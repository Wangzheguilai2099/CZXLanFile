# -*- coding: utf-8 -*-
"""设备名友好化：把容器/沙箱主机名之类的长串替换成简短可读的名称。

手机端上报的 `Build.MODEL`（如 LIO-AN00、ANA-AN00）是正常名称，原样保留；
沙箱/容器里跑出来的 `vefaas-5m1tmhyi-...-sandbox`、`buildkitsandbox` 之类
则替换为「安卓手机-IP末段」，保证电脑端授权列表与手机共享下拉显示同一串文字。
"""
from __future__ import annotations

import re

_JUNK_HINTS = (
    "sandbox", "vefaas", "buildkit", "localhost", "127.0.0.1",
    "docker", "container", "kube", "ip-10-", "ip-172-", "ip-192-", "unknown",
)

# 纯小写字母/数字/点/下划线/连字符，且长度 ≥ 19：典型的主机名或容器名
_HOSTLIKE = re.compile(r"[a-z0-9][a-z0-9._-]{18,}")


def looks_junk(name: str) -> bool:
    n = (name or "").strip()
    if not n:
        return True
    low = n.lower()
    if any(h in low for h in _JUNK_HINTS):
        return True
    if _HOSTLIKE.fullmatch(n) and ("-" in n or "." in n):
        return True
    if len(n) > 32:
        return True
    return False


def friendly_name(name: str, ip: str = "", fallback: str = "安卓手机") -> str:
    """返回可读名称；无法识别时用「fallback-IP末段」。"""
    n = (name or "").strip()
    if not looks_junk(n):
        return n[:40]
    tail = ""
    for part in (ip or "").split("."):
        if part.isdigit():
            tail = part
    return f"{fallback}-{tail}" if tail else fallback


def friendly_device_name(name: str, ip: str = "") -> str:
    """电脑端设备名：Windows 的 DESKTOP-XXXXXXX 保留，其余异常长串简化。"""
    n = (name or "").strip()
    if not n:
        return "我的电脑"
    if n.upper().startswith("DESKTOP-") or n.upper().startswith("LAPTOP-"):
        return n[:40]
    return friendly_name(n, ip, fallback="电脑")
