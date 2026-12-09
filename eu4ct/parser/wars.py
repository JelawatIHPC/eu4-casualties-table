"""战争、战役与省份控制信息解析。"""

import re

from eu4ct.core.analyzer import extract_war_dates, merge_active_wars
from eu4ct.core.patterns import (
    _RE_ACTIVE_WAR,
    _RE_ATTACKERS,
    _RE_BATTLE_BLOCK,
    _RE_BATTLE_COUNTRY,
    _RE_BATTLE_UNIT,
    _RE_CONTROLLER,
    _RE_DEFENDERS,
    _RE_HISTORY,
    _RE_LOCATION,
    _RE_OWNER,
    _RE_PARTICIPANTS,
    _RE_PERSISTENT_ATTACKERS,
    _RE_PERSISTENT_DEFENDERS,
    _RE_PREVIOUS_WAR,
    _RE_PROV_ID,
    _RE_RESULT,
    _RE_WAR_NAME,
    get_prov_name,
)
from eu4ct.core.text_encoding import decode_text

WAR_TYPE_ACTIVE = 'active'
WAR_TYPE_HISTORY = 'history'


# ============================================================================
# 战争块
# ============================================================================

def extract_war_blocks(content, pattern, war_type):
    """从 gamestate 中提取所有战争块"""
    wars = []
    pos = 0
    war_num = 0

    while True:
        match = pattern.search(content, pos)
        if not match:
            break

        start = match.start()
        brace_start = match.end() - 1
        brace_count = 1
        end = brace_start

        for i in range(brace_start + 1, len(content)):
            c = content[i]
            if c == '{':
                brace_count += 1
            elif c == '}':
                brace_count -= 1
                if brace_count == 0:
                    end = i
                    break

        war_content = content[start:end + 1]
        war_num += 1

        name_match = _RE_WAR_NAME.search(war_content)
        if name_match:
            raw_name = name_match.group(1)
            name = decode_text(raw_name, new_version=True)
        else:
            name = 'Unknown'

        wars.append({
            'index': war_num,
            'type': war_type,
            'name': name,
            'content': war_content,
        })
        pos = end + 1

    return wars


def extract_active_war_blocks(content):
    return extract_war_blocks(content, _RE_ACTIVE_WAR, WAR_TYPE_ACTIVE)


def extract_previous_war_blocks(content):
    return extract_war_blocks(content, _RE_PREVIOUS_WAR, WAR_TYPE_HISTORY)


def extract_war_sides(war_content):
    """从战争内容中提取攻击方和防守方 TAG 集合"""
    attackers = set()
    defenders = set()

    patt_match = _RE_PERSISTENT_ATTACKERS.search(war_content)
    pdef_match = _RE_PERSISTENT_DEFENDERS.search(war_content)

    if patt_match:
        attackers = set(patt_match.group(1).strip().split())
    elif _RE_ATTACKERS.search(war_content):
        attackers = set(_RE_ATTACKERS.search(war_content).group(1).strip().split())

    if pdef_match:
        defenders = set(pdef_match.group(1).strip().split())
    elif _RE_DEFENDERS.search(war_content):
        defenders = set(_RE_DEFENDERS.search(war_content).group(1).strip().split())

    return attackers, defenders


def extract_participants_from_war(war_content):
    """从战争内容中提取所有参战者的 losses 数据和 value"""
    participants = []
    for match in _RE_PARTICIPANTS.finditer(war_content):
        value = float(match.group(1))
        tag = match.group(2)
        war_score = float(match.group(3))
        members_str = match.group(4).strip()
        members = [int(x) for x in members_str.split()]
        participants.append({
            'tag': tag,
            'value': value,
            'war_score': war_score,
            'members': members,
        })
    return participants


# ============================================================================
# 战争选项
# ============================================================================

def participants_list(participants):
    """把 ``{tag: {'members': [...], 'value': v}}`` 转为生成伤亡数据用的列表"""
    return [
        {
            'tag': tag,
            'value': data.get('value', 0),
            'war_score': 0,
            'members': data['members'],
        }
        for tag, data in participants.items()
    ]


def war_loss_sum(participants):
    """按伤亡统计口径累加战争总损失（伤亡 + 损耗）"""
    total = 0
    for data in participants.values():
        m = data['members']
        for idx in (0, 1, 3, 4, 6, 7):
            if idx < len(m):
                total += m[idx]
    return total


def _war_descriptor(war, player_tags):
    """创建战争选项描述（供前端下拉框使用）"""
    return {
        'id': war['id'],
        'type': war['type'],
        'name': war['name'],
        'start_date': war.get('start_date', ''),
        'end_date': war.get('end_date', ''),
        'casualties': war['casualties'],
        'attacker_count': len(war['attackers']),
        'defender_count': len(war['defenders']),
        'player_attacker_count': len(war['attackers'] & player_tags),
        'player_defender_count': len(war['defenders'] & player_tags),
        'war': war,
    }


