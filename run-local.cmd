@echo off
cd /d "%~dp0"
if not exist USB-Power-MCP.exe (
  powershell.exe -NoProfile -File build-local.ps1
  if errorlevel 1 exit /b 1
)
start "" "USB-Power-MCP.exe"
