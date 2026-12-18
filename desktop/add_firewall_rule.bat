@echo off
chcp 65001 >nul
echo.
echo 正在为 成长虾局域网文件管家 添加 Windows 防火墙入站规则...
echo （需要管理员权限，如果提示拒绝请右键本文件选择"以管理员身份运行"）
echo.

netsh advfirewall firewall delete rule name="CZXLanFile TCP" >nul 2>nul
netsh advfirewall firewall delete rule name="CZXLanFile UDP" >nul 2>nul

netsh advfirewall firewall add rule name="CZXLanFile TCP" dir=in action=allow protocol=TCP localport=8765
netsh advfirewall firewall add rule name="CZXLanFile UDP" dir=in action=allow protocol=UDP localport=8766

if errorlevel 1 (
    echo.
    echo [失败] 添加规则失败，请右键"以管理员身份运行"本文件。
) else (
    echo.
    echo [成功] 已放行 TCP 8765（文件传输）和 UDP 8766（自动发现）。
    echo 如果手机仍然连不上，请检查是否连的是同一个 Wi-Fi（访客网络/AP 隔离会阻断）。
)
echo.
pause
