"""
解析器模块
包含所有数据解析功能：文件处理、省份解析、玩家解析、战争解析、战役解析
"""

import os
import sys
import zipfile

from eu4ct.core.text_encoding import decode_text
from eu4ct.core.patterns import (
    _RE_PROV_ID, _RE_OWNER, _RE_CONTROLLER, _RE_PLAYERS_COUNTRIES,
    _RE_TAG_3CHAR, _RE_ACTIVE_WAR, _RE_PREVIOUS_WAR, _RE_WAR_NAME,
    _RE_ATTACKERS, _RE_DEFENDERS, _RE_PERSISTENT_ATTACKERS, _RE_PERSISTENT_DEFENDERS,
    _RE_PARTICIPANTS, _RE_HISTORY, _RE_DATE_BLOCK, _RE_LOCATION, _RE_RESULT,
    _RE_BATTLE_UNIT, _RE_BATTLE_BLOCK, _RE_CHANGED_TAG, _RE_TAG_PATTERN,
    _RE_BATTLE_COUNTRY, NAME_TO_TAG, is_dynamic_tag, get_prov_name,
    _RE_COLORS_BLOCK, _RE_MAP_COLOR, _RE_COUNTRY_NAME
)


# ============================================================================
# 文件处理
# ============================================================================

def open_gamestate_file(filepath):
    """打开 gamestate 文件（支持 .eu4 压缩包或直接文本文件）"""

    if filepath.endswith('.eu4'):
        if not os.path.exists(filepath):
            sys.exit(1)

        try:
            with zipfile.ZipFile(filepath, 'r') as zf:
                namelist = zf.namelist()

                if 'gamestate' not in namelist:
                    sys.exit(1)

                content = zf.read('gamestate').decode('latin-1')
                return content

        except zipfile.BadZipFile:
            sys.exit(1)

    elif os.path.exists(filepath):
        try:
            with open(filepath, 'r', encoding='latin-1') as f:
                content = f.read()
            return content
        except Exception as e:
            sys.exit(1)

    else:
        sys.exit(1)


# ============================================================================
# 通用工具
# ============================================================================

def extract_block(text, brace_pos):
    """从 brace_pos（'{' 位置）开始提取完整括号块内容（包含外层括号）"""
    brace_count = 0
    i = brace_pos
    text_len = len(text)
    while i < text_len:
        if text[i] == '{':
            brace_count += 1
        elif text[i] == '}':
            brace_count -= 1
            if brace_count == 0:
                return text[brace_pos:i + 1]
        # 优化：跳过非括号字符，直接定位到下一个 { 或 }
        next_open = text.find('{', i + 1)
        next_close = text.find('}', i + 1)
        if next_open == -1 and next_close == -1:
            return None
        elif next_open == -1:
            i = next_close
        elif next_close == -1:
            i = next_open
        else:
            i = min(next_open, next_close)
    return None


# ============================================================================
# 省份解析
# ============================================================================

def extract_province_info(content):
    """从 gamestate 中提取所有省份的 ID、owner、controller"""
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
            # 优化：跳过非括号字符，直接定位到下一个 { 或 }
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
        
        block_end = pos
        block_content = content[block_start:block_end]
        
        owner_match = _RE_OWNER.search(block_content)
        controller_match =  _RE_CONTROLLER.search(block_content)
        
        owner = owner_match.group(1) if owner_match else ""
        controller = controller_match.group(1) if controller_match else ""
        
        if owner and controller:
            provinces.append((prov_id, owner, controller))
    
    provinces.sort(key=lambda x: x[0])
    return provinces


# ============================================================================
# 玩家解析
# ============================================================================

def extract_player_tags(content):
    """从 gamestate 内容中提取玩家使用的国家 tag
    
    players_countries 格式为交替的 "玩家名" "TAG" "玩家名" "TAG" ...
    只需要提取偶数位置的引号内容（TAG）
    """
    player_tags = set()
    content_len = len(content)
    
    match = _RE_PLAYERS_COUNTRIES.search(content)
    if not match:
        return player_tags
    
    start = match.end()
    brace_count = 1
    quote_idx = 0  # 只计算引号，不计算 \n 行
    pos = start
    
    while pos < content_len and brace_count > 0:
        ch = content[pos]
        
        if ch == '{':
            brace_count += 1
        elif ch == '}':
            brace_count -= 1
            if brace_count == 0:
                break
        elif ch == '"':
            end = content.find('"', pos + 1)
            if end == -1:
                break
            item = content[pos + 1:end]
            quote_idx += 1
            # 偶数位置的引号是 TAG（第2、4、6...个）
            if quote_idx % 2 == 0:
                if _RE_TAG_3CHAR.match(item):
                    player_tags.add(item)
            pos = end + 1
            continue
        
        pos += 1
    
    return player_tags


