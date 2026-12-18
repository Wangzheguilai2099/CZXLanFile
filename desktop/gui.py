# -*- coding: utf-8 -*-
"""PySide6 图形界面：配对码、授权设备、日志、权限开关、托盘常驻。"""
from __future__ import annotations

import os
import re
import sys
import time
import shutil
import threading
from typing import Optional

from PySide6.QtCore import (Qt, QTimer, Signal, QSize, QUrl, QObject, QThread, QMimeData,
                            QEvent, QPoint)
from PySide6.QtGui import (QAction, QColor, QCursor, QDesktopServices, QDrag, QFont, QIcon, QImage,
                           QPainter, QPalette, QPixmap, QTextCursor)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QSizePolicy, QSystemTrayIcon, QVBoxLayout, QWidget,
    QInputDialog, QListView, QStyle, QScrollArea, QSplitter, QTabWidget, QTextBrowser,
    QAbstractItemView, QProgressDialog,
)

from lanfile import APP_NAME, APP_VERSION
from lanfile.config import _windows_drives, effective_shares
from lanfile.naming import friendly_name
from lanfile.api import find_apk
from lanfile.server import ServerController

C_BG = "#eef1f7"
C_CARD = "#ffffff"
C_CARD2 = "#f3f6fb"
C_TXT = "#151923"
C_DIM = "#6d778c"
C_ACCENT = "#2f6bff"
C_OK = "#12a150"
C_WARN = "#c77700"
C_ERR = "#e5484d"

CHECK_PNG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "check.png").replace("\\", "/")
ARROW_PNG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "arrow_down.png").replace("\\", "/")