def build_active_war_options(active_blocks, player_tags):
    candidates = []
    for war in active_blocks:
        attackers, defenders = extract_war_sides(war['content'])
        if not (attackers & player_tags) or not (defenders & player_tags):
            continue
        candidates.append({
            'name': war['name'],
            'content': war['content'],
            'attackers': attackers,
            'defenders': defenders,
            'participants': extract_participants_from_war(war['content']),
        })

    if not candidates:
        return []

    merged_groups = merge_active_wars(candidates, player_tags)
    options = []
    for idx, group in enumerate(merged_groups):
        war = {
            'id': f'a{idx}',
            'type': WAR_TYPE_ACTIVE,
            'name': group['name'],
            'attackers': group['attackers'],
            'defenders': group['defenders'],
            'participants': group['participants'],
            'contents': group.get('contents', []),
            'start_date': '',
            'end_date': '',
            'casualties': war_loss_sum(group['participants']),
        }
        options.append(_war_descriptor(war, player_tags))

    options.sort(key=lambda o: o['casualties'], reverse=True)
    return options


def build_history_war_options(history_blocks, player_tags):
    options = []
    for war in history_blocks:
        attackers, defenders = extract_war_sides(war['content'])
        if not (attackers & player_tags) or not (defenders & player_tags):
            continue

        parts = extract_participants_from_war(war['content'])
        participants = {
            p['tag']: {'members': p['members'], 'value': p['value']}
            for p in parts
        }
        casualties = war_loss_sum(participants)
        if casualties <= 0:
            continue

        start_date, end_date = extract_war_dates(war['content'])
        model = {
            'id': 'h%d' % war['index'],
            'type': WAR_TYPE_HISTORY,
            'name': war['name'],
            'attackers': attackers,
            'defenders': defenders,
            'participants': participants,
            'contents': [war['content']],
            'start_date': start_date or '',
            'end_date': end_date or '',
            'casualties': casualties,
        }
        options.append(_war_descriptor(model, player_tags))

    options.sort(key=lambda o: o['casualties'], reverse=True)
    return options


def build_war_options(active_blocks, history_blocks, player_tags):
    """构建可供选择的战争列表

    Returns:
        tuple: (options, wars_by_id)
    """
    active_options = build_active_war_options(active_blocks, player_tags)
    history_options = build_history_war_options(history_blocks, player_tags)
    options = active_options + history_options
    wars_by_id = {opt['id']: opt['war'] for opt in options}
    return options, wars_by_id


# ============================================================================
# 省份控制信息
# ============================================================================

def extract_province_info(content):
    """提取所有省份的 ID、owner、controller"""
    provinces = []
    content_len = len(content)

    for match in _RE_PROV_ID.finditer(content):
        prov_id = -int(match.group(1))
        block_start = match.end()

        brace_count = 1
        pos = block_start

        while pos < content_len and brace_count > 0:
            ch = content[pos]
            if ch == '{':
                brace_count += 1
            elif ch == '}':
                brace_count -= 1
                if brace_count == 0:
                    break
            next_open = content.find('{', pos + 1)
            next_close = content.find('}', pos + 1)
            if next_open == -1 and next_close == -1:
                break
            elif next_open == -1:
                pos = next_close
            elif next_close == -1:
                pos = next_open
            else:
                pos = min(next_open, next_close)

        block_content = content[block_start:pos]

        owner_match = _RE_OWNER.search(block_content)
        controller_match = _RE_CONTROLLER.search(block_content)

        owner = owner_match.group(1) if owner_match else ''
        controller = controller_match.group(1) if controller_match else ''

        if owner and controller:
            provinces.append((prov_id, owner, controller))

    provinces.sort(key=lambda x: x[0])
    return provinces


# ============================================================================
# 战役
# ============================================================================

