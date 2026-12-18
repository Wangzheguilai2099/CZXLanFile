# -*- coding: utf-8 -*-
"""内置二维码矩阵生成（vendored qrcode 的裁剪版）。

只保留矩阵生成，不依赖 Pillow / pypng，也不依赖外部 pip 的 qrcode 包：
所有导入都改成相对导入，随程序一起打包即可用。
"""
from .main import QRCode  # noqa: F401
from .constants import (  # noqa: F401
    ERROR_CORRECT_L,
    ERROR_CORRECT_M,
    ERROR_CORRECT_Q,
    ERROR_CORRECT_H,
)

__all__ = ["QRCode", "ERROR_CORRECT_L", "ERROR_CORRECT_M",
           "ERROR_CORRECT_Q", "ERROR_CORRECT_H"]
