@echo off
if not exist "%~dp0dist\SvgDrawer\SvgDrawer.exe" (
  echo SvgDrawer.exe wurde nicht gefunden. Bitte zuerst build_windows.ps1 ausfuehren.
  pause
  exit /b 1
)
start "" "%~dp0dist\SvgDrawer\SvgDrawer.exe"
