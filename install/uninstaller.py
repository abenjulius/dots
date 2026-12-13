"""Remove the dotfiles that the installer linked or copied into $HOME."""

from __future__ import annotations

import shutil

from configs import CONFIGS, config_status
from paths import DOTS_DIR, HOME
from ui import NORD, confirm, fail, faint, info, ok, section, style, warn


def latest_backup(dest):
    """Return the newest `<name>.bak.<timestamp>` sibling, if there is one."""
    if not dest.parent.is_dir():
        return None
    backups = sorted(
        (item for item in dest.parent.glob(dest.name + ".bak.*")),
        key=lambda item: item.name,
    )
    return backups[-1] if backups else None


def points_into_repo(dest):
    if not dest.is_symlink():
        return False
    try:
        dest.resolve().relative_to(DOTS_DIR)
        return True
    except ValueError:
        return False


def plan(dest, *, force=False):
    """Decide what to do with one target.

    Returns (action, backup). Actions:
        unlink        managed symlink -> remove it
        remove        real file/dir (copy mode) -> remove it with --force
        restore       target missing but a backup exists -> restore the backup
        foreign-link  symlink to somewhere else -> leave it alone
        keep          real file/dir without --force -> leave it alone
        missing       nothing to do
    """
    backup = latest_backup(dest)
    if dest.is_symlink():
        if points_into_repo(dest):
            return "unlink", backup
        return "foreign-link", None
    if dest.exists():
        return ("remove" if force else "keep"), backup
    if backup is not None:
        return "restore", backup
    return "missing", None


def describe(action, backup):
    if action == "unlink":
        suffix = f", restore {backup.name}" if backup else ""
        return f"remove symlink{suffix}"
    if action == "remove":
        suffix = f", restore {backup.name}" if backup else ""
        return f"remove copy{suffix}"
    if action == "restore":
        return f"restore {backup.name}"
    if action == "foreign-link":
        return "skip (symlink does not point into this repo)"
    if action == "keep":
        return "skip (not a symlink; use --force)"
    return "nothing to remove"


def print_table(force):
    header = f"{'STATUS':<11} {'CONFIG':<30} ACTION"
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
        action, backup = plan(dest, force=force)
        print(
            f"  {style(status.ljust(11), color)} "
            f"{label:<30} {faint(describe(action, backup))}"
        )


def apply(dest, action, backup, *, restore_backups=True):
    if action == "restore":
        backup.rename(dest)
        return f"restored {backup.name}"
    if dest.is_symlink() or dest.is_file():
        dest.unlink()
    elif dest.exists():
        shutil.rmtree(dest)
    if restore_backups and backup is not None:
        backup.rename(dest)
        return f"removed and restored {backup.name}"
    return "removed"


def uninstall_configs(args):
    section("Dotfiles")
    print_table(args.force)

    results = []
    actions = []
    for label, rel_src, rel_dest in CONFIGS:
        dest = HOME / rel_dest
        action, backup = plan(dest, force=args.force)
        if action not in ("unlink", "remove", "restore"):
            continue
        actions.append((label, dest, action, backup))

    print()
    if not actions:
        ok("Nothing to remove.")
        return results

    if args.dry_run or args.check:
        for label, dest, action, backup in actions:
            print(f"  {faint('would ' + describe(action, backup).replace(', ', ' and '))} {label}")
        print()
        info(f"{len(actions)} target(s) would be removed.")
        return results

    from ui import confirm

    if not args.yes and not confirm(
        "Remove these dotfiles from your home directory?", False
    ):
        return results

    for label, dest, action, backup in actions:
        try:
            outcome = apply(dest, action, backup, restore_backups=not args.keep_backups)
            results.append((label, outcome))
            ok(f"{label}: {outcome}")
        except Exception as exc:  # noqa: BLE001
            fail(f"{label}: {exc}")
            results.append((label, f"failed: {exc}"))

    skipped = len(CONFIGS) - len(actions)
    if skipped:
        warn(f"{skipped} target(s) left untouched; see the table above.")
    return results
