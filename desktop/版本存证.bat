@echo off
chcp 936 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   版本存证：给 zip / apk / dist 算 SHA-256
echo ============================================
echo.
set PY=python
%PY% -c "import sys" >nul 2>nul
if errorlevel 1 set PY=py -3
%PY% -c "import sys" >nul 2>nul
if errorlevel 1 goto nopy
%PY% "版本存证.py" %*
echo.
pause
exit /b 0

:nopy
echo [错误] 没找到 Python。这个脚本要用打包用的那个 Python 跑。
pause
exit /b 1
