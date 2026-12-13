#!/usr/bin/env python3
"""
Blade's Dotfiles installer.

Detects the Linux distribution, picks the right package manager, checks every
dependency and installs the missing ones one by one, then links the dotfiles.

Usage:
    ./install/install.sh                 # interactive install
    ./install/install.sh --check         # only show status
    ./install/install.sh --yes           # non-interactive (install missing + link configs)
    ./install/install.sh --config-only   # only link/copy dotfiles
    ./install/install.sh --help
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import sys

import ui
from configs import install_configs, print_config_table
from deps import build_deps
from installer import Installer
from system import PackageManager, detect_distro, detect_pm
from ui import (
    NORD,
    banner,
    choose_deps,
    confirm,
    fail,
    faint,
    info,
    kv,
    ok,
    print_dep_table,
    section,
    style,
    warn,
)

# ---------------------------------------------------------------------------
# Filtering / CLI
# ---------------------------------------------------------------------------
ALIASES = {
    "nvim": "neovim",
    "omz": "oh-my-zsh",
    "ohmyzsh": "oh-my-zsh",
    "font": "nerd-font",
    "nerdfont": "nerd-font",
    "node": "nodejs",
    "rg": "ripgrep",
}


def parse_key_list(raw):
    keys = set()
    for item in re.split(r"[\s,]+", raw or ""):
        item = item.strip().lower()
        if item:
            keys.add(ALIASES.get(item, item))
    return keys


def filter_deps(deps, only, skip):
    only_keys = parse_key_list(only)
    skip_keys = parse_key_list(skip)
    result = []
    for dep in deps:
        if only_keys and dep.key not in only_keys:
            continue
        if dep.key in skip_keys:
            continue
        result.append(dep)
    return result


def parse_args():
    parser = argparse.ArgumentParser(
        description="Interactive installer for Blade's dotfiles environment.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Dependency keys:\n  "
            + ", ".join(dep.key for dep in build_deps())
            + "\n\nExamples:\n"
            "  ./install/install.sh --check\n"
            "  ./install/install.sh --yes\n"
            "  ./install/install.sh --only eza,fzf\n"
            "  ./install/install.sh --skip nerd-font,nodejs\n"
        ),
    )
    parser.add_argument("--check", action="store_true", help="only show status and exit")
    parser.add_argument("-y", "--yes", action="store_true", help="assume yes (non-interactive)")
    parser.add_argument("--copy", action="store_true", help="copy dotfiles instead of symlinking")
    parser.add_argument("--no-config", action="store_true", help="do not install dotfiles")
    parser.add_argument("--config-only", action="store_true", help="only install dotfiles")
    parser.add_argument("--dry-run", action="store_true", help="show what would be done")
    parser.add_argument("--no-sudo", action="store_true", help="never run sudo")
    parser.add_argument("--no-color", action="store_true", help="disable colors")
    parser.add_argument("--only", metavar="DEPS", help="comma-separated dependency keys to consider")
    parser.add_argument("--skip", metavar="DEPS", default="", help="comma-separated dependency keys to skip")
    parser.add_argument("--list-deps", action="store_true", help="list dependency keys and exit")
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    args = parse_args()
    if args.no_color:
        ui.COLOR = False

    banner()

    if args.list_deps:
        section("Dependency keys")
        for dep in build_deps():
            tag = "optional" if dep.optional else "required"
            print(f"  {dep.key:<24} {faint(tag)}")
        return 0

    distro = detect_distro()
    pm_key = detect_pm(distro)
    pm = PackageManager(pm_key, dry_run=args.dry_run, no_sudo=args.no_sudo) if pm_key else None
    installer = Installer(args, distro, pm)

    section("System")
    kv("Distro", distro.pretty)
    kv("Architecture", platform.machine())
    kv("Package manager", pm.label if pm else "not detected")
    kv("sudo", "available" if os.geteuid() == 0 or shutil.which("sudo") else "missing")

    deps = filter_deps(build_deps(), args.only, args.skip)
    if not deps:
        warn("No dependencies matched --only/--skip.")
        return 1

    section("Dependencies")
    print_dep_table(deps)

    missing_required = [dep for dep in deps if not dep.is_installed() and not dep.optional]
    missing_optional = [dep for dep in deps if not dep.is_installed() and dep.optional]

    if args.check:
        if not args.no_config:
            section("Dotfiles")
            print_config_table()
        return 0 if not missing_required else 1

    if not args.config_only:
        selected = []
        if missing_required:
            print()
            if args.yes or confirm(
                f"Install {len(missing_required)} missing required dependency(ies)?", True
            ):
                selected.extend(missing_required)
            else:
                selected.extend(choose_deps(missing_required))
        else:
            ok("All required dependencies are installed.")

        if missing_optional:
            names = ", ".join(dep.name for dep in missing_optional)
            print()
            if args.yes or confirm(
                f"Also install optional dependency(ies): {names}?", False
            ):
                selected.extend(missing_optional)

        if selected:
            installer.install_list(selected)
        installer.finish()

    if not args.no_config:
        install_configs(args)

    # Summary -------------------------------------------------------------
    section("Summary")
    if installer.installed:
        info("installed: " + ", ".join(dep.name for dep in installer.installed))
    if installer.failed:
        for dep, reason in installer.failed:
            fail(f"{dep.name}: {str(reason).splitlines()[0]}")
    if all(dep.is_installed() for dep in deps):
        ok("Every dependency is present.")

    print()
    if installer.failed:
        print(
            "  "
            + style("Finished with errors.", NORD["red"], bold=True)
            + " Re-run the installer to retry."
        )
        return 1
    print(
        "  "
        + style("Done.", NORD["green"], bold=True)
        + " Open a new terminal or run "
        + style("exec zsh", NORD["teal"], bold=True)
        + "."
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  Cancelled.")
        sys.exit(130)
