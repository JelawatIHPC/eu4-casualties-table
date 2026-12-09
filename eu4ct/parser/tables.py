"""国家信息表格所需的存档数据解析

只提取表格字段，避免构建完整语法树带来的开销。
所有解析函数都基于 EU4 存档中稳定的缩进结构：

    countries={
    \tTAG={
    \t\tkey=value
    \t\tblock={
    ...
"""

import re

from eu4ct.core.patterns import (
    _RE_CHANGED_TAG,
    _RE_PLAYERS_COUNTRIES,
    _RE_TAG_3CHAR,
)
from eu4ct.parser.text import (
    block_values,
    decode_save_text,
    extract_block,
    flag_yes,
    parse_date_tuple,
    sub_block,
    text_value,
    top_level_block,
)

_RE_COUNTRY_START = re.compile(r'\n\t([A-Za-z0-9_]{3})=\{')
_RE_MAP_COLOR = re.compile(r'map_color=\{\s*(\d+)\s+(\d+)\s+(\d+)')
_RE_TECH = re.compile(r'\n\t\ttechnology=\{\s*adm_tech=(\d+)\s+dip_tech=(\d+)\s+mil_tech=(\d+)')
_RE_POWERS = re.compile(r'\n\t\tpowers=\{\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)')
_RE_TOTAL_EXPENSE = re.compile(r'totalexpensetable=\{([^}]*)\}')

# EU4 的累计花费使用 32 位定点数，约 2,147,483.647 后溢出为负数
_MAX_LEDGER = 2147483.647

_RE_LOAN_BLOCK = re.compile(r'\n\t\tloan=\{\n(.*?)\n\t\t\}', re.S)
_RE_LOAN_AMOUNT = re.compile(r'\bamount=(-?\d+(?:\.\d+)?)')
_RE_LOAN_INTEREST = re.compile(r'\binterest=(-?\d+(?:\.\d+)?)')
_RE_LOAN_EXPIRY = re.compile(r'\bexpiry_date=(\d+)\.(\d+)\.(\d+)')
_RE_SUBJECTS = re.compile(r'\n\t\tsubjects=\{\s*([^}]*)\}')
_RE_SUBUNIT_TYPES = re.compile(r'(infantry|cavalry|artillery|heavy_ship|light_ship|galley|transport)=\{([^}]*)\}')
_RE_STARTING_DEV = re.compile(r'starting_development=(-?\d+(?:\.\d+)?)')
_RE_IDEA_ENTRY = re.compile(r'\n\t\t\t([A-Za-z0-9_]+)=(-?\d+)')
# 国家理念组的键名形如 TUR_ideas / CHI_ideas（3 位 TAG + _ideas）
_RE_NATIONAL_IDEA_GROUP = re.compile(r'^[A-Z0-9]{3}_ideas$')
_RE_TAG_3 = re.compile(r'^[A-Za-z0-9_]{3}$')

SIMPLE_FIELDS = {
    'estimated_monthly_income',
    'raw_development',
    'development',
    'capped_development',
    'realm_development',
    'great_power_score',
    'manpower',
    'max_manpower',
    'sailors',
    'max_sailors',
    'treasury',
    'inflation',
    'prestige',
    'stability',
    'legitimacy',
    'devotion',
    'meritocracy',
    'republican_tradition',
    'army_tradition',
    'army_professionalism',
    'war_exhaustion',
    'corruption',
    'innovativeness',
    'government_rank',
    'num_of_subjects',
    'num_of_cities',
    'num_of_total_ports',
    'average_autonomy',
    'overextension_percentage',
    'religious_unity',
    'used_governing_capacity',
    'score_place',
    'total_war_worth',
}

LAND_UNIT_TYPES = ('infantry', 'cavalry', 'artillery')
NAVAL_UNIT_TYPES = ('heavy_ship', 'light_ship', 'galley', 'transport')

