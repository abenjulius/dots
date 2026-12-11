#!/bin/sh
# Count pending package updates using whichever package manager is present.
# Only local metadata is consulted where possible, so new shells stay fast.

if command -v pacman >/dev/null 2>&1; then
    n=$(pacman -Qu 2>/dev/null | wc -l)
elif command -v apt-get >/dev/null 2>&1; then
    n=$(apt list --upgradable 2>/dev/null | grep -c '\[upgradable')
elif command -v dnf >/dev/null 2>&1; then
    n=$(dnf -q --cacheonly check-update 2>/dev/null | grep -cE '^[[:alnum:]]')
elif command -v zypper >/dev/null 2>&1; then
    n=$(zypper -q --no-refresh lu 2>/dev/null | grep -c '^v ')
elif command -v apk >/dev/null 2>&1; then
    n=$(apk version -l '<' 2>/dev/null | grep -c '<')
elif command -v xbps-install >/dev/null 2>&1; then
    n=$(xbps-install -un 2>/dev/null | wc -l)
elif command -v brew >/dev/null 2>&1; then
    n=$(brew outdated 2>/dev/null | wc -l)
else
    echo "unknown"
    exit 0
fi

n=$(printf '%s' "$n" | tr -d '[:space:]')
[ -z "$n" ] && n=0
if [ "$n" -eq 1 ] 2>/dev/null; then
    echo "1 package"
else
    echo "$n packages"
fi
