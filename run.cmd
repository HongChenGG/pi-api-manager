@echo off
setlocal EnableExtensions
cd /d "%~dp0"

:: Try py launcher first, then python
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0main.py"
  if errorlevel 1 pause
  exit /b %errorlevel%
)

where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0main.py"
  if errorlevel 1 pause
  exit /b %errorlevel%
)

:: Try pyenv python directly
if exist "D:\tools\pyenv\pyenv-win\shims\python.bat" (
  call "D:\tools\pyenv\pyenv-win\shims\python.bat" "%~dp0main.py"
  if errorlevel 1 pause
  exit /b %errorlevel%
)

echo [ERROR] Python not found. Please install Python or add it to PATH.
pause
exit /b 1
