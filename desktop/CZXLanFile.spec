# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（onedir）。

用法（任选一种）：
  1. 双击 pack_exe.bat
  2. 在本目录执行：python -m PyInstaller --noconfirm --clean CZXLanFile.spec

产物：dist/CZXLanFile/CZXLanFile.exe（连同整个文件夹一起分发）
"""

a = Analysis(
    ['CZXLanFile.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('lanfile', 'lanfile'),        # 含 lanfile/selfcert.py（内置证书生成）、certs/README.txt
        ('assets', 'assets'),          # 复选框/箭头/赞赏码图，漏了会变空白
        ('appicon.png', '.'),          # 窗口图标
        ('apk', 'apk'),                # 扫码下载用的 APK，漏了 exe 版会 404
    ],
    hiddenimports=['PySide6.QtSvg'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CZXLanFile',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                        # 不用 UPX：压缩后更容易被杀软误报
    console=False,                    # 无控制台窗口
    disable_windowed_traceback=False,
    icon='appicon.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='CZXLanFile',
)