_RE_PROVINCE_START = re.compile(r'\n-(\d+)=\{')
_RE_PROV_OWNER = re.compile(r'\n\t\towner="([^"]+)"')
_RE_PROV_TAX = re.compile(r'\n\t\tbase_tax=(-?\d+(?:\.\d+)?)')
_RE_PROV_PROD = re.compile(r'\n\t\tbase_production=(-?\d+(?:\.\d+)?)')
_RE_PROV_MANPOWER = re.compile(r'\n\t\tbase_manpower=(-?\d+(?:\.\d+)?)')
_RE_BUILDINGS = re.compile(r'\n\t\tbuildings=\{(.*?)\n\t\t\}', re.S)
_RE_DEPENDENCY = re.compile(r'\n\tdependency=\{')
_RE_DEP_FIRST = re.compile(r'\bfirst="([^"]+)"')
_RE_DEP_SECOND = re.compile(r'\bsecond="([^"]+)"')
_RE_DEP_TYPE = re.compile(r'\bsubject_type="([^"]+)"')


def _expense_slot(value):
    """还原单个累计花费槽位

    正值直接计入；小额负值视为真实的冲减/退款，不计入总花费；
    极端负值（超出定点范围）按溢出还原。
    """
    if value >= 0:
        return value
    if value > -_MAX_LEDGER:
        return 0.0
    return max(0.0, value + 2 * _MAX_LEDGER)


def _parse_scalars(block):
    """一次遍历提取国家块第二层的标量字段"""
    values = {}
    for line in block.split('\n'):
        if not line.startswith('\t\t'):
            continue
        if line.startswith('\t\t\t'):
            continue
        s = line.strip()
        if not s or '=' not in s:
            continue
        key, _, raw = s.partition('=')
        if key in SIMPLE_FIELDS and raw and not raw.startswith('{'):
            try:
                values[key] = float(raw.strip('"'))
            except ValueError:
                pass
    return values


