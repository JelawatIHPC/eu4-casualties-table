"""资源路径解析模块

统一处理 web/ 与 assets/ 目录定位，兼容两种运行方式：
    - 源码运行（python app.py）：以项目根目录为基准
    - Nuitka standalone 编译运行：以可执行文件所在目录为基准
"""

import os
import sys

# Nuitka 编译后会向模块命名空间注入 __compiled__ 标记
_IS_COMPILED = ("__compiled__" in globals()) or getattr(sys, 'frozen', False)


def get_base_dir():
    """获取程序基础目录

    编译运行时返回可执行文件所在目录；源码运行时返回项目根目录。
    """
    if _IS_COMPILED:
        return os.path.dirname(os.path.abspath(sys.argv[0]))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_assets_dir(*parts):
    """获取 assets 目录下的资源路径"""
    return os.path.join(get_base_dir(), 'assets', *parts)


def get_web_dir():
    """获取前端资源目录"""
    return os.path.join(get_base_dir(), 'web')
