@echo off
setlocal enabledelayedexpansion
chcp 936 >nul
set "TARGET=%~1"
if "%TARGET%"=="" set "TARGET=%~dp0."
echo 清理隐私数据：%TARGET%
echo.

set "N=0"
for %%F in (config.json devices.json) do (
    if exist "%TARGET%\%%F" (
        del /q "%TARGET%\%%F" >nul 2>&1
        echo   - 已删 %%F（含本机设备名、配对令牌）
        set /a N+=1
    )
)
for %%D in (logs phone_shares 电脑共享 trash certs __pycache__ build) do (
    if exist "%TARGET%\%%D" (
        rd /s /q "%TARGET%\%%D" >nul 2>&1
        echo   - 已删 %%D\
        set /a N+=1
    )
)
for /d %%D in ("%TARGET%\lanfile\__pycache__") do (
    rd /s /q "%%D" >nul 2>&1
    echo   - 已删 lanfile\__pycache__\
    set /a N+=1
)
if exist "%TARGET%\*.pyc" (
    del /q "%TARGET%\*.pyc" >nul 2>&1
    echo   - 已删 *.pyc
    set /a N+=1
)
if exist "%TARGET%\*.log" (
    del /q "%TARGET%\*.log" >nul 2>&1
    echo   - 已删 *.log
    set /a N+=1
)

echo.
if "%N%"=="0" (
    echo   没有需要清理的东西，目录是干净的。
) else (
    echo   共清理 %N% 项。config.json 里的设备令牌、logs 里的 IP 记录、
    echo   phone_shares 里的手机文件、certs 里的本机私钥都已不在。
)
if "%~2"=="quiet" exit /b 0
echo.
pause
exit /b 0
