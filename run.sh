#!/bin/sh
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || ./setup.sh
exec .venv/bin/python -m app
