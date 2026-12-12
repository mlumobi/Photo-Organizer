@echo off
setlocal DisableDelayedExpansion
set "APP_DIR=%~dp0"
set "VENV_PYTHON=%APP_DIR%.venv\Scripts\python.exe"
set "CHECK_PYTHON=import sys, tkinter; raise SystemExit(sys.version_info < (3, 10))"
set "PYTHON_ARGS="

if not exist "%VENV_PYTHON%" goto :system_python
"%VENV_PYTHON%" -c "%CHECK_PYTHON%" >nul 2>&1
if errorlevel 1 goto :system_python
set "PYTHON=%VENV_PYTHON%"
goto :dependencies

:system_python
set "PYTHON=python"
python -c "%CHECK_PYTHON%" >nul 2>&1
if not errorlevel 1 goto :dependencies
set "PYTHON=py"
set "PYTHON_ARGS=-3"
py -3 -c "%CHECK_PYTHON%" >nul 2>&1
if not errorlevel 1 goto :dependencies
echo Photo Organizer requires Python 3.10 or later with Tcl/Tk.
goto :failed

:dependencies
"%PYTHON%" %PYTHON_ARGS% -c "import PIL; raise SystemExit(int(PIL.__version__.split('.')[0]) < 10)" >nul 2>&1
if not errorlevel 1 goto :run
if "%PYTHON%"=="%VENV_PYTHON%" goto :install
if exist "%APP_DIR%.venv" (
    echo The existing .venv cannot run Photo Organizer. Use a working Python with Pillow or repair .venv.
    goto :failed
)
echo Setting up Photo Organizer for the first time...
"%PYTHON%" %PYTHON_ARGS% -m venv "%APP_DIR%.venv"
if errorlevel 1 goto :failed
set "PYTHON=%VENV_PYTHON%"
set "PYTHON_ARGS="

:install
"%PYTHON%" -m pip install -r "%APP_DIR%requirements.txt"
if errorlevel 1 goto :failed

:run
"%PYTHON%" %PYTHON_ARGS% "%APP_DIR%photo_organizer.py" %*
if errorlevel 1 goto :failed
exit /b 0

:failed
echo Photo Organizer could not start or reported an error.
if "%~1"=="" pause
exit /b 1
