@chcp 65001 >nul
@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
title PyQuadDir
py -3.11 -c "import sys" >nul 2>nul
if errorlevel 1 goto generic
py -3.11 -B "%~dp0setup\launch.py" %*
goto finish

:generic
py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto path_python
py -3 -B "%~dp0setup\launch.py" %*
goto finish

:path_python
python -B "%~dp0setup\launch.py" %*

:finish
set "STATUS=%ERRORLEVEL%"
if not "%STATUS%"=="0" (
    echo PyQuadDir could not start. Check Python 3.11+ and logs\.
    pause
)
exit /b %STATUS%
