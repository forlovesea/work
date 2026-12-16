
@echo off
setlocal
cd /d "%~dp0"

set "PYTHON=.venv_release\Scripts\python.exe"

echo ========================================
echo 48V CAN Simulator Release Build
echo Protocol : Rev 0.3
echo Platform : Windows x64
echo ========================================

if not exist "%PYTHON%" (
    py -3.11 -m venv .venv_release
    if errorlevel 1 goto fail
)

echo [1/4] Installing dependencies...

"%PYTHON%" -m pip install pyinstaller pyserial
if errorlevel 1 goto fail

echo [2/4] Checking Python sources...

"%PYTHON%" -m py_compile rectifier_sim.py battery_sim.py ui_common.py can_log.py slcan_transport.py
if errorlevel 1 goto fail

echo [3/4] Building Rectifier Simulator...

"%PYTHON%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "Rectifier_CAN_Simulator" ^
    --icon "icons\rectifier.ico" ^
    --add-data "icons:icons" ^
    --hidden-import serial.tools.list_ports_windows ^
    rectifier_sim.py

if errorlevel 1 goto fail

echo [4/4] Building Battery Simulator...

"%PYTHON%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "Battery_CAN_Simulator" ^
    --icon "icons\battery.ico" ^
    --add-data "icons:icons" ^
    --hidden-import serial.tools.list_ports_windows ^
    battery_sim.py

if errorlevel 1 goto fail

echo ========================================
echo RELEASE BUILD SUCCESS
echo Output : %CD%\dist
echo ========================================

explorer "%CD%\dist"
pause
exit /b 0

:fail
echo ========================================
echo RELEASE BUILD FAILED
echo ========================================
pause
exit /b 1
