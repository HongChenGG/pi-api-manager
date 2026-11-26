@echo off
echo Killing explorer...
taskkill /f /im explorer.exe >nul 2>nul
timeout /t 2 /nobreak >nul

echo Deleting icon cache...
del /f /q "%LOCALAPPDATA%\Microsoft\Windows\Explorer\iconcache*.db" 2>nul
del /f /q "%LOCALAPPDATA%\Microsoft\Windows\Explorer\thumbcache*.db" 2>nul
del /f /q "%LOCALAPPDATA%\IconCache.db" 2>nul

echo Restarting explorer...
start explorer.exe

echo.
echo Done! Icon cache cleared.
echo Now look at pi-Manager.exe again - the icon should be the pi symbol.
pause
