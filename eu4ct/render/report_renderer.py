"""
渲染器模块
包含所有输出渲染功能：Markdown表格生成、战争报告生成
"""

from eu4ct.core.patterns import get_country_name, format_number
from eu4ct.core.analyzer import generate_casualties_data, extract_war_dates


# ============================================================================
# 表格渲染
# ============================================================================

def generate_battle_table(top_battles):
    """生成主要战役 Markdown 表格（不含序号列）"""
    if not top_battles:
        return ""

    lines = []
    lines.append("")
    lines.append("**主要战役**:")
    lines.append("")
    lines.append("| 地点 | 结果 | 攻击方人数 | 防守方人数 | 总人数 |")
    lines.append("|------|------|------------|------------|--------|")
    for b in top_battles:
        lines.append(f"| {b['location']} | {b['result']} | {format_number(b['attacker_forces'])} | {format_number(b['defender_forces'])} | **{format_number(b['total_forces'])}** |")
    lines.append("")

    return '\n'.join(lines)


def generate_markdown_table_combined(attacker_data, defender_data, tag_to_player=None):
    """生成左右两栏合并的 Markdown 表格（攻击方 | 防守方）

    当 tag_to_player 为空时，不显示"玩家"列
    """

    show_player = bool(tag_to_player)

    lines = []
    if show_player:
        lines.append("| 攻击方 | 玩家 | 伤亡 | 损耗 | 战损 | 贡献 | 防守方 | 玩家 | 伤亡 | 损耗 | 战损 | 贡献 |")
        lines.append("|--------|------|------|------|------|------|--------|------|------|------|------|------|")
    else:
        lines.append("| 攻击方 | 伤亡 | 损耗 | 战损 | 贡献 | 防守方 | 伤亡 | 损耗 | 战损 | 贡献 |")
        lines.append("|--------|------|------|------|------|--------|------|------|------|------|")

    max_rows = max(len(attacker_data), len(defender_data))

    att_max_contrib = max((d.get('contribution', 0) for d in attacker_data), default=0)
    def_max_contrib = max((d.get('contribution', 0) for d in defender_data), default=0)

    for i in range(max_rows):
        att = attacker_data[i] if i < len(attacker_data) else None
        def_ = defender_data[i] if i < len(defender_data) else None

        att_name = f"**{att['name']}**" if att else ""
        att_cas = format_number(att['war_loss']) if att else ""
        att_man = format_number(att['manpower_lost']) if att else ""
        att_loss = f"**{format_number(att['casualties'])}**" if att else ""
        att_contrib_val = att.get('contribution', 0) if att else 0
        att_contrib = f"**{att_contrib_val}%**" if att and att_contrib_val == att_max_contrib and att_contrib_val > 0 else f"{att_contrib_val}%" if att else ""

        def_name = f"**{def_['name']}**" if def_ else ""
        def_cas = format_number(def_['war_loss']) if def_ else ""
        def_man = format_number(def_['manpower_lost']) if def_ else ""
        def_loss = f"**{format_number(def_['casualties'])}**" if def_ else ""
        def_contrib_val = def_.get('contribution', 0) if def_ else 0
        def_contrib = f"**{def_contrib_val}%**" if def_ and def_contrib_val == def_max_contrib and def_contrib_val > 0 else f"{def_contrib_val}%" if def_ else ""

        if show_player:
            att_player = tag_to_player.get(att['tag'], '') if att else ''
            def_player = tag_to_player.get(def_['tag'], '') if def_ else ''
            lines.append(f"| {att_name} | {att_player} | {att_cas} | {att_man} | {att_loss} | {att_contrib} | {def_name} | {def_player} | {def_cas} | {def_man} | {def_loss} | {def_contrib} |")
        else:
            lines.append(f"| {att_name} | {att_cas} | {att_man} | {att_loss} | {att_contrib} | {def_name} | {def_cas} | {def_man} | {def_loss} | {def_contrib} |")

    if show_player:
        att_total_cas = sum(d['casualties'] for d in attacker_data)
        att_total_man = sum(d['manpower_lost'] for d in attacker_data)
        att_total_war = sum(d['war_loss'] for d in attacker_data)
        def_total_cas = sum(d['casualties'] for d in defender_data)
        def_total_man = sum(d['manpower_lost'] for d in defender_data)
        def_total_war = sum(d['war_loss'] for d in defender_data)
        lines.append(f"| **攻击方总计** | | **{format_number(att_total_war)}** | **{format_number(att_total_man)}** | **{format_number(att_total_cas)}** | | **防守方总计** | | **{format_number(def_total_war)}** | **{format_number(def_total_man)}** | **{format_number(def_total_cas)}** | |")
    else:
        att_total_cas = sum(d['casualties'] for d in attacker_data)
        att_total_man = sum(d['manpower_lost'] for d in attacker_data)
        att_total_war = sum(d['war_loss'] for d in attacker_data)
        def_total_cas = sum(d['casualties'] for d in defender_data)
        def_total_man = sum(d['manpower_lost'] for d in defender_data)
        def_total_war = sum(d['war_loss'] for d in defender_data)
        lines.append(f"| **攻击方总计** | **{format_number(att_total_war)}** | **{format_number(att_total_man)}** | **{format_number(att_total_cas)}** | | **防守方总计** | **{format_number(def_total_war)}** | **{format_number(def_total_man)}** | **{format_number(def_total_cas)}** | |")
    lines.append("")

    return '\n'.join(lines)


