"""
分析器模块
包含所有数据分析功能：伤亡数据生成、战争日期提取、战争合并逻辑
"""

from eu4ct.core.patterns import get_country_name, is_dynamic_tag, _RE_HISTORY, _RE_DATE_BLOCK


# ============================================================================
# 伤亡数据分析
# ============================================================================

def generate_casualties_data(participants, filter_tags, dynamic_info=None):
    """生成伤亡数据（仅包含指定 tag）
    
    Args:
        dynamic_info: {动态TAG: {'name': 中文名, 'map_color': (R, G, B)}} 用于动态国家名称显示
    """

    casualties_data = []

    for p in participants:
        tag = p['tag']

        if tag not in filter_tags:
            continue

        members = p['members']
        
        # 对动态TAG使用动态名称，否则使用映射名称
        if dynamic_info and tag in dynamic_info:
            name = dynamic_info[tag]['name']
        else:
            name = get_country_name(tag)

        land_casualties = members[0] if len(members) > 0 else 0
        navy_casualties = members[3] if len(members) > 3 else 0
        merc_casualties = members[6] if len(members) > 6 else 0
        total_casualties = land_casualties + navy_casualties + merc_casualties

        land_manpower = members[1] if len(members) > 1 else 0
        navy_manpower = members[4] if len(members) > 4 else 0
        merc_manpower = members[7] if len(members) > 7 else 0
        total_manpower = land_manpower + navy_manpower + merc_manpower

        war_loss = total_casualties + total_manpower

        casualties_data.append({
            'tag': tag,
            'name': name,
            'casualties': total_casualties,
            'manpower_lost': total_manpower,
            'war_loss': war_loss,
            'value': p.get('value', 0)
        })

    casualties_data.sort(key=lambda x: x['casualties'], reverse=True)

    return casualties_data


def extract_war_total_casualties(participants, filter_tags):
    """计算战争双方总伤亡"""
    total = 0
    for p in participants:
        tag = p['tag']
        if tag not in filter_tags:
            continue
        members = p['members']
        land_cas = members[0] if len(members) > 0 else 0
        navy_cas = members[3] if len(members) > 3 else 0
        merc_cas = members[6] if len(members) > 6 else 0
        land_man = members[1] if len(members) > 1 else 0
        navy_man = members[4] if len(members) > 4 else 0
        merc_man = members[7] if len(members) > 7 else 0
        total += land_cas + navy_cas + merc_cas + land_man + navy_man + merc_man
    return total


# ============================================================================
# 战争日期分析
# ============================================================================

def extract_war_dates(war_content):
    """从战争 history 块中提取最早的 add_attacker 和最晚的 rem_defender 日期"""
    history_match = _RE_HISTORY.search(war_content)
    if not history_match:
        return None, None

    start = history_match.end()
    brace_count = 1
    pos = start
    war_len = len(war_content)

    earliest_add_attacker = None
    latest_rem_defender = None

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
            if line and not line.startswith('#') and not line.startswith('name') and not line.startswith('war_goal'):
                date_match = _RE_DATE_BLOCK.match(line)
                if date_match:
                    date_str = date_match.group(1)

                    line_content = war_content[pos:line_end]
                    brace_idx = line_content.rfind('{')
                    if brace_idx == -1:
                        pos = line_end + 1
                        continue

                    block_brace = 1
                    block_pos = pos + brace_idx + 1
                    block_lines = []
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
                            block_lines.append(bline)
                            block_pos = bline_end
                            continue
                        block_pos += 1

                    for bline in block_lines:
                        if 'add_attacker' in bline:
                            if earliest_add_attacker is None or date_str < earliest_add_attacker:
                                earliest_add_attacker = date_str
                        if 'rem_defender' in bline:
                            if latest_rem_defender is None or date_str > latest_rem_defender:
                                latest_rem_defender = date_str

        pos += 1

    return earliest_add_attacker, latest_rem_defender


# ============================================================================
# 战争合并分析
# ============================================================================

