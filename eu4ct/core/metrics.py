"""指标计算与列定义

把解析出的原始存档字段转换成信息表格中的指标，并给出列的元数据。
"""

import os

from eu4ct.data.tag_names import TAG_TO_NAME

# ============================================================================
# 列定义
# ============================================================================
# kind 决定前端/CSV 的显示方式：
#   int    整数（千分位）
#   float0 保留 0 位小数
#   float1 保留 1 位小数
#   float2 保留 2 位小数
#   men    人力/兵力（存档以“千人”为单位，展示为具体人数）
#   percent1 百分比（数值已在 0-100 区间）
#   rank   政府等级

COLUMNS = [
    # ---- 默认列 ----
    {'key': 'monthly_income', 'label': '月收入', 'group': '经济', 'kind': 'float1', 'default': True,
     'tooltip': '存档记录的月度收入估算值（estimated_monthly_income）'},
    {'key': 'development', 'label': '发展度', 'group': '发展', 'kind': 'float0', 'default': True,
     'tooltip': '本国所有省份的发展度总和（税收+生产+人力），即存档中的 raw_development'},
    {'key': 'great_power_dev', 'label': '列强发展', 'group': '发展', 'kind': 'float1', 'default': True,
     'tooltip': '自身发展度 + 附庸发展度的 50%（附庸、侯国、联姻共主等，不含朝贡国）'},
    {'key': 'land_forcelimit', 'label': '陆军上限', 'group': '军事', 'kind': 'int', 'default': True,
     'tooltip': '估算值：6 + 0.1×发展度（按平均自治扣减）+ 军营/征兵中心 + 附庸加成；不含理念、政体等国家修正'},
    {'key': 'army_men', 'label': '当前陆军总人数', 'group': '军事', 'kind': 'men', 'default': True,
     'tooltip': '当前陆军团数 × 1000（步兵+骑兵+炮兵）'},
    {'key': 'max_manpower', 'label': '人力上限', 'group': '军事', 'kind': 'men', 'default': True,
     'tooltip': '人力池上限'},
    {'key': 'manpower', 'label': '当前人力', 'group': '军事', 'kind': 'men', 'default': True,
     'tooltip': '人力池中当前可用人力'},
    {'key': 'adm_spent', 'label': '行政点数花费', 'group': '点数', 'kind': 'int', 'default': True,
     'tooltip': '自开局以来累计消耗的行政点数（存档 adm_spent_indexed 合计）'},
    {'key': 'dip_spent', 'label': '外交点数花费', 'group': '点数', 'kind': 'int', 'default': True,
     'tooltip': '自开局以来累计消耗的外交点数（存档 dip_spent_indexed 合计）'},
    {'key': 'mil_spent', 'label': '军事点数花费', 'group': '点数', 'kind': 'int', 'default': True,
     'tooltip': '自开局以来累计消耗的军事点数（存档 mil_spent_indexed 合计）'},
    {'key': 'money_spent', 'label': '金钱总花费', 'group': '经济', 'kind': 'float1', 'default': True,
     'tooltip': '自开局以来累计支出（存档 ledger 的 totalexpensetable 合计）；切换 TAG 时游戏可能重置该计数'},
    {'key': 'debt', 'label': '目前负债', 'group': '经济', 'kind': 'float1', 'default': True,
     'tooltip': '当前所有未偿还贷款的本金合计（已剔除到期后残留在存档中的偿还贷款）'},

    # ---- 可选列 ----
    {'key': 'treasury', 'label': '国库', 'group': '经济', 'kind': 'float1', 'default': False,
     'tooltip': '当前国库余额'},
    {'key': 'monthly_expense', 'label': '月支出', 'group': '经济', 'kind': 'float1', 'default': False,
     'tooltip': '上个月的总支出'},
    {'key': 'loan_count', 'label': '贷款笔数', 'group': '经济', 'kind': 'int', 'default': False,
     'tooltip': '当前未偿还贷款数量（不含已偿还贷款）'},
    {'key': 'monthly_interest', 'label': '月利息', 'group': '经济', 'kind': 'float2', 'default': False,
     'tooltip': '按各笔贷款利率估算的每月利息支出'},
    {'key': 'inflation', 'label': '通货膨胀', 'group': '经济', 'kind': 'percent1', 'default': False,
     'tooltip': '当前通货膨胀率'},
    {'key': 'army_tradition', 'label': '陆军传统', 'group': '军事', 'kind': 'float1', 'default': False,
     'tooltip': '当前陆军传统'},
    {'key': 'army_professionalism', 'label': '陆军职业度', 'group': '军事', 'kind': 'percent1', 'default': False,
     'tooltip': '当前陆军职业度'},
    {'key': 'navy_ships', 'label': '海军舰船', 'group': '军事', 'kind': 'int', 'default': False,
     'tooltip': '当前海军舰船数量（重型/轻型/桨帆/运输）'},
    {'key': 'max_sailors', 'label': '水手上限', 'group': '军事', 'kind': 'men', 'default': False,
     'tooltip': '水手池上限'},
    {'key': 'sailors', 'label': '当前水手', 'group': '军事', 'kind': 'men', 'default': False,
     'tooltip': '当前可用水手'},
    {'key': 'war_exhaustion', 'label': '战争疲惫', 'group': '军事', 'kind': 'float2', 'default': False,
     'tooltip': '当前战争疲惫值'},
    {'key': 'provinces', 'label': '省份数', 'group': '发展', 'kind': 'int', 'default': False,
     'tooltip': '当前拥有的省份数量'},
    {'key': 'starting_development', 'label': '开局发展度', 'group': '发展', 'kind': 'float0', 'default': False,
     'tooltip': '存档记录的本国开局发展度'},
    {'key': 'dev_growth', 'label': '发展度增量', 'group': '发展', 'kind': 'float0', 'default': False,
     'tooltip': '当前发展度 - 开局发展度'},
    {'key': 'autonomy', 'label': '平均自治度', 'group': '发展', 'kind': 'percent1', 'default': False,
     'tooltip': '全国省份的平均自治度'},
    {'key': 'innovativeness', 'label': '创新度', 'group': '发展', 'kind': 'float1', 'default': False,
     'tooltip': '当前创新度'},
    {'key': 'great_power_score', 'label': '列强分数（存档）', 'group': '外交', 'kind': 'float1', 'default': False,
     'tooltip': '游戏内计算并写入存档的列强分数（可能与自定义列强发展公式略有差异）'},
    {'key': 'num_subjects', 'label': '附庸数量', 'group': '外交', 'kind': 'int', 'default': False,
     'tooltip': '当前附属国数量'},
    {'key': 'prestige', 'label': '威望', 'group': '外交', 'kind': 'float1', 'default': False,
     'tooltip': '当前威望'},
    {'key': 'legitimacy', 'label': '正统性', 'group': '外交', 'kind': 'float1', 'default': False,
     'tooltip': '当前正统性（共和/神权政体取对应数值）'},
    {'key': 'government_rank', 'label': '政府等级', 'group': '外交', 'kind': 'rank', 'default': False,
     'tooltip': '1=公国，2=王国，3=帝国'},
    {'key': 'tech_adm', 'label': '行政科技', 'group': '科技', 'kind': 'int', 'default': False,
     'tooltip': '当前行政科技等级'},
    {'key': 'tech_dip', 'label': '外交科技', 'group': '科技', 'kind': 'int', 'default': False,
     'tooltip': '当前外交科技等级'},
    {'key': 'tech_mil', 'label': '军事科技', 'group': '科技', 'kind': 'int', 'default': False,
     'tooltip': '当前军事科技等级'},
    {'key': 'power_adm', 'label': '当前行政点数', 'group': '点数', 'kind': 'int', 'default': False,
     'tooltip': '当前持有的行政点数'},
    {'key': 'power_dip', 'label': '当前外交点数', 'group': '点数', 'kind': 'int', 'default': False,
     'tooltip': '当前持有的外交点数'},
    {'key': 'power_mil', 'label': '当前军事点数', 'group': '点数', 'kind': 'int', 'default': False,
     'tooltip': '当前持有的军事点数'},
    {'key': 'total_points_spent', 'label': '点数总花费', 'group': '点数', 'kind': 'int', 'default': False,
     'tooltip': '行政+外交+军事点数累计花费'},
    {'key': 'idea_points', 'label': '理念', 'group': '点数', 'kind': 'int', 'default': False,
     'tooltip': '当前已点亮的理念数量（各普通理念组进度之和，不含国家理念）'},
    {'key': 'overextension', 'label': '过度扩张', 'group': '其他', 'kind': 'percent1', 'default': False,
     'tooltip': '当前过度扩张百分比'},
    {'key': 'corruption', 'label': '腐败', 'group': '其他', 'kind': 'float2', 'default': False,
     'tooltip': '当前腐败值'},
    {'key': 'religious_unity', 'label': '宗教统一', 'group': '其他', 'kind': 'percent1', 'default': False,
     'tooltip': '当前宗教统一度'},
    {'key': 'score_place', 'label': '分数排名', 'group': '其他', 'kind': 'int', 'default': False,
     'tooltip': '存档记录的国家分数排名'},
]

