#!/bin/sh
# Thin launcher kept so `./install.sh` still works.
# The actual installer is install.py (Python 3, standard library only).
set -e

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if command -v python3 >/dev/null 2>&1; then
    exec python3 "$DIR/install.py" "$@"
elif command -v python >/dev/null 2>&1; then
    exec python "$DIR/install.py" "$@"
else
    echo "Python 3 is required to run this installer." >&2
    exit 1
fi
