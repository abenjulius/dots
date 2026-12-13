"""Dotfile targets, linking/copying and backups."""

from __future__ import annotations

import shutil
import time

from paths import DOTS_DIR, HOME
from ui import NORD, confirm, fail, faint, ok, section, style, warn

CONFIGS = [
    ("Zsh", ".zshrc", ".zshrc"),
    ("Starship", ".config/starship/starship.toml", ".config/starship.toml"),
    ("Fastfetch", ".config/fastfetch", ".config/fastfetch"),
    ("Kitty", ".config/kitty", ".config/kitty"),
    ("Neovim", ".config/nvim", ".config/nvim"),
    ("Theme", ".config/theme", ".config/theme"),
]


def config_status(src, dest):
    if dest.is_symlink() and dest.resolve() == src.resolve():
        return "linked"
    if dest.exists() or dest.is_symlink():
        return "present"
    return "missing"


def unique_path(path):
    if not path.exists() and not path.is_symlink():
        return path
    counter = 1
    while True:
        candidate = path.with_name(f"{path.name}.{counter}")
        if not candidate.exists() and not candidate.is_symlink():
            return candidate
        counter += 1


def print_config_table():
    header = f"{'STATUS':<11} {'CONFIG':<30} TARGET"
    print(f"  {faint(header)}")
    print(f"  {faint('─' * 72)}")
    for label, rel_src, rel_dest in CONFIGS:
        src = DOTS_DIR / rel_src
        dest = HOME / rel_dest
        status = config_status(src, dest)
        color = {
            "linked": NORD["green"],
            "present": NORD["yellow"],
            "missing": NORD["red"],
        }[status]
        print(
            f"  {style(status.ljust(11), color)} "
            f"{label:<30} {faint('~/' + rel_dest)}"
        )


def apply_config(src, dest, *, copy_mode, dry_run=False):
    if dest.is_symlink() and dest.resolve() == src.resolve():
        return "already linked"
    action = "copy" if copy_mode else "link"
    if dry_run:
        return f"would {action}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        dest.unlink()
    elif dest.exists():
        backup = unique_path(
            dest.with_name(dest.name + f".bak.{time.strftime('%Y%m%d-%H%M%S')}")
        )
        dest.rename(backup)
        warn(f"backed up {dest.name} → {backup.name}")
    if copy_mode:
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            shutil.copy2(src, dest)
        return "copied"
    dest.symlink_to(src, target_is_directory=src.is_dir())
    return "linked"


def install_configs(args):
    section("Dotfiles")
    print_config_table()
    if args.dry_run:
        print()
        for label, rel_src, _ in CONFIGS:
            print(f"  {faint('would apply')} {label}")
        return []
    if not args.yes and not confirm("Apply these dotfiles to your home directory?", True):
        return []
    results = []
    for label, rel_src, rel_dest in CONFIGS:
        src = DOTS_DIR / rel_src
        dest = HOME / rel_dest
        try:
            outcome = apply_config(src, dest, copy_mode=args.copy)
            results.append((label, outcome))
            ok(f"{label}: {outcome}")
        except Exception as exc:  # noqa: BLE001
            fail(f"{label}: {exc}")
            results.append((label, f"failed: {exc}"))
    return results
