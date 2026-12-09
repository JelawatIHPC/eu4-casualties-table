"""pywebview 后端 API 模块

封装解析/计算逻辑，通过 pywebview js_api 暴露给前端调用。
"""

import base64
import csv
import io
import os
import time
import traceback

import webview

from eu4ct.core.analyzer import generate_casualties_data
from eu4ct.core.cache import CACHE_VERSION, load_cache, save_cache
from eu4ct.core.metrics import COLUMN_MAP, build_state
from eu4ct.discovery import find_eu4_game_dir, is_valid_game_dir
from eu4ct.installer import (
    copy_bmp_files,
    create_installed_marker,
    pack_flags_zip,
    setup_assets_directory,
)
from eu4ct.parser import SaveError, SaveParser
from eu4ct.paths import get_assets_dir, get_base_dir
from eu4ct.render.map_renderer import render_map
from eu4ct.render.report_renderer import generate_markdown_table_combined


# 保持旧名称兼容
SaveLoadError = SaveError


def _csv_number(value):
    """CSV 中输出纯数字（不带千分位/百分号）"""
    if value is None:
        return ''
    if isinstance(value, int):
        return value
    try:
        f = float(value)
    except (TypeError, ValueError):
        return value
    if f.is_integer():
        return int(f)
    return round(f, 4)


def _default_save_dir():
    """EU4 默认存档目录（存在时作为文件选择器的初始位置）"""
    candidate = os.path.join(
        os.path.expanduser('~'), 'Documents', 'Paradox Interactive',
        'Europa Universalis IV', 'save games',
    )
    return candidate if os.path.isdir(candidate) else ''


