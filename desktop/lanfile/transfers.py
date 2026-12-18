# -*- coding: utf-8 -*-
"""活跃传输统计：上传/下载的进度、速率、设备标识。

服务端在文件流与上传流里埋点，GUI 用 QTimer 轮询 snapshot() 刷新进度弹窗。
纯线程安全内存表，不持久化；已完成记录保留一小段时间供界面展示后自动清理。
"""
from __future__ import annotations

import threading
import time
import uuid
from typing import Dict, List, Optional


class TransferManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: Dict[str, Dict] = {}
        self._cancel: set = set()

    def start(self, direction: str, device: str, name: str, total: int = 0) -> str:
        """direction: 'up'（手机→电脑，接收）或 'down'（电脑→手机，发送）。"""
        tid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._items[tid] = {
                "id": tid,
                "direction": direction,
                "device": device or "未知设备",
                "name": name or "?",
                "total": max(0, int(total or 0)),
                "sent": 0,
                "speed": 0.0,
                "start": now,
                "last_ts": now,
                "last_sent": 0,
                "done": False,
                "error": "",
                "finished": 0.0,
            }
        return tid

    def update(self, tid: str, delta: int = 0, sent: Optional[int] = None,
              total: Optional[int] = None) -> None:
        with self._lock:
            it = self._items.get(tid)
            if not it or it.get("done"):
                return
            now = time.time()
            if total is not None:
                it["total"] = max(0, int(total))
            if sent is not None:
                it["sent"] = max(it["sent"], int(sent))
            else:
                it["sent"] += max(0, int(delta))
            dt = now - it["last_ts"]
            if dt >= 0.5:
                inst = (it["sent"] - it["last_sent"]) / dt
                it["speed"] = inst if it["speed"] <= 0 else it["speed"] * 0.5 + inst * 0.5
                it["last_ts"] = now
                it["last_sent"] = it["sent"]

    def cancel(self, tid: str) -> bool:
        """请求取消一个进行中的传输；服务端读写循环检测到标志后中断。"""
        with self._lock:
            it = self._items.get(tid)
            if not it or it.get("done"):
                return False
            self._cancel.add(tid)
            return True

    def is_cancelled(self, tid: str) -> bool:
        with self._lock:
            return tid in self._cancel

    def finish(self, tid: str, error: str = "") -> None:
        with self._lock:
            it = self._items.get(tid)
            if not it:
                self._cancel.discard(tid)
                return
            it["done"] = True
            it["error"] = error or ""
            it["speed"] = 0.0
            it["finished"] = time.time()
            self._cancel.discard(tid)

    def snapshot(self) -> List[Dict]:
        self.cleanup()
        with self._lock:
            return [dict(v) for v in self._items.values()]

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for v in self._items.values() if not v.get("done"))

    def cleanup(self, keep_seconds: float = 30.0) -> None:
        now = time.time()
        with self._lock:
            dead = [k for k, v in self._items.items()
                    if v.get("done") and now - v.get("finished", v["start"]) > keep_seconds]
            for k in dead:
                self._items.pop(k, None)
