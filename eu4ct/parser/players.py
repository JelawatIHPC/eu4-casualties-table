"""玩家国家识别

基于 ``was_player=yes`` 标识与 ``changed_tag_from`` 递归演变链识别玩家国家，
并提取动态 TAG（E00、E01 等）的名称与颜色。
"""

from eu4ct.core.patterns import (
    NAME_TO_TAG,
    _RE_CHANGED_TAG,
    _RE_COLORS_BLOCK,
    _RE_COUNTRY_NAME,
    _RE_MAP_COLOR,
    _RE_PLAYERS_COUNTRIES,
    _RE_TAG_3CHAR,
    _RE_TAG_PATTERN,
    is_dynamic_tag,
)
from eu4ct.core.text_encoding import decode_text
from eu4ct.parser.text import extract_block


def expand_player_tags(was_player_tags, tag_to_changed_from, all_tags):
    """递归沿 changed_tag_from 演变链扩展玩家 TAG 集合"""
    def is_player_recursive(tag, visited=None):
        if visited is None:
            visited = set()
        if tag in visited:
            return False
        visited.add(tag)
        if tag in was_player_tags:
            return True
        original = tag_to_changed_from.get(tag)
        if original:
            return is_player_recursive(original, visited)
        return False

    player_tags = set(was_player_tags)
    for tag in all_tags:
        if tag not in player_tags and is_player_recursive(tag):
            player_tags.add(tag)
    return player_tags


def identify_players(countries, players, gamestate):
    """识别玩家国家

    Returns:
        tuple: (player_tags, tag_to_player, dynamic_info)
    """
    if countries:
        was_player_tags = {tag for tag, c in countries.items() if c['was_player']}
        tag_to_changed_from = {
            tag: c['changed_tag_from']
            for tag, c in countries.items()
            if c['changed_tag_from']
        }
        player_tags = expand_player_tags(
            was_player_tags, tag_to_changed_from, countries.keys()
        )
        dynamic_info = extract_dynamic_country_info(gamestate, player_tags)
        return player_tags, dict(players), dynamic_info

    return build_active_war_tag_to_player(gamestate, players)


def extract_player_tags(content):
    """从 players_countries 中提取玩家使用的国家 TAG"""
    player_tags = set()
    content_len = len(content)

    match = _RE_PLAYERS_COUNTRIES.search(content)
    if not match:
        return player_tags

    start = match.end()
    brace_count = 1
    quote_idx = 0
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
            # 偶数位置的引号是 TAG
            if quote_idx % 2 == 0 and _RE_TAG_3CHAR.match(item):
                player_tags.add(item)
            pos = end + 1
            continue

        pos += 1

    return player_tags


def extract_was_player_tags(content):
    """提取所有具有 was_player=yes 标识的国家 TAG 及其演变来源"""
    was_player_tags = set()
    tag_to_changed_from = {}
    all_tags = []

    for m in _RE_TAG_PATTERN.finditer(content):
        tag = m.group(1)
        all_tags.append(tag)
        block = extract_block(content, m.end() - 1)
        if not block:
            continue

        if 'was_player=yes' in block:
            was_player_tags.add(tag)

        changed_match = _RE_CHANGED_TAG.search(block)
        if changed_match:
            tag_to_changed_from[tag] = changed_match.group(1)

    return expand_player_tags(was_player_tags, tag_to_changed_from, all_tags)


def extract_dynamic_country_info(content, player_tags):
    """提取动态 TAG 的国家名称和颜色"""
    dynamic_info = {}
    dynamic_player_tags = [tag for tag in player_tags if is_dynamic_tag(tag)]
    if not dynamic_player_tags:
        return dynamic_info

    # 预先定位所有 was_player=yes 位置，避免按 TAG 重复扫描
    was_player_positions = []
    pos = 0
    while True:
        idx = content.find('was_player=yes', pos)
        if idx == -1:
            break
        was_player_positions.append(idx)
        pos = idx + 1

    for tag in dynamic_player_tags:
        for was_player_pos in was_player_positions:
            search_start = max(0, was_player_pos - 50000)
            search_content = content[search_start:was_player_pos]

            tag_matches = list(_RE_TAG_PATTERN.finditer(search_content))
            if not tag_matches:
                continue
            last_tag_match = tag_matches[-1]
            if last_tag_match.group(1) != tag:
                continue

            block_start = search_start + last_tag_match.start()
            preview = content[block_start:block_start + 15000]

            colors_match = _RE_COLORS_BLOCK.search(preview)
            if not colors_match:
                continue

            colors_brace_pos = colors_match.end() - 1
            colors_block = extract_block(preview, colors_brace_pos)
            if not colors_block:
                continue

            colors_end_pos = colors_brace_pos + len(colors_block)
            after_colors = preview[colors_end_pos:]

            name_match = _RE_COUNTRY_NAME.search(after_colors)
            decoded_name = tag
            if name_match:
                raw_name = name_match.group(1)
                decoded_name = decode_text(raw_name, new_version=True)

            map_color_match = _RE_MAP_COLOR.search(colors_block)
            r, g, b = 255, 255, 255
            if map_color_match:
                r, g, b = int(map_color_match.group(1)), int(map_color_match.group(2)), int(map_color_match.group(3))

            dynamic_info[tag] = {
                'name': decoded_name,
                'map_color': (r, g, b),
            }
            break

    return dynamic_info


