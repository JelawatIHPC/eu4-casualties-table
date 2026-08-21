"""
旗帜加载模块
从 FlagsTGA.zip 中按需加载国家旗帜图像

用法:
    from eu4ct.render.flag_loader import load_flag
    img = load_flag("FRA")  # 返回 RGBA 图像，失败返回 None
"""

import os
import sys
import zipfile
from PIL import Image

from eu4ct.paths import get_assets_dir

_CACHE = {}
_ERROR_SHOWN = False


def _get_zip_path():
    """获取 FlagsTGA.zip 路径（懒解析，兼容编译运行）"""
    return get_assets_dir('FlagsTGA.zip')


def _show_install_hint():
    """显示安装提示（只显示一次）"""
    global _ERROR_SHOWN
    if not _ERROR_SHOWN:
        _ERROR_SHOWN = True
        print("\n" + "=" * 80)
        print("错误: 未找到资源文件 FlagsTGA.zip")
        print("=" * 80)
        print(f"预期路径: {_get_zip_path()}")
        print("\n请先运行安装脚本从EU4游戏复制资源文件:")
        print("  python install.py <eu4_game_path>")
        print("\n示例:")
        print("  python install.py \"D:\\Steam\\steamapps\\common\\Europa Universalis IV\"")
        print("=" * 80)


def _get_zip():
    """获取 zip 文件对象（懒加载）"""
    if not hasattr(_get_zip, 'instance'):
        zip_path = _get_zip_path()
        if not os.path.exists(zip_path):
            _show_install_hint()
            sys.exit(1)
        try:
            _get_zip.instance = zipfile.ZipFile(zip_path, 'r')
        except zipfile.BadZipFile:
            print(f"错误: FlagsTGA.zip 文件损坏")
            _show_install_hint()
            sys.exit(1)
    return _get_zip.instance


def load_flag(tag):
    """
    根据 tag 加载旗帜图像
    
    Args:
        tag: 国家 tag 字符串，如 "FRA"
    
    Returns:
        PIL.Image.Image (RGBA 模式)，找不到或加载失败时返回 None
    """
    if tag in _CACHE:
        return _CACHE[tag]
    
    filename = f"{tag}.tga"
    try:
        zip_file = _get_zip()
        with zip_file.open(filename) as f:
            img = Image.open(f).convert('RGBA')
            _CACHE[tag] = img
            return img
    except (KeyError, Exception):
        return None
