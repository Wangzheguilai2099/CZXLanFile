# -*- coding: utf-8 -*-
"""授权体系：6 位配对码 + 长期设备令牌（服务端只存哈希）。"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from typing import Dict, List, Optional

from .config import DEVICES_PATH
from .naming import friendly_name


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class DeviceStore:
    """已授权设备列表，持久化到 devices.json。"""

    def __init__(self, path: str = DEVICES_PATH):
        self.path = path
        self._lock = threading.RLock()
        self._devices: List[Dict] = []
        self._load()
        self.dedupe()

    def _load(self) -> None:
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._devices = data.get("devices", [])
            except Exception:
                self._devices = []

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"devices": self._devices}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def dedupe(self) -> int:
        """启动时合并历史重复设备（旧版无 device_key 升级、同 IP 同名多次配对残留）。

        合并条件（满足其一）：device_key 相同；同 IP 且同名；带 key 记录与同 IP 的旧无 key 记录。
        授权取更宽松（任一永久即永久），禁用/绑定取并集（安全优先），令牌取最近一次配对。
        返回合并掉的记录数。
        """
        with self._lock:
            if len(self._devices) <= 1:
                return 0
            groups: List[List[Dict]] = []
            for dev in self._devices:
                dk = (dev.get("device_key") or "").strip()
                ip = dev.get("ip") or ""
                name = dev.get("name") or ""
                placed = None
                for g in groups:
                    for gdev in g:
                        gk = (gdev.get("device_key") or "").strip()
                        gip = gdev.get("ip") or ""
                        gname = gdev.get("name") or ""
                        if dk and gk and dk == gk:
                            placed = g
                            break
                        if ip and gip and ip == gip and name and gname and name == gname:
                            placed = g
                            break
                        if dk and gip == ip and not gk:
                            placed = g
                            break
                        if gk and gip == ip and not dk:
                            placed = g
                            break
                    if placed is not None:
                        break
                if placed is None:
                    groups.append([dev])
                else:
                    placed.append(dev)
            if len(groups) == len(self._devices):
                return 0
            merged: List[Dict] = []
            for g in groups:
                if len(g) == 1:
                    merged.append(g[0])
                    continue
                newest = max(g, key=lambda d: int(d.get("last_seen") or 0))
                main = dict(newest)
                keys = [(d.get("device_key") or "").strip() for d in g if d.get("device_key")]
                if keys:
                    main["device_key"] = keys[0]
                # 名称优先取最近活跃记录（通常是最近一次配对上报的友好名），
                # 若其为默认名则回退到组内任一非默认名。
                newest_name = newest.get("name")
                if not newest_name or newest_name == "未命名设备":
                    for d in sorted(g, key=lambda x: -int(x.get("last_seen") or 0)):
                        if d.get("name") and d.get("name") != "未命名设备":
                            newest_name = d["name"]
                            break
                if newest_name:
                    main["name"] = newest_name
                main["last_seen"] = max(int(d.get("last_seen") or 0) for d in g)
                main["created"] = min(int(d.get("created") or 0) for d in g) or main.get("created", int(time.time()))
                if any((d.get("mode") or "perm") == "perm" for d in g):
                    main["mode"] = "perm"
                    main["expires"] = 0
                else:
                    main["mode"] = "temp"
                    main["expires"] = max(int(d.get("expires") or 0) for d in g)
                    main["minutes"] = max(int(d.get("minutes") or 30) for d in g)
                main["revoked"] = all(bool(d.get("revoked")) for d in g)
                main["blocked"] = any(bool(d.get("blocked")) for d in g)
                main["pin"] = any(bool(d.get("pin")) for d in g)
                merged.append(main)
            removed = len(self._devices) - len(merged)
            self._devices = merged
            self._save()
            return removed

    def add(self, name: str, ip: str, mode: str = "temp", minutes: int = 30,
            device_key: str = "") -> str:
        """登记/更新设备，返回明文令牌（只返回这一次）。

        - 带 device_key（手机稳定标识，如 Android ID）时，同一台手机重复配对只更新
          原记录（换新令牌、刷新 IP/授权期限），不会在列表里反复出现；
        - 旧版 APK 不带 device_key 时，用「同 IP + 同名」兜底去重；
        - 都匹配不到才新增。
        mode = "perm" 永久授权；mode = "temp" 临时授权，minutes 分钟后自动失效。
        """
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        # 容器/沙箱主机名统一简化为「安卓手机-IP末段」，保证两处显示一致
        name = friendly_name(name, ip)
        m = "perm" if str(mode).lower() in ("perm", "permanent", "forever") else "temp"
        try:
            mins = max(1, int(minutes))
        except Exception:
            mins = 30
        key = (device_key or "").strip()[:64]
        with self._lock:
            existing = None
            # 1) 稳定 device_key 命中（含已撤销记录，重新配对即复活，避免重复新增）
            if key:
                for dev in self._devices:
                    if dev.get("device_key") == key:
                        existing = dev
                        break
            # 2) 同 IP + 同名兜底：旧版 APK 无 device_key，或手机改名后重新配对
            if existing is None:
                for dev in self._devices:
                    if dev.get("ip") == ip and dev.get("name") == (name or "未命名设备"):
                        existing = dev
                        break
            # 3) 带 key 的新客户端升级场景：同 IP 且旧记录没有 key，则迁移绑定
            if existing is None and key:
                for dev in self._devices:
                    if dev.get("ip") == ip and not dev.get("device_key"):
                        existing = dev
                        break
            if existing is not None:
                # 同一台设备重新配对：换新令牌、刷新资料与授权，解除旧的禁用/撤销状态
                existing.update({
                    "token": _hash(token),
                    "name": name or existing.get("name") or "未命名设备",
                    "ip": ip,
                    "last_seen": now,
                    "revoked": False,
                    "blocked": False,
                    "mode": m,
                    "minutes": mins,
                    "expires": 0 if m == "perm" else now + mins * 60,
                })
                if key:
                    existing["device_key"] = key
                self._save()
                return token
            dev = {
                "id": secrets.token_hex(8),
                "name": name or "未命名设备",
                "token": _hash(token),
                "ip": ip,
                "created": now,
                "last_seen": now,
                "revoked": False,
                "mode": m,
                "minutes": mins,
                "expires": 0 if m == "perm" else now + mins * 60,
                "blocked": False,
            }
            if key:
                dev["device_key"] = key
            self._devices.append(dev)
            self._save()
        return token

    @staticmethod
    def expired(dev: Dict, now: Optional[int] = None) -> bool:
        if (dev.get("mode") or "perm") != "temp":
            return False
        exp = int(dev.get("expires") or 0)
        return bool(exp) and int(now or time.time()) >= exp

    def check(self, token: str, ip: str = "", pin_ip: bool = False):
        """校验令牌，返回 (设备, 失败原因)。原因：blocked / expired。成功时原因为空。"""
        if not token:
            return None, "no_token"
        h = _hash(token)
        now = int(time.time())
        with self._lock:
            for dev in self._devices:
                if dev.get("revoked"):
                    continue
                if secrets.compare_digest(dev.get("token", ""), h):
                    if dev.get("blocked"):
                        return None, "blocked"
                    if self.expired(dev, now):
                        return None, "expired"
                    if (pin_ip or dev.get("pin")) and dev.get("ip") and ip and dev["ip"] != ip:
                        return None, "ip"
                    dev["last_seen"] = now
                    # 节流写盘：一分钟内不重复写
                    if now - dev.get("_saved", 0) > 60:
                        dev["_saved"] = now
                        self._save()
                    return dev, ""
        return None, "unknown"

    def verify(self, token: str, ip: str = "", pin_ip: bool = False) -> Optional[Dict]:
        return self.check(token, ip, pin_ip)[0]

    def decorate(self, dev: Dict, now: Optional[int] = None) -> Dict:
        """给单条设备补上界面需要的派生字段（剩余秒数、状态文案）。"""
        now = int(now or time.time())
        out = {k: v for k, v in dev.items() if not k.startswith("_") and k != "token"}
        # 历史记录里可能有沙箱主机名，展示时再洗一遍（幂等）
        out["name"] = friendly_name(out.get("name"), out.get("ip"))
        mode = out.get("mode") or "perm"
        out["mode"] = mode
        out["blocked"] = bool(out.get("blocked"))
        out["pin"] = bool(out.get("pin"))
        # 在线判定：最近 40 秒内有过鉴权请求（含心跳）即视为在线
        out["online"] = bool(now - int(out.get("last_seen") or 0) <= 40)
        exp = int(out.get("expires") or 0)
        out["left"] = 0 if mode == "perm" else max(0, exp - now)
        if out["blocked"]:
            out["state"] = "blocked"
        elif mode == "temp" and out["left"] <= 0:
            out["state"] = "expired"
        else:
            out["state"] = "blocked" if out["blocked"] else ("perm" if mode == "perm" else "temp")
        return out

    def list(self, include_blocked: bool = True) -> List[Dict]:
        now = int(time.time())
        with self._lock:
            items = []
            for d in self._devices:
                if d.get("revoked"):
                    continue
                if not include_blocked and (d.get("blocked") or self.expired(d, now)):
                    continue
                items.append(self.decorate(d, now))
            return items

    def set_mode(self, device_id: str, mode: str, minutes: int = 30) -> bool:
        """改授权方式：permanent 永久 / temp 临时（重新计时）。"""
        now = int(time.time())
        m = "perm" if str(mode).lower() in ("perm", "permanent", "forever") else "temp"
        try:
            mins = max(1, int(minutes))
        except Exception:
            mins = 30
        with self._lock:
            for dev in self._devices:
                if dev.get("id") == device_id and not dev.get("revoked"):
                    dev["mode"] = m
                    dev["minutes"] = mins
                    dev["expires"] = 0 if m == "perm" else now + mins * 60
                    # 重新授权即解禁
                    dev["blocked"] = False
                    self._save()
                    return True
        return False

    def set_name(self, device_id: str, name: str) -> bool:
        """给设备打个自己认得出的备注名（只影响显示，不影响令牌）。"""
        name = (name or "").strip()[:24]
        if not name:
            return False
        with self._lock:
            for dev in self._devices:
                if dev.get("id") == device_id and not dev.get("revoked"):
                    dev["name"] = name
                    self._save()
                    return True
        return False

    def set_pin(self, device_id: str, pinned: bool) -> bool:
        """单台设备绑定 IP：换网/换 IP 后该设备需要重新配对。"""
        with self._lock:
            for dev in self._devices:
                if dev.get("id") == device_id and not dev.get("revoked"):
                    dev["pin"] = bool(pinned)
                    self._save()
                    return True
        return False

    def set_blocked(self, device_id: str, blocked: bool) -> bool:
        """黑名单：禁用后该设备的令牌立即失效，但记录保留，可随时解禁。"""
        with self._lock:
            for dev in self._devices:
                if dev.get("id") == device_id and not dev.get("revoked"):
                    dev["blocked"] = bool(blocked)
                    self._save()
                    return True
        return False

    def revoke(self, device_id: str) -> bool:
        with self._lock:
            for dev in self._devices:
                if dev.get("id") == device_id:
                    dev["revoked"] = True
                    self._save()
                    return True
        return False

    def revoke_all(self) -> int:
        with self._lock:
            n = 0
            for dev in self._devices:
                if not dev.get("revoked"):
                    dev["revoked"] = True
                    n += 1
            self._save()
            return n


class PairSession:
    """当前有效的配对码，带过期与失败锁定。"""

    CODE_TTL = 600          # 配对码有效期（秒）
    MAX_FAIL = 8            # 连续失败次数
    LOCK_SECONDS = 600      # 锁定时长

    def __init__(self):
        self._lock = threading.RLock()
        self.code = self._new_code()
        self.created = time.time()
        self._fails: Dict[str, List] = {}   # ip -> [count, lock_until]

    @staticmethod
    def _new_code() -> str:
        return f"{secrets.randbelow(10 ** 6):06d}"

    @property
    def expires_at(self) -> float:
        return self.created + self.CODE_TTL

    def remaining(self) -> int:
        return max(0, int(self.expires_at - time.time()))

    def refresh(self) -> str:
        with self._lock:
            self.code = self._new_code()
            self.created = time.time()
            return self.code

    def locked(self, ip: str) -> int:
        with self._lock:
            rec = self._fails.get(ip)
            if not rec:
                return 0
            left = int(rec[1] - time.time())
            return max(0, left)

    def try_consume(self, code: str, ip: str) -> bool:
        code = (code or "").strip().replace(" ", "")
        with self._lock:
            rec = self._fails.setdefault(ip, [0, 0])
            if rec[1] > time.time():
                return False
            expired = time.time() > self.expires_at
            ok = (not expired) and secrets.compare_digest(self.code, code)
            if ok:
                self._fails.pop(ip, None)
                # 一次性：用过立即换新码
                self.code = self._new_code()
                self.created = time.time()
                return True
            rec[0] += 1
            if rec[0] >= self.MAX_FAIL:
                rec[0] = 0
                rec[1] = time.time() + self.LOCK_SECONDS
            return False