def extract_was_player_tags(content):
    """提取所有具有 was_player=yes 标识的国家TAG及其演变来源
    
    新逻辑：如果国家具有 was_player=yes，或者其 changed_tag_from 来源是 was_player=yes 的国家，
    则将其识别为玩家国家。这样可以识别存档时已退出游戏但仍参与战争的玩家国家。
    
    Returns:
        set: 所有玩家TAG（包含直接具有was_player=yes的和从其演变而来的）
    """
    was_player_tags = set()
    tag_to_changed_from = {}
    
    # 搜索所有TAG块
    for m in _RE_TAG_PATTERN.finditer(content):
        tag = m.group(1)
        # pos 应该指向 '{' 的位置（match.end()-1），因为 extract_block 从 brace_pos 开始
        pos = m.end() - 1
        
        block = extract_block(content, pos)
        if not block:
            continue
        
        # 检查 was_player=yes
        if 'was_player=yes' in block:
            was_player_tags.add(tag)
        
        # 检查 changed_tag_from
        changed_match = _RE_CHANGED_TAG.search(block)
        if changed_match:
            original_tag = changed_match.group(1)
            tag_to_changed_from[tag] = original_tag
    
    # 递归查找：如果TAG的演变来源是was_player的国家，则该TAG也是玩家
    def is_player_recursive(tag, visited=None):
        if visited is None:
            visited = set()
        if tag in visited:
            return False
        visited.add(tag)
        
        # 如果直接是 was_player，返回 True
        if tag in was_player_tags:
            return True
        
        # 查找演变来源
        original = tag_to_changed_from.get(tag)
        if original:
            return is_player_recursive(original, visited)
        
        return False
    
    # 构建最终集合
    player_tags = set(was_player_tags)
    
    # 检查所有TAG，找出演变来源是玩家的
    for m in _RE_TAG_PATTERN.finditer(content):
        tag = m.group(1)
        if tag not in player_tags:
            if is_player_recursive(tag):
                player_tags.add(tag)
    
    return player_tags


def extract_dynamic_country_info(content, player_tags):
    """提取所有动态TAG的国家名称和颜色
    
    Args:
        content: 存档内容
        player_tags: 玩家TAG集合
    
    Returns:
        dict: {动态TAG: {'name': 中文名, 'map_color': (R, G, B)}}
    """
    dynamic_info = {}
    
    # 只处理玩家TAG中的动态TAG
    dynamic_player_tags = [tag for tag in player_tags if is_dynamic_tag(tag)]
    
    if not dynamic_player_tags:
        return dynamic_info
    
    # 对每个动态TAG，从 was_player=yes 的位置向前搜索
    for tag in dynamic_player_tags:
        # 查找包含 was_player=yes 的位置
        # 构造搜索模式：tag块起始 + ... + was_player=yes
        
        # 先找到所有包含 was_player=yes 的位置
        was_player_positions = []
        pos = 0
        while True:
            idx = content.find('was_player=yes', pos)
            if idx == -1:
                break
            was_player_positions.append(idx)
            pos = idx + 1
        
        # 对每个 was_player=yes 位置，向前搜索最近的TAG块
        for was_player_pos in was_player_positions:
            search_start = max(0, was_player_pos - 50000)
            search_content = content[search_start:was_player_pos]
            
            tag_matches = list(_RE_TAG_PATTERN.finditer(search_content))
            if tag_matches:
                last_tag_match = tag_matches[-1]
                found_tag = last_tag_match.group(1)
                
                # 检查是否是我们要找的TAG
                if found_tag == tag:
                    # 找到了！提取国家块
                    block_start = search_start + last_tag_match.start()
                    preview = content[block_start:block_start+15000]
                    
                    # 查找 colors 块
                    colors_match = _RE_COLORS_BLOCK.search(preview)
                    if colors_match:
                        colors_brace_pos = colors_match.end() - 1
                        colors_block = extract_block(preview, colors_brace_pos)
                        
                        if colors_block:
                            # 在 colors 块之后查找国家显示名
                            colors_end_pos = colors_brace_pos + len(colors_block)
                            after_colors = preview[colors_end_pos:]
                            
                            name_match = _RE_COUNTRY_NAME.search(after_colors)
                            decoded_name = tag
                            if name_match:
                                raw_name = name_match.group(1)
                                decoded_name = decode_text(raw_name, new_version=True)
                            
                            # 在 colors 块内查找 map_color
                            map_color_match = _RE_MAP_COLOR.search(colors_block)
                            r, g, b = 255, 255, 255  # 默认白色
                            if map_color_match:
                                r, g, b = map_color_match.groups()
                                r, g, b = int(r), int(g), int(b)
                            
                            dynamic_info[tag] = {
                                'name': decoded_name,
                                'map_color': (r, g, b)
                            }
                            break  # 找到了就跳出循环
    
    return dynamic_info