def parse_country(tag, block, current_date=None):
    """解析单个国家的数据块"""
    scalars = _parse_scalars(block)

    # 名称（自定义国家 / 动态 TAG 会写入 name 字段）
    raw_name = text_value(block, 'name')
    save_name = decode_save_text(raw_name) if raw_name else ''

    changed_match = _RE_CHANGED_TAG.search(block)
    changed_from = changed_match.group(1) if changed_match else ''

    color = (128, 128, 128)
    m = _RE_MAP_COLOR.search(block)
    if m:
        color = (int(m.group(1)), int(m.group(2)), int(m.group(3)))

    tech = (0, 0, 0)
    m = _RE_TECH.search(block)
    if m:
        tech = tuple(int(x) for x in m.groups())

    powers = (0, 0, 0)
    m = _RE_POWERS.search(block)
    if m:
        powers = tuple(int(float(x)) for x in m.groups())

    # 君主点数累计花费：存档按“花费类别=点数”记录
    adm_spent = sum(block_values(block, 'adm_spent_indexed'))
    dip_spent = sum(block_values(block, 'dip_spent_indexed'))
    mil_spent = sum(block_values(block, 'mil_spent_indexed'))

    # 金钱累计花费
    money_spent = 0.0
    monthly_expense = 0.0
    last_income = scalars.get('estimated_monthly_income', 0.0)
    ledger = sub_block(block, 'ledger')
    if ledger:
        m = _RE_TOTAL_EXPENSE.search(ledger)
        if m:
            money_spent = sum(_expense_slot(float(x)) for x in m.group(1).split())
        m = re.search(r'lastmonthexpense=(-?\d+(?:\.\d+)?)', ledger)
        if m:
            monthly_expense = float(m.group(1))
        m = re.search(r'lastmonthincome=(-?\d+(?:\.\d+)?)', ledger)
        if m:
            last_income = float(m.group(1))

    # 贷款：到期日早于当前日期的贷款是已偿还但残留在存档里的条目，
    # pdx.tools 不计入当前负债，这里同样剔除（保存日期未知时无法判断）。
    debt = 0.0
    monthly_interest = 0.0
    loan_count = 0
    for lm in _RE_LOAN_BLOCK.finditer(block):
        body = lm.group(1)
        em = _RE_LOAN_EXPIRY.search(body)
        if current_date and em:
            expiry = (int(em.group(1)), int(em.group(2)), int(em.group(3)))
            if expiry < current_date:
                continue
        am = _RE_LOAN_AMOUNT.search(body)
        im = _RE_LOAN_INTEREST.search(body)
        if am:
            amount = float(am.group(1))
            debt += amount
            loan_count += 1
            if im:
                monthly_interest += amount * float(im.group(1)) / 1200.0

    # 附属国
    subjects = []
    m = _RE_SUBJECTS.search(block)
    if m:
        subjects = [t for t in m.group(1).split() if _RE_TAG_3.match(t)]

    # 陆军 / 海军单位数
    land_regiments = 0
    navy_ships = 0
    m = re.search(r'\n\t\tnum_subunits_type_and_cat=\{', block)
    if m:
        subunit_block = extract_block(block, m.end() - 1) or ''
        for unit, body in _RE_SUBUNIT_TYPES.findall(subunit_block):
            count = sum(int(x) for x in re.findall(r'=(\d+)', body))
            if unit in LAND_UNIT_TYPES:
                land_regiments += count
            elif unit in NAVAL_UNIT_TYPES:
                navy_ships += count

    # 开局发展度（用于计算发展度增量）
    starting_dev = 0.0
    hist = sub_block(block, 'historic_stats_cache')
    if hist:
        m = _RE_STARTING_DEV.search(hist)
        if m:
            starting_dev = float(m.group(1))

    # 已点亮的理念数量（不含国家理念组）
    idea_points = 0
    idea_groups = sub_block(block, 'active_idea_groups')
    if idea_groups:
        for group_key, value in _RE_IDEA_ENTRY.findall(idea_groups):
            if _RE_NATIONAL_IDEA_GROUP.match(group_key):
                continue
            idea_points += int(value)

    development = scalars.get('raw_development', 0.0)
    if development <= 0:
        development = scalars.get('development', 0.0)

    legitimacy = scalars.get('legitimacy')
    if legitimacy is None:
        legitimacy = scalars.get('devotion')
    if legitimacy is None:
        legitimacy = scalars.get('republican_tradition')
    if legitimacy is None:
        legitimacy = scalars.get('meritocracy', 0.0)

    return {
        'tag': tag,
        'save_name': save_name,
        'color': color,
        'human': flag_yes(block, 'human') or flag_yes(block, 'was_player'),
        'was_player': flag_yes(block, 'was_player'),
        'changed_tag_from': changed_from,
        'is_great_power': flag_yes(block, 'is_great_power'),
        'monthly_income': round(scalars.get('estimated_monthly_income', 0.0), 3),
        'last_month_income': round(last_income, 3),
        'monthly_expense': round(monthly_expense, 3),
        'development': round(development, 3),
        'capped_development': round(scalars.get('capped_development', development), 3),
        'realm_development': round(scalars.get('realm_development', development), 3),
        'starting_development': round(starting_dev, 3),
        'great_power_score': round(scalars.get('great_power_score', 0.0), 3),
        'land_forcelimit': 0.0,  # 由 metrics 计算
        'army_men': land_regiments * 1000,
        'land_regiments': land_regiments,
        'navy_ships': navy_ships,
        'max_manpower': round(scalars.get('max_manpower', 0.0), 3),
        'manpower': round(scalars.get('manpower', 0.0), 3),
        'max_sailors': round(scalars.get('max_sailors', 0.0), 3),
        'sailors': round(scalars.get('sailors', 0.0), 3),
        'adm_spent': int(round(adm_spent)),
        'dip_spent': int(round(dip_spent)),
        'mil_spent': int(round(mil_spent)),
        'idea_points': idea_points,
        'money_spent': round(money_spent, 2),
        'debt': round(debt, 2),
        'loan_count': loan_count,
        'monthly_interest': round(monthly_interest, 3),
        'treasury': round(scalars.get('treasury', 0.0), 3),
        'inflation': round(scalars.get('inflation', 0.0), 3),
        'prestige': round(scalars.get('prestige', 0.0), 2),
        'stability': round(scalars.get('stability', 0.0), 2),
        'legitimacy': round(float(legitimacy or 0.0), 2),
        'army_tradition': round(scalars.get('army_tradition', 0.0), 2),
        'army_professionalism': round(scalars.get('army_professionalism', 0.0), 4),
        'war_exhaustion': round(scalars.get('war_exhaustion', 0.0), 3),
        'corruption': round(scalars.get('corruption', 0.0), 3),
        'innovativeness': round(scalars.get('innovativeness', 0.0), 3),
        'government_rank': int(scalars.get('government_rank', 0)),
        'autonomy': round(scalars.get('average_autonomy', 0.0), 2),
        'overextension': round(scalars.get('overextension_percentage', 0.0) * 100.0, 2),
        'religious_unity': round(scalars.get('religious_unity', 0.0), 3),
        'tech_adm': tech[0],
        'tech_dip': tech[1],
        'tech_mil': tech[2],
        'power_adm': powers[0],
        'power_dip': powers[1],
        'power_mil': powers[2],
        'subjects': subjects,
        'num_subjects': len(subjects),
        'provinces': 0,
        'regimental_camps': 0,
        'conscription_centers': 0,
    }


