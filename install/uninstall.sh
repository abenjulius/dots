#!/bin/sh
# Thin launcher: the actual uninstaller is uninstall.py (Python 3, standard library only).
set -e

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if command -v python3 >/dev/null 2>&1; then
    exec python3 "$DIR/uninstall.py" "$@"
elif command -v python >/dev/null 2>&1; then
    exec python "$DIR/uninstall.py" "$@"
else
    echo "Python 3 is required to run this uninstaller." >&2
    exit 1
fi