def extract_tag_history(content, target_tags):
    """
    从存档中提取指定 TAG 的历史演变信息（双向）
    
    Args:
        content: 存档内容
        target_tags: 要追踪的当前 TAG 列表
    
    Returns:
        dict: {TAG: [曾为TAG列表]} (包含正向和反向演变)
    """
    history = {tag: [] for tag in target_tags}
    
    for m in _RE_CHANGED_TAG.finditer(content):
        old_tag = m.group(1)
        pos = m.start()
        
        before = content[max(0, pos-50000):pos]
        tag_matches = list(_RE_TAG_PATTERN.finditer(before))
        if tag_matches:
            tag = tag_matches[-1].group(1)
            if tag in history and old_tag not in history[tag]:
                history[tag].append(old_tag)
    
    return history


def extract_tag_history_reverse(content, initial_tags):
    """
    反向查找：找到所有从 initial_tags 演变而来的新 TAG
    
    Args:
        content: 存档内容
        initial_tags: 玩家的初始 TAG 列表
    
    Returns:
        dict: {新TAG: [历史TAG列表]} 即 {演变后的TAG: [曾为的TAG, 包括initial_tags中的]}
    """
    result = {}
    
    for m in _RE_CHANGED_TAG.finditer(content):
        old_tag = m.group(1)
        if old_tag not in initial_tags:
            continue
        
        pos = m.start()
        
        before = content[max(0, pos-50000):pos]
        tag_matches = list(_RE_TAG_PATTERN.finditer(before))
        if tag_matches:
            tag = tag_matches[-1].group(1)
            if tag not in result:
                result[tag] = []
            if old_tag not in result[tag]:
                result[tag].append(old_tag)
    
    return result


def _parse_player_list(filepath):
    """
    解析玩家列表文件（格式: "序号 国家中文名 玩家名"）
    
    Returns:
        dict: {中文国家名: 玩家名}
    """
    players = {}
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 3:
                country_name = parts[1]
                player_name = ''.join(parts[2:])
                players[country_name] = player_name
            elif len(parts) == 2:
                country_name = parts[0]
                player_name = parts[1]
                players[country_name] = player_name
    return players


def _find_player_by_history(tag, tag_history, tag_to_player, visited=None):
    """通过演变链追溯找到对应玩家
    
    Args:
        tag: 要追溯的TAG
        tag_history: {TAG: [它从什么演变来]}
        tag_to_player: 已知的TAG到玩家映射
        visited: 防止循环
    """
    if visited is None:
        visited = set()
    if tag in visited:
        return None
    visited.add(tag)
    
    # 如果TAG已经在映射中，直接返回
    if tag in tag_to_player:
        return tag_to_player[tag]
    
    # 否则追溯它的历史TAG
    older_tags = tag_history.get(tag, [])
    for older_tag in older_tags:
        player_name = _find_player_by_history(older_tag, tag_history, tag_to_player, visited)
        if player_name:
            return player_name
    
    return None


