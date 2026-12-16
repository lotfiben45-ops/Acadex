@echo off
setlocal
cd /d "%~dp0"
set "APP_URL=http://127.0.0.1:8000/"

curl.exe --silent --fail --max-time 2 "%APP_URL%" >nul 2>&1
if not errorlevel 1 goto open_app

where python >nul 2>&1
if errorlevel 1 (
    echo Python was not found in PATH.
    echo Install Python or add it to PATH, then run this file again.
    pause
    exit /b 1
)

echo Starting GeoCampus server...
start "GeoCampus server" /D "%~dp0" cmd /k python server.py

for /L %%I in (1,1,30) do (
    curl.exe --silent --fail --max-time 2 "%APP_URL%" >nul 2>&1
    if not errorlevel 1 goto open_app
    timeout /t 1 /nobreak >nul
)

echo GeoCampus did not respond at %APP_URL%.
echo Check the server window for startup errors.
pause
exit /b 1

:open_app
set "FIREFOX="
for /f "delims=" %%F in ('where firefox.exe 2^>nul') do if not defined FIREFOX set "FIREFOX=%%F"
if not defined FIREFOX if exist "%ProgramFiles%\Mozilla Firefox\firefox.exe" set "FIREFOX=%ProgramFiles%\Mozilla Firefox\firefox.exe"
if not defined FIREFOX if exist "%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe" set "FIREFOX=%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe"
if not defined FIREFOX if exist "%LOCALAPPDATA%\Programs\Mozilla Firefox\firefox.exe" set "FIREFOX=%LOCALAPPDATA%\Programs\Mozilla Firefox\firefox.exe"

if defined FIREFOX (
    start "" "%FIREFOX%" "%APP_URL%"
) else (
    start "" "%APP_URL%"
)
exit /b 0
