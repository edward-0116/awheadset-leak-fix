@echo off
rem Double-click to put the original AWHeadsetService.exe back.
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"%~dp0swap.ps1\" original'"
type "%~dp0swap.log"
pause
