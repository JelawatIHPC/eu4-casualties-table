"""EU4 存档解析器

统一提供存档读取与解析能力：
    - 读取 ``.eu4``（ZIP）或纯文本 gamestate，解析 meta 摘要；
    - 解析国家 / 省份 / 外交关系，供国家信息表格使用；
    - 识别玩家国家（was_player 标识 + changed_tag_from 演变链）；
    - 提取活跃 / 历史战争、战役、省份控制信息；
    - 构建可供选择的战争列表。

典型用法：

    parser = SaveParser()
    parser.load(path)
    parser.build_war_options()
    parser.select_war('a0')
"""

from eu4ct.data.tag_names import TAG_TO_NAME
from eu4ct.parser import players, savefile, tables, wars
from eu4ct.parser.errors import SaveError


class SaveParser:
    """EU4 存档解析器"""

    def __init__(self):
        self.path = ''
        self.meta = {}
        self.gamestate = ''
        self._read_errors = None

        # 国家信息表格原始数据
        self.players = {}
        self.countries = {}
        self.provinces = {}
        self.dependencies = []

        # 玩家识别
        self.player_tags = set()
        self.tag_to_player = {}
        self.dynamic_info = {}

        # 战争
        self.war_options = []
        self.selected_war_id = None
        self._wars_by_id = {}
        self._active_war_blocks = None
        self._history_war_blocks = None

        self._province_info = None

    # ------------------------------------------------------------------
    # 读取与入口
    # ------------------------------------------------------------------

    @staticmethod
    def read_save(path):
        """读取存档，返回 ``(meta_text, gamestate_text)``"""
        return savefile.read_save(path)

    @staticmethod
    def parse_meta(meta_text):
        return savefile.parse_meta(meta_text)

    def load(self, path):
        """读取并解析存档（meta + 国家信息表格 + 玩家识别）"""
        meta_text, gamestate = savefile.read_save(path)
        self.path = path
        self.meta = savefile.parse_meta(meta_text)
        self.gamestate = gamestate

        # 国家信息表格数据
        self.players = tables.parse_players_countries(gamestate)
        self.countries = tables.parse_countries(gamestate, self.meta.get('date', ''))
        self.provinces = tables.parse_provinces(gamestate)
        self.dependencies = tables.parse_dependencies(gamestate)

        # 玩家识别
        self._build_players()

        self._active_war_blocks = None
        self._history_war_blocks = None
        self._province_info = None
        self.war_options = []
        self.selected_war_id = None
        self._wars_by_id = {}
        return self

    def parse_players_countries(self, gamestate):
        return tables.parse_players_countries(gamestate)

    def parse_countries(self, gamestate):
        return tables.parse_countries(gamestate, self.meta.get('date', ''))

    def parse_provinces(self, gamestate):
        return tables.parse_provinces(gamestate)

    def parse_dependencies(self, gamestate):
        return tables.parse_dependencies(gamestate)

    def table_data(self):
        """返回国家信息表格所需的原始数据字典"""
        return {
            'players': self.players,
            'countries': self.countries,
            'provinces': self.provinces,
            'dependencies': self.dependencies,
        }

    # ------------------------------------------------------------------
    # 玩家识别
    # ------------------------------------------------------------------

    def _build_players(self):
        """识别玩家国家，填充 player_tags / tag_to_player / dynamic_info"""
        self.player_tags, self.tag_to_player, self.dynamic_info = \
            players.identify_players(self.countries, self.players, self.gamestate)

    @staticmethod
    def _expand_player_tags(was_player_tags, tag_to_changed_from, all_tags):
        return players.expand_player_tags(was_player_tags, tag_to_changed_from, all_tags)

    def extract_player_tags(self, content):
        return players.extract_player_tags(content)

    def extract_was_player_tags(self, content):
        return players.extract_was_player_tags(content)

    def extract_dynamic_country_info(self, content, player_tags):
        return players.extract_dynamic_country_info(content, player_tags)

    def build_active_war_tag_to_player(self, content, player_list_path=None):
        return players.build_active_war_tag_to_player(content, self.players, player_list_path)

    @staticmethod
    def _parse_player_list(filepath):
        return players.parse_player_list(filepath)

    def extract_tag_history(self, content, target_tags):
        return players.extract_tag_history(content, target_tags)

    def extract_tag_history_reverse(self, content, initial_tags):
        return players.extract_tag_history_reverse(content, initial_tags)

    @staticmethod
    def _find_player_by_history(tag, tag_history, tag_to_player, visited=None):
        return players.find_player_by_history(tag, tag_history, tag_to_player, visited)

    def get_tag_names(self):
        """返回 TAG→中文名映射（静态数据 + 存档动态 TAG）"""
        result = dict(TAG_TO_NAME)
        if self.dynamic_info:
            for tag, info in self.dynamic_info.items():
                result[tag] = info['name']
        return result

    def display_name(self, tag):
        """获取国家显示名：动态 TAG 优先，其次内置中文名"""
        if self.dynamic_info and tag in self.dynamic_info:
            return self.dynamic_info[tag]['name']
        return TAG_TO_NAME.get(tag, tag)

    # ------------------------------------------------------------------
    # 战争
    # ------------------------------------------------------------------

    def extract_war_blocks(self, content, pattern, war_type):
        return wars.extract_war_blocks(content, pattern, war_type)

    def extract_active_war_blocks(self, content=None):
        content = self.gamestate if content is None else content
        if content is self.gamestate and self._active_war_blocks is not None:
            return self._active_war_blocks
        result = wars.extract_active_war_blocks(content)
        if content is self.gamestate:
            self._active_war_blocks = result
        return result

    def extract_previous_war_blocks(self, content=None):
        content = self.gamestate if content is None else content
        if content is self.gamestate and self._history_war_blocks is not None:
            return self._history_war_blocks
        result = wars.extract_previous_war_blocks(content)
        if content is self.gamestate:
            self._history_war_blocks = result
        return result

    @staticmethod
    def extract_war_sides(war_content):
        return wars.extract_war_sides(war_content)

    @staticmethod
    def extract_participants_from_war(war_content):
        return wars.extract_participants_from_war(war_content)

    def build_war_options(self):
        """构建可供选择的战争列表（活跃战争按并查集合并，历史战争按伤亡排序）"""
        if self.war_options:
            return self.war_options

        self.war_options, self._wars_by_id = wars.build_war_options(
            self.extract_active_war_blocks(),
            self.extract_previous_war_blocks(),
            self.player_tags,
        )
        return self.war_options

    def select_war(self, war_id):
        """选择战争，返回该战争的摘要信息"""
        if not self.war_options:
            self.build_war_options()
        war = self._wars_by_id.get(war_id)
        if war is None:
            raise SaveError('未找到指定的战争')

        self.selected_war_id = war_id
        return self.war_summary(war)

    def war_summary(self, war):
        """构建战争摘要（双方玩家 TAG、显示名、重名冲突等）"""
        all_tags = war['attackers'] | war['defenders']
        display_names = {tag: self.display_name(tag) for tag in all_tags}

        name_to_tags = {}
        for tag, name in display_names.items():
            name_to_tags.setdefault(name, []).append(tag)

        duplicate_names = {
            name: tags for name, tags in name_to_tags.items() if len(tags) > 1
        }

        return {
            'id': war['id'],
            'type': war['type'],
            'name': war['name'],
            'start_date': war.get('start_date', ''),
            'end_date': war.get('end_date', ''),
            'casualties': war['casualties'],
            'attackers': sorted(war['attackers'] & self.player_tags),
            'defenders': sorted(war['defenders'] & self.player_tags),
            'all_attacker_tags': sorted(war['attackers']),
            'all_defender_tags': sorted(war['defenders']),
            'display_names': display_names,
            'duplicate_names': duplicate_names,
            'dynamic_countries': {
                tag: info['name']
                for tag, info in (self.dynamic_info or {}).items()
            },
        }

    def selected_war(self):
        """返回当前选中的战争数据"""
        if self.selected_war_id is None:
            return None
        return self._wars_by_id.get(self.selected_war_id)

    def selected_participants_list(self):
        """当前选中战争的参与者列表"""
        war = self.selected_war()
        if not war:
            return []
        return wars.participants_list(war['participants'])

    def selected_war_contents(self):
        """当前选中战争的原始内容列表（供地图导出使用）"""
        war = self.selected_war()
        if not war:
            return []
        return war.get('contents', [])

    # ------------------------------------------------------------------
    # 省份与战役
    # ------------------------------------------------------------------

    def extract_province_info(self, content=None):
        """提取所有省份的 ID、owner、controller"""
        content = self.gamestate if content is None else content
        if content is self.gamestate and self._province_info is not None:
            return self._province_info

        result = wars.extract_province_info(content)
        if content is self.gamestate:
            self._province_info = result
        return result

    def extract_battles_with_dates(self, war_content):
        return wars.extract_battles_with_dates(war_content)

    def extract_battles_from_war(self, war_content):
        return wars.extract_battles_from_war(war_content)

    @staticmethod
    def parse_battle_data(battle_lines):
        return wars.parse_battle_data(battle_lines)
