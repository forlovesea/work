@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onedir --windowed --name BlogStudio --add-data "defaults.json;." --add-data "sceneids.txt;." --add-data "scenes;scenes" --hidden-import holidays.countries.south_korea --hidden-import keyring.backends.Windows --collect-data tzdata --exclude-module matplotlib --exclude-module numpy --exclude-module pandas --exclude-module scipy main.py
