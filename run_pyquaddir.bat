@echo off
setlocal
chcp 65001 >nul
title PyQuadDir v3.3.0 4분할 파일 탐색기
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "CHECK_SYNTAX="
if /I "%AGY_SMOKE_TEST%"=="1" set "CHECK_SYNTAX=1"
if /I "%~1"=="--self-test" set "CHECK_SYNTAX=1"
if not defined CHECK_SYNTAX if exist "%~dp0dist\PyQuadDir.exe" goto executable
if not exist "%~dp0pyquaddir.py" (
    echo PyQuadDir source and executable are missing. Extract the complete package. 1>&2
    exit /b 2
)

set "PYCMD="
set "PYARGS="
if defined PYQUADDIR_PYTHON (
    if not exist "%PYQUADDIR_PYTHON%" (
        echo PYQUADDIR_PYTHON does not point to an existing Python executable. 1>&2
        exit /b 2
    )
    set "PYCMD=%PYQUADDIR_PYTHON%"
    goto source
)
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYCMD=%~dp0.venv\Scripts\python.exe"
    goto source
)
if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\python.exe" (
    set "PYCMD=%VIRTUAL_ENV%\Scripts\python.exe"
    goto source
)
py -3.11 -c "import sys" >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=py"
    set "PYARGS=-3.11"
    goto source
)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=python"
    goto source
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if not errorlevel 1 (
    set "PYCMD=py"
    set "PYARGS=-3"
    goto source
)
echo Python 3.11 or newer is required. See README.md for installation. 1>&2
exit /b 2

:source
if defined CHECK_SYNTAX goto syntax
"%PYCMD%" %PYARGS% -B "%~dp0pyquaddir.py" %*
exit /b %errorlevel%

:syntax
"%PYCMD%" %PYARGS% -B -c "import pathlib,sys; p=pathlib.Path(sys.argv[1]); compile(p.read_text(encoding='utf-8-sig'),str(p),'exec')" "%~dp0pyquaddir.py"
exit /b %errorlevel%

:executable
"%~dp0dist\PyQuadDir.exe" %*
exit /b %errorlevel%
