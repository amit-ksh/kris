#!/bin/sh
# First-time setup for macOS (not yet tested on a Mac)
cd "$(dirname "$0")" || exit 1
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip && .venv/bin/python -m pip install -r requirements.txt && echo "Done. Start Kris with ./run.sh"
