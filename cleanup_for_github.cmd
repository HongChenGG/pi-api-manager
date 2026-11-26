@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo Cleaning for GitHub...
where py >nul 2>nul
if not errorlevel 1 (
  py -3 cleanup_for_github.py
) else (
  python cleanup_for_github.py
)
if errorlevel 1 (
  echo Fallback: manual delete...
  if exist build rd /s /q build
  if exist dist rd /s /q dist
  if exist __pycache__ rd /s /q __pycache__
  del /q pi-Extension-Manager.spec 2>nul
  del /q main_head_patch.txt 2>nul
  del /q build.bat 2>nul
  del /q build.ps1 2>nul
  del /q nuitka.bat 2>nul
  del /q package.bat 2>nul
  del /q run.bat 2>nul
  del /q README.txt 2>nul
  del /q 文件说明.txt 2>nul
)
echo.
echo Next:
echo   git init
echo   git add .
echo   git commit -m "Initial commit: pi Manager"
pause
