# -*- coding: utf-8 -*-
"""HTTP API：REST + Range 流式传输。"""
from __future__ import annotations

import glob
import html
import hashlib
import json
import os
import re
import shutil
import socket
import ssl
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional

from .auth import DeviceStore, PairSession
from .config import APP_NAME, APP_VERSION, DATA_DIR, Config, ConfigStore, short_name
from .fs import FsError, FileService, guess_mime
from .naming import friendly_device_name
from .transfers import TransferManager


class TransferCancelled(Exception):
    """电脑端主动取消了正在进行的上传。"""


class _CountingReader:
    """包装上传流，按读取字节数上报传输进度。"""

    def __init__(self, raw, tm: "TransferManager", tid: str):
        self._raw = raw
        self._tm = tm
        self._tid = tid

    def read(self, n: int = -1) -> bytes:
        if self._tm.is_cancelled(self._tid):
            raise TransferCancelled()
        data = self._raw.read(n)
        if data:
            self._tm.update(self._tid, delta=len(data))
        return data

    def __getattr__(self, name: str):
        return getattr(self._raw, name)


class _ChunkedReader:
    """最小化的 chunked 传输解码器，用于手机端拿不到文件大小时的流式上传。"""

    def __init__(self, rfile):
        self._r = rfile
        self._left = 0
        self._done = False

    def read(self, n: int) -> bytes:
        if self._done:
            return b""
        if self._left == 0:
            line = self._r.readline(18).strip()
            if not line:
                self._done = True
                return b""
            try:
                size = int(line.split(b";")[0], 16)
            except ValueError:
                self._done = True
                return b""
            if size == 0:
                self._r.readline(18)
                self._done = True
                return b""
            self._left = size
        data = self._r.read(min(n, self._left))
        if not data:
            self._done = True
            return b""
        self._left -= len(data)
        if self._left == 0:
            self._r.readline(18)  # chunk 结尾的 CRLF
        return data


class ApiContext:
    def __init__(self, store: ConfigStore, devices: DeviceStore, pairs: PairSession,
                 on_event: Optional[Callable[[str, str], None]] = None):
        self.store = store
        self.devices = devices
        self.pairs = pairs
        self.on_event = on_event
        self.fs = FileService(store.cfg)
        self.transfers = TransferManager()
        self.started = time.time()
        self.tls_fp = ""
        self.tls_port = 0
        self._lock = threading.RLock()

    @property
    def cfg(self) -> Config:
        return self.store.cfg

    def refresh_fs(self) -> None:
        with self._lock:
            self.fs.config = self.store.cfg

    def log(self, kind: str, message: str) -> None:
        if self.on_event:
            try:
                self.on_event(kind, message)
            except Exception:
                pass


class ApiHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    # HTTP 头只能放 latin-1 字符，这里必须用 ASCII，展示名走 APP_NAME
    server_version = f"CZXLanFile/{APP_VERSION}"
    timeout = 120          # 空闲 keep-alive 连接的回收时间
    ctx: ApiContext = None  # type: ignore

    # ---------- 基础设施 ----------
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        return  # 由 ctx.log 统一记录

    def send_response(self, code: int, message=None) -> None:
        self._last_code = code
        super().send_response(code, message)

    def _ip(self) -> str:
        return self.client_address[0] if self.client_address else ""

    def _token(self) -> str:
        auth = self.headers.get("Authorization", "") or ""
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not token:
            token = self.headers.get("X-LanFile-Token", "")
        if not token:
            # 视频播放器（MediaPlayer）不一定透传自定义请求头，
            # 因此额外支持把令牌放在 query 里，两种方式等价。
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            token = (qs.get("tk") or [""])[0]
        return token or ""

    def _device(self) -> Optional[Dict]:
        return self.ctx.devices.check(self._token(), self._ip(), self.ctx.cfg.pin_ip)[0]

    def _require_auth(self) -> Optional[Dict]:
        dev, why = self.ctx.devices.check(self._token(), self._ip(), self.ctx.cfg.pin_ip)
        if not dev:
            msg = {
                "blocked": "这台设备已被电脑端禁用，请在电脑端解禁后再连",
                "expired": "临时授权已到期，请重新输入配对码授权",
                "ip": "电脑端开启了地址绑定，换网络后需要重新配对",
                "no_token": "未授权，请先配对",
            }.get(why, "未授权，请先配对")
            self._json(401, {"error": msg, "code": why or "unauthorized"})
            return None
        return dev

    def _json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _ok(self, data: Any) -> None:
        self._json(200, {"ok": True, **data} if isinstance(data, dict) else {"ok": True, "data": data})

    def _err(self, ex: FsError) -> None:
        self._json(ex.status, {"ok": False, "error": ex.message, "code": ex.code})

    def _query(self) -> Dict[str, str]:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        return {k: v[0] for k, v in qs.items()}, parsed.path

    def _body_json(self) -> Dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0:
            return {}
        if n > 8 * 1024 * 1024:
            raise FsError("请求体过大", "too_large", 413)
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            raise FsError("请求格式错误", "bad_json")

    # ---------- 路由 ----------
    def do_GET(self) -> None:  # noqa: N802
        try:
            q, path = self._query()
            if path == "/q":
                return self._handle_qr_page()
            if path == "/apk":
                return self._handle_apk()
            if path == "/icon.png":
                return self._handle_icon()
            if path == "/api/ping":
                return self._handle_ping()
            if path != "/api/raw" or getattr(self.ctx.cfg, "tls_only", False):
                # raw 也走鉴权，所以统一在下面判断；这里只处理严格模式
                if not self._tls_gate(path):
                    return
            if path == "/api/raw":
                return self._handle_raw(q, head_only=False)
            if path == "/api/thumb":
                return self._handle_thumb(q)

            if not self._require_auth():
                return
            if path in ("/api/list", "/api/dir"):
                res = self.ctx.fs.list_dir(q.get("path", ""), q.get("sort", "name"),
                                           q.get("hidden") == "1")
                # 电脑端「全部磁盘」里不要再出现别的手机的共享目录，只看自己这台
                self._filter_phone_root(res, q.get("path", ""))
                return self._ok(res)
            if path == "/api/fp":
                # 快指纹：size + 头 64KB + 尾 64KB。大文件先比这个，能立刻分出“肯定不同”
                target = self.ctx.fs.resolve(q.get("path", ""))
                if not os.path.isfile(target):
                    raise FsError("不是文件", "not_file")
                st = os.stat(target)
                size = int(st.st_size)
                h = hashlib.sha256(str(size).encode())
                with open(target, "rb") as fh:
                    h.update(fh.read(65536))
                    if size > 131072:
                        fh.seek(max(0, size - 65536))
                        h.update(fh.read(65536))
                return self._ok({"fp": h.hexdigest(), "size": size, "mtime": int(st.st_mtime)})
            if path == "/api/hash":
                # 单文件 SHA-256：两端判定「是否同一个文件」用，避免只靠时间戳来回同步
                target = self.ctx.fs.resolve(q.get("path", ""))
                if not os.path.isfile(target):
                    raise FsError("不是文件", "not_file")
                h = hashlib.sha256()
                with open(target, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                        h.update(chunk)
                st = os.stat(target)
                return self._ok({"hash": h.hexdigest(), "size": int(st.st_size),
                                 "mtime": int(st.st_mtime)})
            if path == "/api/tree":
                # 递归清单：给手机端做双向增量同步用（只回传相对路径/大小/修改时间）
                return self._ok(self._tree_of(q.get("path", "")))
            if path == "/api/stat":
                return self._ok(self.ctx.fs.stat_path(q.get("path", "")))
            if path == "/api/search":
                def _num(key):
                    try:
                        v = q.get(key)
                        return int(v) if v not in (None, "") else None
                    except (TypeError, ValueError):
                        return None
                return self._ok(self.ctx.fs.search(
                    q.get("path", ""), q.get("q", ""), int(q.get("limit", 200) or 200),
                    ext=q.get("ext", ""), min_size=_num("min"), max_size=_num("max")))
            if path == "/api/text":
                return self._ok(self.ctx.fs.read_text(q.get("path", "")))
            if path == "/api/roots":
                roots = self.ctx.fs.usage()
                # 手机共享根替换成本设备自己的目录：手机端只该看到自己的共享，不该看到别的手机
                try:
                    phone_root = self._phone_root()
                    own_names = self._own_phone_dirs()
                    own = os.path.join(phone_root, own_names[0])
                    try:
                        os.makedirs(own, exist_ok=True)
                    except Exception:
                        pass
                    fixed = []
                    for r in roots:
                        if os.path.normcase(os.path.abspath(r.get("path", ""))) == \
                                os.path.normcase(os.path.abspath(phone_root)):
                            r = dict(r)
                            r["path"] = own
                            r["label"] = "我的手机共享"
                        fixed.append(r)
                    roots = fixed
                except Exception:
                    pass
                return self._ok({"roots": roots, "writable": self.ctx.cfg.allow_write,
                                 "deletable": self.ctx.cfg.allow_delete,
                                 "device_name": friendly_device_name(self.ctx.cfg.device_name)})
            if path == "/api/usage":
                return self._ok({"roots": self.ctx.fs.usage()})
            if path == "/api/devices":
                devs = [{k: v for k, v in d.items() if k != "token"} for d in self.ctx.devices.list()]
                return self._ok({"devices": devs})
            if path == "/api/heartbeat":
                return self._ok({"ts": int(time.time())})
            if path == "/api/info":
                dev = self._device() or {}
                mode = dev.get("mode") or "perm"
                exp = int(dev.get("expires") or 0)
                return self._ok({
                    "device_name": friendly_device_name(self.ctx.cfg.device_name),
                    "version": APP_VERSION,
                    "platform": os.name,
                    "allow_write": self.ctx.cfg.allow_write,
                    "allow_delete": self.ctx.cfg.allow_delete,
                    "uptime": int(time.time() - self.ctx.started),
                    # 授权时效：perm = 永久；temp = 剩余秒数（0 表示已到期）
                    "my_share_dir": os.path.join(self._phone_root(),
                                                 self._own_phone_dirs(dev)[0]) if dev else "",
                    "tls_port": int(getattr(self.ctx.cfg, "tls_port", 0) or 0),
                    "tls_fp": self._tls_fp(),
                    "auth_mode": mode,
                    "auth_left": 0 if mode == "perm" else max(0, exp - int(time.time())),
                })
            self._json(404, {"ok": False, "error": "接口不存在", "code": "not_found"})
        except FsError as ex:
            self._err(ex)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.ctx.log("error", traceback.format_exc())
            try:
                self._json(500, {"ok": False, "error": "服务端内部错误", "code": "server_error"})
            except Exception:
                pass

    def do_HEAD(self) -> None:  # noqa: N802
        try:
            q, path = self._query()
            if path == "/api/raw":
                return self._handle_raw(q, head_only=True)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except FsError as ex:
            self._err(ex)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self) -> None:  # noqa: N802
        try:
            q, path = self._query()
            if path == "/api/pair" and not self._tls_gate(path):
                return
            if path == "/api/pair":
                return self._handle_pair()
            if path != "/api/upload" and not self._tls_gate(path):
                return
            if path == "/api/upload":
                return self._handle_upload(q)

            if not self._require_auth():
                return
            if path == "/api/mkdir":
                b = self._body_json()
                return self._ok(self.ctx.fs.mkdir(b.get("path", ""), b.get("name", "")))
            if path == "/api/rename":
                b = self._body_json()
                return self._ok(self.ctx.fs.rename(b.get("path", ""), b.get("new_name", "")))
            if path == "/api/delete":
                b = self._body_json()
                paths = b.get("paths") or ([b["path"]] if b.get("path") else [])
                if not paths:
                    raise FsError("没有指定要删除的路径", "bad_path")
                return self._ok(self.ctx.fs.delete(paths, bool(b.get("permanent"))))
            if path == "/api/trash/clear":
                return self._ok(self.ctx.fs.clear_trash())
            if path == "/api/revoke":
                b = self._body_json()
                if b.get("all"):
                    n = self.ctx.devices.revoke_all()
                    self.ctx.pairs.refresh()
                    return self._ok({"revoked": n})
                return self._ok({"revoked": self.ctx.devices.revoke(b.get("id", ""))})
            if path == "/api/phone_share/remove":
                b = self._body_json()
                return self._ok(self._remove_phone_share(b.get("rel", ""), self._device()))
            if path == "/api/utime":
                # 内容相同但时间戳不同：把电脑端的时间校准成手机端的，下次直接命中“未变化”快路径
                b = self._body_json()
                target = self.ctx.fs.resolve(b.get("path", ""))
                if not os.path.isfile(target):
                    raise FsError("不是文件", "not_file")
                try:
                    mt = int(b.get("mtime") or 0)
                except (TypeError, ValueError):
                    mt = 0
                if mt > 0:
                    os.utime(target, (mt, mt))
                st = os.stat(target)
                return self._ok({"size": int(st.st_size), "mtime": int(st.st_mtime)})
            if path == "/api/phone_share/delete":
                b = self._body_json()
                return self._ok(self._delete_phone_file(b.get("rel", ""), self._device()))
            if path == "/api/settings":
                b = self._body_json()
                changed = {}
                for k in ("allow_write", "allow_delete", "pin_ip", "device_name", "max_upload_mb"):
                    if k in b:
                        changed[k] = b[k]
                self.ctx.store.update(**changed)
                self.ctx.refresh_fs()
                return self._ok({"settings": changed})
            self._json(404, {"ok": False, "error": "接口不存在", "code": "not_found"})
        except FsError as ex:
            self._err(ex)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.ctx.log("error", traceback.format_exc())
            try:
                self._json(500, {"ok": False, "error": "服务端内部错误", "code": "server_error"})
            except Exception:
                pass

    # ---------- 具体处理 ----------
    def _handle_ping(self) -> None:
        cfg = self.ctx.cfg
        self._json(200, {
            "ok": True,
            "app": APP_NAME,
            "version": APP_VERSION,
            "device_name": friendly_device_name(cfg.device_name),
            "device_short": short_name(friendly_device_name(cfg.device_name)),
            "need_pair": True,
            "paired_devices": len(self.ctx.devices.list()),
            "platform": "windows" if os.name == "nt" else "linux",
            "server_time": int(time.time()),
            # 加密传输参数：手机首次配对时把指纹存起来，之后每次握手比对
            "tls_port": int(getattr(cfg, "tls_port", 0) or 0),
            "tls_fp": self._tls_fp(),
        })

    def _is_tls(self) -> bool:
        try:
            return isinstance(self.connection, ssl.SSLSocket)
        except Exception:
            return False

    def _tls_gate(self, path: str) -> bool:
        """配置 tls_only 时，除扫码/下载 APK/探测外一律要求加密连接。"""
        if not getattr(self.ctx.cfg, "tls_only", False):
            return True
        if self._is_tls() or path in ("/q", "/apk", "/icon.png", "/api/ping"):
            return True
        self._json(426, {"ok": False, "code": "tls_required",
                         "error": "电脑端已启用「仅加密连接」，请升级手机端后重新配对",
                         "tls_port": int(getattr(self.ctx.cfg, "tls_port", 0) or 0),
                         "tls_fp": self._tls_fp()})
        return False

    def _tls_fp(self) -> str:
        try:
            return str(getattr(self.server, "tls_fp", "") or
                       getattr(self.ctx, "tls_fp", "") or "")
        except Exception:
            return ""

    # ---------- 扫码页 / APK 下载（免鉴权，供新手机首次获取） ----------
    def _handle_qr_page(self) -> None:
        cfg = self.ctx.cfg
        code = html.escape(self.ctx.pairs.code)
        left = max(0, self.ctx.pairs.remaining())
        mins = left // 60
        pname = html.escape(cfg.device_name or "我的电脑")
        apk = find_apk(cfg)
        if apk:
            kb = max(1, os.path.getsize(apk) // 1024)
            btn = '<a class="btn" href="/apk">下载 App 安装包</a>'
            meta = f"{APP_NAME} v{APP_VERSION} · {kb} KB"
        else:
            btn = '<span class="btn off">电脑端还没有放入 APK 文件</span>'
            meta = "把 APK 放到电脑端程序目录，或在电脑端点二维码选择文件"
        css = """
*{box-sizing:border-box;margin:0;padding:0}
body{background:#EEF1F7;color:#151923;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;display:flex;justify-content:center;padding:24px 16px 40px}
.wrap{width:100%;max-width:420px}
.brand{display:flex;align-items:center;gap:12px;margin-bottom:18px}
.logo{width:46px;height:46px;border-radius:12px;background:#fff;border:1px solid #E3E8F2;display:flex;align-items:center;justify-content:center}
.logo img{width:38px;height:38px;display:block}
h1{font-size:18px}
.sub{color:#6D778C;font-size:12px;margin-top:3px}
.card{background:#fff;border:1px solid #E3E8F2;border-radius:14px;padding:16px;margin-bottom:12px}
.label{color:#6D778C;font-size:12px;letter-spacing:.04em;margin-bottom:8px}
.pc{font-size:16px;font-weight:600;word-break:break-all}
.code{font-size:34px;font-weight:700;letter-spacing:.28em;color:#2F6BFF;font-family:ui-monospace,Menlo,monospace;text-align:center;padding:6px 0 2px}
.hint{color:#6D778C;font-size:12px;line-height:1.6;margin-top:8px}
.btn{display:block;text-align:center;background:#2F6BFF;color:#fff;text-decoration:none;padding:13px;border-radius:11px;font-size:15px;font-weight:600}
.btn.off{background:#F3F6FB;color:#8A93A6;border:1px solid #E3E8F2}
.foot{color:#8A93A6;font-size:12px;text-align:center;margin-top:6px;line-height:1.8}
"""
        page = f"""<!doctype html>
<html lang="zh"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{APP_NAME} · 手机端</title>
<style>{css}</style>
</head><body>
<div class="wrap">
  <div class="brand"><span class="logo"><img src="/icon.png" alt="成长虾"></span>
    <div><h1>{APP_NAME}</h1><p class="sub">小工具 · 版本 {APP_VERSION} · 开发人员：CZX2099Ai</p></div>
  </div>
  <div class="card">
    <p class="label">连接这台电脑</p>
    <p class="pc">{pname}</p>
  </div>
  <div class="card">
    <p class="label">配对码</p>
    <p class="code">{code}</p>
    <p class="hint">有效期约 {mins} 分钟 · 装好 App 后输入这 6 位数字完成绑定</p>
  </div>
  <div class="card">
    {btn}
    <p class="hint">{meta}</p>
  </div>
  <p class="foot">手机与电脑需要在同一个 Wi-Fi 下<br>开发人员：CZX2099Ai · Email：1347167507@qq.com</p>
</div>
</body></html>"""
        body = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _handle_icon(self) -> None:
        """落地页用的品牌图标（免鉴权）。"""
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        p = os.path.join(here, "appicon.png")
        if not os.path.exists(p):
            return self._json(404, {"ok": False, "error": "图标不存在", "code": "no_icon"})
        try:
            with open(p, "rb") as f:
                data = f.read()
        except Exception:
            return self._json(500, {"ok": False, "error": "图标读取失败", "code": "icon_read"})
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=3600")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _handle_apk(self) -> None:
        p = find_apk(self.ctx.cfg)
        if not p:
            body = "APK 文件不存在，请在电脑端指定 APK 路径".encode("utf-8")
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        try:
            with open(p, "rb") as f:
                data = f.read()
        except Exception:
            return self._json(500, {"ok": False, "error": "APK 读取失败", "code": "apk_read"})
        fname = os.path.basename(p)
        try:
            fname.encode("ascii")
        except Exception:
            fname = f"CZXLanFile-{APP_VERSION}.apk"
        self.ctx.log("info", f"下载 APK：{os.path.basename(p)}（{len(data) // 1024} KB）")
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.android.package-archive")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _handle_pair(self) -> None:
        b = self._body_json()
        code = str(b.get("code", "")).strip()
        name = str(b.get("device", "") or "安卓设备")[:60]
        ip = self._ip()

        lock = self.ctx.pairs.locked(ip)
        if lock:
            return self._json(429, {"ok": False, "error": f"尝试次数过多，请 {lock} 秒后再试", "code": "locked"})

        if not self.ctx.pairs.try_consume(code, ip):
            self.ctx.log("warn", f"配对失败 来自 {ip}，配对码 {code}")
            return self._json(403, {"ok": False, "error": "配对码错误或已过期", "code": "bad_code"})

        cfg = self.ctx.cfg
        device_id = str(b.get("device_id", "") or "").strip()
        token = self.ctx.devices.add(name, ip, cfg.pair_mode, cfg.pair_minutes, device_id)
        scope = "永久授权" if cfg.pair_mode == "perm" else f"临时授权 {cfg.pair_minutes} 分钟"
        self.ctx.log("success", f"设备已授权：{name}（{ip}）· {scope}")
        self._json(200, {
            "ok": True,
            "token": token,
            "device_name": self.ctx.cfg.device_name,
            "roots": self.ctx.fs.usage(),
            "allow_write": self.ctx.cfg.allow_write,
            "allow_delete": self.ctx.cfg.allow_delete,
            "phone_share_root": os.path.join(DATA_DIR, "phone_shares"),
            "tls_port": int(getattr(cfg, "tls_port", 0) or 0),
            "tls_fp": self._tls_fp(),
        })

    def _raw_log(self, head_only: bool, q: Dict[str, str], code: int) -> None:
        try:
            name = os.path.basename(q.get("path", "")) or "?"
            rng = self.headers.get("Range", "") or "-"
            sent = getattr(self, "_sent_bytes", None)
            tail = ""
            if sent is not None:
                tail = f"，已发 {sent} 字节"
            dev = self._device()
            who = f"{dev.get('name', '?')}({self._ip()})" if dev else self._ip()
            kind = "warn" if code >= 400 else "info"
            self.ctx.log(kind, f"{'HEAD' if head_only else 'GET'} 文件流 [{name}] 设备={who} Range={rng} → {code}{tail}")
        except Exception:
            pass

    def _handle_raw(self, q: Dict[str, str], head_only: bool) -> None:
        """文件流式传输，支持 Range。视频播放器的探测与拖动都会走这里。"""
        if not self._device():
            self._raw_log(head_only, q, 401)
            if head_only:
                self.send_response(401)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            return self._json(401, {"ok": False, "error": "未授权", "code": "unauthorized"})
        try:
            self._stream_file(q, head_only)
        except FsError as ex:
            self._raw_log(head_only, q, ex.status)
            raise
        else:
            self._raw_log(head_only, q, getattr(self, "_last_code", 200))

    def _stream_file(self, q: Dict[str, str], head_only: bool) -> None:
        path = q.get("path", "")
        p, st = self.ctx.fs.open_file(path)
        size = st.st_size
        ctype = guess_mime(p)
        rng = self.headers.get("Range", "")
        start, end = 0, size - 1
        partial = False

        if rng.startswith("bytes=") and size > 0:
            spec = rng[6:].split(",")[0].strip()
            try:
                if spec.startswith("-"):
                    length = int(spec[1:] or 0)
                    start = max(0, size - length)
                    end = size - 1
                else:
                    a, _, b = spec.partition("-")
                    start = int(a or 0)
                    end = int(b) if b else size - 1
                if start >= size or start > end:
                    raise ValueError
                end = min(end, size - 1)
                partial = True
            except Exception:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

        length = 0 if size == 0 else (end - start + 1)
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
        # 播放器会在播放中途另起连接做 seek，keep-alive 下同一连接只能串行，
        # 容易出现"第二个 Range 请求排队等到超时"，所以文件流一律短连接。
        self.send_header("Connection", "close")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if q.get("dl") == "1":
            fn = urllib.parse.quote(os.path.basename(p))
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{fn}")
        self.end_headers()

        if head_only or length == 0:
            return
        dev = self._device()
        who = f"{dev.get('name', '?')}({self._ip()})" if dev else self._ip()
        tid = self.ctx.transfers.start("down", who, os.path.basename(p), length)
        sent = 0
        cancelled = False
        try:
            with open(p, "rb") as f:
                f.seek(start)
                remain = length
                while remain > 0:
                    if self.ctx.transfers.is_cancelled(tid):
                        cancelled = True
                        break
                    chunk = f.read(min(64 * 1024, remain))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    sent += len(chunk)
                    remain -= len(chunk)
                    self.ctx.transfers.update(tid, delta=len(chunk))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            # 客户端拿到想要的一段后主动关闭，属正常行为，不记 traceback
            pass
        finally:
            self._sent_bytes = sent
            self.ctx.transfers.finish(tid, "已取消" if cancelled else "")

    def _handle_thumb(self, q: Dict[str, str]) -> None:
        if not self._device():
            return self._json(401, {"ok": False, "error": "未授权", "code": "unauthorized"})
        try:
            data = self.ctx.fs.thumbnail(q.get("path", ""), int(q.get("w", 512) or 512))
            if not data:
                return self._json(404, {"ok": False, "error": "无法生成缩略图", "code": "no_thumb"})
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "max-age=86400")
            self.end_headers()
            self.wfile.write(data)
        except FsError as ex:
            self._err(ex)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _tree_of(self, root: str) -> Dict:
        """把目录递归展开成 [{rel,size,mtime,is_dir}]，用于两端对账。"""
        base = self.ctx.fs.resolve(root)
        if not os.path.isdir(base):
            raise FsError("不是目录", "not_dir")
        items = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for d in dirnames:
                full = os.path.join(dirpath, d)
                rel = os.path.relpath(full, base).replace("\\", "/")
                items.append({"rel": rel, "is_dir": True, "size": 0, "mtime": 0})
            for f in filenames:
                if f.startswith(".") or f.endswith(".lanfile-part"):
                    continue
                full = os.path.join(dirpath, f)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                items.append({
                    "rel": os.path.relpath(full, base).replace("\\", "/"),
                    "is_dir": False,
                    "size": int(st.st_size),
                    "mtime": int(st.st_mtime),
                })
        return {"root": base, "count": len(items), "items": items}

    def _handle_upload(self, q: Dict[str, str]) -> None:
        dev = self._require_auth()
        if not dev:
            return
        # 手机共享上传统一落到 phone_shares/<当前授权手机名>_<手机IP>/，
        # 忽略旧 APK 传错的设备段，保证多台手机分目录、电脑端可按设备下拉。
        upload_dir = self._normalize_phone_share_dir(q.get("dir", ""), dev)
        # 手机共享可能是首次上传的新设备/新文件夹层级，先建目录再落盘；
        # 普通共享目录仍交给 resolve 做严格沙箱与存在性校验。
        try:
            if os.path.commonpath([self._phone_root(), os.path.abspath(upload_dir)]) == self._phone_root():
                os.makedirs(upload_dir, exist_ok=True)
        except Exception:
            pass
        chunked = "chunked" in (self.headers.get("Transfer-Encoding") or "").lower()
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 and not chunked:
            raise FsError("缺少文件内容", "empty")
        # 增量上传：手机端带上本机 mtime 与 skip_same=1 时，
        # 目标文件大小一致且修改时间相差 ≤2 秒就当作“没变化”，不重写磁盘。
        name_q = q.get("name", "upload.bin")
        if q.get("skip_same", "0") == "1" and not chunked:
            try:
                mt_client = int(q.get("mtime") or 0)
            except ValueError:
                mt_client = 0
            dest_f = os.path.join(upload_dir, name_q)
            try:
                if os.path.isfile(dest_f):
                    st = os.stat(dest_f)
                    if st.st_size == n and (mt_client <= 0
                                            or abs(int(st.st_mtime) - mt_client) <= 2):
                        left = n  # 读掉请求体，避免连接上残留数据
                        while left > 0:
                            chunk = self.rfile.read(min(65536, left))
                            if not chunk:
                                break
                            left -= len(chunk)
                        self._ok({"name": name_q, "size": st.st_size, "skipped": True})
                        return
            except OSError:
                pass
        who = f"{dev.get('name', '?')}({self._ip()})"
        tid = self.ctx.transfers.start("up", who, q.get("name", "upload.bin"),
                                       0 if chunked else n)
        raw_stream = _ChunkedReader(self.rfile) if chunked else self.rfile
        stream = _CountingReader(raw_stream, self.ctx.transfers, tid)
        try:
            result = self.ctx.fs.save_upload(
                upload_dir,
                q.get("name", "upload.bin"),
                stream,
                0 if chunked else n,
                overwrite=q.get("overwrite", "1") == "1",
            )
            # 保留手机端给的修改时间，否则下次增量同步永远判定“有变化”，会重复上传
            try:
                mt_keep = int(q.get("mtime") or 0)
                if mt_keep > 0 and result.get("path") and os.path.isfile(result["path"]):
                    os.utime(result["path"], (mt_keep, mt_keep))
            except (ValueError, OSError):
                pass
            self.ctx.transfers.finish(tid)
        except TransferCancelled:
            self.ctx.transfers.finish(tid, "已取消")
            self._cleanup_upload_file(upload_dir, q.get("name", "upload.bin"))
            return self._json(499, {"ok": False, "error": "已取消", "code": "cancelled"})
        except Exception as ex:
            self.ctx.transfers.finish(tid, str(ex))
            raise
        self.ctx.log("success",
                     f"收到文件 [{result['name']}] 来自 {who}（{result['size']} 字节）"
                     f" → {q.get('dir', '') or '根目录'}")
        self._ok(result)

    # ---------- 手机共享目录 ----------
    @staticmethod
    def _safe_dev_dir(dev: Optional[Dict]) -> str:
        dev = dev or {}
        name = str(dev.get("name") or "手机")
        ip = str(dev.get("ip") or "")
        raw = f"{name}_{ip}" if ip else name
        cleaned = re.sub(r"[\\/:*?\"<>|\s]+", "_", raw).strip("_")
        return (cleaned or "手机")[:60]

    def _own_phone_dirs(self, dev: Optional[Dict] = None) -> List[str]:
        """本设备在 phone_shares 下可能存在的目录名（换 IP 会换目录，按名字前缀认领）。"""
        safe = self._safe_dev_dir(dev if dev is not None else self._device())
        prefix = safe.split("_")[0]
        rest: List[str] = []
        try:
            root = self._phone_root()
            for n in os.listdir(root):
                full = os.path.join(root, n)
                if not os.path.isdir(full):
                    continue
                if n == safe:
                    continue           # 当前设备目录由下面固定放在第一位
                if n.startswith(prefix + "_") or n == prefix:
                    rest.append(n)
        except Exception:
            pass
        # 顺序很重要：调用方（/api/info 的 my_share_dir）取第一个。
        # 必须优先返回「设备名_当前IP」，否则换过 IP 的手机可能拿到旧 IP 的目录，
        # 于是电脑端往新目录拖文件、手机端却在同步旧目录——表现出来就是“电脑加了文件手机没反应”。
        names = [safe] + sorted(rest)
        return names

    def _filter_phone_root(self, res: Dict, req_path: str) -> None:
        """列 phone_shares 根时，只留下当前设备自己的目录（别的手机不露出来）。"""
        try:
            phone_root = os.path.abspath(self._phone_root())
            if os.path.normcase(os.path.abspath(req_path or "")) != os.path.normcase(phone_root):
                return
            own = set(self._own_phone_dirs())
            items = res.get("items") or []
            res["items"] = [it for it in items
                            if os.path.basename(it.get("name") or it.get("path") or "") in own]
            res["total"] = len(res["items"])
        except Exception:
            pass

    def _phone_root(self) -> str:
        root = os.path.abspath(os.path.join(DATA_DIR, "phone_shares"))
        try:
            os.makedirs(root, exist_ok=True)
        except Exception:
            pass
        return root

    def _normalize_phone_share_dir(self, dir_in: str, dev: Optional[Dict]) -> str:
        """上传目录若在 phone_shares 内，把第一级设备目录规范化为当前授权设备。"""
        phone_root = self._phone_root()
        try:
            abs_dir = os.path.abspath(dir_in or "")
            if os.path.commonpath([phone_root, abs_dir]) == phone_root:
                rel = os.path.relpath(abs_dir, phone_root)
                parts = [p for p in rel.split(os.sep) if p not in ("", ".")]
                safe_dev = self._safe_dev_dir(dev)
                rest = parts[1:] if parts else []
                if rest:
                    return os.path.join(phone_root, safe_dev, *rest)
                return os.path.join(phone_root, safe_dev)
        except Exception:
            pass
        return dir_in

    def _delete_phone_file(self, rel: str, dev: Optional[Dict]) -> Dict:
        """手机端把文件移走后，把电脑端对应副本删掉，避免下次同步又拉回来。"""
        if not rel:
            raise FsError("缺少文件相对路径", "bad_path")
        phone_root = self._phone_root()
        dev_dir = os.path.abspath(os.path.join(phone_root, self._safe_dev_dir(dev)))
        # 兼容两种 rel 约定：既接受「共享目录/文件」，也接受「设备目录/共享目录/文件」。
        # 手机端 deleteRemote() 传的是后者（带设备目录），早先版本这里拼成 设备目录/设备目录/... 静默删不掉，
        # 表现就是“手机端移走的文件，下次同步又从电脑拉回来”。
        rel = rel.replace("\\", "/").strip("/")
        try:
            own = set(self._own_phone_dirs(dev)) | {self._safe_dev_dir(dev)}
        except Exception:
            own = {self._safe_dev_dir(dev)}
        head, _, tail = rel.partition("/")
        cand = tail if (tail and head in own) else rel
        if not cand:
            raise FsError("缺少文件相对路径", "bad_path")
        target = os.path.abspath(os.path.join(dev_dir, rel))
        if os.path.commonpath([dev_dir, target]) != dev_dir or target == dev_dir:
            raise FsError("非法的共享路径", "forbidden", 403)
        # 带设备目录前缀的那份不存在、去掉前缀的那份存在时，才按去前缀的删
        # （共享目录万一和设备目录重名，也不会误删别的目录）
        if cand != rel and not os.path.exists(target):
            target = os.path.abspath(os.path.join(dev_dir, cand))
            if os.path.commonpath([dev_dir, target]) != dev_dir or target == dev_dir:
                raise FsError("非法的共享路径", "forbidden", 403)
            rel = cand
        if not os.path.exists(target):
            return {"deleted": rel, "existed": False}
        if os.path.isdir(target):
            shutil.rmtree(target, ignore_errors=True)
        else:
            try:
                os.remove(target)
            except OSError as ex:
                raise FsError(f"删除失败：{ex}", "delete_failed")
        return {"deleted": rel, "existed": True}

    def _remove_phone_share(self, rel: str, dev: Optional[Dict]) -> Dict:
        """手机端取消共享：删除 phone_shares/<当前设备>/<rel> 下的电脑端副本。"""
        if not rel:
            raise FsError("缺少要移除的共享项", "bad_path")
        phone_root = self._phone_root()
        dev_dir = os.path.abspath(os.path.join(phone_root, self._safe_dev_dir(dev)))
        target = os.path.abspath(os.path.join(dev_dir, rel))
        if os.path.commonpath([dev_dir, target]) != dev_dir or target == dev_dir:
            raise FsError("非法的共享路径", "forbidden", 403)
        if not os.path.exists(target):
            return {"removed": rel, "existed": False}
        if os.path.isdir(target):
            shutil.rmtree(target, ignore_errors=True)
        else:
            try:
                os.remove(target)
            except OSError:
                pass
        self.ctx.log("info", f"手机取消共享并删除电脑端副本：{self._safe_dev_dir(dev)}/{rel}")
        return {"removed": rel, "existed": True}

    def _cleanup_upload_file(self, directory: str, name: str) -> None:
        try:
            p = os.path.join(directory, os.path.basename(name or ""))
            if os.path.isfile(p):
                os.remove(p)
            tmp = p + ".lanfile-part"
            if os.path.isfile(tmp):
                os.remove(tmp)
        except Exception:
            pass


class LanFileServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    # 手机端切换页面时会直接断开 keep-alive 连接，属于正常行为。
    # 默认的 handle_error 会把这些断连打印成 traceback，把日志刷满，这里静默掉。
    SILENT_ERRORS = (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, TimeoutError)

    def handle_error(self, request, client_address) -> None:
        import sys as _sys
        ex = _sys.exc_info()[1]
        if isinstance(ex, self.SILENT_ERRORS):
            return
        try:
            ctx = getattr(self.RequestHandlerClass, "ctx", None)
            if ctx:
                ctx.log("error", f"连接异常 {client_address}：{ex!r}")
        except Exception:
            pass


class LanFileTlsServer(LanFileServer):
    """在 accept 之后立刻做 TLS 握手；握手超时限制在 15 秒，避免拖住 accept 循环。"""

    def __init__(self, addr, handler, sslctx):
        self.sslctx = sslctx
        super().__init__(addr, handler)

    def get_request(self):
        sock, addr = self.socket.accept()
        try:
            sock.settimeout(15)
            tls_sock = self.sslctx.wrap_socket(sock, server_side=True)
            tls_sock.settimeout(None)
            return tls_sock, addr
        except Exception:
            try:
                sock.close()
            except Exception:
                pass
            raise


def create_tls_server(ctx: ApiContext, host: str, port: int, sslctx) -> LanFileTlsServer:
    handler = type("BoundTlsApiHandler", (ApiHandler,), {"ctx": ctx})
    srv = LanFileTlsServer((host, port), handler, sslctx)
    srv.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    return srv


