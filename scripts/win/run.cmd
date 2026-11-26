@echo off
setlocal EnableExtensions
cd /d "%~dp0\..\.."

:: Try py launcher first, then python
set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)

if not defined PY (
  echo [ERROR] Python not found. Please install Python or add it to PATH.
  pause
  exit /b 1
)

:: Ensure customtkinter is installed
%PY% -c "import customtkinter" >nul 2>nul
if errorlevel 1 (
  echo [INFO] customtkinter not found, installing...
  %PY% -m pip install -U customtkinter
  if errorlevel 1 (
    echo [ERROR] Failed to install customtkinter
    pause
    exit /b 1
  )
  echo.
)

:: Run
%PY% main.py
if errorlevel 1 pause