def extract_battles_with_dates(war_content):
    """从战争 history 块中提取所有 battle 数据（包含日期）"""
    history_match = _RE_HISTORY.search(war_content)
    if not history_match:
        return []

    start = history_match.end()
    brace_count = 1
    pos = start
    war_len = len(war_content)

    battles = []

    while pos < war_len and brace_count > 0:
        ch = war_content[pos]
        if ch == '{':
            brace_count += 1
        elif ch == '}':
            brace_count -= 1
            if brace_count == 0:
                break
        elif ch == '\n':
            line_end = war_content.find('\n', pos + 1)
            if line_end == -1:
                line_end = war_len
            line = war_content[pos:line_end].strip()

            date_match = _RE_BATTLE_BLOCK.match(line)
            if date_match:
                date_str = date_match.group(1)

                line_content = war_content[pos:line_end]
                brace_idx = line_content.rfind('{')
                if brace_idx == -1:
                    pos = line_end + 1
                    continue

                block_brace = 1
                block_pos = pos + brace_idx + 1
                battle_lines = []
                while block_pos < war_len and block_brace > 0:
                    bch = war_content[block_pos]
                    if bch == '{':
                        block_brace += 1
                    elif bch == '}':
                        block_brace -= 1
                    elif bch == '\n':
                        bline_end = war_content.find('\n', block_pos + 1)
                        if bline_end == -1:
                            bline_end = war_len
                        bline = war_content[block_pos:bline_end].strip()
                        block_brace += bline.count('{') - bline.count('}')
                        battle_lines.append(bline)
                        block_pos = bline_end
                        continue
                    block_pos += 1

                battle_info = parse_battle_data(battle_lines)
                if battle_info:
                    battles.append((date_str, battle_info))

        pos += 1

    return battles


def extract_battles_from_war(war_content):
    """从战争 history 块中提取所有 battle 数据，返回按参战人数排序的 top 5"""
    history_match = _RE_HISTORY.search(war_content)
    if not history_match:
        return []

    start = history_match.end()
    brace_count = 1
    pos = start
    war_len = len(war_content)

    battles = []

    while pos < war_len and brace_count > 0:
        ch = war_content[pos]
        if ch == '{':
            brace_count += 1
        elif ch == '}':
            brace_count -= 1
            if brace_count == 0:
                break
        elif ch == '\n':
            line_end = war_content.find('\n', pos + 1)
            if line_end == -1:
                line_end = war_len
            line = war_content[pos:line_end].strip()

            if line == 'battle={':
                line_raw = war_content[pos:line_end]
                brace_idx = line_raw.rfind('{')
                if brace_idx == -1:
                    pos = line_end + 1
                    continue

                block_brace = 1
                block_pos = pos + brace_idx + 1
                battle_lines = []
                while block_pos < war_len and block_brace > 0:
                    bch = war_content[block_pos]
                    if bch == '{':
                        block_brace += 1
                    elif bch == '}':
                        block_brace -= 1
                        if block_brace == 0:
                            break
                    elif bch == '\n':
                        bline_end = war_content.find('\n', block_pos + 1)
                        if bline_end == -1:
                            bline_end = war_len
                        bline = war_content[block_pos:bline_end].strip()
                        block_brace += bline.count('{') - bline.count('}')
                        battle_lines.append(bline)
                        block_pos = bline_end
                        continue
                    block_pos += 1

                battle_info = parse_battle_data(battle_lines)
                if battle_info:
                    battles.append(battle_info)

        pos += 1

    battles.sort(key=lambda x: x['total_forces'], reverse=True)
    return battles[:5]


def parse_battle_data(battle_lines):
    """解析单个 battle 块的数据"""
    location = None
    result_str = None
    attacker_forces = 0
    defender_forces = 0
    attacker_country = None
    defender_country = None

    current_side = None
    for line in battle_lines:
        if not line:
            continue

        loc_match = _RE_LOCATION.match(line)
        if loc_match:
            location = int(loc_match.group(1))
            continue

        res_match = _RE_RESULT.match(line)
        if res_match:
            result_str = res_match.group(1)
            continue

        if line == 'attacker={':
            current_side = 'attacker'
            continue
        elif line == 'defender={':
            current_side = 'defender'
            continue
        elif line == '}':
            current_side = None
            continue

        if current_side == 'attacker':
            num_match = _RE_BATTLE_UNIT.match(line)
            if num_match:
                attacker_forces += int(num_match.group(2))
            country_match = _RE_BATTLE_COUNTRY.match(line)
            if country_match:
                attacker_country = country_match.group(1)
        elif current_side == 'defender':
            num_match = _RE_BATTLE_UNIT.match(line)
            if num_match:
                defender_forces += int(num_match.group(2))
            country_match = _RE_BATTLE_COUNTRY.match(line)
            if country_match:
                defender_country = country_match.group(1)

    if location is None:
        return None

    attacker_won = (result_str == 'yes')

    return {
        'location': get_prov_name(location),
        'location_id': location,
        'result': '攻击方胜利' if attacker_won else '防守方胜利',
        'attacker_won': attacker_won,
        'attacker_country': attacker_country,
        'defender_country': defender_country,
        'attacker_forces': attacker_forces,
        'defender_forces': defender_forces,
        'total_forces': attacker_forces + defender_forces,
    }