def create_server(ctx: ApiContext, host: str, port: int) -> LanFileServer:
    handler = type("BoundApiHandler", (ApiHandler,), {"ctx": ctx})
    srv = LanFileServer((host, port), handler)
    srv.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    return srv


def find_apk(cfg: Optional[Config] = None) -> str:
    """定位可下载的 APK：优先配置里指定的路径，其次程序目录里最新的 *.apk。"""
    if cfg is not None:
        p = (getattr(cfg, "apk_path", "") or "").strip()
        if p:
            p = os.path.expanduser(p)
            if os.path.isfile(p):
                return p
    try:
        dirs = [DATA_DIR, os.path.join(DATA_DIR, "apk")]
        # 打包成 exe 时资源在 _internal 里（PyInstaller 的解包目录），不在 exe 旁边，
        # 这里把包内目录也找一遍，否则 exe 版「扫码下载 APK」会 404。
        base = os.path.dirname(os.path.abspath(__file__))
        for d in (base, os.path.dirname(base)):
            if d not in dirs:
                dirs.append(d)
                dirs.append(os.path.join(d, "apk"))
        cands = []
        for d in dirs:
            cands += glob.glob(os.path.join(d, "*.apk"))
        cands = [c for c in cands if os.path.isfile(c)]
        if cands:
            return max(cands, key=os.path.getmtime)
    except Exception:
        pass
    return ""


def lan_ip() -> str:
    """获取本机在局域网中的地址（用于展示）。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"
    finally:
        s.close()


class DiscoveryResponder(threading.Thread):
    """UDP 广播应答：手机端无需输入 IP 即可发现电脑。"""

    PROBE = b"LANFILE_DISCOVER"

    def __init__(self, port: int, get_info: Callable[[], Dict]):
        super().__init__(daemon=True, name="discovery")
        self.port = port
        self.get_info = get_info
        self._stop = threading.Event()
        self.sock: Optional[socket.socket] = None

    def run(self) -> None:
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            except Exception:
                pass
            self.sock.bind(("", self.port))
            self.sock.settimeout(1.0)
        except Exception:
            return
        while not self._stop.is_set():
            try:
                data, addr = self.sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data.strip().startswith(self.PROBE):
                continue
            try:
                info = self.get_info()
                payload = json.dumps({"app": APP_NAME, "version": APP_VERSION, **info},
                                     ensure_ascii=False).encode("utf-8")
                self.sock.sendto(payload, addr)
            except Exception:
                continue
        try:
            self.sock.close()
        except Exception:
            pass

    def stop(self) -> None:
        self._stop.set()
