#!/bin/sh
# Builds dist/Kris.app and the disk image dist/Kris-macos.dmg. Built on GitHub's Mac (.github/workflows/macos.yml);
# NOT YET USED on a real Mac.
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || ./setup.sh
.venv/bin/python -m pip install pyinstaller || exit 1
.venv/bin/pyinstaller --noconfirm --clean --windowed --name Kris --icon app/ui/icon.ico --add-data "app/ui:app/ui" \
  --collect-submodules pynput --collect-submodules keyring launch.py || exit 1
plist=dist/Kris.app/Contents/Info.plist
plutil -replace NSMicrophoneUsageDescription -string "Kris listens only while you dictate a task." "$plist"
plutil -replace NSAppleEventsUsageDescription -string "Kris controls apps to do the tasks you ask for." "$plist"
plutil -replace LSMinimumSystemVersion -string "14.0" "$plist"        # an older Mac says so instead of failing to open
codesign --force --deep --sign - dist/Kris.app || exit 1

# the usual Mac installer: open it, then drag Kris onto Applications
disk=$(mktemp -d)
cp -R dist/Kris.app "$disk/" && ln -s /Applications "$disk/Applications" || exit 1
for try in 1 2 3; do            # hdiutil sometimes finds the disk busy
  hdiutil create -volname Kris -srcfolder "$disk" -ov -format UDZO dist/Kris-macos.dmg && break
  [ "$try" = 3 ] && exit 1
  sleep 5
done
rm -rf "$disk"
echo "Built dist/Kris.app and dist/Kris-macos.dmg"
