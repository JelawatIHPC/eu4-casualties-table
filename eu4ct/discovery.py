"""Steam 游戏库扫描与 EU4 安装目录检测

应用启动时读取本机 Steam 注册的游戏库路径，逐个查找
``steamapps/common/Europa Universalis IV``，用于自动填写游戏路径。
"""

import os
import re

GAME_FOLDER_NAME = 'Europa Universalis IV'
_GAME_EXECUTABLES = ('eu4.exe', 'eu4', 'Eu4.app')

_QUOTED_PAIR_RE = re.compile(r'"((?:\\.|[^"\\])*)"\s*"((?:\\.|[^"\\])*)"')


def is_valid_game_dir(path):
    """路径是否为有效的 EU4 游戏目录（包含游戏可执行文件）"""
    if not path or not os.path.isdir(path):
        return False
    return any(os.path.exists(os.path.join(path, name)) for name in _GAME_EXECUTABLES)


def _registry_steam_roots():
    """从 Windows 注册表读取 Steam 安装目录"""
    if os.name != 'nt':
        return []

    try:
        import winreg
    except ImportError:
        return []

    locations = (
        (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Valve\Steam', 'InstallPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'),
    )

    roots = []
    for hive, key_path, value_name in locations:
        try:
            with winreg.OpenKey(hive, key_path) as key:
                value, _ = winreg.QueryValueEx(key, value_name)
        except OSError:
            continue
        if isinstance(value, str) and value.strip():
            roots.append(value)
    return roots


def _default_steam_roots():
    """常见 Steam 安装位置（注册表缺失时兜底）"""
    roots = []
    if os.name == 'nt':
        for env_name in ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'LOCALAPPDATA'):
            base = os.environ.get(env_name)
            if base:
                roots.append(os.path.join(base, 'Steam'))
        for drive in 'CDEFGH':
            roots.append(drive + ':\\Steam')
    else:
        home = os.path.expanduser('~')
        roots.extend((
            os.path.join(home, '.steam', 'steam'),
            os.path.join(home, '.steam', 'root'),
            os.path.join(home, '.local', 'share', 'Steam'),
            os.path.join(home, '.var', 'app', 'com.valvesoftware.Steam', '.local', 'share', 'Steam'),
            os.path.join(home, 'Steam'),
        ))
    return roots


def _normalize(path):
    """统一路径格式，避免同一目录被重复扫描"""
    path = path.strip().strip('"')
    # libraryfolders.vdf 中的路径使用双反斜杠转义
    if '\\\\' in path:
        path = path.replace('\\\\', '\\')
    return os.path.normpath(path)


def _dedupe(paths):
    seen = set()
    result = []
    for path in paths:
        if not path:
            continue
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(path)
    return result


def _steam_roots():
    """本机所有 Steam 根目录"""
    candidates = _registry_steam_roots() + _default_steam_roots()
    return [path for path in _dedupe(candidates) if os.path.isdir(path)]


def _library_folders(steam_root):
    """读取某个 Steam 根目录的 libraryfolders.vdf，返回全部游戏库路径"""
    libraries = [steam_root]
    vdf_path = os.path.join(steam_root, 'steamapps', 'libraryfolders.vdf')
    try:
        with open(vdf_path, 'r', encoding='utf-8', errors='replace') as f:
            text = f.read()
    except OSError:
        return libraries

    for key, value in _QUOTED_PAIR_RE.findall(text):
        # 新版 VDF 使用 "path" 键，旧版使用数字键直接对应路径
        if key != 'path' and not key.isdigit():
            continue
        path = _normalize(value)
        if path and os.path.isdir(path):
            libraries.append(path)
    return libraries


def _game_dir_in_library(library_path):
    """在游戏库中查找 EU4 目录"""
    candidate = os.path.join(library_path, 'steamapps', 'common', GAME_FOLDER_NAME)
    return candidate if is_valid_game_dir(candidate) else None


def find_eu4_game_dir(preferred=None):
    """搜索本机 Steam 游戏库，返回 EU4 游戏目录

    Args:
        preferred: 上次使用的游戏目录，仍然有效时优先返回。

    Returns:
        找到时返回目录绝对路径，否则返回空字符串。
    """
    if preferred and is_valid_game_dir(preferred):
        return os.path.normpath(preferred)

    checked = set()
    for steam_root in _steam_roots():
        for library_path in _library_folders(steam_root):
            normalized = os.path.normcase(os.path.abspath(library_path))
            if normalized in checked:
                continue
            checked.add(normalized)

            game_dir = _game_dir_in_library(library_path)
            if game_dir:
                return os.path.normpath(game_dir)

    return ''
