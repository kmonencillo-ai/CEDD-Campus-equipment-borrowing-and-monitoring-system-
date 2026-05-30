@echo off
cd /d "%~dp0"
set /p RFID_PORT=Enter RFID COM port (example COM3, leave blank to use saved System Settings port): 
if "%RFID_PORT%"=="" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_system_with_rfid.ps1"
) else (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_system_with_rfid.ps1" -RfidPort "%RFID_PORT%"
)
pause
