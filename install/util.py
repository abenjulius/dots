"""Process helpers shared by the installer and uninstaller."""

from __future__ import annotations

import shlex
import subprocess
import textwrap

from ui import faint


class InstallError(Exception):
    pass


def run(cmd, *, dry_run=False, timeout=None):
    """Run a command, capture output, and raise InstallError on failure."""
    printable = " ".join(shlex.quote(str(c)) for c in cmd)
    if dry_run:
        print(f"      {faint(printable)}")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise InstallError(f"command not found: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise InstallError(f"`{printable}` timed out") from exc
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-6:]
        detail = "\n".join(tail) if tail else f"exit code {proc.returncode}"
        raise InstallError(f"`{printable}` failed:\n{textwrap.indent(detail, '        ')}")
    return proc
