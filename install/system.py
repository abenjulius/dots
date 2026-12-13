"""Distribution and package-manager detection."""

from __future__ import annotations

import os
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path

from util import InstallError, run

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
