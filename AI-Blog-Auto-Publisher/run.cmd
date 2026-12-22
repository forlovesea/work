@echo off
cd /d "%~dp0"
if exist "dist\BlogStudio\BlogStudio.exe" (
 start "" "dist\BlogStudio\BlogStudio.exe"
) else (
 python main.py
)
