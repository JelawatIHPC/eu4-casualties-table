"""用户配置缓存（.cache）

使用简单的 KV 明文格式，便于人工查看和未来扩展：

    # EU4 Table 用户配置缓存
    version=1
    columns=monthly_income,development,great_power_dev

每行一个 ``key=value``，``#`` 开头为注释。读取时保留未知键，
写回时原样保存，因此后续新增配置项不需要迁移旧文件。
"""

import os

from eu4ct.paths import get_base_dir

CACHE_FILENAME = '.cache'
CACHE_VERSION = 1


def get_cache_path():
    """缓存文件路径：程序根目录下的 .cache"""
    return os.path.join(get_base_dir(), CACHE_FILENAME)


def _parse(text):
    data = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        key = key.strip()
        if key:
            data[key] = value.strip()
    return data


def load_cache():
    """读取缓存，文件不存在或损坏时返回空字典"""
    try:
        with open(get_cache_path(), 'r', encoding='utf-8') as f:
            return _parse(f.read())
    except (OSError, UnicodeDecodeError):
        return {}


def save_cache(data):
    """原子写入缓存文件"""
    path = get_cache_path()
    lines = [
        '# EU4 Table 用户配置缓存',
        '# KV 明文格式：每行 key=value，未识别的键会原样保留',
        'version={}'.format(data.get('version', CACHE_VERSION)),
    ]
    for key in sorted(k for k in data if k != 'version'):
        lines.append('{}={}'.format(key, data[key]))

    tmp_path = path + '.tmp'
    with open(tmp_path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    os.replace(tmp_path, path)
