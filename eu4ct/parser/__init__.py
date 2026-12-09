"""模块级 EU4 存档解析器

对外只暴露 ``SaveParser`` 与 ``SaveError``，内部分模块维护：

    savefile.py    存档读取与 meta 摘要
    text.py        括号块提取、本地化文本解码、日期转换
    tables.py      国家 / 省份 / 外交关系解析（表格字段）
    players.py     玩家识别与动态 TAG
    wars.py        战争、战役、省份控制信息
    save_parser.py SaveParser 类（统一入口）
"""

from eu4ct.parser.errors import MAX_SAVE_SIZE, SaveError
from eu4ct.parser.save_parser import SaveParser

__all__ = ['SaveParser', 'SaveError', 'MAX_SAVE_SIZE']
