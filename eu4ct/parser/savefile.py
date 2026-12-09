"""存档文件读取与 meta 摘要解析。"""

import os
import re
import zipfile

from eu4ct.parser.errors import MAX_SAVE_SIZE, SaveError

_RE_DATE = re.compile(r'\bdate=([\d.]+)')
_RE_VERSION = re.compile(
    r'savegame_version=\{\s*first=(\d+)\s+second=(\d+)\s+third=(\d+)\s+forth=(\d+)\s+name="([^"]*)"',
    re.S,
)
_RE_CAMPAIGN = re.compile(r'campaign_id="([^"]*)"')
_RE_SAVE_VERSIONS = re.compile(r'savegame_versions=\{\s*"([^"]+)"')
_RE_PLAYER = re.compile(r'\nplayer="([^"]*)"')
_RE_MULTI = re.compile(r'\nmulti_player=(yes|no)')
_RE_MOD = re.compile(r'mods_enabled_names=\{(.*?)\n\}', re.S)
_RE_MOD_NAME = re.compile(r'name="([^"]*)"')


def read_save(path):
    """读取存档，返回 ``(meta_text, gamestate_text)``"""
    if not path or not os.path.exists(path):
        raise SaveError('存档文件不存在')

    size = os.path.getsize(path)
    if size > MAX_SAVE_SIZE:
        raise SaveError('存档文件过大，无法处理')
    if size == 0:
        raise SaveError('存档文件为空')

    if zipfile.is_zipfile(path):
        meta_text, gamestate = _read_zip(path)
    else:
        meta_text, gamestate = _read_plain(path)

    if 'countries={' not in gamestate:
        raise SaveError('存档内容中找不到 countries 数据块，可能不是 EU4 存档')
    return meta_text, gamestate


def _read_zip(path):
    try:
        with zipfile.ZipFile(path, 'r') as zf:
            names = set(zf.namelist())
            if 'gamestate' not in names:
                raise SaveError('存档内缺少 gamestate 数据块，可能不是有效的 EU4 存档')
            gamestate = zf.read('gamestate').decode('latin-1')
            meta_text = zf.read('meta').decode('latin-1') if 'meta' in names else ''
            return meta_text, gamestate
    except zipfile.BadZipFile:
        raise SaveError('无法解压存档：文件不是有效的 ZIP 压缩包')
    except SaveError:
        raise
    except Exception as e:
        raise SaveError(f'解压存档失败: {e}')


def _read_plain(path):
    try:
        with open(path, 'r', encoding='latin-1') as f:
            content = f.read()
    except OSError as e:
        raise SaveError(f'无法读取存档：{e}')

    if 'countries={' not in content:
        raise SaveError('存档内容中找不到 countries 数据块，可能不是 EU4 存档')

    # 纯文本存档可能把 meta 内容放在文件开头，这里仅按 gamestate 解析
    return '', content


def parse_meta(meta_text):
    """从 meta 文本中提取存档摘要信息"""
    info = {
        'date': '',
        'version': '',
        'campaign_id': '',
        'player': '',
        'multiplayer': False,
        'mods': [],
    }
    if not meta_text:
        return info

    m = _RE_DATE.search(meta_text)
    if m:
        info['date'] = m.group(1)

    m = _RE_SAVE_VERSIONS.search(meta_text)
    if m:
        version = m.group(1)
        parts = version.split('.')
        if len(parts) == 4 and parts[-1] == '0':
            version = '.'.join(parts[:3])
        info['version'] = version
    else:
        m = _RE_VERSION.search(meta_text)
        if m:
            numeric = '.'.join(m.group(1, 2, 3))
            info['version'] = numeric if numeric != '0.0.0' else m.group(5)

    m = _RE_CAMPAIGN.search(meta_text)
    if m:
        info['campaign_id'] = m.group(1)

    m = _RE_PLAYER.search(meta_text)
    if m:
        info['player'] = m.group(1)

    m = _RE_MULTI.search(meta_text)
    if m:
        info['multiplayer'] = m.group(1) == 'yes'

    m = _RE_MOD.search(meta_text)
    if m:
        info['mods'] = _RE_MOD_NAME.findall(m.group(1))

    return info
