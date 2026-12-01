@echo off
setlocal
set /p "SST_INSTALL_DEST=Enter absolute path to an empty dedicated SST folder: "
if not defined SST_INSTALL_DEST exit /b
start "" "%~dp0SteamStrictTracker.exe" --install-custom
