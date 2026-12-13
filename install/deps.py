"""Dependency model and the list of tools this repository needs."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from paths import (
    LOCAL_BIN,
    LOCAL_FONTS,
    OMZ_DIR,
    OMZ_PLUGINS,
    SYSTEM_ZSH_PLUGINS,
    ZSH_SITE_FUNCTIONS,
)


@dataclass
class Dep:
    key: str
    name: str
    kind: str = "package"
    commands: tuple[str, ...] = ()
    paths: tuple[Path, ...] = ()
    detect: Callable[[], bool] | None = None
    packages: dict[str, str] = field(default_factory=dict)
    optional: bool = False
    repo: str = ""
    hint: str = ""

    def is_installed(self):
        if self.detect is not None:
            try:
                return bool(self.detect())
            except Exception:  # noqa: BLE001 - detection must never crash the scan
                return False
        if any(shutil.which(command) for command in self.commands):
            return True
        if any(path.exists() for path in self.paths):
            return True
        return False

    def detail(self):
        for command in self.commands:
            found = shutil.which(command)
            if found:
                return found
        for path in self.paths:
            if path.exists():
                return str(path)
        return "installed" if self.is_installed() else "missing"


def font_installed():
    if LOCAL_FONTS.exists():
        for item in LOCAL_FONTS.rglob("*"):
            name = item.name.lower()
            if item.is_file() and "jetbrainsmono" in name and "nerd" in name:
                return True
    if shutil.which("fc-list"):
        try:
            out = subprocess.run(
                ["fc-list", ":", "family"], capture_output=True, text=True, timeout=8
            ).stdout.lower()
            if "jetbrainsmono nerd" in out or "jetbrains mono nerd" in out:
                return True
        except Exception:  # noqa: BLE001
            pass
    return False


def plugin_installed(name):
    if (OMZ_PLUGINS / name).exists():
        return True
    if (SYSTEM_ZSH_PLUGINS / name).is_dir():
        return True
    if name == "zsh-completions" and (ZSH_SITE_FUNCTIONS / "_age").exists():
        return True
    return False


PLUGIN_REPOS = {
    "zsh-autosuggestions": "https://github.com/zsh-users/zsh-autosuggestions",
    "zsh-syntax-highlighting": "https://github.com/zsh-users/zsh-syntax-highlighting",
    "zsh-completions": "https://github.com/zsh-users/zsh-completions",
}

PLUGIN_PACKAGES = {
    "zsh-autosuggestions": {
        "pacman": "zsh-autosuggestions",
        "apt": "zsh-autosuggestions",
        "dnf": "zsh-autosuggestions",
        "brew": "zsh-autosuggestions",
    },
    "zsh-syntax-highlighting": {
        "pacman": "zsh-syntax-highlighting",
        "apt": "zsh-syntax-highlighting",
        "dnf": "zsh-syntax-highlighting",
        "brew": "zsh-syntax-highlighting",
    },
    "zsh-completions": {"pacman": "zsh-completions"},
}


def all_pms(package):
    return {
        "pacman": package,
        "apt": package,
        "dnf": package,
        "zypper": package,
        "apk": package,
        "xbps": package,
        "brew": package,
    }


def build_deps():
    def plugin(key, name):
        return Dep(
            key=key,
            name=name,
            kind="plugin",
            detect=lambda k=key: plugin_installed(k),
            packages=PLUGIN_PACKAGES[key],
            repo=PLUGIN_REPOS[key],
            hint="Loaded by Oh My Zsh from ~/.oh-my-zsh/custom/plugins",
        )

    return [
        Dep("zsh", "Zsh shell", commands=("zsh",), packages=all_pms("zsh")),
        Dep("git", "Git", commands=("git",), packages=all_pms("git")),
        Dep("curl", "curl", commands=("curl",), packages=all_pms("curl")),
        Dep(
            "neovim", "Neovim", commands=("nvim",),
            packages=all_pms("neovim"),
        ),
        Dep(
            "kitty", "Kitty terminal", commands=("kitty",),
            packages=all_pms("kitty"),
        ),
        Dep(
            "starship", "Starship prompt", kind="starship",
            commands=("starship",), paths=(LOCAL_BIN / "starship",),
            packages={
                "pacman": "starship", "apt": "starship", "dnf": "starship",
                "zypper": "starship", "brew": "starship",
            },
            hint="Falls back to the official binary in ~/.local/bin",
        ),
        Dep("eza", "eza (ls replacement)", commands=("eza",), packages=all_pms("eza")),
        Dep("fzf", "fzf (fuzzy finder)", commands=("fzf",), packages=all_pms("fzf")),
        Dep(
            "fastfetch", "Fastfetch (system info)",
            commands=("fastfetch",), packages=all_pms("fastfetch"),
        ),
        Dep("ripgrep", "ripgrep", commands=("rg",), packages=all_pms("ripgrep")),
        Dep(
            "fd", "fd (find replacement)", kind="fd",
            commands=("fd", "fdfind"),
            packages={
                "pacman": "fd", "apt": "fd-find", "dnf": "fd-find",
                "zypper": "fd", "apk": "fd", "xbps": "fd", "brew": "fd",
            },
            hint="On Debian/Ubuntu the binary is named fdfind; a fd symlink is created",
        ),
        Dep("unzip", "unzip", commands=("unzip",), packages=all_pms("unzip")),
        Dep(
            "oh-my-zsh", "Oh My Zsh", kind="omz",
            paths=(OMZ_DIR / "oh-my-zsh.sh",),
            hint="Cloned from github.com/ohmyzsh/ohmyzsh",
        ),
        plugin("zsh-autosuggestions", "zsh-autosuggestions"),
        plugin("zsh-syntax-highlighting", "zsh-syntax-highlighting"),
        plugin("zsh-completions", "zsh-completions"),
        Dep(
            "make", "make", commands=("make",), packages=all_pms("make"),
            optional=True, hint="Useful for building Neovim plugins",
        ),
        Dep(
            "nodejs", "Node.js / npm", commands=("node",),
            packages={
                "pacman": "nodejs", "apt": "nodejs", "dnf": "nodejs",
                "zypper": "nodejs", "apk": "nodejs", "xbps": "nodejs", "brew": "node",
            },
            optional=True, hint="Used by some Neovim LSP servers",
        ),
        Dep(
            "nerd-font", "JetBrainsMono Nerd Font", kind="font",
            detect=font_installed,
            packages={"pacman": "ttf-jetbrains-mono-nerd"},
            optional=True, hint="Required by the Kitty font settings",
        ),
    ]
