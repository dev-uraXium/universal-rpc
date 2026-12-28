@echo off
setlocal
cd /d "%~dp0"
title Universal RPC - Installer
set PY=python
%PY% --version >nul 2>&1 || set PY=py
%PY% --version >nul 2>&1 || (echo Python not found. Install Python 3.10+ from python.org and tick "Add to PATH". & pause & exit /b 1)

echo.
echo  [1/4] Stopping any old copy...
taskkill /im UniversalRPC.exe /f >nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process | ? { $_.Name -like 'python*' -and ($_.CommandLine -like '*UniversalRPC*main.py*' -or $_.CommandLine -like '*UniversalRPC*ui.py*') } | %% { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Universal RPC.lnk" >nul 2>&1

echo  [2/4] Installing dependencies...
%PY% -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller || goto fail

echo  [3/4] Building UniversalRPC.exe (takes ~1 min)...
%PY% -m PyInstaller --noconfirm --clean --log-level WARN --onefile --windowed --name UniversalRPC ^
  --icon app.ico --hidden-import pystray._win32 --hidden-import win32timezone ui.py || goto fail

echo  [4/4] Installing...
set DEST=%LOCALAPPDATA%\Programs\UniversalRPC
if not exist "%DEST%" mkdir "%DEST%"
copy /y dist\UniversalRPC.exe "%DEST%\UniversalRPC.exe" >nul || goto fail
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; foreach($p in @([Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('Desktop'))){ $s=$w.CreateShortcut($p+'\Universal RPC.lnk'); $s.TargetPath='%DEST%\UniversalRPC.exe'; $s.WorkingDirectory='%DEST%'; $s.Save() }"
rmdir /s /q build >nul 2>&1

echo.
echo  Done! Universal RPC is in your Start menu and on your Desktop.
start "" "%DEST%\UniversalRPC.exe"
timeout /t 4 >nul
exit /b 0

:fail
echo.
echo  Something went wrong - scroll up for the error.
pause
exit /b 1