def merge_active_wars(active_wars_data, player_tags):
    """合并活跃战争：如果两方有匹配的玩家，则合并双方

    使用并查集合并活跃战争：

    对于任意两场战争 A 和 B：
    - 如果 A 的进攻方与 B 的进攻方有相同玩家（交集非空），
      或 A 的防守方与 B 的防守方有相同玩家（交集非空），
      则将 A 和 B 合并，且 B 的阵营方向与 A 保持一致（不翻转）。

    - 如果 A 的进攻方与 B 的防守方有相同玩家（交集非空），
      或 A 的防守方与 B 的进攻方有相同玩家（交集非空），
      则将 A 和 B 合并，但 B 的阵营方向相对于 A 需要翻转
      （即 B 的进攻方合并到 A 的防守方，B 的防守方合并到 A 的进攻方）。

    合并后的阵营关系：
    - 同一并查集组内的所有战争，根据 flip 标记决定阵营方向：
      - flip=False：该战争的进攻方加入合并后的进攻方，防守方加入合并后的防守方
      - flip=True：该战争的进攻方加入合并后的防守方，防守方加入合并后的进攻方

    合并时累加参战国的伤亡数据：
    - 战损（members[0], members[3], members[6]）：累加求和
    - 损耗（members[1], members[4], members[7]）：取最大值
    - 其他成员：累加求和

    返回合并后的战争组列表，每组包含合并后的 attackers, defenders, 所有 participants 内容
    """
    n = len(active_wars_data)
    if n == 0:
        return []

    parent = list(range(n))
    flipped = [False] * n

    def find(x):
        if parent[x] != x:
            root = find(parent[x])
            flipped[x] = flipped[x] ^ flipped[parent[x]]
            parent[x] = root
        return parent[x]

    def union(i, j, should_flip):
        ri, rj = find(i), find(j)
        if ri == rj:
            return
        parent[rj] = ri
        flipped[rj] = should_flip ^ flipped[i] ^ flipped[j]

    for i in range(n):
        for j in range(i + 1, n):
            ai = active_wars_data[i]['attackers'] & player_tags
            di = active_wars_data[i]['defenders'] & player_tags
            aj = active_wars_data[j]['attackers'] & player_tags
            dj = active_wars_data[j]['defenders'] & player_tags

            if (ai & aj) or (di & dj):
                union(i, j, False)
            elif (ai & dj) or (di & aj):
                union(i, j, True)

    groups = {}
    for i in range(n):
        root = find(i)
        if root not in groups:
            groups[root] = []
        groups[root].append((i, flipped[i]))

    merged = []
    for root, members in groups.items():
        all_attackers = set()
        all_defenders = set()
        all_participants = {}
        all_content = []
        names = []

        for idx, flip in members:
            war = active_wars_data[idx]
            names.append(war['name'])

            if flip:
                all_attackers |= war['defenders']
                all_defenders |= war['attackers']
            else:
                all_attackers |= war['attackers']
                all_defenders |= war['defenders']

            for p in war['participants']:
                tag = p['tag']
                if tag not in all_participants:
                    all_participants[tag] = {'members': list(p['members']), 'value': p.get('value', 0)}
                else:
                    existing = all_participants[tag]
                    max_len = max(len(existing['members']), len(p['members']))
                    new_members = [0] * max_len
                    for k in range(max_len):
                        ek = existing['members'][k] if k < len(existing['members']) else 0
                        pk = p['members'][k] if k < len(p['members']) else 0
                        if k in (0, 3, 6):
                            new_members[k] = ek + pk
                        elif k in (1, 4, 7):
                            new_members[k] = max(ek, pk)
                        else:
                            new_members[k] = ek + pk
                    existing['members'] = new_members
                    existing['value'] += p.get('value', 0)

            all_content.append(war['content'])

        merged.append({
            'type': '活跃（合并）',
            'name': ' / '.join(names) if len(names) > 1 else names[0],
            'attackers': all_attackers,
            'defenders': all_defenders,
            'participants': all_participants,
            'contents': all_content
        })

    return merged