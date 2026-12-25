@echo off
rem Builds dist\Kris\Kris.exe
cd /d "%~dp0"
.venv\Scripts\python -m pip install pyinstaller
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name Kris --icon app\ui\icon.ico --add-data "app\ui;app\ui" --collect-submodules pynput --collect-submodules keyring launch.py
