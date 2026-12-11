#!/bin/sh
# Days since the root filesystem was created / the OS was installed.
# Uses GNU stat on Linux and BSD stat on macOS/BSD, with a fallback when the
# filesystem does not expose a birth time.

case "$(uname -s)" in
    Darwin|FreeBSD|NetBSD|OpenBSD)
        t=$(stat -f %B / 2>/dev/null)
        ;;
    *)
        t=$(stat -c %W / 2>/dev/null)
        # %W is 0 when the filesystem has no birth time; fall back to ctime.
        case "$t" in
            ''|*[!0-9]*|0) t=$(stat -c %Y / 2>/dev/null) ;;
        esac
        ;;
esac

case "$t" in
    ''|*[!0-9]*) echo unknown; exit 0 ;;
esac

if [ "$t" -le 0 ]; then
    echo unknown
    exit 0
fi

echo "$(( ( $(date +%s) - t ) / 86400 )) days"
