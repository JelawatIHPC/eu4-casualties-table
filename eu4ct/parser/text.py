"""存档文本辅助工具

提供括号块提取、本地化文本解码与日期转换。
"""

import re

from eu4ct.core.text_encoding import decode_text

_RE_BRACE = re.compile(r'[{}]')


def extract_block(text, brace_pos):
    """从 ``{`` 位置开始提取完整括号块（含外层花括号）

    只迭代花括号本身（用正则批量定位），避免对数十 MB 文本逐字符扫描。
    """
    depth = 0
    pos = brace_pos
    n = len(text)
    chunk_size = 1 << 20

    while pos < n:
        end = min(pos + chunk_size, n)
        for m in _RE_BRACE.finditer(text, pos, end):
            if text[m.start()] == '{':
                depth += 1
            else:
                depth -= 1
                if depth == 0:
                    return text[brace_pos:m.end()]
        pos = end
    return None


def top_level_block(text, name):
    """提取顶层数据块（行首无缩进的 ``name={``）"""
    m = re.search(r'(?:\n|\A)' + re.escape(name) + r'=\{', text)
    if not m:
        return None
    return extract_block(text, m.end() - 1)


def sub_block(text, name):
    """提取国家块内的二级数据块（``\\n\\t\\tname={``）"""
    needle = '\n\t\t' + name + '={'
    i = text.find(needle)
    if i < 0:
        return None
    return extract_block(text, i + len(needle) - 1)


def block_values(text, name):
    """提取国家块内只含数字的二级数据块，返回 float 列表"""
    blk = sub_block(text, name)
    if not blk:
        return []
    return [float(v) for v in re.findall(r'-?\d+(?:\.\d+)?', blk)]


def text_value(text, key, default=''):
    m = re.search(r'\n\t\t' + re.escape(key) + r'="([^"]*)"', text)
    return m.group(1) if m else default


def flag_yes(text, key):
    return re.search(r'\n\t\t' + re.escape(key) + r'=yes\b', text) is not None


def _decode_utf8_run(run):
    """把一段按 latin-1 读入的文本按 UTF-8 解码；失败则原样返回"""
    if not run:
        return ''
    try:
        return run.encode('latin-1').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    try:
        decoded = run.encode('latin-1').decode('utf-8', errors='ignore')
    except UnicodeEncodeError:
        return run
    if any(ord(ch) > 0x7f for ch in decoded):
        return decoded
    return run


def decode_save_text(raw):
    """解码存档中的本地化文本（中文/日文等多字节字符）

    存档中的文本可能混用两种编码：
      - EU4 特殊转义字节（0x10-0x13 + 两个字节）；
      - 直接写入的 UTF-8 字节（读取时按 latin-1 变成了乱码）。
    """
    if not raw:
        return ''
    if not any(0x10 <= ord(ch) <= 0x13 for ch in raw):
        return _decode_utf8_run(raw).strip()

    out = []
    buf = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if 0x10 <= ord(ch) <= 0x13 and i + 2 < n:
            if buf:
                out.append(_decode_utf8_run(''.join(buf)))
                buf = []
            out.append(decode_text(raw[i:i + 3], new_version=True))
            i += 3
        else:
            buf.append(ch)
            i += 1
    if buf:
        out.append(_decode_utf8_run(''.join(buf)))
    return ''.join(out).strip()


def parse_date_tuple(date_text):
    """把 ``1526.8.22`` 形式的日期转为可比较的 (年, 月, 日)"""
    if not date_text:
        return None
    parts = date_text.split('.')
    if len(parts) < 3:
        return None
    try:
        return int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None
