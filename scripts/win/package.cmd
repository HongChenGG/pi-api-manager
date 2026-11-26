@echo off
setlocal EnableExtensions
cd /d "%~dp0\..\.."

echo ==========================================
echo   pi Manager - Build EXE (Windows)
echo ==========================================
echo.

set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)

if not defined PY (
  echo [ERROR] Python not found
  pause
  exit /b 1
)

echo [1/5] Python:
%PY% --version
echo.

echo [2/5] Install deps...
%PY% -m pip install -U pip pyinstaller customtkinter
if errorlevel 1 (
  echo [ERROR] pip failed
  pause
  exit /b 1
)
echo.

echo [3/5] Clean old build...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "*.spec" del /q "*.spec"
echo.

echo [4/5] Build...
%PY% -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "pi-Manager" ^
  --collect-data customtkinter ^
  --add-data "api_manager.py;." ^
  --add-data "extension_manager.py;." ^
  --add-data "pi_paths.py;." ^
  --add-data "ui_theme.py;." ^
  --add-data "dialogs.py;." ^
  --add-data "pages.py;." ^
  --add-data "session_manager.py;." ^
  --add-data "platform_util.py;." ^
  main.py

if errorlevel 1 (
  echo [ERROR] build failed
  pause
  exit /b 1
)
echo.

echo [5/5] Done
echo Output: %cd%\dist\pi-Manager.exe
if exist "dist\pi-Manager.exe" (
  echo.
  echo Build successful!
  explorer /select,"%cd%\dist\pi-Manager.exe"
) else (
  echo [WARNING] EXE not found in dist folder
)
pause
