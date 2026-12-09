"""解析器异常与公共常量。"""

# 4GB 级别的保护：防止用户误选超大文件
MAX_SAVE_SIZE = 512 * 1024 * 1024


class SaveError(Exception):
    """存档读取或解析失败"""
