@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==========================================
echo   成长虾局域网文件管家 - 电脑端
echo ==========================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 没有检测到 Python。
    echo 请先安装 Python 3.9 或更高版本：https://www.python.org/downloads/
    echo 安装时务必勾选 "Add Python to PATH"。
    echo.
    pause
    exit /b 1
)

python -c "import PySide6" >nul 2>nul
if errorlevel 1 (
    echo 首次运行，正在安装界面组件 PySide6（约 100MB，需联网）...
    python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple --upgrade pip >nul 2>nul
    python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple PySide6
    if errorlevel 1 (
        echo.
        echo [提示] PySide6 安装失败，将改用命令行模式运行。
        echo 命令行模式一样可以被手机访问，只是没有图形窗口。
        echo.
        python CZXLanFile.py --headless
        pause
        exit /b
    )
)

echo 正在启动...
python CZXLanFile.py %*

if errorlevel 1 pause
endlocal
