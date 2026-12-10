@echo off
setlocal
if not exist "%~dp0node_modules\electron\dist\electron.exe" (
    echo The Raccoon Studio Electron runtime is missing.
    exit /b 1
)
start "" "%~dp0node_modules\electron\dist\electron.exe" "%~dp0."
