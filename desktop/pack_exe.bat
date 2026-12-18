@echo off
setlocal enabledelayedexpansion
chcp 936 >nul
cd /d "%~dp0"
title CZXLanFile 打包

echo ============================================
echo   CZXLanFile 打包（onedir，产物在 dist 目录）
echo ============================================
echo.

echo [1/5] 检查 Python ...
set "PY=python"
python --version >nul 2>&1
if errorlevel 1 (
    py -3 --version >nul 2>&1
    if errorlevel 1 goto nopython
    set "PY=py -3"
)
%PY% --version
echo.

echo [2/5] 检查 PyInstaller ...
%PY% -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo     未安装，正在安装（需要联网，约 1 分钟）...
    %PY% -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple pyinstaller
    %PY% -m PyInstaller --version >nul 2>&1
    if errorlevel 1 goto nopip
)
%PY% -m PyInstaller --version
echo.

echo [3/5] 开始打包（1-3 分钟，别关窗口）...
if exist "CZXLanFile.spec" (
    %PY% -m PyInstaller --noconfirm --clean CZXLanFile.spec
) else (
    %PY% -m PyInstaller --noconfirm --clean --windowed --name CZXLanFile --icon appicon.ico ^
      --add-data "lanfile;lanfile" --add-data "assets;assets" ^
      --add-data "appicon.png;." --add-data "apk;apk" ^
      --exclude-module tkinter CZXLanFile.py
)
if errorlevel 1 goto buildfail
echo.

echo [4/5] 清理本机隐私数据（配对令牌/日志/手机共享/本机证书）...
call "%~dp0清理隐私.bat" "%~dp0dist\CZXLanFile" quiet
echo [5/5] 生成版本存证（SHA-256 指纹，留着将来举证）...
%PY% "%~dp0版本存证.py" "%~dp0dist\CZXLanFile"
echo.
echo.

if not exist "%~dp0dist\CZXLanFile\CZXLanFile.exe" goto buildfail
echo ============================================
echo   完成：%~dp0dist\CZXLanFile\CZXLanFile.exe
echo   分发时复制【整个 dist\CZXLanFile 文件夹】，不是单个 exe。
echo ============================================
echo 注意：
echo   1) 程序目录要可写（放桌面/文档，别放 C:\Program Files）
echo   2) 首次运行防火墙弹窗要勾“专用网络”
echo   3) 目标机器无需安装 Python
echo.
pause
exit /b 0

:nopython
echo.
echo [错误] 没找到 Python。请先安装 Python 3.10+，安装时勾选 "Add python.exe to PATH"。
echo        下载：https://www.python.org/downloads/windows/
echo.
pause
exit /b 1

:nopip
echo.
echo [错误] PyInstaller 安装失败。多半是网络或镜像问题，手动执行：
echo        %PY% -m pip install pyinstaller
echo        然后重新双击本文件。
echo.
pause
exit /b 1

:buildfail
echo.
echo [错误] 打包失败。把上面红色/最后的报错发我。
echo        常见原因：PySide6 没装好（%PY% -m pip install PySide6）、杀软锁住了 dist 目录、
echo        或者程序正在运行（先关掉 CZXLanFile）。
echo.
pause
exit /b 1