# ============================================================================
# 战争报告渲染
# ============================================================================

def generate_war_markdown(war, player_tags, attackers, defenders, tag_to_player=None, dynamic_info=None, parser=None):
    """为单场战争生成 Markdown 内容
    返回 None 表示不符合条件需要跳过

    Args:
        dynamic_info: {动态TAG: {'name': 中文名, 'map_color': (R, G, B)}} 用于动态国家名称显示
        parser: SaveParser 实例，用于提取主要战役
    """

    attacker_players = attackers & player_tags
    defender_players = defenders & player_tags

    if not attacker_players or not defender_players:
        return None

    if war['type'] == '历史':
        participants_raw = war['participants']
        attacker_data = generate_casualties_data(participants_raw, attacker_players, dynamic_info)
        defender_data = generate_casualties_data(participants_raw, defender_players, dynamic_info)
        att_total_loss = sum(d['war_loss'] for d in attacker_data)
        def_total_loss = sum(d['war_loss'] for d in defender_data)
        if att_total_loss == 0 or def_total_loss == 0:
            return None
    else:
        participants_raw = war['participants']
        participants_list = [
            {'tag': t, 'war_score': 0, 'value': v.get('value', 0), 'members': v['members']}
            if isinstance(v, dict) else {'tag': t, 'war_score': 0, 'value': 0, 'members': v}
            for t, v in participants_raw.items()
        ]
        attacker_data = generate_casualties_data(participants_list, attacker_players, dynamic_info)
        defender_data = generate_casualties_data(participants_list, defender_players, dynamic_info)

    total_casualties = sum(d['war_loss'] for d in attacker_data) + sum(d['war_loss'] for d in defender_data)

    # 计算贡献比
    att_total_value = sum(d['value'] for d in attacker_data)
    def_total_value = sum(d['value'] for d in defender_data)

    for d in attacker_data:
        d['contribution'] = round(d['value'] / att_total_value * 100) if att_total_value > 0 else 0
    for d in defender_data:
        d['contribution'] = round(d['value'] / def_total_value * 100) if def_total_value > 0 else 0

    # 生成攻击方和防守方列表名称（对动态TAG使用动态名称）
    attacker_names = []
    for t in sorted(attacker_players):
        if dynamic_info and t in dynamic_info:
            attacker_names.append(dynamic_info[t]['name'])
        else:
            attacker_names.append(get_country_name(t))
    
    defender_names = []
    for t in sorted(defender_players):
        if dynamic_info and t in dynamic_info:
            defender_names.append(dynamic_info[t]['name'])
        else:
            defender_names.append(get_country_name(t))

    lines = []

    war_label = "" if war['type'].startswith('活跃') else "历史战争"
    if war_label:
        lines.append(f"## [{war_label}] {war['name']}")
    else:
        lines.append(f"## {war['name']}")

    if war['type'] == '历史':
        start_date, end_date = extract_war_dates(war['content'])
        if start_date or end_date:
            date_str = f"**起止时间**: {start_date or '未知'}"
            if end_date and end_date != start_date:
                date_str += f" ~ {end_date}"
            lines.append("")
            lines.append(date_str)

    lines.append("")
    lines.append(f"**攻击方**: {'、'.join(attacker_names)}")
    lines.append("")
    lines.append(f"**防守方**: {'、'.join(defender_names)}")

    lines.append("")
    lines.append("**双方战损**:")
    lines.append("")
    lines.append(generate_markdown_table_combined(attacker_data, defender_data, tag_to_player))

    if war['type'] == '历史':
        top_battles = parser.extract_battles_from_war(war['content']) if parser else []
        lines.append(generate_battle_table(top_battles))

    return '\n'.join(lines), total_casualties