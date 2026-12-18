@echo off
chcp 936 >nul
title ¼ÇÒä¹ÜÀíÆ÷
cd /d "%~dp0"
where pythonw >/dev/null 2>&1 && (start "" pythonw "%~dp0server.py" & exit /b)
python "%~dp0server.py"
pause
