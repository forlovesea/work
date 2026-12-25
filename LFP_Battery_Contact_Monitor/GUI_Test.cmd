@echo off
cd /d "%~dp0"
if exist "dist\LFP_GUI_KR\LFP_GUI_KR.exe" (
    start "" "dist\LFP_GUI_KR\LFP_GUI_KR.exe"
    exit /b
)
if exist "dist\LFP_GUI_Contact\LFP_GUI_Contact.exe" (
    start "" "dist\LFP_GUI_Contact\LFP_GUI_Contact.exe"
    exit /b
)
if exist "dist\LFP_GUI_LED\LFP_GUI_LED.exe" (
    start "" "dist\LFP_GUI_LED\LFP_GUI_LED.exe"
    exit /b
)
if exist "dist\LFP_GUI_Test\LFP_GUI_Test.exe" (
    start "" "dist\LFP_GUI_Test\LFP_GUI_Test.exe"
    exit /b
)
python gui_demo.py
if errorlevel 1 pause
