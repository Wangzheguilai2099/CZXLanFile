#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
成长虾局域网文件管家 电脑端启动入口（CZXLanFile）。

用法：
    python main.py               # 有 PySide6 则打开图形界面，否则控制台模式
    python main.py --headless    # 强制控制台模式（适合 NAS / 计划任务常驻）
    python main.py --port 9000   # 指定端口
    python main.py --readonly    # 只读模式，禁止手机端上传/改名/删除
"""
from __future__ import annotations

import argparse
import os
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from lanfile import APP_NAME, APP_VERSION  # noqa: E402
from lanfile.server import ServerController  # noqa: E402
from lanfile.config import effective_shares  # noqa: E402


def run_console(ctrl: ServerController) -> None:
    port = ctrl.start()
    cfg = ctrl.store.cfg
    print("=" * 56)
    print(f"  {APP_NAME} v{APP_VERSION}  —— 已启动")
    print("=" * 56)
    print(f"  电脑名称 : {cfg.device_name}")
    print(f"  访问地址 : {ctrl.url()}")
    print(f"  共享范围 : {', '.join(effective_shares(cfg)) or '无'}")
    print(f"  写入权限 : {'允许' if cfg.allow_write else '只读'}"
          f" / 删除权限 : {'允许' if cfg.allow_delete else '禁止'}")
    print()
    print(f"  配对码   : {ctrl.pairs.code}   （10 分钟内有效，用一次即作废）")
    print("=" * 56)
    print("  在手机 App 输入上面的配对码即可连接。按 Ctrl+C 退出。")
    print()
    try:
        last_code = ctrl.pairs.code
        while True:
            time.sleep(2)
            now = ctrl.pairs.code
            if now != last_code:
                last_code = now
                print(f"  新配对码 : {now}")
            if ctrl.pairs.remaining() <= 0 and ctrl.pairs.code == now:
                # 到期自动刷新，避免用户干等
                ctrl.pairs.refresh()
    except KeyboardInterrupt:
        pass
        print("\n正在停止服务…")
        ctrl.stop()


def main() -> int:
    ap = argparse.ArgumentParser(description=f"{APP_NAME} 电脑端")
    ap.add_argument("--headless", action="store_true", help="控制台模式，不开图形界面")
    ap.add_argument("--port", type=int, default=None, help="HTTP 端口，默认 8765")
    ap.add_argument("--readonly", action="store_true", help="只读模式")
    args = ap.parse_args()

    ctrl = ServerController()
    if args.readonly:
        ctrl.store.update(allow_write=False, allow_delete=False)

    if not args.headless:
        try:
            from PySide6.QtWidgets import QApplication  # noqa: F401
            has_gui = True
        except Exception:
            has_gui = False
        if has_gui:
            from gui import run_gui
            return run_gui(ctrl, args.port)

    if args.port:
        ctrl.store.update(port=args.port)
    run_console(ctrl)
    return 0


if __name__ == "__main__":
    sys.exit(main())
