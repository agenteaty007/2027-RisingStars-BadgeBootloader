@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 setup_env.py) else (python setup_env.py)
pause