COLUMN_MAP = {c['key']: c for c in COLUMNS}
DEFAULT_COLUMNS = [c['key'] for c in COLUMNS if c['default']]

# 附庸对宗主陆军上限的贡献（+1 固定值 + 比例）
_SUBJECT_FL_BONUS = {
    'vassal': (1.0, 0.10),
    'client_state': (1.0, 0.10),
    'appanage': (1.0, 0.10),
    'daimyo_vassal': (1.0, 0.10),
    'march': (1.0, 0.20),
}
_SUBJECT_LIKE_TYPES = {
    'vassal', 'client_state', 'appanage', 'daimyo_vassal',
    'march', 'personal_union',
}
# 朝贡国不计入“列强发展”的附庸部分
_GP_EXCLUDED_TYPES = {'tributary_state'}


def _resolve_name(tag, save_name):
    """国家显示名：优先使用内置中文映射，其次使用存档内名称"""
    name = TAG_TO_NAME.get(tag)
    if name:
        return name
    if save_name:
        return save_name
    return tag


def compute_metrics(parsed):
    """计算派生指标，返回完整的国家列表"""
    countries = parsed['countries']
    provinces = parsed['provinces']
    players = parsed['players']
    dependencies = parsed['dependencies']

    # 附庸类型索引
    subject_types = {}
    for overlord, subject, stype in dependencies:
        subject_types[(overlord, subject)] = stype
    overlord_of = {}
    for (overlord, subject), stype in subject_types.items():
        overlord_of[subject] = (overlord, stype)
    actual_pairs = {
        (tag, subject)
        for tag, country in countries.items()
        for subject in country['subjects']
    }

    # 先把省份信息合并到国家
    for tag, country in countries.items():
        prov = provinces.get(tag)
        if prov:
            country['provinces'] = prov['provinces']
            country['regimental_camps'] = prov['regimental_camps']
            country['conscription_centers'] = prov['conscription_centers']
            if country['development'] <= 0 and prov['development'] > 0:
                country['development'] = round(prov['development'], 3)

    # 无附庸加成的陆军上限（用于附庸贡献计算）
    base_fl = {}
    for tag, country in countries.items():
        autonomy = max(0.0, min(100.0, country['autonomy'])) / 100.0
        keep = 1.0 - autonomy
        prov = provinces.get(tag)
        dev = prov['development'] if prov and prov['development'] > 0 else country['development']
        fl = 6.0
        fl += 0.1 * dev * keep
        fl += country['regimental_camps'] * 1.0 * keep
        fl += country['conscription_centers'] * 2.0 * keep
        base_fl[tag] = fl

    # 附庸发展度与陆军上限加成
    subject_dev = {}
    subject_fl_bonus = {}
    for tag, country in countries.items():
        dev_sum = 0.0
        fl_bonus = 0.0
        for subject in country['subjects']:
            sub = countries.get(subject)
            stype = subject_types.get((tag, subject), 'vassal')
            if sub is not None and stype not in _GP_EXCLUDED_TYPES:
                dev_sum += sub['development']
            flat, ratio = _SUBJECT_FL_BONUS.get(stype, (0.0, 0.0))
            if flat or ratio:
                fl_bonus += flat + ratio * base_fl.get(subject, 0.0)
        subject_dev[tag] = dev_sum
        subject_fl_bonus[tag] = fl_bonus

    # 写入派生指标
    for tag, country in countries.items():
        country['name'] = _resolve_name(tag, country['save_name'])
        country['player_name'] = players.get(tag, '')
        country['great_power_dev'] = round(country['development'] + 0.5 * subject_dev.get(tag, 0.0), 3)
        country['subject_development'] = round(subject_dev.get(tag, 0.0), 3)

        fl = base_fl.get(tag, 6.0) + subject_fl_bonus.get(tag, 0.0)
        sub_info = overlord_of.get(tag)
        if sub_info and (sub_info[0], tag) in actual_pairs and sub_info[1] in _SUBJECT_LIKE_TYPES:
            fl -= 3.0
        country['land_forcelimit'] = max(0, int(fl))

        country['dev_growth'] = round(country['development'] - country['starting_development'], 3)
        country['total_points_spent'] = country['adm_spent'] + country['dip_spent'] + country['mil_spent']
        country['army_professionalism'] = round(country['army_professionalism'] * 100.0, 2)
        country['religious_unity'] = round(country['religious_unity'] * 100.0, 2)
        # 存档中的人力/水手以“千人”为单位，统一换算成具体人数
        country['sailors'] = round(country['sailors'] * 1000.0)
        country['max_sailors'] = round(country['max_sailors'] * 1000.0)
        country['manpower'] = round(country['manpower'] * 1000.0)
        country['max_manpower'] = round(country['max_manpower'] * 1000.0)

    return countries


