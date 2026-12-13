"""Terminal colors, status output, spinners and downloads."""

from __future__ import annotations

import os
import re
import shutil
import sys
import threading
import time
import urllib.request

NORD = {
    "black": (46, 52, 64),
    "dark": (76, 86, 106),
    "white": (216, 222, 233),
    "blue": (129, 161, 193),
    "deep": (94, 129, 172),
    "teal": (136, 192, 208),
    "red": (191, 97, 106),
    "orange": (208, 135, 112),
    "yellow": (235, 203, 139),
    "green": (163, 190, 140),
    "purple": (180, 142, 173),
}

COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def style(text, color=None, bold=False, dim=False):
    if not COLOR:
        return str(text)
    codes = []
    if color is not None:
        r, g, b = color
        codes.append(f"38;2;{r};{g};{b}")
    if bold:
        codes.append("1")
    if dim:
        codes.append("2")
    if not codes:
        return str(text)
    return "\033[" + ";".join(codes) + "m" + str(text) + "\033[0m"


def ok(msg):
    print(f"  {style('✔', NORD['green'])} {msg}")


def fail(msg):
    print(f"  {style('✘', NORD['red'])} {msg}")


def warn(msg):
    print(f"  {style('!', NORD['yellow'])} {msg}")


def info(msg):
    print(f"  {style('•', NORD['teal'])} {msg}")


def faint(msg):
    return style(msg, NORD["dark"])


def section(title):
    width = max(24, min(shutil.get_terminal_size((80, 24)).columns - 4, 72))
    print()
    print(f"  {style(title.upper(), NORD['teal'], bold=True)}")
    print(f"  {faint('─' * width)}")


def _box_banner(title, subtitle, width):
    border = "─" * width
    print()
    print(style("╭" + border + "╮", NORD["deep"]))
    print(
        style("│", NORD["deep"])
        + " "
        + style(title, NORD["white"], bold=True)
        + " " * (width - len(title) - 2)
        + style("│", NORD["deep"])
    )
    print(
        style("│", NORD["deep"])
        + " "
        + style(subtitle, NORD["teal"])
        + " " * (width - len(subtitle) - 2)
        + style("│", NORD["deep"])
    )
    print(style("╰" + border + "╯", NORD["deep"]))


# BLADE wordmark, rendered with block and box-drawing characters.
BLADE_ART = [
    " ██████╗ ██╗      █████╗ ██████╗ ███████╗",
    " ██╔══██╗██║     ██╔══██╗██╔══██╗██╔════╝",
    " ██████╔╝██║     ███████║██║  ██║█████╗  ",
    " ██╔══██╗██║     ██╔══██║██║  ██║██╔══╝  ",
    " ██████╔╝███████╗██║  ██║██████╔╝███████╗",
    " ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═════╝ ╚══════╝",
]

BLADE_COLORS = [
    (232, 238, 255),
    (198, 214, 248),
    NORD["blue"],
    NORD["blue"],
    NORD["purple"],
    (166, 133, 192),
]


def _art_banner(title, subtitle):
    print()
    for line, color in zip(BLADE_ART, BLADE_COLORS):
        print(f"  {style(line, color, bold=True)}")

    print()
    print(f"  {style(title, NORD['white'], bold=True)}")
    print(f"  {style(subtitle, NORD['teal'])}")


def banner(title="Blade's Dotfiles · Installer", subtitle="zsh · starship · neovim · kitty · eza · fzf"):
    width = shutil.get_terminal_size((80, 24)).columns
    if width >= len(BLADE_ART[0]) + 7:
        _art_banner(title, subtitle)
    else:
        _box_banner(title, subtitle, max(40, min(width - 4, 72)))


def kv(key, value):
    print(f"  {style(key.ljust(16), NORD['dark'])} {style(value, NORD['white'])}")


def print_dep_table(deps):
    header = f"{'#':>2}  {'STATUS':<11} {'DEPENDENCY':<30} DETAIL"
    print(f"  {faint(header)}")
    print(f"  {faint('─' * 72)}")
    for index, dep in enumerate(deps, 1):
        installed = dep.is_installed()
        if installed:
            status, color = "installed", NORD["green"]
        elif dep.optional:
            status, color = "optional", NORD["yellow"]
        else:
            status, color = "missing", NORD["red"]
        detail = dep.detail()
        if len(detail) > 34:
            detail = "…" + detail[-33:]
        print(
            f"  {index:>2}  {style(status.ljust(11), color)} "
            f"{dep.name:<30} {faint(detail)}"
        )


def choose_deps(missing):
    print()
    for index, dep in enumerate(missing, 1):
        label = dep.name + (" (optional)" if dep.optional else "")
        print(f"    {index:>2}. {label}")
    hint = "numbers separated by commas, 'a' for all, Enter to skip"
    print(f"\n  {faint(hint)}")
    try:
        raw = input("  Select: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return []
    if raw in ("a", "all"):
        return list(missing)
    chosen = []
    for part in re.split(r"[\s,]+", raw):
        if part.isdigit():
            idx = int(part) - 1
            if 0 <= idx < len(missing):
                chosen.append(missing[idx])
    return chosen


def confirm(prompt, default=True):
    suffix = " [Y/n]" if default else " [y/N]"
    try:
        answer = input(f"  {style(prompt + suffix, NORD['teal'])} ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    if not answer:
        return default
    return answer in ("y", "yes")



class Spinner:
    FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def __init__(self, text):
        self.text = text
        self._stop = None
        self._thread = None
        self._start = 0.0

    def __enter__(self):
        self._start = time.monotonic()
        if not sys.stdout.isatty():
            print(f"  {style('•', NORD['teal'])} {self.text}...")
            return self
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()
        return self

    def _spin(self):
        i = 0
        while not self._stop.is_set():
            elapsed = time.monotonic() - self._start
            frame = self.FRAMES[i % len(self.FRAMES)]
            sys.stdout.write(
                f"\r  {style(frame, NORD['teal'])} {self.text} "
                f"{faint(f'({elapsed:4.1f}s)')}\033[K"
            )
            sys.stdout.flush()
            i += 1
            time.sleep(0.08)

    def __exit__(self, *_exc):
        if self._thread is not None:
            self._stop.set()
            self._thread.join()
            sys.stdout.write("\r\033[K")
            sys.stdout.flush()
        return False


def human_size(num):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if num < 1024:
            return f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TiB"


def download(url, dest, label):
    """Download a URL with a simple progress bar (when on a TTY)."""
    request = urllib.request.Request(url, headers={"User-Agent": "dots-installer"})
    try:
        response = urllib.request.urlopen(request, timeout=90)
    except Exception as exc:  # noqa: BLE001 - surface a friendly error
        from util import InstallError

        raise InstallError(f"could not download {label}: {exc}") from exc

    with response, open(dest, "wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        if not sys.stdout.isatty():
            print(f"  {style('•', NORD['teal'])} Downloading {label}...")
            shutil.copyfileobj(response, handle)
            return
        while True:
            chunk = response.read(64 * 1024)
            if not chunk:
                break
            handle.write(chunk)
            done += len(chunk)
            if total:
                pct = done / total * 100
                width = 28
                filled = int(width * pct / 100)
                bar = "█" * filled + "░" * (width - filled)
                sys.stdout.write(
                    f"\r  {style(bar, NORD['teal'])} {pct:5.1f}% "
                    f"{faint(human_size(done))}/{human_size(total)}\033[K"
                )
                sys.stdout.flush()
        sys.stdout.write("\r\033[K")
        sys.stdout.flush()
