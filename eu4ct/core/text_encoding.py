#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
EU4 Special Escape - decode_text function only
用于 EU4 本地化文件的编码转换（日文/中文等多字节字符）
"""

CP1252_TO_UCS2 = {
    0x80: 0x20AC, 0x82: 0x201A, 0x83: 0x0192, 0x84: 0x201E,
    0x85: 0x2026, 0x86: 0x2020, 0x87: 0x2021, 0x88: 0x02C6,
    0x89: 0x2030, 0x8A: 0x0160, 0x8B: 0x2039, 0x8C: 0x0152,
    0x8E: 0x017D, 0x91: 0x2018, 0x92: 0x2019, 0x93: 0x201C,
    0x94: 0x201D, 0x95: 0x2022, 0x96: 0x2013, 0x97: 0x2014,
    0x98: 0x02DC, 0x99: 0x2122, 0x9A: 0x0161, 0x9B: 0x203A,
    0x9C: 0x0153, 0x9E: 0x017E, 0x9F: 0x0178
}

UCS2_TO_CP1252 = {v: k for k, v in CP1252_TO_UCS2.items()}


def cp1252_to_ucs2(code):
    return CP1252_TO_UCS2.get(code, code)


def ucs2_to_cp1252(code):
    return UCS2_TO_CP1252.get(code, code)


def decode_text(encoded, new_version=False, from_utf8=False):
    result = []
    i = 0
    while i < len(encoded):
        code = ord(encoded[i])
        if code in (0x10, 0x11, 0x12, 0x13) and i + 2 < len(encoded):
            escape = code
            low = ord(encoded[i + 1])
            high = ord(encoded[i + 2])

            if from_utf8:
                low = ucs2_to_cp1252(low)
                high = ucs2_to_cp1252(high)

            low_byte_offset = 14 if new_version else 15

            if escape == 0x11:
                low -= low_byte_offset
            elif escape == 0x12:
                high += 9
            elif escape == 0x13:
                low -= low_byte_offset
                high += 9

            code_point = (high << 8) | low
            if 0xE100 < code_point <= 0xEA00:
                code_point -= 0xE000
            result.append(chr(code_point))
            i += 3
        else:
            result.append(encoded[i])
            i += 1
    return ''.join(result)