def build_active_war_tag_to_player(content, players=None, player_list_path=None):
    """构建玩家 TAG 映射

    Returns:
        tuple: (player_tags, tag_to_player, dynamic_info)
    """
    players = players or {}
    if player_list_path:
        player_names = parse_player_list(player_list_path)

        chinese_to_tag = {}
        for cn_name in player_names:
            tag = NAME_TO_TAG.get(cn_name)
            if tag:
                chinese_to_tag[cn_name] = tag

        archive_tags = extract_player_tags(content)
        tag_history = extract_tag_history(content, archive_tags)

        tag_to_player = {}
        player_tags_set = set()

        for cn_name, tag in chinese_to_tag.items():
            player_name = player_names[cn_name]
            player_tags_set.add(tag)
            tag_to_player[tag] = player_name

        for archive_tag in archive_tags:
            if archive_tag in tag_to_player:
                continue
            player_name = find_player_by_history(archive_tag, tag_history, tag_to_player)
            if player_name:
                tag_to_player[archive_tag] = player_name
                player_tags_set.add(archive_tag)

        for current_tag, older_tags in tag_history.items():
            if current_tag in tag_to_player:
                player_name = tag_to_player[current_tag]
                for older_tag in older_tags:
                    tag_to_player[older_tag] = player_name
                    player_tags_set.add(older_tag)

        dynamic_info = extract_dynamic_country_info(content, player_tags_set)
        return player_tags_set, tag_to_player, dynamic_info

    player_tags = extract_was_player_tags(content)
    dynamic_info = extract_dynamic_country_info(content, player_tags)
    # players_countries 中的玩家名可补充存档时仍在线的玩家
    return player_tags, dict(players), dynamic_info


def parse_player_list(filepath):
    """解析玩家列表文件（格式: ``序号 国家中文名 玩家名``）"""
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
                players[parts[0]] = parts[1]
    return players


def extract_tag_history(content, target_tags):
    """提取指定 TAG 的历史演变信息（从旧 TAG 到当前 TAG）"""
    history = {tag: [] for tag in target_tags}
    for m in _RE_CHANGED_TAG.finditer(content):
        old_tag = m.group(1)
        pos = m.start()
        before = content[max(0, pos - 50000):pos]
        tag_matches = list(_RE_TAG_PATTERN.finditer(before))
        if tag_matches:
            tag = tag_matches[-1].group(1)
            if tag in history and old_tag not in history[tag]:
                history[tag].append(old_tag)
    return history


def extract_tag_history_reverse(content, initial_tags):
    """反向查找：找到所有从 initial_tags 演变而来的新 TAG"""
    result = {}
    for m in _RE_CHANGED_TAG.finditer(content):
        old_tag = m.group(1)
        if old_tag not in initial_tags:
            continue
        pos = m.start()
        before = content[max(0, pos - 50000):pos]
        tag_matches = list(_RE_TAG_PATTERN.finditer(before))
        if tag_matches:
            tag = tag_matches[-1].group(1)
            if tag not in result:
                result[tag] = []
            if old_tag not in result[tag]:
                result[tag].append(old_tag)
    return result


def find_player_by_history(tag, tag_history, tag_to_player, visited=None):
    """通过演变链追溯找到对应玩家"""
    if visited is None:
        visited = set()
    if tag in visited:
        return None
    visited.add(tag)

    if tag in tag_to_player:
        return tag_to_player[tag]

    for older_tag in tag_history.get(tag, []):
        player_name = find_player_by_history(older_tag, tag_history, tag_to_player, visited)
        if player_name:
            return player_name

    return None
