#!/usr/bin/env python3
"""
Blade's Dotfiles uninstaller.

Removes the symlinks (or copies) that the installer placed in your home
directory and restores the newest `.bak.<timestamp>` backup when one exists.
System packages, Oh My Zsh and fonts installed by the installer are kept.

Usage:
    ./install/uninstall.sh           # interactive uninstall
    ./install/uninstall.sh --check   # only show what would be removed
    ./install/uninstall.sh --yes     # non-interactive
    ./install/uninstall.sh --force   # also remove copied files/directories
    ./install/uninstall.sh --help
"""

from __future__ import annotations

import argparse
import sys

import ui
from paths import DOTS_DIR, HOME
from ui import banner, fail, faint, info, kv, ok, section, style
from uninstaller import uninstall_configs

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args():
    parser = argparse.ArgumentParser(
        description="Remove Blade's dotfiles from your home directory.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  ./install/uninstall.sh --check\n"
            "  ./install/uninstall.sh --yes\n"
            "  ./install/uninstall.sh --force --yes\n"
            "  ./install/uninstall.sh --keep-backups\n"
        ),
    )
    parser.add_argument("--check", action="store_true", help="only show status and exit")
    parser.add_argument("--dry-run", action="store_true", help="show what would be done")
    parser.add_argument("-y", "--yes", action="store_true", help="assume yes (non-interactive)")
    parser.add_argument("--force", action="store_true", help="also remove copied files/directories")
    parser.add_argument("--keep-backups", action="store_true", help="do not restore .bak backups")
    parser.add_argument("--no-color", action="store_true", help="disable colors")
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    args = parse_args()
    if args.no_color:
        ui.COLOR = False

    banner(
        title="Blade's Dotfiles · Uninstaller",
        subtitle="remove linked dotfiles · restore backups",
    )

    if not (args.check or args.dry_run):
        section("System")
        kv("Repository", str(DOTS_DIR))
        kv("Home", str(HOME))

    results = uninstall_configs(args)

    section("Summary")
    removed = [label for label, outcome in results if not outcome.startswith("failed:")]
    failed = [label for label, outcome in results if outcome.startswith("failed:")]
    if removed:
        info("removed: " + ", ".join(removed))
    for label, outcome in results:
        if outcome.startswith("failed:"):
            fail(f"{label}: {outcome}")
    if not results:
        if args.check or args.dry_run:
            ok("Nothing was changed.")
        else:
            ok("Nothing to remove.")
    print()
    print(
        "  "
        + faint("Packages, Oh My Zsh and fonts installed by the installer are left untouched.")
    )
    print()
    if failed:
        print("  " + style("Finished with errors.", ui.NORD["red"], bold=True))
        return 1
    print("  " + style("Done.", ui.NORD["green"], bold=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  Cancelled.")
        sys.exit(130)
