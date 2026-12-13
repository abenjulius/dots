"""Filesystem paths shared by the installer and uninstaller."""

from __future__ import annotations

import os
from pathlib import Path

DOTS_DIR = Path(__file__).resolve().parents[1]
HOME = Path.home()
LOCAL_BIN = HOME / ".local" / "bin"
OMZ_DIR = HOME / ".oh-my-zsh"
OMZ_CUSTOM = OMZ_DIR / "custom"
OMZ_PLUGINS = OMZ_CUSTOM / "plugins"
LOCAL_FONTS = HOME / ".local" / "share" / "fonts"
SYSTEM_ZSH_PLUGINS = Path("/usr/share/zsh/plugins")
ZSH_SITE_FUNCTIONS = Path("/usr/share/zsh/site-functions")

# Make ~/.local/bin visible during this run (Starship fallback installs there).
if LOCAL_BIN.is_dir():
    os.environ["PATH"] = str(LOCAL_BIN) + os.pathsep + os.environ.get("PATH", "")
