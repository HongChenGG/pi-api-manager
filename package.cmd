@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ==========================================
echo   pi Manager - Build EXE (Windows)
echo   Usage: package.cmd        = onefile (single exe, slower start)
echo          package.cmd dir    = onedir  (folder, fastest start)
echo ==========================================
echo.

set "MODE=%~1"
if "%MODE%"=="" set "MODE=onefile"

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
%PY% -m pip install -U pip pyinstaller
if errorlevel 1 (
  echo [ERROR] pip failed
  pause
  exit /b 1
)
echo.

echo [3/5] Kill old instance + clean...
taskkill /f /im pi-Manager.exe >nul 2>nul
timeout /t 2 /nobreak >nul
:: Force-delete old exe to avoid PermissionError
if exist "dist\pi-Manager.exe" (
  del /f /q "dist\pi-Manager.exe" 2>nul
  if exist "dist\pi-Manager.exe" (
    echo Old exe locked by system, trying move...
    move /y "dist\pi-Manager.exe" "dist\pi-Manager.old.exe" >nul 2>nul
  )
)
if exist "dist\pi-Manager" rmdir /s /q "dist\pi-Manager"
if exist "build" rmdir /s /q "build"
if exist "*.spec" del /q "*.spec"
echo.

echo [4/5] Build (%MODE% mode)...
if /i "%MODE%"=="dir" (
  %PY% -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --windowed ^
    --name "pi-Manager" ^
    --icon pi_manager.ico ^
    --collect-data customtkinter ^
    --exclude-module tkinter.test ^
    --exclude-module unittest ^
    --exclude-module pydoc ^
    --add-data "api_manager.py;." ^
    --add-data "extension_manager.py;." ^
    --add-data "pi_paths.py;." ^
    --add-data "ui_theme.py;." ^
    --add-data "nav_button.py;." ^
    --add-data "stats.py;." ^
    --add-data "dialogs.py;." ^
    --add-data "pages.py;." ^
    --add-data "session_manager.py;." ^
    --add-data "platform_util.py;." ^
    --add-data "pi_manager.ico;." ^
    main.py
) else (
  %PY% -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "pi-Manager" ^
    --icon pi_manager.ico ^
    --collect-data customtkinter ^
    --exclude-module tkinter.test ^
    --exclude-module unittest ^
    --exclude-module pydoc ^
    --add-data "api_manager.py;." ^
    --add-data "extension_manager.py;." ^
    --add-data "pi_paths.py;." ^
    --add-data "ui_theme.py;." ^
    --add-data "nav_button.py;." ^
    --add-data "stats.py;." ^
    --add-data "dialogs.py;." ^
    --add-data "pages.py;." ^
    --add-data "session_manager.py;." ^
    --add-data "platform_util.py;." ^
    --add-data "pi_manager.ico;." ^
    main.py
)

if errorlevel 1 (
  echo [ERROR] build failed
  pause
  exit /b 1
)
echo.

echo [5/5] Done
if /i "%MODE%"=="dir" (
  echo Output: %cd%\dist\pi-Manager\pi-Manager.exe
  if exist "dist\pi-Manager\pi-Manager.exe" (
    echo.
    echo Build successful!
    explorer /select,"%cd%\dist\pi-Manager\pi-Manager.exe"
  ) else (
    echo [WARNING] EXE not found in dist folder
  )
) else (
  echo Output: %cd%\dist\pi-Manager.exe
  if exist "dist\pi-Manager.exe" (
    echo.
    echo Build successful!
    explorer /select,"%cd%\dist\pi-Manager.exe"
  ) else (
    echo [WARNING] EXE not found in dist folder
  )
)
pause
