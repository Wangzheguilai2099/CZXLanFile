# -*- coding: utf-8 -*-
"""服务控制器：启动/停止 HTTP + UDP 发现，向界面广播事件。"""
from __future__ import annotations

import errno
import os
import threading
import time
from typing import Callable, Dict, List, Optional

from .api import ApiContext, DiscoveryResponder, create_server, create_tls_server, lan_ip
from .auth import DeviceStore, PairSession
from .config import APP_VERSION, ConfigStore, LOG_DIR


class EventBus:
    """极简事件总线，界面订阅后自行转成 Qt 信号。"""

    def __init__(self):
        self._subs: List[Callable[[str, str], None]] = []
        self._lock = threading.RLock()
        self.history: List[Dict] = []

    def subscribe(self, fn: Callable[[str, str], None]) -> None:
        with self._lock:
            self._subs.append(fn)

    def emit(self, kind: str, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        rec = {"time": stamp, "kind": kind, "message": message}
        with self._lock:
            self.history.append(rec)
            if len(self.history) > 800:
                del self.history[:200]
            subs = list(self._subs)
        for fn in subs:
            try:
                fn(kind, f"[{stamp}] {message}")
            except Exception:
                pass

    def write_audit(self, kind: str, message: str) -> None:
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            with open(os.path.join(LOG_DIR, "audit.log"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{kind}\t{message}\n")
        except Exception:
            pass


class ServerController:
    def __init__(self, store: Optional[ConfigStore] = None):
        self.store = store or ConfigStore()
        self.devices = DeviceStore()
        self.pairs = PairSession()
        self.bus = EventBus()

        def on_event(kind: str, message: str) -> None:
            self.bus.emit(kind, message)
            self.bus.write_audit(kind, message)

        self.ctx = ApiContext(self.store, self.devices, self.pairs, on_event)
        self._http = None
        self._discover: Optional[DiscoveryResponder] = None
        self._thread: Optional[threading.Thread] = None
        self._tls = None
        self._tls_thread: Optional[threading.Thread] = None
        self.tls_port = 0
        self.tls_fp = ""
        self.running = False
        self.port = self.store.cfg.port
        self.ip = lan_ip()

    # ---------- 生命周期 ----------
    def start(self, port: Optional[int] = None) -> int:
        if self.running:
            return self.port
        cfg = self.store.cfg
        base = port or cfg.port
        last_err = None
        for candidate in range(base, base + 12):
            try:
                self._http = create_server(self.ctx, cfg.bind, candidate)
                self.port = candidate
                break
            except OSError as ex:
                last_err = ex
                if ex.errno not in (errno.EADDRINUSE, 98, 10048):
                    raise
        if not self._http:
            raise RuntimeError(f"端口被占用，无法启动：{last_err}")

        self._thread = threading.Thread(target=self._http.serve_forever, daemon=True, name="http")
        self._thread.start()

        def info() -> Dict:
            return {
                "device_name": self.store.cfg.device_name,
                "port": self.port,
                "ip": self.ip,
                "need_pair": True,
            }

        self._start_tls(cfg)

        self._discover = DiscoveryResponder(cfg.discover_port, info)
        self._discover.start()

        self.running = True
        self.ip = lan_ip()
        self.bus.emit("info", f"服务已启动：http://{self.ip}:{self.port}")
        self.bus.emit("info", f"局域网发现端口 UDP {cfg.discover_port}")
        for note in getattr(self.store, "notes", []) or []:
            self.bus.emit("warn", note)
        try:
            self.store.notes.clear()
        except Exception:
            pass
        if cfg.allow_write:
            self.bus.emit("info", "权限：可读 / 可写 / 可删除")
        else:
            self.bus.emit("warn", "权限：只读模式（上传、改名、删除已关闭）")
        return self.port

    def _start_tls(self, cfg) -> None:
        """起一个独立的 HTTPS 监听（默认 TCP 8766），明文端口保持不变以兼容旧版 APK。"""
        base = int(getattr(cfg, "tls_port", 0) or 0)
        if base <= 0:
            return
        try:
            from . import tls as tlsmod
            cert, key = tlsmod.ensure_cert()
            self.tls_fp = tlsmod.fingerprint(cert)
            ctx = tlsmod.server_context(cert, key)
        except Exception as ex:
            self.bus.emit("warn", f"加密端口未启用：{ex}")
            return
        last_err = None
        for cand in range(base, base + 12):
            try:
                self._tls = create_tls_server(self.ctx, cfg.bind, cand, ctx)
                self.tls_port = cand
                break
            except OSError as ex:
                last_err = ex
                if ex.errno not in (errno.EADDRINUSE, 98, 10048):
                    self.bus.emit("warn", f"加密端口启动失败：{ex}")
                    return
        if not self._tls:
            self.bus.emit("warn", f"加密端口被占用，未能启动：{last_err}")
            return
        self.ctx.tls_fp = self.tls_fp
        self.ctx.tls_port = self.tls_port
        self._tls_thread = threading.Thread(target=self._tls.serve_forever, daemon=True,
                                           name="https")
        self._tls_thread.start()
        note = getattr(tlsmod, "last_error", lambda: "")()
        self.bus.emit("info", f"加密传输已启用：https://{self.ip}:{self.tls_port}"
                              f"（TLS1.2+，指纹固定）")
        self.bus.emit("info", f"证书 SHA-256 指纹：{self.tls_fp}")
        if note:
            self.bus.emit("warn", note)

    def stop(self) -> None:
        if self._tls:
            try:
                self._tls.shutdown()
            except Exception:
                pass
            try:
                self._tls.server_close()
            except Exception:
                pass
            self._tls = None
        if self._http:
            try:
                self._http.shutdown()
            except Exception:
                pass
            try:
                self._http.server_close()
            except Exception:
                pass
        if self._discover:
            self._discover.stop()
        self._http = None
        self._discover = None
        self.running = False
        self.bus.emit("info", "服务已停止")

    # ---------- 便捷操作 ----------
    def refresh_code(self) -> str:
        code = self.pairs.refresh()
        self.bus.emit("info", "已生成新的配对码")
        return code

    def set_readonly(self, readonly: bool) -> None:
        self.store.update(allow_write=not readonly, allow_delete=not readonly)
        self.ctx.refresh_fs()
        self.bus.emit("warn" if readonly else "info",
                      "已切换为只读模式" if readonly else "已开启完整读写权限")

    def set_allow_delete(self, value: bool) -> None:
        self.store.update(allow_delete=value)
        self.ctx.refresh_fs()
        self.bus.emit("info", f"删除权限：{'允许' if value else '禁止'}")

    def revoke(self, device_id: str) -> None:
        self.devices.revoke(device_id)
        self.bus.emit("warn", f"已撤销一台设备授权")

    def revoke_all(self) -> None:
        n = self.devices.revoke_all()
        self.pairs.refresh()
        self.bus.emit("warn", f"已撤销全部授权（{n} 台），并重置配对码")

    def url(self) -> str:
        return f"http://{self.ip}:{self.port}"
