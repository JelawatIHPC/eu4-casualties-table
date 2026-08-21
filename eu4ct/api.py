"""
后端 API 模块
封装解析/计算逻辑，通过 pywebview js_api 暴露给前端调用
"""

import os
import zipfile

import webview

from eu4ct.paths import get_assets_dir, get_base_dir
from eu4ct.core.parser import (
    extract_province_info,
    extract_active_war_blocks,
    extract_war_sides,
    extract_participants_from_war,
    build_active_war_tag_to_player,
    extract_player_tags,
    extract_was_player_tags,
    extract_dynamic_country_info,
    extract_battles_with_dates,
)
from eu4ct.core.analyzer import merge_active_wars, generate_casualties_data
from eu4ct.core.patterns import get_country_name
from eu4ct.render.report_renderer import generate_markdown_table_combined
from eu4ct.render.map_renderer import render_map
from eu4ct.installer import (
    setup_assets_directory,
    copy_bmp_files,
    pack_flags_zip,
    create_installed_marker,
)
from eu4ct.data.tag_names import TAG_TO_NAME


class SaveLoadError(Exception):
    """存档加载异常"""
    pass


class Api:
    """pywebview 后端 API 类

    所有方法通过 js_api 暴露给前端，返回值在 JS 端以 Promise 形式接收。
    """

    def __init__(self):
        self.window = None
        self._content = None           # 存档原始内容
        self._player_tags = None       # 检测到的玩家TAG集合
        self._tag_to_player = None     # TAG→玩家名映射
        self._player_names = None      # 国家中文名→玩家名映射
        self._dynamic_info = None      # 动态国家信息 {TAG: {'name': str, 'map_color': tuple}}
        self._merged_war = None        # 合并后的单场战争数据
        self._filepath = None          # 当前加载的存档路径

    # ========================================================================
    # 窗口控制
    # ========================================================================

    def minimize_window(self):
        """最小化窗口"""
        self.window.minimize()

    def close_window(self):
        """关闭窗口"""
        self.window.destroy()

    def move_window(self, x, y):
        """移动窗口到指定位置

        Args:
            x: 目标 X 坐标
            y: 目标 Y 坐标
        """
        self.window.move(int(x), int(y))

    # ========================================================================
    # 文件操作
    # ========================================================================

    def select_save_file(self):
        """打开文件选择器，选择 .eu4 存档文件

        Returns:
            str | None: 选中的文件路径，取消返回 None
        """
        file_types = ('EU4 存档 (*.eu4)', 'All files (*.*)')
        result = self.window.create_file_dialog(
            webview.FileDialog.OPEN,
            file_types=file_types
        )
        if result and len(result) > 0:
            return result[0]
        return None

    # ========================================================================
    # 安装
    # ========================================================================

    def check_installed(self):
        """检查是否已完成资源文件安装

        Returns:
            bool: 已安装返回 True
        """
        marker_path = get_assets_dir('.installed')
        return os.path.exists(marker_path)

    def get_theme(self):
        """读取上次保存的主题

        Returns:
            str: 主题名称，默认为 'snow'
        """
        theme_path = get_assets_dir('theme.txt')
        if os.path.exists(theme_path):
            try:
                with open(theme_path, 'r', encoding='utf-8') as f:
                    return f.read().strip() or 'snow'
            except:
                pass
        return 'snow'

    def set_theme(self, theme):
        """保存主题设置

        Args:
            theme: 主题名称
        """
        theme_path = get_assets_dir('theme.txt')
        try:
            with open(theme_path, 'w', encoding='utf-8') as f:
                f.write(theme)
        except:
            pass

    def select_game_directory(self):
        """打开文件夹选择器，选择 EU4 游戏目录

        Returns:
            str | None: 选中的目录路径，取消返回 None
        """
        result = self.window.create_file_dialog(webview.FileDialog.FOLDER)
        if result and len(result) > 0:
            return result[0]
        return None

    def perform_installation(self, game_dir):
        """执行资源文件安装（从 EU4 游戏目录复制地图和旗帜文件）

        Args:
            game_dir: EU4 游戏目录路径（需包含 eu4.exe）

        Returns:
            dict: {'success': bool, 'error'?: str}
        """
        # 验证游戏路径
        eu4_exe = os.path.join(game_dir, 'eu4.exe')
        if not os.path.exists(eu4_exe):
            return {'success': False, 'error': f'路径中未找到 eu4.exe: {game_dir}'}

        project_dir = get_base_dir()

        try:
            # 创建 assets 目录
            assets_dir = setup_assets_directory(project_dir)

            # 复制地图 BMP 文件
            if not copy_bmp_files(game_dir, assets_dir):
                return {'success': False, 'error': '复制地图文件失败，请检查游戏目录是否完整'}

            # 打包旗帜文件
            if not pack_flags_zip(game_dir, assets_dir):
                return {'success': False, 'error': '打包旗帜文件失败，请检查游戏目录是否完整'}

            # 创建安装标记
            create_installed_marker(assets_dir)

            return {'success': True}

        except Exception as e:
            return {'success': False, 'error': f'安装失败: {str(e)}'}

    # ========================================================================
    # 存档加载
    # ========================================================================

    def load_save(self, filepath):
        """解析存档文件，提取活跃战争信息

        所有活跃战争默认合并为一场。

        Args:
            filepath: .eu4 存档文件路径

        Returns:
            dict: 包含战争摘要信息的字典

        Raises:
            SaveLoadError: 存档加载失败时抛出
        """
        try:
            self._filepath = filepath
            # 1. 读取存档（不使用 sys.exit 的版本）
            self._content = self._open_gamestate(filepath)

            # 2. 识别玩家
            self._player_tags, self._tag_to_player, self._player_names, self._dynamic_info = \
                build_active_war_tag_to_player(self._content)

            # 3. 提取活跃战争
            active_wars_raw = extract_active_war_blocks(self._content)

            # 4. 解析每场战争
            active_wars_data = []
            for war in active_wars_raw:
                participants = extract_participants_from_war(war['content'])
                attackers, defenders = extract_war_sides(war['content'])

                attacker_players = attackers & self._player_tags
                defender_players = defenders & self._player_tags

                if not attacker_players or not defender_players:
                    continue

                active_wars_data.append({
                    'name': war['name'],
                    'content': war['content'],
                    'participants': participants,
                    'attackers': attackers,
                    'defenders': defenders
                })

            if not active_wars_data:
                raise SaveLoadError('存档中未找到双方均有玩家参与的活跃战争')

            # 保存战争内容（供导出地图使用）
            self._war_contents = [war['content'] for war in active_wars_data]

            # 5. 合并所有活跃战争
            merged = merge_active_wars(active_wars_data, self._player_tags)
            self._merged_war = merged[0] if len(merged) == 1 else self._merge_all_wars(merged)

            # 6. 构建显示名映射
            display_names = {}
            all_tags = self._merged_war['attackers'] | self._merged_war['defenders']
            for tag in all_tags:
                if self._dynamic_info and tag in self._dynamic_info:
                    display_names[tag] = self._dynamic_info[tag]['name']
                else:
                    display_names[tag] = get_country_name(tag)

            # 7. 检测中文名冲突
            name_to_tags = {}
            for tag, name in display_names.items():
                if name not in name_to_tags:
                    name_to_tags[name] = []
                name_to_tags[name].append(tag)

            duplicate_names = {}
            for name, tags in name_to_tags.items():
                if len(tags) > 1:
                    duplicate_names[name] = tags

            # 8. 构建参与者列表（用于 calculate_casualties）
            participants_list = []
            for tag, data in self._merged_war['participants'].items():
                participants_list.append({
                    'tag': tag,
                    'value': data.get('value', 0),
                    'war_score': 0,
                    'members': data['members']
                })

            self._merged_war['participants_list'] = participants_list

            # 9. 返回摘要信息
            attacker_tags = sorted(self._merged_war['attackers'] & self._player_tags)
            defender_tags = sorted(self._merged_war['defenders'] & self._player_tags)

            return {
                'filename': os.path.basename(filepath),
                'player_count': len(self._player_tags),
                'war_name': self._merged_war['name'],
                'attackers': attacker_tags,
                'defenders': defender_tags,
                'all_attacker_tags': sorted(self._merged_war['attackers']),
                'all_defender_tags': sorted(self._merged_war['defenders']),
                'display_names': display_names,
                'duplicate_names': duplicate_names,
                'dynamic_countries': {
                    tag: info['name']
                    for tag, info in (self._dynamic_info or {}).items()
                }
            }

        except SaveLoadError:
            raise
        except SystemExit:
            raise SaveLoadError('存档解析过程中发生错误')
        except Exception as e:
            raise SaveLoadError(f'存档加载失败: {str(e)}')

    def _open_gamestate(self, filepath):
        """读取 gamestate 文件（不使用 sys.exit，改为抛出 SaveLoadError）

        逻辑与 parser.open_gamestate_file 相同，但不调用 sys.exit。
        """
        if filepath.endswith('.eu4'):
            if not os.path.exists(filepath):
                raise SaveLoadError(f'文件不存在: {filepath}')

            try:
                with zipfile.ZipFile(filepath, 'r') as zf:
                    namelist = zf.namelist()

                    if 'gamestate' not in namelist:
                        raise SaveLoadError('存档文件中未找到 gamestate')

                    content = zf.read('gamestate').decode('latin-1')
                    return content

            except zipfile.BadZipFile:
                raise SaveLoadError(f'无效的 ZIP 文件: {filepath}')
            except SaveLoadError:
                raise
            except Exception as e:
                raise SaveLoadError(f'解压存档失败: {str(e)}')

        elif os.path.exists(filepath):
            try:
                with open(filepath, 'r', encoding='latin-1') as f:
                    content = f.read()
                return content
            except Exception as e:
                raise SaveLoadError(f'无法读取文件: {str(e)}')
        else:
            raise SaveLoadError(f'文件不存在: {filepath}')

    def _merge_all_wars(self, merged_list):
        """将多组合并战争再次合并为一场

        当 merge_active_wars 返回多组战争时（理论上是罕见的边界情况），
        将它们合并为一场。

        Args:
            merged_list: merge_active_wars 的返回值列表

        Returns:
            dict: 合并后的单场战争数据
        """
        all_attackers = set()
        all_defenders = set()
        all_participants = {}
        names = []

        for war in merged_list:
            all_attackers |= war['attackers']
            all_defenders |= war['defenders']
            names.append(war['name'])

            for tag, data in war['participants'].items():
                if tag not in all_participants:
                    all_participants[tag] = {
                        'members': list(data['members']),
                        'value': data.get('value', 0)
                    }
                else:
                    existing = all_participants[tag]
                    max_len = max(len(existing['members']), len(data['members']))
                    new_members = [0] * max_len
                    for k in range(max_len):
                        ek = existing['members'][k] if k < len(existing['members']) else 0
                        pk = data['members'][k] if k < len(data['members']) else 0
                        if k in (0, 3, 6):
                            new_members[k] = ek + pk
                        elif k in (1, 4, 7):
                            new_members[k] = max(ek, pk)
                        else:
                            new_members[k] = ek + pk
                    existing['members'] = new_members
                    existing['value'] += data.get('value', 0)

        return {
            'type': '活跃（合并）',
            'name': ' / '.join(names),
            'attackers': all_attackers,
            'defenders': all_defenders,
            'participants': all_participants
        }

    # ========================================================================
    # TAG 名称
    # ========================================================================

    def get_tag_names(self):
        """返回 TAG→中文名映射，供 TAG 选择器使用

        包含 tag_names.py 的静态数据 + 存档中的动态 TAG。

        Returns:
            dict: {TAG: 中文名}
        """
        result = dict(TAG_TO_NAME)

        # 追加动态 TAG
        if self._dynamic_info:
            for tag, info in self._dynamic_info.items():
                result[tag] = info['name']

        return result

    # ========================================================================
    # 伤亡计算
    # ========================================================================

    def calculate_casualties(self, attacker_tags, defender_tags):
        """根据用户配置的攻击方/防守方 TAG 列表计算伤亡数据

        Args:
            attacker_tags: list[str] 攻击方 TAG 列表
            defender_tags: list[str] 防守方 TAG 列表

        Returns:
            dict: 包含双方伤亡数据和排序后的 TAG 列表

        Raises:
            SaveLoadError: 未加载存档时抛出
        """
        if not self._merged_war:
            raise SaveLoadError('请先加载存档')

        attacker_set = set(attacker_tags)
        defender_set = set(defender_tags)

        participants_list = self._merged_war.get('participants_list')
        if not participants_list:
            # 从 participants dict 重建
            participants_list = []
            for tag, data in self._merged_war['participants'].items():
                participants_list.append({
                    'tag': tag,
                    'value': data.get('value', 0),
                    'war_score': 0,
                    'members': data['members']
                })

        attacker_data = generate_casualties_data(participants_list, attacker_set, self._dynamic_info)
        defender_data = generate_casualties_data(participants_list, defender_set, self._dynamic_info)

        # 计算贡献百分比
        att_total_value = sum(d['value'] for d in attacker_data)
        def_total_value = sum(d['value'] for d in defender_data)

        for d in attacker_data:
            d['contribution'] = round(d['value'] / att_total_value * 100) if att_total_value > 0 else 0
        for d in defender_data:
            d['contribution'] = round(d['value'] / def_total_value * 100) if def_total_value > 0 else 0

        # 汇总
        att_total = {
            'war_loss': sum(d['war_loss'] for d in attacker_data),
            'manpower_lost': sum(d['manpower_lost'] for d in attacker_data),
            'casualties': sum(d['casualties'] for d in attacker_data),
        }
        def_total = {
            'war_loss': sum(d['war_loss'] for d in defender_data),
            'manpower_lost': sum(d['manpower_lost'] for d in defender_data),
            'casualties': sum(d['casualties'] for d in defender_data),
        }

        # 按战损排序的 TAG 列表（用于前端自动排序）
        sorted_attacker_tags = [d['tag'] for d in attacker_data]
        sorted_defender_tags = [d['tag'] for d in defender_data]

        return {
            'attacker_data': attacker_data,
            'defender_data': defender_data,
            'attacker_total': att_total,
            'defender_total': def_total,
            'sorted_attacker_tags': sorted_attacker_tags,
            'sorted_defender_tags': sorted_defender_tags,
        }

    # ========================================================================
    # Markdown 生成
    # ========================================================================

    def generate_markdown(self, attacker_tags, defender_tags, war_name):
        """生成完整的 Markdown 报告字符串

        Args:
            attacker_tags: list[str] 攻击方 TAG 列表
            defender_tags: list[str] 防守方 TAG 列表
            war_name: str 战争名称

        Returns:
            str: Markdown 格式的报告内容
        """
        if not self._merged_war:
            raise SaveLoadError('请先加载存档')

        attacker_set = set(attacker_tags)
        defender_set = set(defender_tags)

        participants_list = self._merged_war.get('participants_list')
        if not participants_list:
            participants_list = []
            for tag, data in self._merged_war['participants'].items():
                participants_list.append({
                    'tag': tag,
                    'value': data.get('value', 0),
                    'war_score': 0,
                    'members': data['members']
                })

        attacker_data = generate_casualties_data(participants_list, attacker_set, self._dynamic_info)
        defender_data = generate_casualties_data(participants_list, defender_set, self._dynamic_info)

        # 计算贡献百分比
        att_total_value = sum(d['value'] for d in attacker_data)
        def_total_value = sum(d['value'] for d in defender_data)
        for d in attacker_data:
            d['contribution'] = round(d['value'] / att_total_value * 100) if att_total_value > 0 else 0
        for d in defender_data:
            d['contribution'] = round(d['value'] / def_total_value * 100) if def_total_value > 0 else 0

        # 构建显示名列表
        def _get_display_name(tag):
            if self._dynamic_info and tag in self._dynamic_info:
                return self._dynamic_info[tag]['name']
            return get_country_name(tag)

        attacker_names = [_get_display_name(t) for t in sorted(attacker_set)]
        defender_names = [_get_display_name(t) for t in sorted(defender_set)]

        lines = []
        lines.append('# EU4 战争伤亡统计报告')
        lines.append('')
        lines.append(f'**存档文件**: {os.path.basename(self._filepath)}')
        lines.append('')
        lines.append(f'## {war_name}')
        lines.append('')
        lines.append(f'**攻击方**: {"、".join(attacker_names)}')
        lines.append('')
        lines.append(f'**防守方**: {"、".join(defender_names)}')
        lines.append('')
        lines.append('**双方战损**:')
        lines.append('')
        lines.append(generate_markdown_table_combined(attacker_data, defender_data, self._tag_to_player or None))

        return '\n'.join(lines)

    # ========================================================================
    # 导出
    # ========================================================================

    def export_markdown(self, markdown_content):
        """打开保存文件对话框，将 Markdown 写入文件

        Args:
            markdown_content: str Markdown 内容

        Returns:
            str: 保存的文件路径，取消返回 None
        """
        save_filename = 'war_report.md'
        if self._filepath:
            base_name = os.path.splitext(os.path.basename(self._filepath))[0]
            save_filename = f'{base_name}_war_report.md'

        result = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=save_filename,
            file_types=('Markdown 文件 (*.md)', 'All files (*.*)')
        )

        if result and len(result) > 0:
            filepath = result[0]
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(markdown_content)
                return filepath
            except Exception as e:
                raise SaveLoadError(f'保存文件失败: {str(e)}')

        return None

    # ========================================================================
    # 导出表格为图片
    # ========================================================================

    def save_base64_image(self, base64_data, save_path):
        """将前端传来的 base64 图片数据保存为文件

        Args:
            base64_data: base64 编码的 PNG 图片数据
            save_path: 保存路径

        Returns:
            str: 保存的文件路径
        """
        try:
            import base64
            from PIL import Image
            import io

            image_data = base64.b64decode(base64_data)
            img = Image.open(io.BytesIO(image_data))
            img.save(save_path, 'PNG')
            return save_path

        except Exception as e:
            raise SaveLoadError(f'保存图片失败: {str(e)}')

    def save_screenshot(self):
        """打开保存文件对话框，保存表格截图

        Returns:
            str | None: 保存的文件路径
        """
        save_filename = 'war_report.png'
        if self._filepath:
            base_name = os.path.splitext(os.path.basename(self._filepath))[0]
            save_filename = f'{base_name}_war_report.png'

        result = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=save_filename,
            file_types=('PNG 图片 (*.png)', 'All files (*.*)')
        )

        if result and len(result) > 0:
            return result[0]
        return None

    # ========================================================================
    # 导出地图
    # ========================================================================

    def export_map(self):
        """导出地图图片

        Returns:
            str: 保存的文件路径

        Raises:
            SaveLoadError: 未加载存档或导出失败时抛出
        """
        if not self._merged_war:
            raise SaveLoadError('请先加载存档')

        if not self._content:
            raise SaveLoadError('存档内容不可用')

        try:
            # 构建省份信息
            provinces = extract_province_info(self._content)
            provinces_dict = {prov_id: (owner, controller) for prov_id, owner, controller in provinces}

            # 构建战役信息
            battles_with_dates = []
            for war_content in getattr(self, '_war_contents', []):
                battles_with_dates.extend(extract_battles_with_dates(war_content))

            battles_dict = {}
            for date_str, battle_info in battles_with_dates:
                loc_id = battle_info['location_id']
                if loc_id not in battles_dict:
                    battles_dict[loc_id] = {
                        'location_id': loc_id,
                        'total_forces': 0,
                        'attackers': set(),
                        'defenders': set(),
                        'battles_ordered': [],
                    }
                entry = battles_dict[loc_id]
                entry['total_forces'] += battle_info.get('total_forces', 0)
                if battle_info.get('attacker_country'):
                    entry['attackers'].add(battle_info['attacker_country'])
                if battle_info.get('defender_country'):
                    entry['defenders'].add(battle_info['defender_country'])
                entry['battles_ordered'].append((date_str, battle_info))

            # 打开保存对话框
            save_filename = 'war_map.png'
            if self._filepath:
                base_name = os.path.splitext(os.path.basename(self._filepath))[0]
                save_filename = f'{base_name}_map.png'

            result = self.window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename=save_filename,
                file_types=('PNG 图片 (*.png)', 'All files (*.*)')
            )

            if not result or len(result) == 0:
                return None

            output_path = result[0]
            render_map(provinces_dict, battles_dict, output_path, dynamic_info=self._dynamic_info)
            return output_path

        except SaveLoadError:
            raise
        except SystemExit:
            raise SaveLoadError('地图渲染过程中发生错误（可能是资源文件缺失）')
        except Exception as e:
            raise SaveLoadError(f'导出地图失败: {str(e)}')
