@echo off
setlocal
where py.exe >nul 2>&1
if errorlevel 1 goto python
py -3 -I -B "%~dp0Tools\core_desk.py"
goto check
:python
python -I -B "%~dp0Tools\core_desk.py"
:check
if not errorlevel 1 exit /b 0
echo Core Desk needs Python 3.10+ with Tk, and Git on PATH. See the error above.
pause
exit /b 1