class Api:
    """pywebview 后端 API 类

    所有方法通过 js_api 暴露给前端，返回值在 JS 端以 Promise 形式接收。
    """

    def __init__(self):
        self.window = None
        self.parser = None          # 当前存档的 SaveParser
        self._table_state = None    # 国家信息表格状态
        self._countries = {}        # TAG → 国家数据（供 CSV 导出）
        self._cache = load_cache()

    # ========================================================================
    # 窗口控制
    # ========================================================================

    def minimize_window(self):
        """最小化窗口"""
        if self.window:
            self.window.minimize()

    def close_window(self):
        """关闭窗口"""
        if self.window:
            self.window.destroy()

    def move_window(self, x, y):
        """移动窗口到指定位置"""
        if self.window:
            self.window.move(int(x), int(y))

    # ========================================================================
    # 主题
    # ========================================================================

    def check_installed(self):
        """检查是否已完成资源文件安装"""
        return os.path.exists(get_assets_dir('.installed'))

    def _remember_game_dir(self, game_dir):
        """记住有效的游戏目录，供下次启动自动填写"""
        if not game_dir or self._cache.get('game_dir') == game_dir:
            return
        self._cache['version'] = CACHE_VERSION
        self._cache['game_dir'] = game_dir
        try:
            save_cache(self._cache)
        except OSError:
            pass

    def get_theme(self):
        """读取上次保存的主题"""
        theme_path = get_assets_dir('theme.txt')
        if os.path.exists(theme_path):
            try:
                with open(theme_path, 'r', encoding='utf-8') as f:
                    return f.read().strip() or 'snow'
            except OSError:
                pass
        return 'snow'

    def set_theme(self, theme):
        """保存主题设置"""
        theme_path = get_assets_dir('theme.txt')
        try:
            with open(theme_path, 'w', encoding='utf-8') as f:
                f.write(theme)
        except OSError:
            pass

    def search_game_directory(self):
        """搜索本机 Steam 游戏库中的 EU4 安装目录"""
        game_dir = find_eu4_game_dir(self._cache.get('game_dir') or None)
        if game_dir:
            self._remember_game_dir(game_dir)
        return {
            'path': game_dir,
            'installed': self.check_installed(),
        }

    def select_game_directory(self):
        """打开文件夹选择器，选择 EU4 游戏目录"""
        result = self.window.create_file_dialog(webview.FileDialog.FOLDER)
        if result and len(result) > 0:
            game_dir = result[0]
            if is_valid_game_dir(game_dir):
                self._remember_game_dir(game_dir)
            return game_dir
        return None

    def perform_installation(self, game_dir):
        """执行资源文件安装（从 EU4 游戏目录复制地图和旗帜文件）"""
        if not is_valid_game_dir(game_dir):
            exe_name = 'eu4.exe' if os.name == 'nt' else 'eu4'
            return {'success': False, 'error': f'路径中未找到 {exe_name}，请选择 EU4 游戏根目录: {game_dir}'}

        project_dir = get_base_dir()
        try:
            assets_dir = setup_assets_directory(project_dir)
            if not copy_bmp_files(game_dir, assets_dir):
                return {'success': False, 'error': '复制地图文件失败，请检查游戏目录是否完整'}
            if not pack_flags_zip(game_dir, assets_dir):
                return {'success': False, 'error': '打包旗帜文件失败，请检查游戏目录是否完整'}
            create_installed_marker(assets_dir)
            self._remember_game_dir(game_dir)
            return {'success': True}
        except Exception as e:
            return {'success': False, 'error': f'安装失败: {str(e)}'}

    # ========================================================================
    # 存档
    # ========================================================================

    def select_save_file(self):
        """打开文件选择器，选择 .eu4 存档文件"""
        try:
            result = self.window.create_file_dialog(
                webview.FileDialog.OPEN,
                directory=_default_save_dir(),
                file_types=('EU4 存档 (*.eu4)', '所有文件 (*.*)'),
            )
        except Exception:
            result = self.window.create_file_dialog(webview.OPEN_DIALOG)

        if result and len(result) > 0:
            return result[0]
        return None

    def load_save(self, filepath):
        """解析存档，返回一次解析后的全部状态（表格 + 战争）

        Returns:
            dict: 成功时返回 ``{'save', 'table', 'wars', 'selectedWarId', 'war'}``；
                  失败时返回 ``{'error': 错误信息}``
        """
        if not filepath:
            return {'error': '未选择存档文件'}

        started = time.perf_counter()
        try:
            parser = SaveParser().load(filepath)
            if not parser.countries:
                raise SaveError('存档中没有解析到任何国家数据')

            # 国家信息表格状态（elapsed 先用表格解析耗时，随后更新为总耗时）
            table_state = build_state(parser.table_data(), parser.meta, filepath, 0)

            war_options = parser.build_war_options()
            selected_id = None
            war_summary = None
            if war_options:
                default = next(
                    (opt for opt in war_options if opt['type'] == 'active'),
                    war_options[0],
                )
                selected_id = default['id']
                war_summary = parser.select_war(selected_id)

            elapsed_ms = int((time.perf_counter() - started) * 1000)
            table_state['save']['elapsedMs'] = elapsed_ms

            self.parser = parser
            self._table_state = table_state
            self._countries = {c['tag']: c for c in table_state['countries']}

            table_state['savedColumns'] = self._read_saved_columns()

            save_info = dict(table_state['save'])
            save_info['warCount'] = len(war_options)
            save_info['activeWarCount'] = sum(1 for o in war_options if o['type'] == 'active')
            save_info['historyWarCount'] = sum(1 for o in war_options if o['type'] == 'history')

            return {
                'save': save_info,
                'table': table_state,
                'wars': self._war_options_payload(war_options),
                'selectedWarId': selected_id,
                'war': war_summary,
            }

        except SaveError as e:
            return {'error': str(e)}
        except Exception:
            traceback.print_exc()
            return {'error': '解析存档时发生未预期错误，请确认存档完整且未被其他程序占用'}

    def close_save(self):
        """关闭当前存档并清空所有解析记录"""
        self.parser = None
        self._table_state = None
        self._countries = {}
        return {'closed': True}

    @staticmethod
    def _war_options_payload(options):
        """去掉下拉框不需要的完整战争数据"""
        return [{k: v for k, v in opt.items() if k != 'war'} for opt in options]

    def get_tag_names(self):
        """返回 TAG→中文名映射（静态数据 + 存档中的动态 TAG）"""
        if self.parser:
            return self.parser.get_tag_names()
        from eu4ct.data.tag_names import TAG_TO_NAME
        return dict(TAG_TO_NAME)

    # ========================================================================
    # 战争选择与伤亡计算
    # ========================================================================

    def select_war(self, war_id):
        """选择战争，返回该战争的摘要信息

        Raises:
            SaveLoadError: 未加载存档或战争不存在时抛出
        """
        if not self.parser:
            raise SaveLoadError('请先加载存档')
        return self.parser.select_war(war_id)

    def calculate_casualties(self, attacker_tags, defender_tags):
        """根据用户配置的攻击方/防守方 TAG 列表计算伤亡数据"""
        if not self.parser or not self.parser.selected_war():
            raise SaveLoadError('请先加载存档并选择战争')

        attacker_set = set(attacker_tags)
        defender_set = set(defender_tags)
        participants = self.parser.selected_participants_list()
        dynamic_info = self.parser.dynamic_info

        attacker_data = generate_casualties_data(participants, attacker_set, dynamic_info)
        defender_data = generate_casualties_data(participants, defender_set, dynamic_info)

        # 计算贡献百分比
        att_total_value = sum(d['value'] for d in attacker_data)
        def_total_value = sum(d['value'] for d in defender_data)

        for d in attacker_data:
            d['contribution'] = round(d['value'] / att_total_value * 100) if att_total_value > 0 else 0
        for d in defender_data:
            d['contribution'] = round(d['value'] / def_total_value * 100) if def_total_value > 0 else 0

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

        return {
            'attacker_data': attacker_data,
            'defender_data': defender_data,
            'attacker_total': att_total,
            'defender_total': def_total,
            'sorted_attacker_tags': [d['tag'] for d in attacker_data],
            'sorted_defender_tags': [d['tag'] for d in defender_data],
        }

    def generate_markdown(self, attacker_tags, defender_tags, war_name):
        """生成完整的 Markdown 报告字符串"""
        if not self.parser or not self.parser.selected_war():
            raise SaveLoadError('请先加载存档并选择战争')

        attacker_set = set(attacker_tags)
        defender_set = set(defender_tags)
        participants = self.parser.selected_participants_list()
        dynamic_info = self.parser.dynamic_info

        attacker_data = generate_casualties_data(participants, attacker_set, dynamic_info)
        defender_data = generate_casualties_data(participants, defender_set, dynamic_info)

        att_total_value = sum(d['value'] for d in attacker_data)
        def_total_value = sum(d['value'] for d in defender_data)
        for d in attacker_data:
            d['contribution'] = round(d['value'] / att_total_value * 100) if att_total_value > 0 else 0
        for d in defender_data:
            d['contribution'] = round(d['value'] / def_total_value * 100) if def_total_value > 0 else 0

        attacker_names = [self.parser.display_name(t) for t in sorted(attacker_set)]
        defender_names = [self.parser.display_name(t) for t in sorted(defender_set)]

        lines = [
            '# EU4 战争伤亡统计报告',
            '',
            f'**存档文件**: {os.path.basename(self.parser.path)}',
            '',
            f'## {war_name}',
            '',
            f'**攻击方**: {"、".join(attacker_names)}',
            '',
            f'**防守方**: {"、".join(defender_names)}',
            '',
            '**双方战损**:',
            '',
            generate_markdown_table_combined(attacker_data, defender_data, self.parser.tag_to_player or None),
        ]

        return '\n'.join(lines)

    # ========================================================================
    # 列配置缓存
    # ========================================================================

    def _read_saved_columns(self):
        """从 .cache 读取已保存的列；未保存过时返回 None"""
        if 'columns' not in self._cache:
            return None
        raw = self._cache.get('columns', '')
        keys = [k.strip() for k in raw.split(',') if k.strip()]
        if not keys:
            # 用户主动清空了所有列
            return []
        valid = [k for k in keys if k in COLUMN_MAP]
        return valid if valid else None

    def save_columns(self, columns):
        """保存当前显示的列到 .cache"""
        if not isinstance(columns, (list, tuple)):
            return {'error': '列配置格式错误'}

        keys = []
        seen = set()
        for key in columns:
            if key in COLUMN_MAP and key not in seen:
                seen.add(key)
                keys.append(key)

        self._cache['version'] = CACHE_VERSION
        self._cache['columns'] = ','.join(keys)
        try:
            save_cache(self._cache)
        except OSError as e:
            return {'error': f'写入 .cache 失败：{e}'}
        return {'saved': True, 'columns': keys}

    # ========================================================================
    # 导出
    # ========================================================================

    def export_markdown(self, markdown_content):
        """打开保存文件对话框，将 Markdown 写入文件"""
        save_filename = 'war_report.md'
        if self.parser:
            base_name = os.path.splitext(os.path.basename(self.parser.path))[0]
            save_filename = f'{base_name}_war_report.md'

        result = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=save_filename,
            file_types=('Markdown 文件 (*.md)', '所有文件 (*.*)'),
        )

        if result and len(result) > 0:
            filepath = result[0]
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(markdown_content)
                return filepath
            except OSError as e:
                raise SaveLoadError(f'保存文件失败: {str(e)}')
        return None

    def export_csv(self, column_keys, tags):
        """把当前表格导出为 CSV（UTF-8 BOM，便于 Excel 直接打开）"""
        if not self._table_state:
            return {'error': '请先导入存档'}

        column_keys = [k for k in (column_keys or []) if k in COLUMN_MAP]
        tags = [t for t in (tags or []) if t in self._countries]
        if not column_keys:
            return {'error': '当前没有可导出的列'}
        if not tags:
            return {'error': '当前没有可导出的国家'}

        date = self._table_state['save'].get('date') or ''
        default_name = f"EU4国家信息_{date.replace('.', '-') or 'export'}.csv"
        directory = os.path.dirname(self._table_state['save'].get('path') or '')

        try:
            result = self.window.create_file_dialog(
                webview.FileDialog.SAVE,
                directory=directory,
                save_filename=default_name,
                file_types=('CSV 文件 (*.csv)',),
            )
        except Exception:
            result = self.window.create_file_dialog(
                webview.SAVE_DIALOG,
                save_filename=default_name,
                file_types=('CSV 文件 (*.csv)',),
            )

        if not result:
            return {'saved': False}
        if isinstance(result, (list, tuple)):
            if not result:
                return {'saved': False}
            path = result[0]
        else:
            path = result

        if not path.lower().endswith('.csv'):
            path += '.csv'

        header = ['国家', 'TAG', '玩家'] + [COLUMN_MAP[k]['label'] for k in column_keys]

        try:
            with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(header)
                for tag in tags:
                    country = self._countries[tag]
                    metrics = country.get('metrics', {})
                    row = [country.get('name', tag), tag, country.get('playerName', '')]
                    row.extend(_csv_number(metrics.get(k)) for k in column_keys)
                    writer.writerow(row)
        except OSError as e:
            return {'error': f'写入文件失败：{e}'}

        return {'saved': True, 'path': path}

    def save_base64_image(self, base64_data, save_path):
        """将前端传来的 base64 图片数据保存为文件"""
        try:
            from PIL import Image

            image_data = base64.b64decode(base64_data)
            img = Image.open(io.BytesIO(image_data))
            img.save(save_path, 'PNG')
            return save_path
        except Exception as e:
            raise SaveLoadError(f'保存图片失败: {str(e)}')

    def save_screenshot(self):
        """打开保存文件对话框，保存表格截图"""
        save_filename = 'war_report.png'
        if self.parser:
            base_name = os.path.splitext(os.path.basename(self.parser.path))[0]
            save_filename = f'{base_name}_war_report.png'

        result = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=save_filename,
            file_types=('PNG 图片 (*.png)', 'All files (*.*)'),
        )

        if result and len(result) > 0:
            return result[0]
        return None

    def export_map(self):
        """导出当前选中战争的地图图片"""
        if not self.parser or not self.parser.selected_war():
            raise SaveLoadError('请先加载存档并选择战争')

        # 在打开保存对话框之前先检查美术资源，避免用户选完路径才报错
        missing_assets = [
            name for name in ('provinces.bmp', 'heightmap.bmp', 'FlagsTGA.zip')
            if not os.path.exists(get_assets_dir(name))
        ]
        if missing_assets:
            raise SaveLoadError(
                '缺少地图资源文件（%s），请先完成资源安装后再导出地图'
                % '、'.join(missing_assets)
            )

        try:
            provinces = self.parser.extract_province_info()
            provinces_dict = {prov_id: (owner, controller) for prov_id, owner, controller in provinces}

            battles_with_dates = []
            for war_content in self.parser.selected_war_contents():
                battles_with_dates.extend(self.parser.extract_battles_with_dates(war_content))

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

            save_filename = 'war_map.png'
            base_name = os.path.splitext(os.path.basename(self.parser.path))[0]
            save_filename = f'{base_name}_map.png'

            result = self.window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename=save_filename,
                file_types=('PNG 图片 (*.png)', 'All files (*.*)'),
            )

            if not result or len(result) == 0:
                return None

            output_path = result[0]
            country_colors = {
                tag: country['color']
                for tag, country in self.parser.countries.items()
            }
            render_map(
                provinces_dict,
                battles_dict,
                output_path,
                dynamic_info=self.parser.dynamic_info,
                country_colors=country_colors,
            )
            return output_path

        except SaveLoadError:
            raise
        except SystemExit:
            raise SaveLoadError('地图渲染过程中发生错误（可能是资源文件缺失）')
        except Exception as e:
            raise SaveLoadError(f'导出地图失败: {str(e)}')