def build_active_war_tag_to_player(content, player_list_path=None):
    """
    构建 active_war 中 TAG 到玩家名的映射
    
    Args:
        content: 存档内容
        player_list_path: 可选的玩家列表文件路径
    
    Returns:
        tuple: (player_tags_set, tag_to_player_dict, player_list_info)
            - player_tags_set: 所有涉及的玩家TAG集合（含历史TAG）
            - tag_to_player_dict: {active_war中的tag: 玩家名}
            - player_list_info: {国名: 玩家名} 完整玩家列表（仅当player_list_path提供时）
    """
    if player_list_path:
        player_names = _parse_player_list(player_list_path)
        
        chinese_to_tag = {}
        for cn_name in player_names:
            tag = NAME_TO_TAG.get(cn_name)
            if tag:
                chinese_to_tag[cn_name] = tag

        # 同时提取存档中 players_countries 的TAG
        archive_tags = extract_player_tags(content)
        
        # 正向：当前TAG → 曾为什么（使用存档TAG作为输入）
        tag_history = extract_tag_history(content, archive_tags)
        
        # 反向：哪些新TAG是从存档的初始TAG演变来的
        reverse_history = extract_tag_history_reverse(content, archive_tags)
        
        tag_to_player = {}
        player_tags_set = set()
        
        # 1. 先处理玩家列表中的TAG
        for cn_name, tag in chinese_to_tag.items():
            player_name = player_names[cn_name]
            player_tags_set.add(tag)
            tag_to_player[tag] = player_name
        
        # 2. 对存档中的每个TAG，通过 tag_history 追溯演变链找到对应玩家
        # tag_history: {存档TAG: [它从什么演变来]}
        # 例如: MUG -> [JNP], JAP -> [KOR], E00 -> [HUN]
        # 如果 JNP/KOR/HUN 是玩家列表中的TAG，则 MUG/JAP/E00 也属于该玩家
        for archive_tag in archive_tags:
            if archive_tag in tag_to_player:
                continue  # 已经在映射中（是玩家列表TAG）
            
            # 追溯演变链找到玩家
            player_name = _find_player_by_history(archive_tag, tag_history, tag_to_player)
            if player_name:
                tag_to_player[archive_tag] = player_name
                player_tags_set.add(archive_tag)
        
        # 3. 处理正向演变：存档TAG 的历史TAG也要关联
        # 例如: MUG -> [JNP]，MUG 在 tag_to_player 中，则 JNP 也属于该玩家
        for current_tag, older_tags in tag_history.items():
            if current_tag in tag_to_player:
                player_name = tag_to_player[current_tag]
                for older_tag in older_tags:
                    tag_to_player[older_tag] = player_name
                    player_tags_set.add(older_tag)
        
        # 提取动态国家信息
        dynamic_info = extract_dynamic_country_info(content, player_tags_set)
        
        return player_tags_set, tag_to_player, player_names, dynamic_info
    else:
        # 新逻辑：使用 was_player=yes + 递归演变来源来识别玩家
        player_tags = extract_was_player_tags(content)
        
        # 提取动态国家信息
        dynamic_info = extract_dynamic_country_info(content, player_tags)
        
        return player_tags, {}, {}, dynamic_info


# ============================================================================
# 战争解析
# ============================================================================

def extract_active_war_blocks(content):
    """从 gamestate 内容中提取所有 active_war 块"""
    return extract_war_blocks(content, _RE_ACTIVE_WAR, '活跃')


def extract_previous_war_blocks(content):
    """从 gamestate 内容中提取所有 previous_war 块"""
    return extract_war_blocks(content, _RE_PREVIOUS_WAR, '历史')


def extract_war_blocks(content, pattern, war_type):
    """从 gamestate 内容中提取所有战争块（通用函数）"""
    total = len(pattern.findall(content))
    
    wars = []
    pos = 0
    war_num = 0
    line_num = 0

    while True:
        match = pattern.search(content[pos:])
        if not match:
            break

        start = pos + match.start()
        brace_start = start + len(match.group(0)) - 1
        brace_count = 1
        end = brace_start

        # 在遍历时计算行号，避免重复扫描
        for i in range(brace_start + 1, len(content)):
            if content[i] == '\n':
                line_num += 1
            elif content[i] == '{':
                brace_count += 1
            elif content[i] == '}':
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
            name = "Unknown"

        wars.append({
            'index': war_num,
            'type': war_type,
            'name': name,
            'start_line': line_num,
            'content': war_content
        })

        pos = end + 1

    return wars


def extract_war_sides(war_content):
    """从战争内容中提取攻击方和防守方的 tag 列表
    
    优先使用 persistent_attackers/persistent_defenders，因为它们包含所有曾经参战的国家，
    而 attackers/defenders 只包含当前仍在参战的国家。
    """
    attackers = set()
    defenders = set()
    
    # 优先使用 persistent 版本，包含所有曾经参战的国家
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
    """从 active_war 内容中提取所有参战者的 losses 数据和 value（贡献分数）"""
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
            'members': members
        })
    
    return participants


# ============================================================================
# 战役解析
# ============================================================================

def extract_battles_with_dates(war_content):
    """从战争 history 块中提取所有 battle 数据（包含日期），返回 (date_str, location, total_forces) 列表"""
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
        'result': "攻击方胜利" if attacker_won else "防守方胜利",
        'attacker_won': attacker_won,
        'attacker_country': attacker_country,
        'defender_country': defender_country,
        'attacker_forces': attacker_forces,
        'defender_forces': defender_forces,
        'total_forces': attacker_forces + defender_forces
    }