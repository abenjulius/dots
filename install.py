#!/usr/bin/env python3
"""
Blade's Dotfiles installer.

Detects the Linux distribution, picks the right package manager, checks every
dependency and installs the missing ones one by one, then links the dotfiles.

Usage:
    ./install.py                 # interactive install
    ./install.py --check         # only show status
    ./install.py --yes           # non-interactive (install missing + link configs)
    ./install.py --config-only   # only link/copy dotfiles
    ./install.py --help
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
DOTS_DIR = Path(__file__).resolve().parent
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

# ---------------------------------------------------------------------------
# Colors / pretty output
# ---------------------------------------------------------------------------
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


def banner():
    width = max(56, min(shutil.get_terminal_size((80, 24)).columns - 4, 72))
    title = "Blade's Dotfiles · Installer"
    subtitle = "zsh · starship · neovim · kitty · eza · fzf"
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


def kv(key, value):
    print(f"  {style(key.ljust(16), NORD['dark'])} {style(value, NORD['white'])}")


# ---------------------------------------------------------------------------
# Process helpers
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Distribution + package manager detection
# ---------------------------------------------------------------------------
ARCH_IDS = {
    "arch", "manjaro", "endeavouros", "garuda", "artix", "arcolinux",
    "cachyos", "rebornos", "archcraft",
}
DEBIAN_IDS = {
    "debian", "ubuntu", "linuxmint", "pop", "kali", "raspbian",
    "elementary", "zorin", "neon", "mx", "devuan", "deepin", "peppermint",
}
FEDORA_IDS = {"fedora", "rhel", "centos", "rocky", "alma", "nobara", "ol"}
SUSE_IDS = {
    "opensuse", "opensuse-leap", "opensuse-tumbleweed", "suse", "sles", "sled",
}


@dataclass
class Distro:
    id: str
    name: str
    pretty: str
    version: str
    id_like: list[str]


def detect_distro():
    if platform.system() == "Darwin":
        return Distro("macos", "macOS", platform.platform(), platform.mac_ver()[0], [])
    data = {}
    os_release = Path("/etc/os-release")
    if os_release.exists():
        for line in os_release.read_text(errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip().strip('"').strip("'")
    distro_id = data.get("ID", "linux")
    name = data.get("NAME", distro_id)
    pretty = data.get("PRETTY_NAME") or name or platform.platform()
    id_like = data.get("ID_LIKE", "").split()
    return Distro(distro_id, name, pretty, data.get("VERSION_ID", ""), id_like)


def detect_pm(distro):
    if platform.system() == "Darwin":
        return "brew" if shutil.which("brew") else None
    ids = {distro.id.lower(), *(item.lower() for item in distro.id_like)}
    checks = [
        (ARCH_IDS, "pacman", "pacman"),
        (DEBIAN_IDS, "apt", "apt-get"),
        (FEDORA_IDS, "dnf", "dnf"),
        (SUSE_IDS, "zypper", "zypper"),
    ]
    for candidates, key, binary in checks:
        if ids & candidates and shutil.which(binary):
            return key
    if "alpine" in ids and shutil.which("apk"):
        return "apk"
    if "void" in ids and shutil.which("xbps-install"):
        return "xbps"
    for key, binary in (
        ("pacman", "pacman"),
        ("apt", "apt-get"),
        ("dnf", "dnf"),
        ("zypper", "zypper"),
        ("apk", "apk"),
        ("xbps", "xbps-install"),
        ("brew", "brew"),
    ):
        if shutil.which(binary):
            return key
    return None


@dataclass
class PMMeta:
    label: str
    install: list[str]
    update: list[str] | None = None
    root: bool = True


PM_DEFS = {
    "pacman": PMMeta("pacman (Arch/Manjaro)", ["pacman", "-S", "--needed", "--noconfirm"]),
    "apt": PMMeta("apt (Debian/Ubuntu)", ["apt-get", "install", "-y"], ["apt-get", "update", "-qq"]),
    "dnf": PMMeta("dnf (Fedora/RHEL)", ["dnf", "install", "-y"], ["dnf", "makecache", "-q"]),
    "zypper": PMMeta("zypper (openSUSE)", ["zypper", "install", "-y"]),
    "apk": PMMeta("apk (Alpine)", ["apk", "add"], ["apk", "update"]),
    "xbps": PMMeta("xbps (Void)", ["xbps-install", "-Sy"]),
    "brew": PMMeta("Homebrew (macOS)", ["brew", "install"], root=False),
}


class PackageManager:
    def __init__(self, key, *, dry_run=False, no_sudo=False):
        self.key = key
        self.meta = PM_DEFS[key]
        self.dry_run = dry_run
        self.no_sudo = no_sudo
        self._updated = False

    @property
    def label(self):
        return self.meta.label

    @property
    def requires_root(self):
        return self.meta.root

    def _wrap(self, cmd):
        if self.requires_root and os.geteuid() != 0:
            if self.no_sudo or not shutil.which("sudo"):
                raise InstallError(
                    "administrator access is required, but sudo is unavailable or disabled"
                )
            return ["sudo"] + cmd
        return cmd

    def install(self, packages):
        if self.meta.update and not self._updated:
            run(self._wrap(self.meta.update), dry_run=self.dry_run)
            self._updated = True
        run(self._wrap(self.meta.install + list(packages)), dry_run=self.dry_run)


# ---------------------------------------------------------------------------
# Dependency model
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Config files
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Installer
# ---------------------------------------------------------------------------
class Installer:
    def __init__(self, args, distro, pm):
        self.args = args
        self.distro = distro
        self.pm = pm
        self.sudo_ok = False
        self.installed = []
        self.failed = []

    # -- privileges --------------------------------------------------------
    def _needs_root(self, dep):
        if self.pm is None or not self.pm.requires_root:
            return False
        if dep.kind == "package":
            return True
        return bool(dep.packages.get(self.pm.key))

    def authenticate(self, deps):
        if self.args.dry_run:
            self.sudo_ok = True
            return True
        if os.geteuid() == 0:
            self.sudo_ok = True
            return True
        if self.pm is None or not self.pm.requires_root:
            self.sudo_ok = True
            return True
        needed = [dep for dep in deps if self._needs_root(dep)]
        if not needed:
            self.sudo_ok = True
            return True
        if self.args.no_sudo:
            warn("--no-sudo given: system packages will not be installed.")
            self.sudo_ok = False
            return False
        if not shutil.which("sudo"):
            warn("sudo is not available: system packages cannot be installed.")
            self.sudo_ok = False
            return False
        print()
        info("Administrator access is required for system packages.")
        print(f"  {faint('sudo will ask for your password once.')}")
        result = subprocess.run(["sudo", "-v"]).returncode
        self.sudo_ok = result == 0
        if not self.sudo_ok:
            warn("sudo authentication failed; system packages cannot be installed.")
        return self.sudo_ok

    # -- planning ----------------------------------------------------------
    def plan(self, dep):
        if dep.kind == "omz":
            return "git clone ohmyzsh/ohmyzsh"
        if dep.kind == "plugin":
            package = dep.packages.get(self.pm.key) if self.pm else None
            if package:
                return f"{self.pm.label}: {package}"
            return f"git clone {dep.repo}"
        if dep.kind == "starship":
            package = dep.packages.get(self.pm.key) if self.pm else None
            if package:
                return f"{self.pm.label}: {package} (or official binary)"
            return "official binary -> ~/.local/bin"
        if dep.kind == "font":
            package = dep.packages.get(self.pm.key) if self.pm else None
            if package:
                return f"{self.pm.label}: {package} (or Nerd Fonts release)"
            return "Nerd Fonts release -> ~/.local/share/fonts"
        package = dep.packages.get(self.pm.key) if self.pm else None
        return f"{self.pm.label}: {package}" if package else "no package mapping"

    # -- installing --------------------------------------------------------
    def install_list(self, deps):
        if not deps:
            return
        self.authenticate(deps)
        total = len(deps)
        for index, dep in enumerate(deps, 1):
            print()
            print(
                f"  {style(f'[{index}/{total}]', NORD['deep'], bold=True)} "
                f"{style(dep.name, NORD['white'], bold=True)}"
            )
            if self.args.dry_run:
                print(f"      {faint('would install')} {self.plan(dep)}")
                continue
            try:
                self.install_dep(dep)
                if dep.is_installed():
                    self.installed.append(dep)
                    ok("installed")
                else:
                    self.installed.append(dep)
                    warn("installed, but not detected yet (you may need a new shell)")
            except InstallError as exc:
                self.failed.append((dep, str(exc)))
                fail(str(exc))
            except Exception as exc:  # noqa: BLE001 - keep going with other deps
                self.failed.append((dep, repr(exc)))
                fail(f"unexpected error: {exc}")

    def install_dep(self, dep):
        if dep.is_installed():
            ok("already installed")
            return
        if dep.kind == "omz":
            self.install_omz()
        elif dep.kind == "plugin":
            self.install_plugin(dep)
        elif dep.kind == "starship":
            self.install_starship(dep)
        elif dep.kind == "font":
            self.install_font(dep)
        elif dep.kind == "fd":
            self.install_fd(dep)
        else:
            self.install_package(dep)

    def install_package(self, dep):
        if self.pm is None:
            raise InstallError("no supported package manager detected")
        package = dep.packages.get(self.pm.key)
        if not package:
            hint = f" ({dep.hint})" if dep.hint else ""
            raise InstallError(f"no {self.pm.label} package name known for {dep.name}{hint}")
        if self.pm.requires_root and not self.sudo_ok:
            raise InstallError("administrator access is required for this package")
        with Spinner(f"Installing {package} with {self.pm.label}"):
            self.pm.install([package])

    def install_omz(self):
        if (OMZ_DIR / "oh-my-zsh.sh").exists():
            return
        if not shutil.which("git"):
            raise InstallError("git is required to install Oh My Zsh")
        if OMZ_DIR.exists() and any(OMZ_DIR.iterdir()):
            raise InstallError(f"{OMZ_DIR} exists but is not a valid Oh My Zsh install")
        with Spinner("Cloning Oh My Zsh"):
            run(
                ["git", "clone", "--depth=1",
                 "https://github.com/ohmyzsh/ohmyzsh.git", str(OMZ_DIR)]
            )
        OMZ_PLUGINS.mkdir(parents=True, exist_ok=True)

    def install_plugin(self, dep):
        if dep.is_installed():
            ensure_plugin_link(dep.key)
            return
        package = dep.packages.get(self.pm.key) if self.pm else None
        if package and self.sudo_ok:
            try:
                self.install_package(dep)
            except InstallError as exc:
                warn(f"{str(exc).splitlines()[0]} — falling back to git")
        if dep.is_installed():
            ensure_plugin_link(dep.key)
            return
        if not shutil.which("git"):
            raise InstallError(f"git is required to install {dep.key}")
        dest = OMZ_PLUGINS / dep.key
        if dest.is_symlink() and not dest.exists():
            dest.unlink()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with Spinner(f"Cloning {dep.key}"):
            run(["git", "clone", "--depth=1", dep.repo, str(dest)])

    def install_starship(self, dep):
        if dep.is_installed():
            return
        package = dep.packages.get(self.pm.key) if self.pm else None
        if package and self.sudo_ok:
            try:
                self.install_package(dep)
                if dep.is_installed():
                    return
            except InstallError:
                warn("package install failed — using the official Starship binary")
        self._download_starship()

    def _download_starship(self):
        machine = platform.machine().lower()
        arch = {
            "x86_64": "x86_64", "amd64": "x86_64",
            "aarch64": "aarch64", "arm64": "aarch64",
        }.get(machine)
        if arch is None:
            raise InstallError(f"unsupported CPU architecture for Starship: {machine}")
        platform_part = "apple-darwin" if platform.system() == "Darwin" else "unknown-linux-musl"
        url = (
            "https://github.com/starship/starship/releases/latest/download/"
            f"starship-{arch}-{platform_part}.tar.gz"
        )
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "starship.tar.gz"
            download(url, archive, "Starship")
            with tarfile.open(archive) as tar:
                member = tar.getmember("starship")
                source = tar.extractfile(member)
                if source is None:
                    raise InstallError("downloaded Starship archive has no binary")
                payload = source.read()
            LOCAL_BIN.mkdir(parents=True, exist_ok=True)
            target = LOCAL_BIN / "starship"
            target.write_bytes(payload)
            target.chmod(0o755)

    def install_font(self, dep):
        if dep.is_installed():
            return
        package = dep.packages.get(self.pm.key) if self.pm else None
        if package and self.sudo_ok:
            try:
                self.install_package(dep)
                if dep.is_installed():
                    return
            except InstallError:
                warn("font package install failed — downloading from Nerd Fonts")
        self._download_nerd_font()

    def _download_nerd_font(self):
        url = (
            "https://github.com/ryanoasis/nerd-fonts/releases/latest/download/"
            "JetBrainsMono.zip"
        )
        target = LOCAL_FONTS / "JetBrainsMono"
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "JetBrainsMono.zip"
            download(url, archive, "JetBrainsMono Nerd Font")
            target.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as bundle:
                for entry in bundle.infolist():
                    if entry.filename.lower().endswith((".ttf", ".otf")):
                        name = Path(entry.filename).name
                        (target / name).write_bytes(bundle.read(entry))
        if shutil.which("fc-cache"):
            with Spinner("Refreshing the font cache"):
                run(["fc-cache", "-f", str(target)])

    def install_fd(self, dep):
        self.install_package(dep)

    # -- post install ------------------------------------------------------
    def finish(self):
        if self.args.dry_run:
            return
        ensure_fd_alias()
        ensure_omz_links()


def ensure_plugin_link(name):
    system = SYSTEM_ZSH_PLUGINS / name
    if not system.is_dir():
        return
    dest = OMZ_PLUGINS / name
    if dest.is_symlink():
        if dest.resolve() == system.resolve():
            return
        dest.unlink()
    elif dest.exists():
        return  # a real clone is already there
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(system, target_is_directory=True)


def ensure_omz_links():
    if not OMZ_DIR.exists():
        return
    for name in ("zsh-autosuggestions", "zsh-syntax-highlighting"):
        ensure_plugin_link(name)


def ensure_fd_alias():
    if shutil.which("fd"):
        return
    fdfind = shutil.which("fdfind")
    if not fdfind:
        return
    LOCAL_BIN.mkdir(parents=True, exist_ok=True)
    link = LOCAL_BIN / "fd"
    if link.exists() or link.is_symlink():
        return
    link.symlink_to(fdfind)


# ---------------------------------------------------------------------------
# Dependency table + selection
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Dotfile installation
# ---------------------------------------------------------------------------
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
            "  ./install.sh --check\n"
            "  ./install.sh --yes\n"
            "  ./install.sh --only eza,fzf\n"
            "  ./install.sh --skip nerd-font,nodejs\n"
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
    global COLOR
    args = parse_args()
    if args.no_color:
        COLOR = False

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
