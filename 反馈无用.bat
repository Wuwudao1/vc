@echo off
chcp 65001 >nul
echo ========================================
echo    VC日报 - 提交"不感兴趣"反馈
echo ========================================
echo.
set /p id="请输入反馈ID: "
python src/main.py feedback not_interested %id%
echo.
echo 操作完成，按任意键退出...
pause >nul