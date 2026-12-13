"""The dependency installer."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

from paths import (
    LOCAL_BIN,
    LOCAL_FONTS,
    OMZ_DIR,
    OMZ_PLUGINS,
    SYSTEM_ZSH_PLUGINS,
)
from ui import NORD, Spinner, download, fail, faint, info, ok, style, warn
from util import InstallError, run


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