QSS = f"""
#leftHost {{ background: {C_BG}; }}
#fmPanel {{ background: #ffffff; border-left: 1px solid #e3e8f2; }}
QToolTip {{ background:#ffffff; color:#20293a; border:1px solid #cfd6e3;
    border-radius:6px; padding:5px 8px; font-size:11px; }}
QTabWidget::pane {{ border:1px solid #e3e8f2; border-radius:8px; background:#ffffff; top:-1px; }}
QTabBar::tab {{ background:#eef1f7; color:#5a6478; padding:6px 14px; margin-right:2px;
    border-top-left-radius:8px; border-top-right-radius:8px; font-size:12px; }}
QTabBar::tab:selected {{ background:#ffffff; color:#2f6bff; font-weight:600; }}
QTabBar::tab:hover {{ color:#2f6bff; }}
QWidget {{ background: {C_BG}; color: {C_TXT};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif; }}
QFrame#card {{ background: {C_CARD}; border-radius: 14px; border: 1px solid #e2e8f2; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 14px; font-weight: 700; color: {C_TXT}; }}
QLabel#sub {{ color: {C_DIM}; font-size: 11px; }}
QLabel#h2 {{ font-size: 12px; font-weight: 600; color: {C_DIM}; letter-spacing: 1px; }}
QLabel#code {{ font-family: "Consolas", "DejaVu Sans Mono", monospace; font-size: 23px;
    font-weight: 700; color: {C_ACCENT}; background: {C_CARD2}; border-radius: 10px; }}
QLabel#addr {{ font-family: "Consolas", "DejaVu Sans Mono", monospace; font-size: 13px; color: #24304a; }}
QLabel#pill {{ font-size: 11px; padding: 2px 8px; border-radius: 9px; color: {C_DIM}; background: #e8edf7; }}
QPushButton {{ background: {C_CARD2}; border: 1px solid #dde4f0; border-radius: 7px;
    padding: 5px 9px; font-size: 12px; color: {C_TXT}; }}
QPushButton:hover {{ background: #e9effc; border-color: {C_ACCENT}; }}
QPushButton:pressed {{ background: #dfe7f7; }}
QPushButton#primary {{ background: {C_ACCENT}; border: none; color: #ffffff; font-weight: 600; }}
QPushButton#primary:hover {{ background: #4b82ff; }}
QPushButton#mini {{ padding: 1px 6px; font-size: 10.5px; border-radius: 6px; min-height: 20px; }}
QPushButton#minidanger {{ padding: 1px 6px; font-size: 10.5px; border-radius: 6px; min-height: 20px;
    color: {C_ERR}; border-color: #f2cfd2; }}
QComboBox {{ background: {C_CARD2}; border: 1px solid #dde4f0; border-radius: 6px;
    padding: 1px 5px; font-size: 11px; color: {C_TXT}; min-width: 78px; }}
QComboBox QAbstractItemView {{ background: #ffffff; color: #151923;
    border: 1px solid #dde4f0; border-radius: 6px; padding: 4px; outline: none;
    selection-background-color: #e9effc; selection-color: #151923; }}
QComboBox QAbstractItemView::item {{ background: #ffffff; color: #151923;
    min-height: 24px; padding: 4px 10px; border: none; }}
QComboBox QAbstractItemView::item:hover {{ background: #eef3ff; color: #151923; }}
QComboBox QAbstractItemView::item:selected {{ background: #e9effc; color: #151923; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right;
    width: 22px; border-left: 1px solid #e3e8f2; border-top-right-radius: 6px;
    border-bottom-right-radius: 6px; background: #f4f7fd; }}
QComboBox::drop-down:hover {{ background: #e8efff; }}
QComboBox::down-arrow {{ image: url("{ARROW_PNG}"); width: 10px; height: 10px; }}
QPushButton#danger {{ color: {C_ERR}; border-color: #f2cfd2; }}
QPushButton#danger:hover {{ background: #fff2f3; border-color: {C_ERR}; }}
QPushButton:disabled {{ color: #a8b0c0; background: #f2f4f8; border-color: #e6eaf2; }}
QCheckBox {{ font-size: 12px; padding: 2px 0; spacing: 7px; color: {C_TXT}; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px;
    background: #ffffff; border: 1px solid #cfd8e6; }}
QCheckBox::indicator:checked {{ background: {C_ACCENT}; border: 1px solid {C_ACCENT};
    image: url("{CHECK_PNG}"); }}
QCheckBox::indicator:hover {{ border-color: {C_ACCENT}; }}
QListWidget {{ background: transparent; border: none; font-size: 13px; color: {C_TXT}; }}
QListWidget::item {{ padding: 9px 10px; border-radius: 8px; }}
QListWidget::item:selected {{ background: #e9effc; color: {C_TXT}; }}
QPlainTextEdit {{ background: {C_CARD2}; border: none; border-radius: 10px;
    font-family: "Consolas", "DejaVu Sans Mono", monospace; font-size: 11px; color: #46536b; padding: 8px; }}
QProgressBar {{ background: #e3e9f4; border: none; border-radius: 2px; height: 4px; }}
QProgressBar::chunk {{ background: {C_ACCENT}; border-radius: 2px; }}
QMenu {{ background: #ffffff; border: 1px solid #dde4f0; padding: 6px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; color: {C_TXT}; }}
QMenu::item:selected {{ background: #e9effc; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #cdd6e4; border-radius: 4px; min-height: 22px; }}
QScrollBar::handle:vertical:hover {{ background: {C_ACCENT}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: none; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""


ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "appicon.png")


def make_icon() -> QIcon:
    """优先使用同目录的 appicon.png（成长虾标志），缺失时退回绘制的占位图标。"""
    if os.path.exists(ICON_PATH):
        pm = QPixmap(ICON_PATH)
        if not pm.isNull():
            ic = QIcon()
            for size in (16, 24, 32, 48, 64, 128, 256):
                ic.addPixmap(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            return ic
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(C_ACCENT))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 16, 16)
    p.setPen(QColor("#ffffff"))
    p.setFont(QFont("Segoe UI", 30, QFont.Bold))
    p.drawText(pm.rect(), Qt.AlignCenter, "Z")
    p.end()
    return QIcon(pm)


def qr_pixmap(text: str, size: int = 96, border: int = 2) -> QPixmap:
    """把二维码矩阵直接画到 QImage 上再转 QPixmap。

    这里刻意不走 PNG 编码/解码：不同平台的 Qt 对自编码 PNG 宽容度不同，
    Windows 上曾出现 loadFromData() 静默返回空图（二维码区域一片空白）。
    """
    from lanfile.qr import matrix
    m = matrix(text, border=border)
    n = len(m)
    img = QImage(n, n, QImage.Format_RGB32)
    img.fill(QColor("#ffffff"))
    ink = QColor("#12161f")
    for y in range(n):
        row = m[y]
        for x in range(n):
            if row[x]:
                img.setPixelColor(x, y, ink)
    scale = max(1, int(size) // n)
    return QPixmap.fromImage(img.scaled(n * scale, n * scale, Qt.KeepAspectRatio, Qt.FastTransformation))


class HoverTip(QLabel):
    """自己画的悬浮提示：白底黑字，完全不依赖系统 QToolTip。

    为什么要自己画：Windows 深色主题下 QToolTip 会忽略 QSS 的背景/前景色，
    表现为“黑底灰字”（灰字还是从被悬停控件的 color 继承来的），
    调色板和样式表都压不住，所以二维码这类提示改成自绘气泡。
    """

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setTextFormat(Qt.PlainText)
        self.setStyleSheet(
            "QLabel { background:#ffffff; color:#20293a; border:1px solid #cfd6e3;"
            " border-radius:6px; padding:5px 8px; font-size:11px; }")


class HoverTipBinder(QObject):
    """把 HoverTip 绑到某个控件上：进入显示、离开隐藏。"""

    def __init__(self, widget: QWidget, text: str):
        super().__init__(widget)
        self._w = widget
        self._text = text
        self._tip = None
        widget.installEventFilter(self)

    def _show(self) -> None:
        if not self._text:
            return
        if self._tip is None:
            self._tip = HoverTip(self._text, self._w.window())
        self._tip.adjustSize()
        self._tip.move(QCursor.pos() + QPoint(14, 18))
        self._tip.show()
        self._tip.raise_()

    def _hide(self) -> None:
        if self._tip is not None:
            self._tip.hide()

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Enter:
            self._show()
        elif t in (QEvent.Leave, QEvent.Hide, QEvent.MouseButtonPress, QEvent.Wheel):
            self._hide()
        return False


def hover_tip(widget: QWidget, text: str) -> "HoverTipBinder":
    """给控件加“白底黑字”的自绘提示（替代 setToolTip）。"""
    binder = HoverTipBinder(widget, text)
    widget._hover_tip = binder        # 防止被 GC
    try:
        widget.setToolTip("")         # 关掉系统原生 tooltip，避免两层气泡
    except Exception:
        pass
    return binder


class Dot(QWidget):
    def __init__(self, color: str = C_OK, parent=None):
        super().__init__(parent)
        self.color = color
        self.setFixedSize(10, 10)

    def set_color(self, c: str) -> None:
        self.color = c
        self.update()

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(self.color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(0, 0, 9, 9)


class MainWindow(QWidget):
    log_signal = Signal(str, str)
    code_signal = Signal(str)
    state_signal = Signal(bool)

    def __init__(self, ctrl: ServerController, port: Optional[int] = None):
        super().__init__()
        self.ctrl = ctrl
        self._port_arg = port
        self._allow_close = False
        self.setWindowTitle(f"{APP_NAME}-小工具")
        self.setWindowIcon(make_icon())
        self.setMinimumWidth(432)
        self.setMinimumHeight(600)
        try:
            _scr = QApplication.primaryScreen().availableGeometry()
            _h = int(_scr.height() * 0.92)
            _w = int(_h * 16 / 9)
            if _w > int(_scr.width() * 0.96):
                _w = int(_scr.width() * 0.96)
                _h = int(_w * 9 / 16)
            self.resize(max(980, _w), max(620, _h))
        except Exception:
            self.resize(1280, 720)
        self.setStyleSheet(QSS)
        self._build()

        self.log_signal.connect(self._append_log)
        self.code_signal.connect(self._set_code)
        self.state_signal.connect(self._apply_state)
        self.ctrl.bus.subscribe(lambda kind, msg: self.log_signal.emit(kind, msg))

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)

        self._setup_tray()
        QTimer.singleShot(120, self._auto_start)

    # ---------- 界面 ----------
    def _build(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        left_host = QWidget()
        left_host.setObjectName("leftHost")
        left_host.setFixedWidth(432)
        root = QVBoxLayout(left_host)
        root.setContentsMargins(22, 12, 22, 10)
        root.setSpacing(9)
        outer.addWidget(left_host, 0)

        # 标题栏：第一行 品牌+运行状态，第二行 版本+开发者/邮箱（可点击捐赠）
        head = QVBoxLayout()
        head.setSpacing(5)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_icon().pixmap(QSize(32, 32)))
        logo.setFixedSize(32, 32)
        logo.setScaledContents(True)
        row1.addWidget(logo)

        col = QVBoxLayout()
        col.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(8)
        t = QLabel(APP_NAME)
        t.setObjectName("title")
        t.setWordWrap(False)
        top.addWidget(t)

        self.pill_wrap = QFrame()
        self.pill_wrap.setStyleSheet("background: transparent;")
        pl = QHBoxLayout(self.pill_wrap)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(5)
        self.dot = Dot(C_DIM)
        self.pill = QLabel("未启动")
        self.pill.setObjectName("pill")
        pl.addWidget(self.dot)
        pl.addWidget(self.pill)
        top.addWidget(self.pill_wrap)
        top.addStretch(1)
        col.addLayout(top)
        row1.addLayout(col, 1)
        head.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        s = QLabel(f'小工具 · 版本 {APP_VERSION} · '
                   f'<a href="donate:all" style="color:#2f6bff;text-decoration:none;">捐助</a>')
        s.setOpenExternalLinks(False)
        s.linkActivated.connect(self._donate)
        s.setObjectName("sub")
        row2.addWidget(s)
        row2.addStretch(1)
        who = QHBoxLayout()
        who.setSpacing(12)
        a = QLabel("开发人员：CZX2099Ai")
        a.setObjectName("sub")
        a.setStyleSheet("font-size:10px;")
        b = QLabel("Email：1347167507@qq.com")
        b.setObjectName("sub")
        b.setStyleSheet("font-size:10px;")
        who.addWidget(a)
        who.addWidget(b)
        row2.addLayout(who)
        head.addLayout(row2)

        root.addLayout(head)

        # 地址卡
        card = QFrame()
        card.setObjectName("card")
        v = QVBoxLayout(card)
        v.setContentsMargins(13, 11, 13, 11)
        v.setSpacing(8)
        row = QHBoxLayout()
        lab = QLabel("手机访问地址")
        lab.setObjectName("h2")
        row.addWidget(lab)
        row.addStretch(1)
        self.btn_copy = QPushButton("复制")
        self.btn_copy.setFixedHeight(28)
        self.btn_copy.clicked.connect(self._copy_addr)
        row.addWidget(self.btn_copy)

        self.btn_scan = QPushButton("扫码下载")
        self.btn_scan.setFixedHeight(28)
        self.btn_scan.setToolTip("弹出大二维码：手机扫码下载 App、查看配对码")
        self.btn_scan.clicked.connect(self._show_qr)
        row.addWidget(self.btn_scan)
        v.addLayout(row)
        body = QHBoxLayout()
        body.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(7)
        self.lbl_addr = QLabel("—")
        self.lbl_addr.setObjectName("addr")
        self.lbl_addr.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left.addWidget(self.lbl_addr)
        self.lbl_hint = QLabel("同一 Wi-Fi 下自动发现这台电脑")
        self.lbl_hint.setObjectName("sub")
        self.lbl_hint.setWordWrap(True)
        left.addWidget(self.lbl_hint)
        left.addStretch(1)
        body.addLayout(left, 1)

        qbox = QVBoxLayout()
        qbox.setSpacing(3)
        self.qr_label = QLabel()
        self.qr_label.setFixedSize(80, 80)
        self.qr_label.setAlignment(Qt.AlignCenter)
        self.qr_label.setCursor(Qt.PointingHandCursor)
        hover_tip(self.qr_label, "手机扫码：下载 App、查看配对码")
        self.qr_label.setObjectName("qrMini")
        self.qr_label.setStyleSheet("QLabel#qrMini { background: transparent; font-size: 11px; color: #6d778c; }")
        self.qr_label.mouseReleaseEvent = lambda e: self._show_qr()
        qbox.addWidget(self.qr_label, 0, Qt.AlignHCenter)
        self.qr_cap = QLabel("扫码下载 App")
        self.qr_cap.setObjectName("sub")
        self.qr_cap.setAlignment(Qt.AlignCenter)
        self.qr_cap.setCursor(Qt.PointingHandCursor)
        self.qr_cap.mouseReleaseEvent = lambda e: self._show_qr()
        qbox.addWidget(self.qr_cap)
        body.addLayout(qbox)
        v.addLayout(body)
        card.setFixedHeight(140)
        root.addWidget(card)

        # 配对码卡
        card2 = QFrame()
        card2.setObjectName("card")
        v2 = QVBoxLayout(card2)
        v2.setContentsMargins(13, 11, 13, 11)
        v2.setSpacing(10)
        row2 = QHBoxLayout()
        lab2 = QLabel("配对码")
        lab2.setObjectName("h2")
        row2.addWidget(lab2)
        row2.addStretch(1)
        self.lbl_left = QLabel("—")
        self.lbl_left.setObjectName("sub")
        row2.addWidget(self.lbl_left)
        # 「生成」跟标题同一行，放在时效文字后面；过期后不会自动换码，必须手动点
        self.btn_new = QPushButton("生成")
        self.btn_new.setFixedHeight(24)
        self.btn_new.setMinimumWidth(58)
        self.btn_new.setToolTip("生成一个新的 6 位配对码（10 分钟有效，过期后需再次点击）")
        self.btn_new.clicked.connect(self._refresh_code)
        row2.addWidget(self.btn_new)
        v2.addLayout(row2)

        codes = QHBoxLayout()
        codes.setSpacing(5)
        codes.addStretch(1)
        self.code_labels = []
        for _ in range(6):
            cl = QLabel("0")
            cl.setObjectName("code")
            cl.setAlignment(Qt.AlignCenter)
            cl.setFixedSize(44, 50)
            codes.addWidget(cl)
            self.code_labels.append(cl)
        codes.addStretch(1)
        v2.addLayout(codes)

        self.bar = QProgressBar()
        self.bar.setRange(0, 600)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        v2.addWidget(self.bar)
        root.addWidget(card2)

        # 权限卡
        card3 = QFrame()
        card3.setObjectName("card")
        v3 = QVBoxLayout(card3)
        v3.setContentsMargins(13, 10, 13, 10)
        v3.setSpacing(4)
        lab3 = QLabel("手机端权限")
        lab3.setObjectName("h2")
        v3.addWidget(lab3)
        self.cb_write = QCheckBox("允许上传文件、新建文件夹")
        self.cb_del = QCheckBox("允许重命名、删除文件（手机端会二次确认）")
        self.cb_ro = QCheckBox("只读模式：全部禁止写入")
        for cb in (self.cb_write, self.cb_del, self.cb_ro):
            v3.addWidget(cb)
        self.cb_write.stateChanged.connect(self._on_write_changed)
        self.cb_del.stateChanged.connect(self._on_del_changed)
        self.cb_ro.stateChanged.connect(self._on_ro_changed)
        root.addWidget(card3)

        # 设备卡
        card4 = QFrame()
        card4.setObjectName("card")
        v4 = QVBoxLayout(card4)
        v4.setContentsMargins(13, 10, 13, 10)
        v4.setSpacing(6)
        row4 = QHBoxLayout()
        row4.setSpacing(6)
        lab4 = QLabel("已授权设备")
        lab4.setObjectName("h2")
        row4.addWidget(lab4)
        row4.addStretch(1)

        lab_mode = QLabel("新设备")
        lab_mode.setObjectName("sub")
        row4.addWidget(lab_mode)
        self.cb_pairmode = QComboBox()
        self.cb_pairmode.setFixedHeight(26)
        self.cb_pairmode.addItem("临时 30 分钟", ("temp", 30))
        self.cb_pairmode.addItem("临时 1 小时", ("temp", 60))
        self.cb_pairmode.addItem("临时 8 小时", ("temp", 480))
        self.cb_pairmode.addItem("永久授权", ("perm", 0))
        self.cb_pairmode.setToolTip("手机配对成功后，按这里的默认方式授权；单台设备还能单独改")
        self.cb_pairmode.currentIndexChanged.connect(self._on_pair_mode)
        row4.addWidget(self.cb_pairmode)

        self.btn_revoke_all = QPushButton("全部撤销")
        self.btn_revoke_all.setObjectName("danger")
        self.btn_revoke_all.setFixedHeight(24)
        self.btn_revoke_all.setMinimumWidth(92)
        self.btn_revoke_all.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.btn_revoke_all.clicked.connect(self._revoke_all)
        row4.addWidget(self.btn_revoke_all)
        v4.addLayout(row4)
        self.dev_list = QListWidget()
        self.dev_list.setMinimumHeight(104)
        self.dev_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.dev_list.customContextMenuRequested.connect(self._dev_menu)
        v4.addWidget(self.dev_list, 1)

        # 日志（默认折叠只留标题栏，点击展开明细，把空间留给设备/传输）
        card5 = QFrame()
        card5.setObjectName("card")
        v5 = QVBoxLayout(card5)
        v5.setContentsMargins(13, 8, 13, 8)
        v5.setSpacing(6)
        log_head = QHBoxLayout()
        log_head.setSpacing(6)
        self.btn_log_toggle = QPushButton("访问日志  ▸")
        self.btn_log_toggle.setFlat(True)
        self.btn_log_toggle.setStyleSheet(
            "text-align:left; font-weight:600; font-size:12px; color:#2b3445;"
            "background:transparent; border:none; padding:3px 0;")
        self.btn_log_toggle.clicked.connect(self._toggle_log)
        log_head.addWidget(self.btn_log_toggle, 1)
        self.btn_log_clear = QPushButton("清空")
        self.btn_log_clear.setObjectName("mini")
        self.btn_log_clear.setFixedHeight(22)
        self.btn_log_clear.clicked.connect(lambda: self.log.clear())
        log_head.addWidget(self.btn_log_clear)
        v5.addLayout(log_head)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(70)
        self.log.setVisible(False)
        v5.addWidget(self.log, 1)
        self._log_expanded = False

        # 设备卡 / 日志卡：中间可拖动分隔，日志高度跟着窗口一起放大缩小
        self.vsplit = QSplitter(Qt.Vertical)
        self.vsplit.setChildrenCollapsible(False)
        self.vsplit.setHandleWidth(6)
        self.vsplit.addWidget(card4)
        self.vsplit.addWidget(card5)
        self.vsplit.setStretchFactor(0, 3)
        self.vsplit.setStretchFactor(1, 2)
        self.vsplit.setSizes([300, 200])
        root.addWidget(self.vsplit, 1)

        # 底部按钮
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.btn_share = QPushButton("文件管家")
        self.btn_share.setToolTip("显示/收起右侧文件管家面板：管共享目录、看本机磁盘")
        self.btn_share.clicked.connect(self._toggle_filemgr)
        self.btn_toggle = QPushButton("停止服务")
        self.btn_toggle.clicked.connect(self._toggle)
        self.btn_save = QPushButton("保存应用")
        self.btn_save.setObjectName("primary")
        self.btn_save.setToolTip("把界面上的权限、授权默认值等参数写入配置并立即生效")
        self.btn_save.clicked.connect(self._save_apply)
        self.cb_auto = QCheckBox("开机自启")
        self.cb_auto.stateChanged.connect(self._on_auto_start)
        if os.name != "nt":
            self.cb_auto.setVisible(False)
        # 全局复制进度：不管在文件管家哪个区域拖放，主窗底部都能看到进度
        self.g_tip = QLabel("")
        self.g_tip.setObjectName("sub")
        self.g_tip.setMinimumWidth(120)
        self.g_bar = QProgressBar()
        self.g_bar.setFixedHeight(6)
        self.g_bar.setTextVisible(False)
        self.g_bar.setFixedWidth(180)
        self.g_bar.setRange(0, 100)
        self.btn_g_cancel = QPushButton("取消")
        self.btn_g_cancel.setObjectName("minidanger")
        self.btn_g_cancel.setFixedHeight(24)
        self.btn_g_cancel.clicked.connect(lambda: getattr(self.fm_panel, "_cancel_copy", lambda: None)())
        for w in (self.g_tip, self.g_bar, self.btn_g_cancel):
            w.setVisible(False)
            foot.addWidget(w)
        foot.addWidget(self.btn_share)
        foot.addWidget(self.btn_toggle)
        foot.addWidget(self.btn_save)
        foot.addStretch(1)
        self.btn_about = QPushButton("关于")
        self.btn_about.setFixedHeight(28)
        self.btn_about.setToolTip("查看电脑端与手机端支持的系统、网络与硬件说明")
        self.btn_about.clicked.connect(self._show_about)
        foot.addWidget(self.btn_about)
        foot.addWidget(self.cb_auto)
        root.addLayout(foot)

        self.fm_panel = FileManagerDialog(self.ctrl)
        self.fm_panel.setObjectName("fmPanel")
        outer.addWidget(self.fm_panel, 1)
        self.btn_share.setText("收起文件管家")

        self._g_timer = QTimer(self)
        self._g_timer.setInterval(200)
        self._g_timer.timeout.connect(self._poll_copy_global)
        self._g_timer.start()

        self._load_settings()
        self._sync_pair_mode()
        self._refresh_qr()
        self._refresh_devices(force=True)

    def _setup_tray(self) -> None:
        self.tray: Optional[QSystemTrayIcon] = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip(f"{APP_NAME} 正在运行")
        menu = QMenu()
        act_show = QAction("显示窗口", self)
        act_show.triggered.connect(self._show_win)
        act_copy = QAction("复制访问地址", self)
        act_copy.triggered.connect(self._copy_addr)
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self._quit)
        menu.addAction(act_show)
        menu.addAction(act_copy)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self._show_win() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def _load_settings(self) -> None:
        cfg = self.ctrl.store.cfg
        for cb, val in ((self.cb_write, cfg.allow_write), (self.cb_del, cfg.allow_delete)):
            cb.blockSignals(True)
            cb.setChecked(bool(val))
            cb.blockSignals(False)
        self.cb_ro.blockSignals(True)
        self.cb_ro.setChecked(not cfg.allow_write)
        self.cb_ro.blockSignals(False)
        self.cb_auto.blockSignals(True)
        self.cb_auto.setChecked(_auto_start_enabled())
        self.cb_auto.blockSignals(False)
        self._apply_state(False)

    # ---------- 启停 ----------
    def _auto_start(self) -> None:
        try:
            self.ctrl.start(self._port_arg)
        except Exception as ex:
            QMessageBox.critical(self, "启动失败", f"服务无法启动：{ex}")
            return
        self.state_signal.emit(True)
        self._refresh_devices()
        self._set_code(self.ctrl.pairs.code)
        self.timer.start()

    def _toggle(self) -> None:
        if self.ctrl.running:
            self.ctrl.stop()
            self.timer.stop()
            self.state_signal.emit(False)
            self.btn_toggle.setText("启动服务")
        else:
            try:
                self.ctrl.start()
            except Exception as ex:
                QMessageBox.critical(self, "启动失败", str(ex))
                return
            self.state_signal.emit(True)
            self.timer.start()
            self.btn_toggle.setText("停止服务")
            self._refresh_qr()

    def _apply_state(self, running: bool) -> None:
        if running:
            self.dot.set_color(C_OK)
            self.pill.setText("运行中")
            self.pill.setStyleSheet(f"background:#e6f7ee;color:{C_OK};border-radius:10px;padding:4px 10px;")
            self.lbl_addr.setText(self._visit_url())
            ip = self.ctrl.ip or ""
            if ip.startswith("169.254.") or ip.startswith("127."):
                self.lbl_hint.setText("未检测到有效的局域网地址，请确认电脑已连上 Wi-Fi 或网线")
                self.lbl_hint.setStyleSheet(f"color:{C_WARN}; font-size:12px;")
            else:
                self.lbl_hint.setText("手机与电脑连同一个 Wi-Fi，App 会自动发现这台电脑")
                self.lbl_hint.setStyleSheet(f"color:{C_DIM}; font-size:12px;")
            self.btn_toggle.setText("停止服务")
        else:
            self.dot.set_color("#5b6474")
            self.pill.setText("已停止")
            self.pill.setStyleSheet(f"background:#eef1f7;color:{C_DIM};border-radius:10px;padding:4px 10px;")
            self.lbl_addr.setText("—")
            self.btn_toggle.setText("启动服务")

    def _tick(self) -> None:
        if not self.ctrl.running:
            return
        left = self.ctrl.pairs.remaining()
        self.bar.setValue(max(0, left))
        if left <= 0:
            # 过期不自动换码：必须手动点「生成」，避免手机正输一半码就变
            self.lbl_left.setText("已失效 · 点「生成」")
            self.lbl_left.setStyleSheet(f"color:{C_ERR};")
        else:
            self.lbl_left.setText(f"{left // 60}:{left % 60:02d} 后失效")
            self.lbl_left.setStyleSheet("")
        self._refresh_devices()
        self._phone_tick = getattr(self, "_phone_tick", 0) + 1
        if self._phone_tick % 5 == 0:
            fm = getattr(self, "fm_panel", None)
            if fm is not None:
                try:
                    fm.auto_refresh_phone()
                except Exception:
                    pass

    def _refresh_code(self) -> None:
        try:
            self.lbl_left.setStyleSheet("")
        except Exception:
            pass
        self.code_signals_emit()

    def code_signals_emit(self) -> None:
        code = self.ctrl.refresh_code()
        self.code_signal.emit(code)
        self.bar.setValue(600)

    def _set_code(self, code: str) -> None:
        for lab, ch in zip(self.code_labels, code):
            lab.setText(ch)

    # ---------- 权限 ----------
    def _on_write_changed(self, state: int) -> None:
        v = bool(state)
        self.ctrl.store.update(allow_write=v)
        self.ctrl.ctx.refresh_fs()
        if not v:
            self.cb_ro.blockSignals(True)
            self.cb_ro.setChecked(True)
            self.cb_ro.blockSignals(False)
        self.ctrl.bus.emit("info", "上传权限已" + ("开启" if v else "关闭"))

    def _on_del_changed(self, state: int) -> None:
        self.ctrl.store.update(allow_delete=bool(state))
        self.ctrl.ctx.refresh_fs()
        self.ctrl.bus.emit("info", "删除/重命名权限已" + ("开启" if state else "关闭"))

    def _on_ro_changed(self, state: int) -> None:
        ro = bool(state)
        self.ctrl.store.update(allow_write=not ro, allow_delete=not ro)
        self.ctrl.ctx.refresh_fs()
        for cb in (self.cb_write, self.cb_del):
            cb.blockSignals(True)
            cb.setChecked(not ro)
            cb.blockSignals(False)
        self.ctrl.bus.emit("warn" if ro else "info",
                           "已切换为只读模式" if ro else "已开启完整读写权限")

    # ---------- 设备 ----------
    def _poll_copy_global(self) -> None:
        """读文件管家的复制状态，在主窗底部显示进度（面板里的行可能被窗口挤掉）。"""
        fm = getattr(self, "fm_panel", None)
        st = getattr(fm, "_copy_state", None) if fm else None
        if not st:
            if self.g_bar.isVisible():
                self.g_bar.setValue(100)
                self.g_tip.setText("复制完成")
                QTimer.singleShot(1200, lambda: [self.g_tip.setVisible(False),
                                                 self.g_bar.setVisible(False),
                                                 self.btn_g_cancel.setVisible(False)])
            return
        if getattr(fm, "_copy_lock", None) is None:
            return
        with fm._copy_lock:
            snap = dict(st)
        total = int(snap.get("total") or 0)
        done = int(snap.get("done") or 0)
        if total > 0:
            self.g_bar.setRange(0, total)
            self.g_bar.setValue(min(done, total))
        else:
            self.g_bar.setRange(0, 0)
        self.g_tip.setText(f"{snap.get('title', '复制')} {done}/{total} {snap.get('name', '')}"[:52])
        self.g_tip.setVisible(True)
        self.g_bar.setVisible(True)
        self.btn_g_cancel.setVisible(True)
        self.btn_g_cancel.setEnabled(True)

    def _refresh_devices(self, force: bool = False) -> None:
        devs = self.ctrl.devices.list()
        sig = tuple((d.get("id"), d.get("state"), int(d.get("left") or 0) // 60,
                     d.get("name"), bool(d.get("pin")), bool(d.get("online"))) for d in devs)
        if not force and sig == getattr(self, "_dev_sig", None):
            return
        self._dev_sig = sig
        self.dev_list.clear()
        if not devs:
            item = QListWidgetItem("暂无授权设备，在手机上输入配对码即可")
            item.setForeground(QColor(C_DIM))
            item.setFlags(Qt.NoItemFlags)
            self.dev_list.addItem(item)
            return
        for i, d in enumerate(devs, 1):
            item = QListWidgetItem()
            item.setData(Qt.UserRole, d.get("id"))
            item.setSizeHint(QSize(0, 84))
            self.dev_list.addItem(item)
            wd = self._dev_row(d, i)
            self.dev_list.setItemWidget(item, wd)

    @staticmethod
    def _scope_text(d: dict) -> str:
        if d.get("blocked"):
            return "已禁用"
        if (d.get("mode") or "perm") == "perm":
            return "永久授权"
        left = int(d.get("left") or 0)
        if left <= 0:
            return "临时·已过期"
        if left >= 3600:
            return f"临时·剩{left // 3600}h{left % 3600 // 60}m"
        return f"临时·剩{max(1, left // 60)}分"

    def _dev_row(self, d: dict, idx: int) -> QWidget:
        """一台设备占两行：上行是身份信息，下行是全部操作。"""
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        outer = QVBoxLayout(w)
        outer.setContentsMargins(4, 2, 2, 2)
        outer.setSpacing(3)

        # ---- 第一行：序号 + 状态灯 + 名称 + IP + 授权状态 ----
        r1 = QHBoxLayout()
        r1.setSpacing(7)
        no = QLabel(str(idx))
        no.setFixedSize(17, 17)
        no.setAlignment(Qt.AlignCenter)
        no.setStyleSheet(f"background:{C_ACCENT}; color:#ffffff; border-radius:8px;"
                         "font-size:10px; font-weight:600;")
        r1.addWidget(no)

        if d.get("blocked"):
            on_text, on_color = "已禁用", C_ERR
        elif d.get("online"):
            on_text, on_color = "在线", C_OK
        else:
            on_text, on_color = "离线", C_DIM
        on_lab = QLabel(on_text)
        on_lab.setStyleSheet(f"font-size:10px; font-weight:600; color:{on_color}; background:transparent;")
        r1.addWidget(on_lab)

        name = QLabel(str(d.get("name") or "设备")[:12])
        name.setStyleSheet("font-size:12px; font-weight:600; background:transparent;")
        name.setMaximumWidth(120)
        r1.addWidget(name)

        addr = QLabel(str(d.get("ip") or "")
                      + ("  🔒" if d.get("pin") else ""))
        addr.setStyleSheet(f"font-size:11px; color:{C_DIM}; background:transparent;")
        r1.addWidget(addr)
        r1.addStretch(1)

        scope = QLabel(self._scope_text(d))
        scope.setStyleSheet(f"font-size:10.5px; color:{C_DIM}; background:transparent;")
        r1.addWidget(scope)
        outer.addLayout(r1)

        # ---- 第二行：时效下拉 + 改名 + 绑IP + 禁用 + 撤销 ----
        r2 = QHBoxLayout()
        r2.setSpacing(4)
        r2.addSpacing(17 + 5)

        cb = QComboBox()
        cb.setFixedHeight(22)
        for label, data in (("临时30分", ("temp", 30)), ("临时1小时", ("temp", 60)),
                            ("临时8小时", ("temp", 480)), ("永久", ("perm", 0))):
            cb.addItem(label, data)
        want = ("perm", 0) if (d.get("mode") or "perm") == "perm" else ("temp", int(d.get("minutes") or 30))
        for i in range(cb.count()):
            if cb.itemData(i) == want:
                cb.setCurrentIndex(i)
                break
        cb.currentIndexChanged.connect(
            lambda i, did=d.get("id"), box=cb: self._on_dev_mode(did, box.itemData(i)))
        r2.addWidget(cb)

        b_rename = QPushButton("改名")
        b_rename.setObjectName("mini")
        b_rename.setFixedSize(40, 22)
        b_rename.clicked.connect(lambda checked=False, i=d.get("id"): self._rename_device(i))
        r2.addWidget(b_rename)

        b_pin = QPushButton("解绑" if d.get("pin") else "绑IP")
        b_pin.setObjectName("mini")
        b_pin.setFixedSize(44, 22)
        b_pin.setToolTip("绑定后这台手机换 IP 就需要重新配对")
        b_pin.clicked.connect(lambda checked=False, i=d.get("id"), p=bool(d.get("pin")):
                              self._pin_device(i, not p))
        r2.addWidget(b_pin)

        b_blk = QPushButton("解禁" if d.get("blocked") else "禁用")
        b_blk.setObjectName("mini")
        b_blk.setFixedSize(42, 22)
        b_blk.setToolTip("禁用后令牌立即失效，记录保留可随时解禁")
        b_blk.clicked.connect(lambda checked=False, i=d.get("id"), s=bool(d.get("blocked")):
                              self._toggle_block(i, not s))
        r2.addWidget(b_blk)

        b_rev = QPushButton("撤销")
        b_rev.setObjectName("minidanger")
        b_rev.setFixedSize(38, 22)
        b_rev.clicked.connect(lambda checked=False, i=d.get("id"): self._revoke(i))
        r2.addWidget(b_rev)

        r2.addStretch(1)
        outer.addLayout(r2)
        return w

    def _toggle_block(self, device_id: str, blocked: bool) -> None:
        if self.ctrl.devices.set_blocked(device_id, blocked):
            self.ctrl.bus.emit("warn" if blocked else "info",
                               "已加入黑名单，该设备的令牌立即失效" if blocked
                               else "已解除黑名单，该设备可继续访问")
        self._later_refresh()

    def _on_dev_mode(self, device_id: str, data) -> None:
        if not data:
            return
        self._set_device_mode(device_id, data[0], data[1])

    def _rename_device(self, device_id: str) -> None:
        dev = next((x for x in self.ctrl.devices.list() if x.get("id") == device_id), None)
        if not dev:
            return
        text, ok = QInputDialog.getText(self, "修改设备名", "给这台设备起个好认的名字：",
                                        text=str(dev.get("name") or ""))
        if ok and text.strip():
            if self.ctrl.devices.set_name(device_id, text.strip()):
                self.ctrl.bus.emit("success", f"设备已改名为「{text.strip()}」")
            self._later_refresh()

    def _pin_device(self, device_id: str, pinned: bool) -> None:
        if self.ctrl.devices.set_pin(device_id, pinned):
            self.ctrl.bus.emit("info", "已绑定当前 IP，换网络需重新配对" if pinned
                               else "已解除 IP 绑定，换网络不用重新配对")
        self._later_refresh()

    def _later_refresh(self) -> None:
        # 按钮在列表项里，原地重建会销毁自己，延迟到事件循环之后再刷新
        QTimer.singleShot(0, lambda: self._refresh_devices(force=True))

    def _on_pair_mode(self, idx: int) -> None:
        data = self.cb_pairmode.itemData(idx)
        if not data:
            return
        mode, minutes = data
        self.ctrl.store.update(pair_mode=mode, pair_minutes=minutes or 30)
        txt = "永久授权" if mode == "perm" else f"临时授权 {minutes} 分钟"
        self.ctrl.bus.emit("info", f"新设备默认授权方式：{txt}")

    def _sync_pair_mode(self) -> None:
        cfg = self.ctrl.store.cfg
        mode = (cfg.pair_mode or "perm").lower()
        minutes = int(cfg.pair_minutes or 30)
        # 永久授权不带分钟数，只按 mode 匹配；否则 ("perm",30) 匹配不到 ("perm",0) 会退回第一项
        want = (mode, 0 if mode == "perm" else minutes)
        for i in range(self.cb_pairmode.count()):
            if self.cb_pairmode.itemData(i) == want:
                self.cb_pairmode.blockSignals(True)
                self.cb_pairmode.setCurrentIndex(i)
                self.cb_pairmode.blockSignals(False)
                return
        self.cb_pairmode.blockSignals(True)
        self.cb_pairmode.setCurrentIndex(0)
        self.cb_pairmode.blockSignals(False)

    def _set_device_mode(self, device_id: str, mode: str, minutes: int) -> None:
        if self.ctrl.devices.set_mode(device_id, mode, minutes):
            txt = "永久授权" if mode == "perm" else f"临时授权 {minutes} 分钟"
            self.ctrl.bus.emit("success", f"已把该设备改为{txt}")
        self._later_refresh()

    def _dev_menu(self, pos) -> None:
        item = self.dev_list.itemAt(pos)
        if not item or not item.data(Qt.UserRole):
            return
        did = item.data(Qt.UserRole)
        dev = next((x for x in self.ctrl.devices.list() if x.get("id") == did), None)
        menu = QMenu(self)
        for label, mode, mins in (("改为永久授权", "perm", 0),
                                  ("改为临时授权 30 分钟", "temp", 30),
                                  ("改为临时授权 1 小时", "temp", 60)):
            act = QAction(label, self)
            act.triggered.connect(lambda checked=False, m=mode, mm=mins:
                                  self._set_device_mode(did, m, mm))
            menu.addAction(act)
        menu.addSeparator()
        if dev:
            blk = QAction("解除黑名单" if dev.get("blocked") else "加入黑名单（禁用）", self)
            blk.triggered.connect(lambda checked=False, b=bool(dev.get("blocked")):
                                  self._toggle_block(did, not b))
            menu.addAction(blk)
        act2 = QAction("撤销该设备授权", self)
        act2.triggered.connect(lambda checked=False: self._revoke(did))
        menu.addAction(act2)
        menu.exec(self.dev_list.mapToGlobal(pos))

    def _revoke(self, device_id: str) -> None:
        if QMessageBox.question(self, "撤销授权", "撤销后该手机需要重新配对，确定吗？") == QMessageBox.Yes:
            self.ctrl.revoke(device_id)
            self._refresh_devices()

    def _revoke_all(self) -> None:
        if QMessageBox.question(self, "撤销全部", "将断开所有已授权手机，确定吗？") == QMessageBox.Yes:
            self.ctrl.revoke_all()
            self._refresh_devices()
            self._set_code(self.ctrl.pairs.code)

    # ---------- 其他 ----------
    def _toggle_log(self) -> None:
        self._log_expanded = not getattr(self, "_log_expanded", False)
        self.log.setVisible(self._log_expanded)
        self.btn_log_toggle.setText("访问日志  ▾" if self._log_expanded else "访问日志  ▸")
        try:
            sizes = self.vsplit.sizes()
            if self._log_expanded and len(sizes) == 2 and sizes[1] < 150:
                total = max(sum(sizes), 480)
                self.vsplit.setSizes([max(240, total - 200), 200])
            elif not self._log_expanded:
                self.vsplit.setSizes([max(240, sum(sizes) - 60), 60])
        except Exception:
            pass

    def _append_log(self, kind: str, text: str) -> None:
        color = {"error": C_ERR, "warn": C_WARN, "success": C_OK}.get(kind, "#5a6478")
        self.log.appendHtml(f'<span style="color:{color}">{text}</span>')
        self.log.moveCursor(QTextCursor.End)

    def _refresh_qr(self) -> None:
        """地址卡右侧的小二维码：手机扫码进入 /q 页（下载 App + 看配对码）。"""
        base = self.ctrl.url() if self.ctrl.running else f"http://{self.ctrl.ip}:{self.ctrl.port}"
        url = base + "/q"
        try:
            pm = qr_pixmap(url, 80, border=2)
            if pm.isNull() or pm.width() < 30:
                raise RuntimeError("二维码位图为空（Qt 未生成像素）")
            self.qr_label.setPixmap(pm)
            self.qr_label.setText("")
            self.qr_cap.setText("扫码下载 App")
            self.ctrl.bus.emit("info", f"二维码已生成，指向 {url}")
        except Exception as e:
            self.qr_label.setPixmap(QPixmap())
            self.qr_label.setText("二维码\n不可用\n点上方按钮")
            self.qr_cap.setText("扫码失败，请点「扫码下载 APP」")
            # 真实原因写进访问日志，用户可以直接把日志发过来
            self.ctrl.bus.emit("warn", f"二维码生成失败：{type(e).__name__}: {e}")

    def _show_transfers(self) -> None:
        dlg = getattr(self, "_transfer_dlg", None)
        if dlg is None:
            dlg = TransferDialog(self.ctrl, self)
            self._transfer_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _show_about(self) -> None:
        """关于页：内容较长，用可滚动文本框，窗口缩小也看不丢文字。"""
        dlg = QDialog(self)
        dlg.setWindowTitle("关于 成长虾局域网文件管家")
        dlg.resize(620, 520)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(14, 12, 14, 10)
        br = QTextBrowser()
        br.setOpenExternalLinks(True)
        br.setHtml(self._about_html())
        lay.addWidget(br, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        ok = QPushButton("好")
        ok.setObjectName("primary")
        ok.clicked.connect(dlg.accept)
        row.addWidget(ok)
        lay.addLayout(row)
        dlg.exec()

    def _about_html(self) -> str:
        return (
            f"<h3>成长虾局域网文件管家 v{APP_VERSION}</h3>"
            "开发人员：CZX2099Ai　Email：1347167507@qq.com<br><br>"
            "<b>电脑端运行环境</b><br>"
            "· 系统：Windows 10 / Windows 11（64 位），推荐 1909 及以上<br>"
            "· 免安装版：解压后直接运行 start.bat（或打包的 exe），无需安装 Python<br>"
            "· 源码运行：Python 3.10+（实测 3.12），依赖 PySide6<br>"
            "· 网络：与手机连同一 Wi-Fi/局域网；HTTP 端口 8765、UDP 发现端口 8766，"
            "首次运行请在防火墙弹窗中允许专用网络访问<br>"
            "· 硬件：普通 PC/笔记本即可，速度取决于路由器与 Wi-Fi 信号，全程局域网直连、不经互联网<br><br>"
            "<b>v1.0.6 变化</b><br>"
            "· 赞赏码改为内嵌（不再有 assets/donate_*.png），带 SHA-256 校验，被替换或改动就直接停用说明<br>"
            "· 新配对手机默认「永久授权」，不再默认几小时后断开<br>"
            "· 电脑共享至少保留一个「电脑共享」文件夹：列表空或目录被删时自动重建<br>"
            "· 新增「版本存证.bat」：给发布包算 SHA-256 指纹并生成存证单，便于将来举证<br>"
            "<b>v1.0.5 变化</b><br>"
            "· 同步判定改为快指纹（文件头 64KB + 尾 64KB + 大小）前置筛选，大文件不再每次都算全量 SHA-256<br>"
            "· 手机端删除/移走共享文件会同步清理电脑端副本，以最后操作的设备为准<br>"
            "· 同步进度框可取消；手机共享区支持多选批量移动；本地下载支持回收站找回<br>"
            "· 电脑共享区支持多选后整批拖到手机共享区；主窗底部新增全局复制进度条<br>"
            "· 手机端「电脑文件」只显示自己的手机共享目录；配对列表显示「电脑名 (IP)」<br>"
            "· 授权时效：临时授权到期只影响本机连接，不再清空已授权电脑列表<br>"
            "· 首次运行只共享程序目录下的「电脑共享」文件夹，不再默认把整块磁盘/全部分区交给手机；别的目录到「共享设置」里勾<br>"
            "· v1.0.4 已完成：拖放卡死根治、电脑/手机共享区窗口内浏览、配对码生成、界面布局自适应<br><br>"
            "<b>隐私与许可</b><br>"
            "· 无第三方 SDK、无广告、无统计埋点；设备名/IP/文件列表只在本机与已配对手机之间传输，不上传任何服务器<br>"
            "· 加密传输：电脑端起独立 HTTPS 端口（自签证书 TLS1.2+），首次配对时把证书 SHA-256 指纹交给手机，之后手机只认这一张证书；<br>"
            "· 证书每台电脑首次启动时本地生成（有 openssl 就用它，没有就用内置纯 Python 生成器），私钥只在本机 certs/ 下，程序包里不带任何共用私钥，指纹逐机不同；<br>"
            "{tls_line}"
            "· 明文端口仍保留（扫码下载 APK、旧版手机端兼容用），新版手机端连接后全部走加密通道；可在 config.json 里设 \"tls_only\": true 关闭明文 API<br>"
            "· 指纹固定防的是「同网段抓包 / 冒充电脑」，不防「手机本身被安装恶意证书」，请勿在公共 Wi-Fi 下传敏感文件<br>"
            "· 电脑端基于 PySide6 / Qt（LGPLv3）：以动态链接方式使用，可用同版本官方 Qt 二进制替换；许可文本见 https://www.gnu.org/licenses/lgpl-3.0.html<br>"
            "· 本软件免费提供、按「现状」提供，不对数据丢失或误操作导致的损坏作出承诺<br><br>"
            
            "<b>手机端运行环境</b><br>"
            "· 系统：Android 7.0（API 24）及以上，推荐 Android 10 及以上<br>"
            "· 需与电脑同一 Wi-Fi；Android 10+ 下载写入公共 Download 目录，旧系统写入应用专属目录<br>"
            "· 前台服务用于传输保活，通知权限用于下载/传输进度提示<br><br>"
            "<b>使用说明</b><br>"
            "电脑端是 HTTP 服务端、手机是客户端，电脑不能主动推送文件到手机；"
            "拖入「手机共享」区是复制到电脑上该手机的共享目录，手机 App 刷新后即可下载。"
            "<br><br>" + self._tls_section() + "感谢阅读。")

    def _tls_line(self) -> str:
        """加密状态一行：端口 + 指纹，方便和手机端核对。"""
        try:
            port = getattr(self.ctrl, "tls_port", 0)
            fp = getattr(self.ctrl, "tls_fp", "")
            ip = getattr(self.ctrl, "ip", "") or "本机IP"
        except Exception:
            port, fp, ip = 0, "", "本机IP"
        if not port:
            return "· 当前加密端口未启动（见访问日志里的告警）<br>"
        return f"· 当前已启用：https://{ip}:{port}，证书指纹 {fp}<br>"

    def _tls_section(self) -> str:
        return "<b>加密传输</b><br>" + self._tls_line() + "<br>"

    def _donate(self, url: str = "") -> None:
        DonateDialog("wechat", self).exec()

    def _show_qr(self) -> None:
        QrDialog(self.ctrl, self).exec()

    def _visit_url(self) -> str:
        """给手机浏览器打开的地址：走 /q 友好页。

        根路径 http://ip:port 需要配对令牌，手机浏览器直接打开是 401；
        /q 是免鉴权的 HTML 页（下载 App + 显示配对码），扫码和复制都该用它。
        """
        base = (self.ctrl.url() or "").rstrip("/")
        return base + "/q" if base else ""

    def _copy_addr(self) -> None:
        if self.ctrl.running:
            QApplication.clipboard().setText(self._visit_url())
            self.btn_copy.setText("已复制")
            QTimer.singleShot(1200, lambda: self.btn_copy.setText("复制"))

    # ---------- 文件管家（主窗右侧内嵌面板） ----------
    def _toggle_filemgr(self) -> None:
        panel = getattr(self, "fm_panel", None)
        if panel is None:
            return
        vis = not panel.isVisible()
        panel.setVisible(vis)
        self.btn_share.setText("收起文件管家" if vis else "文件管家")
        # 收起时窗口收回到左栏宽度，展开时恢复到左栏+文件管家
        try:
            if vis:
                w = getattr(self, "_expanded_w", 0) or max(self.width(), 980)
                self.resize(w, self.height())
            else:
                self._expanded_w = self.width()
                self.resize(434, self.height())
        except Exception:
            pass

    def _save_apply(self) -> None:
        ro = self.cb_ro.isChecked()
        self.ctrl.store.update(
            allow_write=self.cb_write.isChecked() and not ro,
            allow_delete=self.cb_del.isChecked() and not ro,
        )
        self.ctrl.ctx.refresh_fs()
        cfg = self.ctrl.store.cfg
        txt = "永久授权" if cfg.pair_mode == "perm" else f"临时 {cfg.pair_minutes} 分钟"
        self.ctrl.bus.emit("success",
                           f"参数已保存并应用：写={'开' if cfg.allow_write else '关'} / "
                           f"删={'开' if cfg.allow_delete else '关'} / 新设备默认 {txt}")
        self.btn_save.setText("已保存 ✓")
        QTimer.singleShot(1600, lambda: self.btn_save.setText("保存应用"))

    def _on_auto_start(self, state: int) -> None:
        _set_auto_start(bool(state))
        self.ctrl.bus.emit("info", "开机自启已" + ("开启" if state else "关闭"))

    def _show_win(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e) -> None:  # noqa: N802
        if self._allow_close or not self.tray:
            self.ctrl.stop()
            e.accept()
            return
        e.ignore()
        self.hide()
        self.tray.showMessage(f"{APP_NAME} 仍在运行", "服务保持开启，点击托盘图标可恢复窗口",
                              QSystemTrayIcon.Information, 2500)

    def _quit(self) -> None:
        self._allow_close = True
        self.ctrl.stop()
        QApplication.quit()


def _reg_path() -> str:
    return r"Software\Microsoft\Windows\CurrentVersion\Run"


def _auto_start_enabled() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _reg_path()) as k:
            winreg.QueryValueEx(k, APP_NAME)
        return True
    except Exception:
        return False


def _set_auto_start(enable: bool) -> None:
    if os.name != "nt":
        return
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _reg_path(), 0, winreg.KEY_ALL_ACCESS)
        if enable:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}" --headless'
            else:
                cmd = f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}" --headless'
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except Exception:
        pass


class DropListWidget(QListWidget):
    """支持把电脑文件/文件夹直接拖入的列表，拖放后发出 pathsDropped。"""

    pathsDropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        # 既能接住外部拖入，也能把本列表里的条目拖到另一个区（电脑共享 → 手机共享）
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.CopyAction)
        # 允许 Ctrl / Shift 多选，选中多个后一起拖出去就是批量复制
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)

    def startDrag(self, actions):
        # 支持整批拖出：把当前所有选中项一起打包（多选拖到手机共享区就是批量复制）
        items = list(self.selectedItems())
        cur = self.currentItem()
        if cur is not None and cur not in items:
            items.append(cur)
        paths = []
        for it in items:
            p = it.data(Qt.UserRole) if it else None
            if p and os.path.exists(p) and p not in paths:
                paths.append(p)
        if not paths:
            return super().startDrag(actions)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        mime.setText("\n".join(paths))
        drag = QDrag(self)
        drag.setMimeData(mime)
        ico = self.style().standardIcon(
            QStyle.SP_DirIcon if len(paths) == 1 and os.path.isdir(paths[0])
            else QStyle.SP_FileIcon)
        drag.setPixmap(ico.pixmap(32, 32))
        drag.exec(Qt.CopyAction)

    def _set_highlight(self, on: bool) -> None:
        if on:
            self.setStyleSheet("QListWidget{background:#eaf1ff;border:2px dashed #4f7cff;border-radius:8px;}")
        else:
            self.setStyleSheet("")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._set_highlight(True)
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dragLeaveEvent(self, e):
        self._set_highlight(False)
        super().dragLeaveEvent(e)

    def dropEvent(self, e):
        self._set_highlight(False)
        if e.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            e.acceptProposedAction()
            if paths:
                # 关键：拖放回调立刻返回，150ms 后再发信号。
                # Windows 的 OLE 拖放此时还在自己的模态循环里，任何同步的线程/弹窗都可能互锁。
                QTimer.singleShot(150, lambda: self.pathsDropped.emit(list(paths)))
        else:
            super().dropEvent(e)


class DropCard(QFrame):
    """整张卡片都接收拖放的容器。

    只让列表控件收拖放有个坑：拖到卡片里的空白、标题行、提示行都不算，
    用户会以为“拖进去没反应”。这里让整张卡先接住，再转发同样的处理。
    """

    pathsDropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._base_style = ""

    def _hl(self, on: bool) -> None:
        if on:
            self.setStyleSheet("QFrame{border:2px dashed #4f7cff;border-radius:8px;}")
        else:
            self.setStyleSheet(self._base_style)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hl(True)
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dragLeaveEvent(self, e):
        self._hl(False)
        super().dragLeaveEvent(e)

    def dropEvent(self, e):
        self._hl(False)
        if e.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            e.acceptProposedAction()
            if paths:
                QTimer.singleShot(150, lambda: self.pathsDropped.emit(list(paths)))
        else:
            super().dropEvent(e)


class _CopyWorker:
    """后台复制任务（纯 Python 线程，不是 QObject）。

    只操作普通字典状态，绝不碰任何 Qt 控件：GUI 侧用 QTimer 轮询状态再刷界面。
    这是 v1.0.4 根治 Windows 拖放卡死的关键——上一版把信号连到闭包函数上，
    实际是在**工作线程里**执行 dlg.setValue() / QMessageBox，跨线程碰控件必卡死。
    """

    def __init__(self, items, dest, cancel_event, state, lock):
        self.items = list(items)
        self.dest = dest
        self.cancel_event = cancel_event
        self.state = state
        self.lock = lock

    def _collect(self):
        files = []
        for src in self.items:
            try:
                if os.path.isdir(src):
                    base = os.path.basename(os.path.normpath(src))
                    for root, _dirs, names in os.walk(src):
                        for nm in names:
                            full = os.path.join(root, nm)
                            rel = os.path.join(base, os.path.relpath(full, src))
                            files.append((full, rel))
                elif os.path.isfile(src):
                    files.append((src, os.path.basename(src)))
            except Exception:
                continue
        return files

    def _set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def run(self):
        try:
            files = self._collect()
            total = len(files)
            self._set(total=total, name="准备复制…")
            if total == 0:
                self._set(finished=True, error="没有可复制的文件（可能拖入的是快捷方式或已被移动）")
                return
            ok = fail = 0
            for i, (src, rel) in enumerate(files, 1):
                if self.cancel_event.is_set():
                    self._set(cancelled=True)
                    break
                dst = os.path.join(self.dest, rel)
                part = dst + ".lanfile-part"
                try:
                    os.makedirs(os.path.dirname(dst) or self.dest, exist_ok=True)
                    # 先写半成品再原子改名：中途取消也不会在共享目录里留下损坏的同名文件
                    shutil.copy2(src, part)
                    os.replace(part, dst)
                    ok += 1
                except Exception:
                    fail += 1
                    try:
                        if os.path.exists(part):
                            os.remove(part)
                    except OSError:
                        pass
                self._set(done=i, name=rel, ok=ok, fail=fail)
            if self.cancel_event.is_set():
                for root, _dirs, names in os.walk(self.dest):
                    for nm in names:
                        if nm.endswith(".lanfile-part"):
                            try:
                                os.remove(os.path.join(root, nm))
                            except OSError:
                                pass
        except Exception as ex:
            self._set(error=str(ex))
        finally:
            self._set(finished=True)


class FileManagerDialog(QWidget):
    """文件管家：内嵌在主窗右侧的面板。

    上半区是手机端共享到电脑的文件夹，下半区是电脑本机可加入共享的位置；
    两个列表都支持 Windows 风格的图标视图 / 详细视图切换。
    """

    def __init__(self, ctrl: ServerController, parent=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self._icon_mode = True
        self._copy_thread = None
        self._copy_worker = None
        self.setMinimumWidth(320)
        self.setStyleSheet(QSS)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)

        # ===== 上区：手机共享（按设备下拉切换） =====
        ph_card = DropCard()
        ph_card.setObjectName("card")
        ph_card.pathsDropped.connect(lambda ps: self._drop_to_phone(ps))
        pv = QVBoxLayout(ph_card)
        pv.setContentsMargins(10, 9, 10, 9)
        pv.setSpacing(6)
        ph_row = QHBoxLayout()
        t1 = QLabel("手机共享文件夹")
        t1.setObjectName("h2")
        ph_row.addWidget(t1)
        ph_row.addStretch(1)
        self.btn_transfer = QPushButton("传输进度")
        self.btn_transfer.setFixedHeight(24)
        self.btn_transfer.setToolTip("查看所有设备正在传输的文件进度与速率，窗口可最小化")
        self.btn_transfer.clicked.connect(self._open_transfers)
        ph_row.addWidget(self.btn_transfer)
        self.btn_ph_refresh = QPushButton("刷新")
        self.btn_ph_refresh.setFixedHeight(24)
        self.btn_ph_refresh.clicked.connect(self._reload_phone_devices)
        ph_row.addWidget(self.btn_ph_refresh)
        pv.addLayout(ph_row)

        dev_row = QHBoxLayout()
        dev_row.addWidget(QLabel("手机："))
        self.combo_phone = QComboBox()
        self.combo_phone.setMinimumHeight(26)
        self.combo_phone.currentIndexChanged.connect(self._on_phone_selected)
        dev_row.addWidget(self.combo_phone, 1)
        self.btn_open_phone = QPushButton("资源管理器")
        self.btn_open_phone.setToolTip("用系统资源管理器打开所选手机的共享目录（双击列表项则在本窗口内浏览）")
        self.btn_open_phone.setFixedHeight(26)
        self.btn_open_phone.clicked.connect(self._open_phone)
        dev_row.addWidget(self.btn_open_phone)
        pv.addLayout(dev_row)

        self._ph_bar = QHBoxLayout()
        self._ph_bar.setSpacing(6)
        self.btn_ph_up = QPushButton("← 返回文件夹列表")
        self.btn_ph_up.setObjectName("mini")
        self.btn_ph_up.setFixedHeight(22)
        self.btn_ph_up.clicked.connect(self._ph_up)
        self.lbl_ph_path = QLabel("")
        self.lbl_ph_path.setObjectName("sub")
        self.lbl_ph_path.setWordWrap(False)
        self.lbl_ph_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.btn_ph_parent = QPushButton("↑ 上级")
        self.btn_ph_parent.setObjectName("mini")
        self.btn_ph_parent.setFixedHeight(22)
        self.btn_ph_parent.clicked.connect(self._ph_parent)
        self._ph_bar.addWidget(self.btn_ph_up)
        self._ph_bar.addWidget(self.btn_ph_parent)
        self._ph_bar.addWidget(self.lbl_ph_path, 1)
        self._ph_bar_w = QWidget()
        self._ph_bar_w.setLayout(self._ph_bar)
        self._ph_bar_w.setVisible(False)
        pv.addWidget(self._ph_bar_w)
        self._phone_dir = ""

        self.list_phone = DropListWidget()
        self.list_phone.setMinimumHeight(150)
        self.list_phone.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_phone.setWordWrap(True)
        self.list_phone.itemDoubleClicked.connect(lambda _: self._open_phone_item())
        self.list_phone.pathsDropped.connect(self._drop_to_phone)
        self.list_phone.setAcceptDrops(True)
        self.list_phone.viewport().setAcceptDrops(True)
        self.list_phone.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_phone.customContextMenuRequested.connect(self._phone_menu)
        pv.addWidget(self.list_phone, 1)
        tip_ph = QLabel("可把电脑文件/文件夹直接拖入此区，发送到所选手机的共享目录")
        tip_ph.setObjectName("sub")
        tip_ph.setWordWrap(True)
        pv.addWidget(tip_ph)
        lay.addWidget(ph_card, 1)

        # ===== 下区：电脑共享文件夹 =====
        pc_card = DropCard()
        pc_card.setObjectName("card")
        pc_card.pathsDropped.connect(lambda ps: self._drop_to_shared(ps))
        cv = QVBoxLayout(pc_card)
        cv.setContentsMargins(10, 9, 10, 9)
        cv.setSpacing(6)
        h1 = QHBoxLayout()
        t2 = QLabel("电脑共享文件夹")
        t2.setObjectName("h2")
        h1.addWidget(t2)
        h1.addStretch(1)
        self.btn_view = QPushButton("详细视图")
        self.btn_view.setFixedHeight(24)
        self.btn_view.clicked.connect(self._toggle_view)
        h1.addWidget(self.btn_view)
        cv.addLayout(h1)

        self._pc_bar = QHBoxLayout()
        self._pc_bar.setSpacing(6)
        self.btn_pc_up = QPushButton("← 返回共享列表")
        self.btn_pc_up.setObjectName("mini")
        self.btn_pc_up.setFixedHeight(22)
        self.btn_pc_up.clicked.connect(self._pc_up)
        self.lbl_pc_path = QLabel("")
        self.lbl_pc_path.setObjectName("sub")
        self.lbl_pc_path.setWordWrap(False)
        self.lbl_pc_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.btn_pc_parent = QPushButton("↑ 上级")
        self.btn_pc_parent.setObjectName("mini")
        self.btn_pc_parent.setFixedHeight(22)
        self.btn_pc_parent.clicked.connect(self._pc_parent)
        self._pc_bar.addWidget(self.btn_pc_up)
        self._pc_bar.addWidget(self.btn_pc_parent)
        self._pc_bar.addWidget(self.lbl_pc_path, 1)
        self._pc_bar_w = QWidget()
        self._pc_bar_w.setLayout(self._pc_bar)
        self._pc_bar_w.setVisible(False)
        cv.addWidget(self._pc_bar_w)
        self._pc_dir = ""

        self.list_shared = DropListWidget()
        self.list_shared.setMinimumHeight(150)
        self.list_shared.pathsDropped.connect(self._drop_to_shared)
        self.list_shared.itemDoubleClicked.connect(lambda _: self._open_shared_item())
        self.list_shared.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_shared.customContextMenuRequested.connect(self._shared_menu)
        cv.addWidget(self.list_shared, 1)
        r1 = QHBoxLayout()
        r1.setSpacing(6)
        b_del = QPushButton("移除共享")
        b_del.setObjectName("minidanger")
        b_del.clicked.connect(self._remove)
        r1.addWidget(b_del)
        b_all = QPushButton("恢复全部磁盘")
        b_all.clicked.connect(self._reset_all)
        r1.addWidget(b_all)
        b_pick = QPushButton("添加文件夹…")
        b_pick.clicked.connect(self._pick)
        r1.addWidget(b_pick)
        # 浏览态要切换这几颗按钮的用途（见 _reload）
        self._b_del, self._b_all, self._b_pick = b_del, b_all, b_pick
        r1.addStretch(1)
        cv.addLayout(r1)
        tip_pc = QLabel("把文件/文件夹拖入此区即加入电脑共享，手机端刷新后可下载")
        tip_pc.setObjectName("sub")
        tip_pc.setWordWrap(True)
        cv.addWidget(tip_pc)
        self._tip_pc = tip_pc
        lay.addWidget(pc_card, 1)

        foot = QHBoxLayout()
        self.lbl_tip = QLabel()
        self.lbl_tip.setObjectName("sub")
        self.lbl_tip.setWordWrap(True)
        foot.addWidget(self.lbl_tip, 1)
        close = QPushButton("收起")
        close.clicked.connect(self.hide)
        foot.addWidget(close)
        lay.addLayout(foot)

        # 复制进度条（非模态：不弹窗、不阻塞，任何拖放都不会把窗口卡住）
        self.copy_row = QWidget()
        crow = QHBoxLayout(self.copy_row)
        crow.setContentsMargins(0, 0, 0, 0)
        crow.setSpacing(6)
        self.copy_tip = QLabel("")
        self.copy_tip.setObjectName("sub")
        self.copy_bar = QProgressBar()
        self.copy_bar.setFixedHeight(6)
        self.copy_bar.setTextVisible(False)
        self.copy_bar.setRange(0, 100)
        self.btn_copy_cancel = QPushButton("取消")
        self.btn_copy_cancel.setObjectName("minidanger")
        self.btn_copy_cancel.setFixedHeight(22)
        self.btn_copy_cancel.clicked.connect(self._cancel_copy)
        crow.addWidget(self.copy_tip, 1)
        crow.addWidget(self.copy_bar, 2)
        crow.addWidget(self.btn_copy_cancel)
        self.copy_row.setVisible(False)
        lay.addWidget(self.copy_row)

        self._copy_state = None
        self._copy_lock = None
        self._copy_cancel = None
        self._copy_busy = False
        self._copy_timer = QTimer(self)
        self._copy_timer.setInterval(220)
        self._copy_timer.timeout.connect(self._copy_poll)

        self._reload()

    # ---------- 视图 ----------
    def _toggle_view(self) -> None:
        self._icon_mode = not self._icon_mode
        self.btn_view.setText("详细视图" if self._icon_mode else "图标视图")
        self._apply_view()

    def _apply_view(self) -> None:
        for lst in (self.list_shared, self.list_phone):
            for i in range(lst.count()):
                it = lst.item(i)
                name = it.data(Qt.UserRole + 1) or ""
                path = it.data(Qt.UserRole) or ""
                it.setText(name if self._icon_mode else f"{name}    {path}")
            if self._icon_mode:
                lst.setViewMode(QListWidget.IconMode)
                lst.setIconSize(QSize(26, 26))
                lst.setGridSize(QSize(92, 74))
                lst.setFlow(QListView.LeftToRight)
                lst.setWrapping(True)
                lst.setWordWrap(True)
                lst.setResizeMode(QListView.Adjust)
                lst.setSpacing(3)
                lst.setStyleSheet(
                    "QListWidget { background:#ffffff; border:none; }"
                    "QListWidget::item { padding:4px; border-radius:8px; font-size:11px; }"
                    "QListWidget::item:selected { background:#e9effc; color:#151923; }")
            else:
                lst.setViewMode(QListWidget.ListMode)
                lst.setIconSize(QSize(16, 16))
                lst.setSpacing(1)
                lst.setFlow(QListView.TopToBottom)
                lst.setWrapping(False)
                lst.setResizeMode(QListView.Fixed)
                lst.setGridSize(QSize(-1, -1))
                lst.setWordWrap(False)
                lst.setStyleSheet(
                    "QListWidget { background:#ffffff; border:none; }"
                    "QListWidget::item { padding:5px 6px; font-size:11px; }"
                    "QListWidget::item:selected { background:#e9effc; color:#151923; }")

    def _icon(self, is_drive: bool) -> QIcon:
        st = self.style()
        return st.standardIcon(QStyle.SP_DriveHDIcon if is_drive else QStyle.SP_DirIcon)

    # ---------- 数据 ----------
    def _shares(self) -> list:
        return list(self.ctrl.store.cfg.shares or [])

    @staticmethod
    def _is_drive(p: str) -> bool:
        tail = p.rstrip("\\/")
        return len(tail) <= 2 and (p.endswith("\\") or p.endswith("/"))

    def _local_candidates(self) -> list:
        out = []
        if os.name == "nt":
            out.extend(_windows_drives())
            home = os.path.expanduser("~")
            for sub in ("Desktop", "Documents", "Downloads", "Pictures", "Videos"):
                p = os.path.join(home, sub)
                if os.path.isdir(p) and p not in out:
                    out.append(p)
        else:
            home = os.path.expanduser("~")
            out.append(home)
            for m in ("/media", "/mnt", "/srv"):
                if os.path.isdir(m):
                    out.append(m)
        return out

    @staticmethod
    def _label(path: str) -> str:
        tail = path.rstrip("\\/")
        if FileManagerDialog._is_drive(path):
            return tail
        return os.path.basename(tail) or tail

    def _ensure_default_share(self) -> None:
        """电脑共享区至少留一个可用文件夹：一个都没有时自动新建「电脑共享」并加入共享。"""
        cfg = self.ctrl.store.cfg
        raw = [str(x) for x in (cfg.shares or []) if str(x).strip()]
        if any(r.upper() == "AUTO" for r in raw):
            return                      # 用户主动选了“全部磁盘”，不动它
        valid = [r for r in raw if os.path.isdir(os.path.expanduser(r))]
        if valid:
            return
        from lanfile.config import default_share_dir
        d = default_share_dir()
        self.ctrl.store.update(shares=[d])
        self.ctrl.bus.emit("info", f"共享列表为空，已自动新建并共享：{d}")

    def _reload(self) -> None:
        self.list_shared.clear()
        self._ensure_default_share()
        shares = effective_shares(self.ctrl.store.cfg)
        if self._pc_dir and os.path.isdir(self._pc_dir):
            # 在共享目录里：直接列出文件/文件夹，双击继续进目录，右键可操作
            try:
                self._pc_bar_w.setVisible(True)
                self.lbl_pc_path.setText(self._pc_dir)
                self._b_del.setVisible(False)
                self._b_all.setVisible(False)
                self._b_pick.setText("把文件放到这里…")
                self._tip_pc.setText("正在这个文件夹里浏览：拖文件进本区即复制到当前文件夹；双击文件夹继续进入，双击文件用默认程序打开")
            except Exception:
                pass
            try:
                res = self.ctrl.ctx.fs.list_dir(self._pc_dir, show_hidden=True)
                entries = list(res.get("items") or [])
            except Exception as ex:
                entries = []
                self.lbl_tip.setText(f"读取目录失败：{ex}")
            entries.sort(key=lambda e: (not e.get("is_dir"), str(e.get("name", "")).lower()))
            for e in entries:
                p = e.get("path", "")
                is_dir = bool(e.get("is_dir"))
                it = QListWidgetItem(self._icon(False), "")
                it.setData(Qt.UserRole, p)
                it.setData(Qt.UserRole + 1, e.get("name") or self._label(p))
                it.setToolTip(p)
                it.setIcon(self.style().standardIcon(
                    QStyle.SP_DirIcon if is_dir else QStyle.SP_FileIcon))
                self.list_shared.addItem(it)
            if not entries:
                it = QListWidgetItem("（空文件夹）")
                it.setFlags(Qt.NoItemFlags)
                self.list_shared.addItem(it)
            self.lbl_tip.setText(f"{self._pc_dir} · 双击文件夹进入，双击文件用默认程序打开")
        else:
            self._pc_dir = ""
            try:
                self._pc_bar_w.setVisible(False)
                self._b_del.setVisible(True)
                self._b_all.setVisible(True)
                self._b_pick.setText("添加文件夹…")
                self._tip_pc.setText("把文件/文件夹拖入此区即加入电脑共享，手机端刷新后可下载；双击文件夹可在窗口内浏览")
            except Exception:
                pass
            for r in shares:
                it = QListWidgetItem(self._icon(False), "")
                it.setData(Qt.UserRole, r)
                it.setData(Qt.UserRole + 1, self._label(r))
                it.setToolTip(r)
                self.list_shared.addItem(it)
            self.lbl_tip.setText(f"手机端可见 {len(shares)} 个位置 · 拖入文件即共享，双击文件夹可在窗口内浏览")
        roots = shares
        self._apply_view()
        self._reload_phone_devices()

    # ---------- 手机共享（手机→电脑，按设备下拉） ----------
    def _phone_root(self) -> str:
        from lanfile.config import DATA_DIR
        root = os.path.join(DATA_DIR, "phone_shares")
        try:
            os.makedirs(root, exist_ok=True)
        except Exception:
            pass
        return root

    def _phone_share_dirs(self) -> list:
        """返回手机共享目录名列表：已存在的目录 ∪ 每台已授权设备对应的目录。

        已授权设备即使一次都没同步过，也自动建好「设备名_IP」目录，
        这样“刷新后看不到在线手机、没法拖文件”的情况就不会再出现。
        """
        root = self._phone_root()
        names = set()
        try:
            names = {d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))}
        except OSError:
            names = set()
        online = []
        others = []
        try:
            devs = [d for d in self.ctrl.devices.list()
                    if not d.get("revoked") and not d.get("blocked") and d.get("ip")]
        except Exception:
            devs = []
        for d in devs:
            ip = str(d.get("ip") or "")
            raw = d.get("name") or friendly_name("", ip)
            safe = re.sub(r'[\\/:*?"<>|\s]+', "_", str(raw)).strip("_") or f"安卓手机-{ip.split('.')[-1]}"
            dn = f"{safe}_{ip}"
            p = os.path.join(root, dn)
            if not os.path.isdir(p):
                try:
                    os.makedirs(p, exist_ok=True)
                except OSError:
                    continue
            names.add(dn)
            (online if d.get("online") else others).append(dn)
        rest = sorted(n for n in names if n not in online and n not in others)
        ordered = list(dict.fromkeys(online + others + rest))
        return ordered

    def _reload_phone_devices(self) -> None:
        root = self._phone_root()
        names = self._phone_share_dirs()
        prev = self.combo_phone.currentData()
        ip_name = {}
        try:
            for d in self.ctrl.devices.list():
                if d.get("ip"):
                    ip_name[d["ip"]] = d.get("name") or d["ip"]
        except Exception:
            ip_name = {}
        self.combo_phone.blockSignals(True)
        self.combo_phone.clear()
        if not names:
            self.combo_phone.addItem("暂无手机共享（先在手机上完成配对授权）", "")
        else:
            for n in names:
                p = os.path.join(root, n)
                try:
                    empty = not any(True for _ in os.scandir(p))
                except OSError:
                    empty = True
                label = self._phone_combo_label(n, ip_name)
                if empty:
                    label += "　空"
                self.combo_phone.addItem(label, p)
            if prev:
                for i in range(self.combo_phone.count()):
                    if self.combo_phone.itemData(i) == prev:
                        self.combo_phone.setCurrentIndex(i)
                        break
        self.combo_phone.blockSignals(False)
        self._reload_phone_content()

    @staticmethod
    def _phone_combo_label(dir_name: str, ip_name: dict) -> str:
        """下拉显示「授权设备名 (IP)」，与左侧授权列表里的名字完全一致。

        目录名是「手机名_IP」；名称部分不直接用目录名（早期版本可能存着沙箱主机名），
        优先按末尾 IP 到授权列表里取名字（已做友好化清洗）。
        """
        m = re.search(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})$", dir_name)
        if m:
            ip = m.group(1)
            friendly = ip_name.get(ip)
            if friendly:
                return f"{friendly} ({ip})"
            # 未授权（已撤销）时用目录名里的名称段，也做一次清洗
            raw = dir_name[: -len(ip)].rstrip("_")
            return f"{friendly_name(raw, ip)} ({ip})"
        label = dir_name
        if len(label) > 46:
            label = label[:45] + "…"
        return label

    def auto_refresh_phone(self) -> None:
        """主窗定时器调用：新手机共享出现或当前目录内容变化时静默刷新，不打断选择。"""
        root = self._phone_root()
        names = self._phone_share_dirs()
        cur = [os.path.basename(p) for p in
               (self.combo_phone.itemData(i) for i in range(self.combo_phone.count())) if p]
        if names != cur:
            self._reload_phone_devices()
            return
        dev_dir = self.combo_phone.currentData()
        watch = self._phone_dir if (self._phone_dir and os.path.isdir(self._phone_dir)) else dev_dir
        if watch and os.path.isdir(watch):
            try:
                sig = sorted(os.listdir(watch))
            except OSError:
                sig = []
            if sig != getattr(self, "_phone_content_sig", None):
                self._phone_content_sig = sig
                self._reload_phone_content()

    @staticmethod
    def _dir_has_content(path: str) -> bool:
        try:
            for _root, dirs, files in os.walk(path):
                if dirs or files:
                    return True
        except OSError:
            return False
        return False

    def _on_phone_selected(self) -> None:
        self._phone_dir = ""
        self._reload_phone_content()

    def _reload_phone_content(self) -> None:
        self.list_phone.clear()
        dev_dir = self.combo_phone.currentData() if hasattr(self, "combo_phone") else ""
        # 浏览态：直接把当前文件夹里的内容列出来（和电脑共享区一致）
        if self._phone_dir and dev_dir and os.path.isdir(self._phone_dir) \
                and os.path.normcase(self._phone_dir).startswith(os.path.normcase(dev_dir)):
            self._ph_bar_w.setVisible(True)
            self.lbl_ph_path.setText(self._phone_dir)
            try:
                rows = list(os.scandir(self._phone_dir))
            except OSError:
                rows = []
            rows.sort(key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower()))
            for e in rows:
                try:
                    is_dir = e.is_dir(follow_symlinks=False)
                except OSError:
                    is_dir = False
                it = QListWidgetItem(e.name)
                it.setData(Qt.UserRole, e.path)
                it.setData(Qt.UserRole + 1, e.name)
                it.setIcon(self.style().standardIcon(
                    QStyle.SP_DirIcon if is_dir else QStyle.SP_FileIcon))
                it.setToolTip(e.path)
                self.list_phone.addItem(it)
            if not rows:
                it = QListWidgetItem("（空文件夹）")
                it.setFlags(Qt.NoItemFlags)
                self.list_phone.addItem(it)
            return
        self._phone_dir = ""
        try:
            self._ph_bar_w.setVisible(False)
        except Exception:
            pass
        if not dev_dir or not os.path.isdir(dev_dir):
            it = QListWidgetItem("暂无手机共享：手机 App 选文件夹「共享到电脑」后，在此下拉选择设备")
            it.setFlags(Qt.NoItemFlags)
            self.list_phone.addItem(it)
            return
        try:
            entries = sorted(os.listdir(dev_dir))
        except OSError:
            entries = []
        if not entries:
            it = QListWidgetItem("该手机还没有共享文件夹")
            it.setFlags(Qt.NoItemFlags)
            self.list_phone.addItem(it)
            return
        for name in entries:
            full = os.path.join(dev_dir, name)
            is_dir = os.path.isdir(full)
            it = QListWidgetItem(self._icon(is_dir), name)
            it.setData(Qt.UserRole, full)
            it.setData(Qt.UserRole + 1, name)
            it.setToolTip(full)
            self.list_phone.addItem(it)
        loose = [n for n in entries if os.path.isfile(os.path.join(dev_dir, n))]
        if loose:
            it = QListWidgetItem(
                f"↑ 根目录还有 {len(loose)} 个文件不在共享文件夹里，手机端同步不到；右键选「移入共享文件夹」")
            it.setFlags(Qt.NoItemFlags)
            self.list_phone.addItem(it)

    def _open_phone_item(self) -> None:
        """双击手机共享里的项：文件夹在窗口内展开，文件用默认程序打开。"""
        it = self.list_phone.currentItem()
        path = it.data(Qt.UserRole) if it else None
        if not path:
            return
        if os.path.isdir(path):
            self._phone_dir = path
            dev = self._phone_device_dir()
            if dev and os.path.normcase(path) != os.path.normcase(dev):
                self._phone_last_sub = path
            self._reload_phone_content()
        else:
            self._open_path(path)

    def _ph_up(self) -> None:
        self._phone_dir = ""
        self._reload_phone_content()

    def _ph_parent(self) -> None:
        if not self._phone_dir:
            return
        root = self.combo_phone.currentData() or ""
        parent = os.path.dirname(self._phone_dir.rstrip("\\/"))
        if root and os.path.normcase(parent).startswith(os.path.normcase(root)) \
                and os.path.normcase(parent) != os.path.normcase(root):
            self._phone_dir = parent
        else:
            self._phone_dir = ""
        self._reload_phone_content()

    def _open_phone(self) -> None:
        it = self.list_phone.currentItem()
        path = it.data(Qt.UserRole) if it else None
        if not path:
            path = self.combo_phone.currentData()
        if path and os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # ---------- 拖放发送 ----------
    def _phone_device_dir(self) -> str:
        """当前下拉选中的手机共享目录（设备根，即电脑端 phone_shares/<手机名_IP>）。"""
        d = self.combo_phone.currentData() if hasattr(self, "combo_phone") else ""
        return d if d and os.path.isdir(d) else ""

    def _phone_share_subdirs(self, dev: str) -> list:
        """设备根下的共享文件夹。手机端每个「共享文件夹」= 电脑端这里的同名子目录。"""
        out = []
        try:
            for name in sorted(os.listdir(dev)):
                p = os.path.join(dev, name)
                if os.path.isdir(p) and not name.endswith(".lanfile-part"):
                    out.append(p)
        except OSError:
            pass
        return out

    def _phone_drop_dir(self) -> str:
        """拖放/发送的落点。

        手机端只同步「设备根/<共享文件夹名>/」，所以文件必须落进某个共享子目录；
        直接落到设备根的文件手机端永远看不到（v1.0.5 之前的实际行为，用户报的“加了文件手机没反应”就是这个）。
        规则：浏览中的子目录 → 上次用过的共享子目录 → 第一个共享子目录 → 设备根（该手机还没共享过任何文件夹）。
        """
        if getattr(self, "_phone_dir", "") and os.path.isdir(self._phone_dir):
            return self._phone_dir
        dev = self._phone_device_dir()
        if not dev:
            return ""
        subs = self._phone_share_subdirs(dev)
        if not subs:
            return dev
        last = getattr(self, "_phone_last_sub", "")
        if last and os.path.isdir(last) \
                and os.path.normcase(os.path.dirname(last)) == os.path.normcase(dev):
            return last
        # 没有“上次用过”的记录时，落到最近改动过的那个共享文件夹（通常是用户刚在用的）
        try:
            return max(subs, key=lambda p: os.path.getmtime(p))
        except OSError:
            return subs[0]


    def _drop_to_phone(self, paths: list) -> None:
        # 上一次任务已经结束但标志没清（异常/取消）时，这里兜底让它继续可用
        try:
            if self._copy_busy and (self._copy_state or {}).get("finished"):
                self._copy_busy = False
        except Exception:
            pass
        dest = self._phone_drop_dir()
        if not dest or not os.path.isdir(dest):
            # 不弹模态框：拖放刚结束时弹窗最容易和 Windows 拖放循环互相锁死
            self.lbl_tip.setText("请先在上方下拉选择一台已共享的手机，再拖入文件")
            return
        dev = self._phone_device_dir()
        if os.path.normcase(dest) == os.path.normcase(dev):
            self.lbl_tip.setText(f"正在复制 {len(paths)} 项到设备根目录（该手机还没共享文件夹，手机端暂时看不到）…")
        else:
            self._phone_last_sub = dest
            self.lbl_tip.setText(
                f"正在复制 {len(paths)} 项到「{os.path.basename(dest)}」（手机端的共享文件夹，进度见下方进度行）…")
        self._copy_paths(paths, dest, "发送到手机共享")
        QTimer.singleShot(900, self._reload_phone_content)
        QTimer.singleShot(3000, self._reload_phone_content)

    def _drop_to_shared(self, paths: list) -> None:
        target = self._shared_drop_target()
        self._copy_paths(paths, target, "加入电脑共享")

    def _shared_drop_target(self) -> str:
        if getattr(self, "_pc_dir", "") and os.path.isdir(self._pc_dir):
            return self._pc_dir
        shares = [x for x in self._shares()
                  if (x or "").upper() != "AUTO" and os.path.isdir(x)]
        if shares:
            return shares[0]
        from lanfile.config import DATA_DIR
        target = os.path.join(DATA_DIR, "电脑共享")
        os.makedirs(target, exist_ok=True)
        if target not in self._shares():
            self._save(self._shares() + [target])
        return target

    def _copy_paths(self, paths: list, dest: str, title: str) -> None:
        """把拖入的路径复制到 dest：后台线程干活，界面只负责轮询显示进度。

        全程不弹模态框、不在工作线程里碰任何控件，所以不会卡住主窗口。
        """
        if not paths:
            return
        if self._copy_busy:
            self.lbl_tip.setText("已有一个复制任务在进行，请等它结束或先点「取消」")
            return
        try:
            os.makedirs(dest, exist_ok=True)
        except Exception as ex:
            self.lbl_tip.setText(f"无法创建目标目录：{dest}（{ex}）")
            return
        self._copy_cancel = threading.Event()
        self._copy_lock = threading.Lock()
        self._copy_state = {"total": 0, "done": 0, "name": "准备中…", "ok": 0, "fail": 0,
                            "finished": False, "cancelled": False, "dest": dest,
                            "error": "", "title": title, "t0": time.time()}
        self._copy_busy = True
        self.copy_tip.setText(f"{title}：准备中…")
        self.copy_bar.setRange(0, 0)
        self.copy_row.setVisible(True)
        self.btn_copy_cancel.setEnabled(True)
        worker = _CopyWorker(paths, dest, self._copy_cancel, self._copy_state, self._copy_lock)
        threading.Thread(target=worker.run, daemon=True).start()
        self._copy_timer.start()

    def _copy_poll(self) -> None:
        """GUI 线程定时读状态（唯一允许刷界面的地方）。"""
        st = self._copy_state
        if not st or self._copy_lock is None:
            self._copy_timer.stop()
            return
        with self._copy_lock:
            snap = dict(st)
        total = int(snap.get("total") or 0)
        done = int(snap.get("done") or 0)
        if total > 0:
            self.copy_bar.setRange(0, total)
            self.copy_bar.setValue(min(done, total))
            self.copy_tip.setText(f"{snap.get('title', '复制')}：{done}/{total}  {snap.get('name', '')}")
        else:
            self.copy_tip.setText(f"{snap.get('title', '复制')}：{snap.get('name', '')}")
        if not snap.get("finished"):
            return
        self._copy_timer.stop()
        self._copy_busy = False
        # 小文件几乎是瞬间完成，直接隐藏会让人以为“根本没反应”：至少显示 1.5 秒
        try:
            shown = time.time() - float(snap.get("t0") or time.time())
        except Exception:
            shown = 9.9
        delay = max(0, int((1.5 - shown) * 1000))
        if delay > 0:
            self.copy_tip.setText(f"{snap.get('title', '复制')}：完成")
            QTimer.singleShot(delay, lambda: self.copy_row.setVisible(False))
        else:
            self.copy_row.setVisible(False)
        ok = int(snap.get("ok") or 0)
        fail = int(snap.get("fail") or 0)
        err = snap.get("error") or ""
        cancelled = bool(snap.get("cancelled"))
        self._copy_state = None
        self._reload()
        if err:
            self.lbl_tip.setText(f"复制失败：{err}")
        elif cancelled:
            self.lbl_tip.setText(f"已取消，已完成 {ok} 个文件")
        else:
            msg = f"已复制 {ok} 个文件 → {snap.get('dest')}"
            if fail:
                msg += f"，失败 {fail} 个"
            self.lbl_tip.setText(msg)

    def _cancel_copy(self) -> None:
        if self._copy_cancel is not None and self._copy_busy:
            self._copy_cancel.set()
            self.copy_tip.setText("正在取消…")
            self.btn_copy_cancel.setEnabled(False)

    def _open_transfers(self) -> None:
        win = self.window()
        fn = getattr(win, "_show_transfers", None)
        if callable(fn):
            fn()

    # ---------- 电脑共享区：双击打开 / 右键菜单 ----------
    def _open_shared_item(self) -> None:
        """双击：文件夹在窗口内展开浏览；文件交给系统默认程序打开。"""
        it = self.list_shared.currentItem()
        path = it.data(Qt.UserRole) if it else None
        if not path:
            return
        if os.path.isdir(path):
            self._pc_dir = path
            self._reload()
        else:
            self._open_path(path)

    def _pc_up(self) -> None:
        """标题写的“返回共享列表”，就干脆回到共享根列表。"""
        self._pc_dir = ""
        self._reload()

    def _pc_parent(self) -> None:
        if not self._pc_dir:
            return
        roots = [os.path.normcase(r.rstrip("\\/")) for r in effective_shares(self.ctrl.store.cfg)
                 if r and r.upper() != "AUTO"]
        cur = os.path.normcase(self._pc_dir.rstrip("\\/"))
        inside = any(cur == r or cur.startswith(r + os.sep) for r in roots)
        if not inside or cur in roots:
            self._pc_dir = ""
            self._reload()
            return
        parent = os.path.dirname(self._pc_dir.rstrip("\\/"))
        pc = os.path.normcase(parent.rstrip("\\/"))
        if any(pc == r or pc.startswith(r + os.sep) for r in roots):
            self._pc_dir = parent
        else:
            self._pc_dir = ""
        self._reload()

    @staticmethod
    def _open_path(path: str) -> None:
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa: S606  Windows 上用资源管理器打开
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path) or path))

    @staticmethod
    def _reveal_path(path: str) -> None:
        """在资源管理器里定位到该项（Windows 用 explorer /select）。"""
        try:
            if os.name == "nt":
                import subprocess
                if os.path.isfile(path):
                    subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
                else:
                    os.startfile(os.path.normpath(path))
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path) or path))
        except Exception:
            pass

    def _shared_menu(self, pos) -> None:
        it = self.list_shared.itemAt(pos)
        path = it.data(Qt.UserRole) if it else ""
        cv = self.ctrl.store.cfg
        m = QMenu(self)
        a_open = m.addAction("打开")
        a_reveal = m.addAction("在资源管理器中显示")
        m.addSeparator()
        a_new = m.addAction("新建文件夹…")
        a_rename = m.addAction("重命名…")
        a_del = m.addAction("删除（移入回收站）")
        m.addSeparator()
        a_copy = m.addAction("复制完整路径")
        a_pick = m.addAction("添加文件夹…")
        a_remove = m.addAction("从共享中移除")
        a_refresh = m.addAction("刷新")
        for a in (a_open, a_reveal, a_new, a_rename, a_del, a_copy):
            a.setEnabled(bool(path) and os.path.exists(path))
        a_del.setEnabled(bool(path) and os.path.exists(path) and bool(cv.allow_delete))
        a_remove.setEnabled(bool(path))
        act = m.exec(self.list_shared.mapToGlobal(pos))
        if act is None:
            return
        try:
            if act is a_open:
                self._open_path(path)
            elif act is a_reveal:
                self._reveal_path(path)
            elif act is a_new:
                self._new_folder_in(path or "")
            elif act is a_rename:
                self._rename_path(path)
            elif act is a_del:
                self._delete_path(path)
            elif act is a_copy:
                QApplication.clipboard().setText(path)
                self.lbl_tip.setText(f"已复制路径：{path}")
            elif act is a_pick:
                self._pick()
            elif act is a_remove:
                self._drop_share(path)
            elif act is a_refresh:
                self._reload()
        except Exception as ex:
            self.lbl_tip.setText(f"操作失败：{ex}")

    def _phone_menu(self, pos) -> None:
        """手机共享区的右键菜单：与电脑共享区一致的那一套。"""
        it = self.list_phone.itemAt(pos)
        path = it.data(Qt.UserRole) if it else ""
        cur = self._phone_dir or (self.combo_phone.currentData() or "")
        cv = self.ctrl.store.cfg
        m = QMenu(self)
        a_open = m.addAction("打开")
        a_reveal = m.addAction("在资源管理器中显示")
        m.addSeparator()
        a_new = m.addAction("新建文件夹…")
        a_rename = m.addAction("重命名…")
        a_del = m.addAction("删除（移入回收站）")
        m.addSeparator()
        a_copy = m.addAction("复制完整路径")
        dev0 = self._phone_device_dir()
        loose = bool(path) and os.path.isfile(path) and bool(dev0) \
            and os.path.normcase(os.path.dirname(path)) == os.path.normcase(dev0)
        a_into = m.addAction("移入共享文件夹（手机端可见）")
        a_put = m.addAction("把电脑文件放这里…")
        a_refresh = m.addAction("刷新")
        for a in (a_open, a_reveal, a_rename, a_del, a_copy):
            a.setEnabled(bool(path) and os.path.exists(path))
        subs0 = self._phone_share_subdirs(dev0) if dev0 else []
        a_into.setEnabled(loose and bool(subs0))
        a_del.setEnabled(bool(path) and os.path.exists(path) and bool(cv.allow_delete))
        a_new.setEnabled(bool(cur) and os.path.isdir(cur))
        a_put.setEnabled(bool(cur) and os.path.isdir(cur))
        act = m.exec(self.list_phone.mapToGlobal(pos))
        if act is None:
            return
        try:
            if act is a_open:
                if os.path.isdir(path):
                    self._phone_dir = path
                    self._reload_phone_content()
                else:
                    self._open_path(path)
            elif act is a_reveal:
                self._reveal_path(path)
            elif act is a_new:
                self._new_folder_in(cur, refresh="phone")
            elif act is a_rename:
                self._rename_path(path)
                self._reload_phone_content()
            elif act is a_del:
                self._delete_path(path)
                self._reload_phone_content()
            elif act is a_copy:
                QApplication.clipboard().setText(path)
                self.lbl_tip.setText(f"已复制路径：{path}")
            elif act is a_into:
                self._move_into_share(path, subs0)
            elif act is a_put:
                self._pick_into_phone()
            elif act is a_refresh:
                self._reload_phone_devices()
        except Exception as ex:
            self.lbl_tip.setText(f"操作失败：{ex}")

    def _move_into_share(self, path: str, subs: list) -> None:
        """把设备根目录下的散落文件挪进共享子目录：手机端只认共享子目录里的文件。

        这类文件是 v1.0.5 之前“拖到手机共享区根目录”留下的，手机端从来同步不到。
        """
        if not path or not os.path.exists(path) or not subs:
            return
        names = [os.path.basename(x) for x in subs]
        if len(names) > 1 and self._phone_last_sub in subs:
            names = [os.path.basename(self._phone_last_sub)] + [n for n in names if n != names[0]]
        target_name = names[0]
        if len(subs) > 1:
            pick = QInputDialog.getItem(self, "移入哪个共享文件夹", "目标：", names, 0, False)
            if not pick[1] or not pick[0]:
                return
            target_name = pick[0]
        target = os.path.join(self._phone_device_dir(), target_name)
        try:
            os.makedirs(target, exist_ok=True)
            dest = os.path.join(target, os.path.basename(path))
            base, ext = os.path.splitext(os.path.basename(path))
            n = 1
            while os.path.exists(dest):
                dest = os.path.join(target, f"{base} ({n}){ext}")
                n += 1
            shutil.move(path, dest)
            self.lbl_tip.setText(f"已移入「{target_name}」，手机端点同步即可收到")
            self._phone_last_sub = target
            self._reload_phone_content()
        except Exception as ex:
            self.lbl_tip.setText(f"移动失败：{ex}")

    def _pick_into_phone(self) -> None:
        cur = self._phone_drop_dir()
        if not cur or not os.path.isdir(cur):
            self.lbl_tip.setText("请先选择一台手机")
            return
        if os.path.normcase(cur) != os.path.normcase(self._phone_device_dir()):
            self._phone_last_sub = cur
        files, _ = QFileDialog.getOpenFileNames(self, "选择要放进手机共享的文件")
        if files:
            self._copy_paths(list(files), cur, f"发送到手机共享 · {os.path.basename(cur)}")
            QTimer.singleShot(700, self._reload_phone_content)

    def _new_folder_in(self, parent: str, refresh: str = "pc") -> None:
        if not parent or not os.path.isdir(parent):
            self.lbl_tip.setText("请先选中一个文件夹")
            return
        name, ok = QInputDialog.getText(self, "新建文件夹", "文件夹名称：")
        if not ok or not name.strip():
            return
        target = os.path.join(parent, name.strip())
        try:
            os.makedirs(target, exist_ok=False)
            self.lbl_tip.setText(f"已创建：{target}")
            if refresh == "phone":
                self._reload_phone_content()
            else:
                self._reload()
        except FileExistsError:
            self.lbl_tip.setText("同名文件夹已存在")
        except OSError as ex:
            self.lbl_tip.setText(f"创建失败：{ex}")

    def _rename_path(self, path: str) -> None:
        base = os.path.basename(path.rstrip("\\/"))
        name, ok = QInputDialog.getText(self, "重命名", "新名称：", text=base)
        if not ok or not name.strip() or name.strip() == base:
            return
        try:
            self.ctrl.ctx.fs.rename(path, name.strip())
            self.lbl_tip.setText("已重命名")
            self._reload()
        except Exception as ex:
            self.lbl_tip.setText(f"重命名失败：{ex}")

    def _delete_path(self, path: str) -> None:
        r = QMessageBox.question(self, "删除", f"把「{os.path.basename(path.rstrip(chr(92)+'/'))}」移入回收站？")
        if r != QMessageBox.Yes:
            return
        try:
            self.ctrl.ctx.fs.delete([path])
            self.lbl_tip.setText("已移入回收站")
            self._reload()
        except Exception as ex:
            self.lbl_tip.setText(f"删除失败：{ex}")

    def _drop_share(self, path: str) -> None:
        shares = [x for x in self._shares() if x != path]
        if not shares:
            self.lbl_tip.setText("至少保留一个共享目录；可先「添加文件夹…」再移除这个")
            return
        self._save(shares)
        self.lbl_tip.setText(f"已从共享中移除：{path}")

    def _save(self, shares) -> None:
        clean = []
        for x in shares:
            x = (x or "").strip()
            if x and x not in clean:
                clean.append(x)
        if not clean:
            clean = ["AUTO"]
        self.ctrl.store.update(shares=clean)
        self.ctrl.ctx.refresh_fs()
        self.ctrl.bus.emit("info", "共享目录已更新，手机端立即生效")
        self._reload()

    # ---------- 操作 ----------
    def _remove(self) -> None:
        it = self.list_shared.currentItem()
        if not it:
            return
        val = it.data(Qt.UserRole)
        shares = self._shares()
        if len(shares) <= 1:
            QMessageBox.information(self, "移除共享",
                                    "至少要保留一个位置。\n想让手机看到全部磁盘，点「恢复全部磁盘」。")
            return
        rest = [x for x in shares if x != val]
        if any((x or "").upper() == "AUTO" for x in shares) and val:
            # AUTO 模式下移除单个磁盘：切成显式列表，去掉这一项
            rest = [x for x in rest if (x or "").upper() != "AUTO"]
            for r in effective_shares(self.ctrl.store.cfg):
                if r != val and r not in rest:
                    rest.append(r)
        self._save(rest)

    def _reset_all(self) -> None:
        self._save(["AUTO"])

    def _pick(self) -> None:
        if getattr(self, "_pc_dir", "") and os.path.isdir(self._pc_dir):
            # 浏览态：把本机文件复制进当前文件夹（还是走异步复制，不卡界面）
            files, _ = QFileDialog.getOpenFileNames(self, "选择要放进这个文件夹的文件")
            if files:
                self._copy_paths(list(files), self._pc_dir, f"放入 {os.path.basename(self._pc_dir)}")
                QTimer.singleShot(600, self._reload)
            return
        d = QFileDialog.getExistingDirectory(self, "选择要共享的文件夹")
        if not d:
            return
        shares = self._shares()
        if any((x or "").upper() == "AUTO" for x in shares):
            if QMessageBox.question(self, "切换共享范围",
                                    "现在共享的是全部磁盘，要改成只共享手动选的目录吗？",
                                    QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.Yes) == QMessageBox.Yes:
                shares = [x for x in shares if (x or "").upper() != "AUTO"]
        if d not in shares:
            shares.append(d)
        self._save(shares)


def _fmt_bytes(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{int(n)} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


class TransferDialog(QDialog):
    """所有设备的上传/下载进度汇总，非模态、可最小化。"""

    def __init__(self, ctrl: ServerController, parent=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self.setWindowTitle("传输进度")
        self.setWindowFlags(Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowCloseButtonHint)
        self.resize(620, 420)
        self.setStyleSheet(QSS)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("所有设备传输进度")
        t.setObjectName("h2")
        head.addWidget(t)
        head.addStretch(1)
        self.lbl_summary = QLabel("")
        self.lbl_summary.setObjectName("sub")
        head.addWidget(self.lbl_summary)
        lay.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.host = QWidget()
        self.host.setStyleSheet("background:transparent;")
        self.box = QVBoxLayout(self.host)
        self.box.setContentsMargins(2, 2, 2, 2)
        self.box.setSpacing(8)
        self.scroll.setWidget(self.host)
        lay.addWidget(self.scroll, 1)

        foot = QHBoxLayout()
        foot.addStretch(1)
        btn = QPushButton("关闭")
        btn.setObjectName("primary")
        btn.clicked.connect(self.hide)
        foot.addWidget(btn)
        lay.addLayout(foot)

        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self) -> None:
        items = self.ctrl.ctx.transfers.snapshot()
        while self.box.count():
            item = self.box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        active = [x for x in items if not x.get("done")]
        total_speed = sum(float(x.get("speed") or 0) for x in active)
        self.lbl_summary.setText(
            f"进行中 {len(active)} 个 · 总速率 {_fmt_bytes(total_speed)}/s · 记录 {len(items)} 条")
        if not items:
            empty = QLabel("当前没有传输任务。\n手机上传文件、或从电脑下载文件时，这里会实时显示进度与速率。")
            empty.setObjectName("sub")
            empty.setWordWrap(True)
            self.box.addWidget(empty)
        for it in items:
            self.box.addWidget(self._row(it))
        self.box.addStretch(1)

    def _row(self, it: dict) -> QFrame:
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(12, 9, 12, 9)
        v.setSpacing(6)

        r1 = QHBoxLayout()
        arrow = "↑ 手机上传" if it.get("direction") == "up" else "↓ 手机下载"
        dir_lab = QLabel(arrow)
        dir_lab.setStyleSheet("color:#2f6bff;font-weight:600;")
        r1.addWidget(dir_lab)
        name = QLabel(str(it.get("name", "?")))
        name.setStyleSheet("font-weight:600;")
        name.setMaximumWidth(250)
        r1.addWidget(name)
        r1.addStretch(1)
        dev = QLabel(str(it.get("device", "")))
        dev.setObjectName("sub")
        r1.addWidget(dev)
        v.addLayout(r1)

        bar = QProgressBar()
        bar.setFixedHeight(14)
        total = int(it.get("total") or 0)
        sent = int(it.get("sent") or 0)
        if total > 0:
            pct = min(100, int(sent * 100 / total))
            bar.setRange(0, 100)
            bar.setValue(pct)
            bar.setFormat(f"{pct}%")
        else:
            bar.setRange(0, 0)
            bar.setFormat("传输中…")
        v.addWidget(bar)

        r2 = QHBoxLayout()
        detail = f"{_fmt_bytes(sent)} / {_fmt_bytes(total)}" if total > 0 else f"已传 {_fmt_bytes(sent)}"
        dl = QLabel(detail)
        dl.setObjectName("sub")
        r2.addWidget(dl)
        r2.addStretch(1)
        if it.get("done"):
            status = "已完成" if not it.get("error") else f"失败：{it['error']}"
            if total > 0:
                bar.setValue(100)
        else:
            status = f"{_fmt_bytes(it.get('speed', 0))}/s"
        sl = QLabel(status)
        sl.setObjectName("sub")
        r2.addWidget(sl)
        if not it.get("done"):
            b_cancel = QPushButton("取消")
            b_cancel.setObjectName("minidanger")
            b_cancel.setFixedHeight(22)
            b_cancel.clicked.connect(lambda checked=False, tid=it.get("id"): self._cancel_one(tid))
            r2.addWidget(b_cancel)
        v.addLayout(r2)
        return f

    def _cancel_one(self, tid: str) -> None:
        if self.ctrl.ctx.transfers.cancel(tid):
            self.ctrl.bus.emit("warn", "已请求取消该传输，正在中断…")


DONATE_TEXT = (
    "我是一名独立开发者，目前在全职维护成长虾软件。如果您喜欢成长虾软件，"
    "可以通过下面的方式捐助支持我，用于支持成长虾软件的持续开发和维护。"
    "金额不限、全凭自愿，哪怕一分钱也是在告诉我：“嗯，您的产品不错，请继续加油”。"
)


class DonateDialog(QDialog):
    """捐助：一段说明 + 微信、支付宝两张码，自己挑一个扫。

    图片内嵌在 lanfile/donate.py（由 tools/embed_donate.py 生成），不放 assets/*.png ——
    放外部文件谁都能直接换成自己的收款码。内嵌数据带 SHA-256 校验，被改过就拒绝显示。
    """

    def __init__(self, kind: str = "wechat", parent=None):
        super().__init__(parent)
        self.setWindowTitle("捐助支持 · 成长虾")
        self.setFixedWidth(346)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)

        title = QLabel("支持独立开发者")
        title.setObjectName("h2")
        lay.addWidget(title)

        desc = QLabel(DONATE_TEXT)
        desc.setObjectName("sub")
        desc.setWordWrap(True)
        lay.addWidget(desc)

        self._code_block(lay, "wechat", "微信赞赏")
        self._code_block(lay, "alipay", "支付宝收款")

        mark = QLabel(f"官方赞赏码 · {APP_NAME} v{APP_VERSION}")
        mark.setObjectName("sub")
        mark.setAlignment(Qt.AlignCenter)
        lay.addWidget(mark)

        info = QLabel("本软件完全免费，赞赏纯属自愿，不影响任何功能。\n"
                      "如遇付费下载 / 付费解锁，那不是官方，请勿付款。")
        info.setObjectName("sub")
        info.setWordWrap(True)
        info.setAlignment(Qt.AlignCenter)
        lay.addWidget(info)

        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)

    def _code_block(self, lay, kind: str, title: str) -> None:
        pm = QPixmap()
        raw = None
        try:
            from lanfile.donate import donation_png
            raw = donation_png(kind)
        except Exception:
            raw = None
        if not raw or not pm.loadFromData(raw, "PNG"):
            bad = QLabel("赞赏码校验失败（数据被改动过），已停用。")
            bad.setObjectName("sub")
            bad.setWordWrap(True)
            lay.addWidget(bad)
            return
        name = QLabel(title)
        name.setObjectName("sub")
        name.setAlignment(Qt.AlignCenter)
        lay.addWidget(name)
        lab = QLabel()
        lab.setPixmap(pm.scaled(210, 210, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        lab.setAlignment(Qt.AlignCenter)
        lay.addWidget(lab)


class QrDialog(QDialog):
    """扫码弹窗：大二维码 + 下载页地址 + APK 状态。"""

    def __init__(self, ctrl: ServerController, parent=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self.setWindowTitle("扫码下载与授权")
        self.setFixedWidth(392)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)

        t = QLabel("手机扫码下载 App 并授权")
        t.setObjectName("h2")
        lay.addWidget(t)

        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignCenter)
        hover_tip(self.qr, "手机扫一扫：打开下载页并显示 6 位配对码")
        lay.addWidget(self.qr)

        self.url = QLabel()
        self.url.setObjectName("addr")
        self.url.setAlignment(Qt.AlignCenter)
        self.url.setWordWrap(True)
        self.url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.url)

        hint = QLabel("扫码打开网页后，可直接下载「成长虾局域网文件管家」APK；"
                      "页面上同时显示 6 位配对码，装好 App 输入配对码即完成授权绑定。")
        hint.setObjectName("sub")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.apk = QLabel()
        self.apk.setObjectName("sub")
        self.apk.setWordWrap(True)
        lay.addWidget(self.apk)

        row = QHBoxLayout()
        row.setSpacing(8)
        pick = QPushButton("选择 APK 文件")
        pick.clicked.connect(self._pick)
        row.addWidget(pick)
        copyb = QPushButton("复制地址")
        copyb.clicked.connect(self._copy)
        row.addWidget(copyb)
        row.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)

        self._refresh()

    def _page_url(self) -> str:
        base = self.ctrl.url() if self.ctrl.running else f"http://{self.ctrl.ip}:{self.ctrl.port}"
        return base + "/q"

    def _refresh(self) -> None:
        url = self._page_url()
        try:
            pm = qr_pixmap(url, 250, border=2)
            if pm.isNull() or pm.width() < 30:
                raise RuntimeError("位图为空")
            self.qr.setPixmap(pm)
            self.qr.setText("")
            self.url.setText(url)
        except Exception as e:
            self.qr.setPixmap(QPixmap())
            self.qr.setText("二维码生成失败，\n请用下方地址手动访问")
            self.url.setText(url)
            self.ctrl.bus.emit("warn", f"大二维码生成失败：{type(e).__name__}: {e}")

        p = find_apk(self.ctrl.store.cfg)
        if p:
            self.apk.setText(f"APK 已就绪：{os.path.basename(p)}（{os.path.getsize(p) // 1024} KB）")
        else:
            self.apk.setText("还没有 APK：点「选择 APK 文件」指定安装包")

    def _pick(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "选择 APK 安装包", "", "Android 安装包 (*.apk)")
        if not f:
            return
        self.ctrl.store.update(apk_path=f)
        self.ctrl.bus.emit("info", f"已指定 APK：{os.path.basename(f)}")
        self._refresh()

    def _copy(self) -> None:
        QApplication.clipboard().setText(self._page_url())


def run_gui(ctrl: ServerController, port: Optional[int] = None) -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    # 提示条（QToolTip）统一白底深字：
    # 1) 样式表挂到应用级 —— 只挂在主窗上时，部分平台/样式（Windows 原生主题）会忽略 QToolTip 规则；
    # 2) 再把调色板的 ToolTipBase/ToolTipText 显式设成白底深字，
    #    这样 Windows 深色模式下也不会出现“黑底灰字看不清”。
    try:
        app.setStyleSheet(QSS)
        _pal = app.palette()
        _pal.setColor(QPalette.ToolTipBase, QColor("#ffffff"))
        _pal.setColor(QPalette.ToolTipText, QColor("#20293a"))
        app.setPalette(_pal)
    except Exception:
        pass
    app.setQuitOnLastWindowClosed(False)
    win = MainWindow(ctrl, port)
    win.show()
    return app.exec()