def _default_player_tags(parsed, countries):
    """默认展示的玩家国家：was_player 优先，其次 human，最后 players_countries"""
    alive = lambda tag: countries[tag]['development'] > 0

    tags = [t for t, c in countries.items() if c['was_player'] and alive(t)]
    if not tags:
        tags = [t for t, c in countries.items() if c['human'] and alive(t)]
    if not tags:
        tags = [t for t in parsed['players'] if t in countries and alive(t)]

    tags.sort(key=lambda t: countries[t]['development'], reverse=True)
    return tags


def build_state(parsed, meta, path, elapsed_ms=0):
    """构建前端所需的完整状态"""
    countries = compute_metrics(parsed)
    player_tags = _default_player_tags(parsed, countries)

    items = []
    for tag, c in countries.items():
        items.append({
            'tag': tag,
            'name': c['name'],
            'playerName': c['player_name'],
            'color': list(c['color']),
            'isPlayer': tag in player_tags,
            'isHuman': c['human'],
            'isAlive': c['development'] > 0,
            'metrics': {key: c.get(key, 0) for key in COLUMN_MAP},
        })

    players = [{'tag': t, 'name': countries[t]['name'], 'playerName': countries[t]['player_name']}
               for t in player_tags]

    return {
        'save': {
            'path': path,
            'filename': os.path.basename(path),
            'date': meta.get('date', ''),
            'version': meta.get('version', ''),
            'campaignId': meta.get('campaign_id', ''),
            'multiplayer': meta.get('multiplayer', False),
            'mods': meta.get('mods', []),
            'elapsedMs': int(elapsed_ms),
            'countryCount': len(countries),
            'playerCount': len(players),
        },
        'countries': items,
        'players': players,
        'defaultTags': player_tags,
        'columns': COLUMNS,
        'defaultColumns': DEFAULT_COLUMNS,
    }
