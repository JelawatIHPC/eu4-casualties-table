"""
正则表达式、缓存和格式化工具模块
包含所有预编译的正则表达式、名称缓存和格式化函数
"""

import re
from eu4ct.data.tag_names import TAG_TO_NAME
from eu4ct.data.prov_names import PROV_TO_NAME


# 预编译正则表达式以提升性能
_RE_PROV_ID = re.compile(r'^(-\d+)=\{', re.MULTILINE)
_RE_OWNER = re.compile(r'^\s*owner="([^"]*)"', re.MULTILINE)
_RE_CONTROLLER = re.compile(r'^\s*controller="([^"]*)"', re.MULTILINE)
_RE_PLAYERS_COUNTRIES = re.compile(r'players_countries=\{')
_RE_TAG_3CHAR = re.compile(r'^\w{3}$')
_RE_ACTIVE_WAR = re.compile(r'active_war=\{')
_RE_PREVIOUS_WAR = re.compile(r'previous_war=\{')
_RE_WAR_NAME = re.compile(r'name="([^"]*)"')
_RE_ATTACKERS = re.compile(r'attackers=\{([^}]+)\}')
_RE_DEFENDERS = re.compile(r'defenders=\{([^}]+)\}')
_RE_PERSISTENT_ATTACKERS = re.compile(r'persistent_attackers=\{([^}]+)\}')
_RE_PERSISTENT_DEFENDERS = re.compile(r'persistent_defenders=\{([^}]+)\}')
_RE_PARTICIPANTS = re.compile(r'participants=\{[^}]*?value=([\d.]+)[^}]*?tag="(\w+)"[^}]*?war_score=([\d.]+)[^}]*?losses=\{[^}]*?members=\{([^}]+?)\}', re.DOTALL)
_RE_HISTORY = re.compile(r'history=\{')
_RE_DATE_BLOCK = re.compile(r'^\s*(\d{4}\.\d{1,2}\.\d{1,2})\s*=\s*\{')
_RE_LOCATION = re.compile(r'location=(\d+)')
_RE_RESULT = re.compile(r'result=(\w+)')
_RE_BATTLE_UNIT = re.compile(r'(infantry|cavalry|artillery|galley|heavy_ship|light_ship|transport|unemployed_sailors)=(\d+)')
_RE_BATTLE_BLOCK = re.compile(r'^\s*(\d{4}\.\d{1,2}\.\d{1,2})\s*=\s*\{')
_RE_CHANGED_TAG = re.compile(r'changed_tag_from="(\w{3})"')
_RE_TAG_PATTERN = re.compile(r'\n\t+(\w{3})=\{')
_RE_BATTLE_COUNTRY = re.compile(r'country="([^"]*)"')

# 动态TAG识别（特殊释放扮演国家TAG，格式：E\d{2}）
_RE_DYNAMIC_TAG = re.compile(r'E\d{2}')
_RE_COLORS_BLOCK = re.compile(r'\tcolors=\{')
_RE_MAP_COLOR = re.compile(r'map_color=\{\s*(\d+)\s+(\d+)\s+(\d+)\s*\}')
_RE_COUNTRY_NAME = re.compile(r'\n\t\tname="([^"]*)"')


# 反向映射：中文国家名 -> TAG
NAME_TO_TAG = {v: k for k, v in TAG_TO_NAME.items()}


def is_dynamic_tag(tag):
    """判断是否是动态TAG（特殊释放扮演国家TAG）
    
    动态TAG格式：E开头+两个数字（如E00、E01、E02等）
    """
    return _RE_DYNAMIC_TAG.match(tag) is not None


# 省份名称缓存
_PROV_NAME_CACHE = {}

def get_prov_name(prov_id):
    """获取省份中文名（使用缓存加速）"""
    if prov_id in _PROV_NAME_CACHE:
        return _PROV_NAME_CACHE[prov_id]
    name = PROV_TO_NAME.get(prov_id, str(prov_id))
    _PROV_NAME_CACHE[prov_id] = name
    return name


# 国家名称缓存
_COUNTRY_NAME_CACHE = {}

def get_country_name(tag):
    """获取国家中文名（使用缓存加速）"""
    if tag in _COUNTRY_NAME_CACHE:
        return _COUNTRY_NAME_CACHE[tag]
    name = TAG_TO_NAME.get(tag, tag)
    _COUNTRY_NAME_CACHE[tag] = name
    return name


def format_number(num):
    """将数字格式化为 k 单位（如 2120k）"""
    if num >= 1000:
        return f"{num // 1000}k"
    return str(num)