def parse_players_countries(gamestate):
    """解析 players_countries 块，返回 ``{tag: 玩家名}``"""
    m = _RE_PLAYERS_COUNTRIES.search(gamestate)
    if not m:
        return {}

    start = m.end()
    depth = 1
    pos = start
    n = len(gamestate)
    tokens = []

    while pos < n and depth > 0:
        ch = gamestate[pos]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                break
        elif ch == '"':
            end = gamestate.find('"', pos + 1)
            if end < 0:
                break
            tokens.append(gamestate[pos + 1:end])
            pos = end + 1
            continue
        pos += 1

    players = {}
    for i in range(0, len(tokens) - 1, 2):
        name, tag = tokens[i], tokens[i + 1]
        if _RE_TAG_3CHAR.match(tag):
            players[tag] = decode_save_text(name)
    return players


def parse_countries(gamestate, date_text=''):
    """解析所有国家，返回 ``{tag: country dict}``"""
    countries_block = top_level_block(gamestate, 'countries')
    if not countries_block:
        return {}

    current_date = parse_date_tuple(date_text)
    starts = list(_RE_COUNTRY_START.finditer(countries_block))
    countries = {}
    for i, m in enumerate(starts):
        # 国家块之间是连续的：下一个国家块起始位置即当前块结束位置
        end = starts[i + 1].start() if i + 1 < len(starts) else len(countries_block)
        block = countries_block[m.end() - 1:end]
        tag = m.group(1)
        countries[tag] = parse_country(tag, block, current_date)
    return countries


def parse_provinces(gamestate):
    """按所有者聚合省份数据"""
    provinces_block = top_level_block(gamestate, 'provinces')
    if not provinces_block:
        return {}

    result = {}
    starts = list(_RE_PROVINCE_START.finditer(provinces_block))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(provinces_block)
        block = provinces_block[m.end() - 1:end]

        owner = _RE_PROV_OWNER.search(block)
        if not owner or owner.group(1) == '':
            continue
        tag = owner.group(1)

        entry = result.get(tag)
        if entry is None:
            entry = {
                'provinces': 0,
                'development': 0.0,
                'regimental_camps': 0,
                'conscription_centers': 0,
            }
            result[tag] = entry

        entry['provinces'] += 1

        tax = _RE_PROV_TAX.search(block)
        prod = _RE_PROV_PROD.search(block)
        mp = _RE_PROV_MANPOWER.search(block)
        if tax:
            entry['development'] += float(tax.group(1))
        if prod:
            entry['development'] += float(prod.group(1))
        if mp:
            entry['development'] += float(mp.group(1))

        bm = _RE_BUILDINGS.search(block)
        if bm:
            buildings = bm.group(1)
            entry['regimental_camps'] += buildings.count('regimental_camp=yes')
            entry['conscription_centers'] += buildings.count('conscription_center=yes')

    return result


def parse_dependencies(gamestate):
    """解析附庸关系，返回 ``[(宗主, 附庸, 类型)]``"""
    dip = top_level_block(gamestate, 'diplomacy')
    if not dip:
        return []

    result = []
    for m in _RE_DEPENDENCY.finditer(dip):
        block = extract_block(dip, m.end() - 1)
        if not block:
            continue
        first = _RE_DEP_FIRST.search(block)
        second = _RE_DEP_SECOND.search(block)
        stype = _RE_DEP_TYPE.search(block)
        if first and second:
            result.append((first.group(1), second.group(1), stype.group(1) if stype else 'vassal'))
    return result
