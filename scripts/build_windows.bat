@echo off
rem EU4 Casualties Table - Windows build launcher (double-click or call from CLI)
rem All arguments are forwarded to build_windows.ps1, e.g.:
rem   build_windows.bat -Debug        build debug version (console visible)
rem   build_windows.bat -SkipAssets   skip copying assets into output
rem NOTE: keep this file CRLF + ASCII-only, cmd.exe misparses LF/UTF-8 batch files.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_windows.ps1" %*
pause
