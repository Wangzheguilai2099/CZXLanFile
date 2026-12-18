# -*- coding: utf-8 -*-
"""二维码：内置 QR 编码器（不依赖 pip 安装）+ 纯标准库 PNG 输出。

编码算法来自 vendored 的 qrcode 库（BSD），只用到它的矩阵生成；
PNG 部分自己写，避免引入 Pillow。
"""
from __future__ import annotations

import struct
import zlib
from typing import List

from .vendor.qrcode import QRCode


def matrix(data: str, border: int = 2, ecc: str = "M") -> List[List[bool]]:
    """返回二维码模块矩阵（True = 深色）。"""
    q = QRCode(border=border)
    q.add_data(data)
    q.make(fit=True)
    return q.get_matrix()


def _chunk(tag: bytes, payload: bytes) -> bytes:
    # PNG 规范：长度(4) + 类型(4) + 数据 + CRC(4)
    return (
        struct.pack(">I", len(payload))
        + tag
        + payload
        + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    )


def png(data: str, module_px: int = 8, border: int = 2) -> bytes:
    """生成灰度 PNG 字节流，可直接给 Qt / 浏览器使用。"""
    m = matrix(data, border=border)
    n = len(m)
    module_px = max(1, int(module_px))
    side = n * module_px

    rows = []
    for row in m:
        line = bytearray()
        for cell in row:
            line.extend(bytes([0]) * module_px if cell else bytes([255]) * module_px)
        packed = b"\x00" + bytes(line)   # 每行 filter type 0
        # 一个模块占 module_px × module_px 像素，垂直方向要重复
        for _ in range(module_px):
            rows.append(packed)
    raw = b"".join(rows)

    ihdr = struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )
