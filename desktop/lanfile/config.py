# -*- coding: utf-8 -*-
"""配置管理：读写 config.json，热更新，线程安全。"""
from __future__ import annotations

import json
import os
import sys
import threading
from dataclasses import dataclass, field, asdict
from typing import List

APP_NAME = "成长虾局域网文件管家"
APP_VERSION = "1.0.6"

# 首次运行只共享程序目录下的「电脑共享」文件夹，绝不默认把整块磁盘/全部分区暴露给手机。
# AUTO 仍然支持（设置里可以手动选“全部磁盘”），但不再是默认值。
DEFAULT_SHARES: List[str] = []


def short_name(name: str, limit: int = 18) -> str:
    """把冗长的主机名（如 vefaas-y4z9k65v-xxx-sandbox）压成一眼能认出的短名。"""
    s = (name or "").strip()
    if not s:
        return "电脑"
    if s.lower().startswith("desktop-") and len(s) <= limit:
        return s.upper()
    if len(s) <= limit:
        return s
    head = s.split("-")[0].split(".")[0]
    if not head:
        head = s
    return head if len(head) <= limit else head[:limit] + "…"


def app_dir() -> str:
    """程序数据目录（配置、设备、日志），打包成 exe 时跟随可执行文件。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


DATA_DIR = app_dir()
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEVICES_PATH = os.path.join(DATA_DIR, "devices.json")
LOG_DIR = os.path.join(DATA_DIR, "logs")


@dataclass
class Config:
    device_name: str = ""
    port: int = 8765
    discover_port: int = 8766
    bind: str = "0.0.0.0"
    # 权限：写 = 上传/新建；del 权限 = 重命名/删除（可单独关掉）
    allow_write: bool = True
    allow_delete: bool = True
    # "AUTO" 表示全部磁盘；否则为指定目录列表
    shares: List[str] = field(default_factory=lambda: list(DEFAULT_SHARES))
    # 禁止访问的目录（相对路径片段或绝对路径）
    exclude: List[str] = field(default_factory=list)
    # 配对成功后把 token 绑定到首次使用的 IP（换网需要重新配对时才需要开）
    pin_ip: bool = False
    max_upload_mb: int = 4096
    # 单个文本预览上限（KB）
    max_text_kb: int = 512
    # 手机扫码下载用的 APK 路径；留空则在程序目录里自动找 *.apk
    apk_path: str = ""
    # 新设备配对后的默认授权方式：temp = 临时授权，perm = 永久授权（默认永久，手机不会隔天失效）
    pair_mode: str = "perm"
    # 临时授权的默认时长（分钟）
    pair_minutes: int = 30
    # 加密传输（自签 TLS + 证书指纹固定）的独立端口；0 = 不开
    tls_port: int = 8766
    # 允许手机端只用加密连接时，这里可关掉明文 API（默认仍保留明文，兼容旧版 APK）
    tls_only: bool = False
    # shares 归一化标记：v1.0.5 修订起默认不再“全盘共享”，老配置一次性迁到「电脑共享」
    shares_v2: bool = False
    # 授权默认值归一化标记：v1.0.5 修订起默认“永久授权”
    auth_v2: bool = False

    def __post_init__(self):
        if not self.device_name:
            import socket
            try:
                self.device_name = short_name(socket.gethostname()) or "我的电脑"
            except Exception:
                self.device_name = "我的电脑"


class ConfigStore:
    def __init__(self, path: str = CONFIG_PATH):
        self.path = path
        self._lock = threading.RLock()
        self._cfg = Config()
        self.notes: List[str] = []
        self.load()

    def load(self) -> Config:
        with self._lock:
            if os.path.exists(self.path):
                try:
                    with open(self.path, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    known = {f for f in Config.__dataclass_fields__}
                    data = {k: v for k, v in raw.items() if k in known}
                    self._cfg = Config(**data)
                    _sh = self._normalize_shares()
                    _au = self._normalize_auth()
                    if _sh or _au:
                        self.save()
                except Exception:
                    # 配置损坏时退回默认值，避免服务起不来
                    self._cfg = Config()
            else:
                self._cfg = Config()
                self._normalize_shares(first_run=True)
                self._normalize_auth()
                self.save()
            return self._cfg

    def _normalize_auth(self) -> bool:
        """老配置里的「临时授权」一次性改成「永久授权」（只迁一次）。"""
        cfg = self._cfg
        if getattr(cfg, "auth_v2", False):
            return False
        if (cfg.pair_mode or "").lower() != "perm":
            cfg.pair_mode = "perm"
            self.notes.append("新设备默认授权已改为「永久授权」（原来是临时授权，到期手机会断开）；"
                              "想改成几小时，在左侧「新设备默认授权」里选。")
        cfg.auth_v2 = True
        return True

    def _normalize_shares(self, first_run: bool = False) -> bool:
        """老配置（默认全盘 = AUTO）一次性迁到「电脑共享」目录；用户自己加的目录保留。"""
        cfg = self._cfg
        if getattr(cfg, "shares_v2", False):
            return False
        d = default_share_dir()
        old = [x for x in (cfg.shares or []) if x]
        if not old:
            cfg.shares = [d]
        elif any(str(x).upper() == "AUTO" for x in old):
            keep = [x for x in old if str(x).upper() != "AUTO"]
            cfg.shares = [d] + [x for x in keep if os.path.abspath(os.path.expanduser(x)) != os.path.abspath(d)]
        cfg.shares_v2 = True
        if first_run and not old:
            self.notes.append("首次运行：只共享「电脑共享」文件夹（不再默认共享整块磁盘）；"
                              "要共享别的目录请到「共享设置」里添加。")
        else:
            self.notes.append("共享范围已改为「电脑共享」文件夹（不再默认共享整块磁盘）；"
                              "原来自定义的目录仍保留，需要别的目录请到「共享设置」里添加。")
        return True

    def save(self) -> None:
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(asdict(self._cfg), f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)

    @property
    def cfg(self) -> Config:
        with self._lock:
            return self._cfg

    def update(self, **kwargs) -> Config:
        with self._lock:
            cfg = self._cfg
            for k, v in kwargs.items():
                if hasattr(cfg, k) and v is not None:
                    setattr(cfg, k, v)
            self.save()
            return cfg


def default_share_dir() -> str:
    """首次运行唯一默认共享的目录：<程序目录>/电脑共享（自动创建）。"""
    d = os.path.join(DATA_DIR, "电脑共享")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return d


def _windows_drives() -> List[str]:
    drives = []
    if os.name != "nt":
        return drives
    try:
        import string
        import ctypes
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if bitmask & (1 << i):
                # 3 = 固定磁盘，2 = 可移动磁盘
                dtype = ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\")
                if dtype in (2, 3):
                    drives.append(f"{letter}:\\")
    except Exception:
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            p = f"{letter}:\\"
            if os.path.exists(p):
                drives.append(p)
    return drives


def effective_shares(cfg: Config) -> List[str]:
    """把配置里的 shares 解析成实际可用的绝对根目录列表。"""
    raw = [s for s in (cfg.shares or []) if s]
    if not raw:
        raw = [default_share_dir()]   # 兜底也绝不用 AUTO（全盘）

    roots: List[str] = []
    if "AUTO" in [r.upper() for r in raw]:
        if os.name == "nt":
            roots.extend(_windows_drives())
        else:
            home = os.path.expanduser("~")
            roots.append(home)
            for mnt in ("/media", "/mnt", "/Volumes"):
                if os.path.isdir(mnt):
                    roots.append(mnt)
            if os.path.isdir("/srv"):
                roots.append("/srv")

    for r in raw:
        if r.upper() == "AUTO":
            continue
        p = os.path.expanduser(r)
        p = os.path.abspath(p)
        if os.path.isdir(p) and p not in roots:
            roots.append(p)

    # 去重 + 去掉被其它根包含的子目录（避免列表重复）
    roots = sorted(set(roots), key=len)
    pruned: List[str] = []
    for r in roots:
        if not any(_under(r, k) for k in pruned):
            pruned.append(r)
    return pruned


def _under(path: str, root: str) -> bool:
    try:
        p = os.path.normcase(os.path.abspath(path))
        r = os.path.normcase(os.path.abspath(root))
        if p == r:
            return True
        return p.startswith(r.rstrip(os.sep) + os.sep)
    except Exception:
        return False
