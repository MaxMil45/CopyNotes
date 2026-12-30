@echo off
where pythonw.exe >nul 2>&1
if errorlevel 1 (
    if /i "%~1"=="--check" exit /b 1
    echo CopyNotes needs Python 3.10 or newer with Tk. Add Python to PATH and try again.
    pause
    exit /b 1
)
pythonw.exe -c "import sys, tkinter; sys.exit(sys.version_info < (3, 10))"
if errorlevel 1 (
    if /i "%~1"=="--check" exit /b 1
    echo CopyNotes needs Python 3.10 or newer with Tk. Check your Python installation.
    pause
    exit /b 1
)
if /i "%~1"=="--check" exit /b 0
start "" pythonw.exe "%~dp0copynotes.pyw"
