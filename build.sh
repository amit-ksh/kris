#!/bin/sh
# Builds dist/Kris.app on macOS. NOT YET TESTED on a Mac.
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || ./setup.sh
.venv/bin/python -m pip install pyinstaller || exit 1
.venv/bin/pyinstaller --noconfirm --clean --windowed --name Kris --icon app/ui/icon.ico --add-data "app/ui:app/ui" \
  --collect-submodules pynput --collect-submodules keyring launch.py || exit 1
plist=dist/Kris.app/Contents/Info.plist
plutil -replace NSMicrophoneUsageDescription -string "Kris listens only while you dictate a task." "$plist"
plutil -replace NSAppleEventsUsageDescription -string "Kris controls apps to do the tasks you ask for." "$plist"
codesign --force --deep --sign - dist/Kris.app
echo "Built dist/Kris.app"
