# Blade's Dotfiles

<p align="center">
  <img src="assets/badge.svg" alt="Blade's Dotfiles — zsh, Neovim, Kitty, Starship, Fastfetch" width="500">
</p>

Welcome to my dotfiles repository! This project houses my personal configuration files for various tools and applications I use on a daily basis.

## Overview

Included in this repository:
- **Neovim** (`.config/nvim`): A custom Lua-based Neovim configuration featuring extensive plugins, LSP integrations, and a centralized theme manager.
- **Kitty Terminal** (`.config/kitty`): A fast, feature-rich, GPU-based terminal emulator configuration. It loads a local theme file (`themes/tokyonight-night.conf`) that mirrors the active Neovim colorscheme.
- **Starship Prompt** (`.config/starship`): A blazing-fast cross-shell prompt configuration.
- **Fastfetch** (`.config/fastfetch`): A rich system-information screen with a custom hardware/software/uptime layout.
- **Zsh** (`.zshrc`): My personal zsh configuration.
- **Theme Synchronization Mechanism**: A seamless, automated theme synchronization tool tightly coupling Kitty and Neovim.

### Noteworthy Features

**Neovim & Kitty Theme Synchronization:**
The active theme is stored in `~/.config/theme/current_theme` (currently `tokyonight-night`) and Neovim maps it to the matching colorscheme.
- When you select a new colorscheme via Telescope or standard `:colorscheme <theme>` commands, Neovim automatically saves the state to `~/.config/theme/current_theme`.
- It executes real-time terminal escape sequence updates to currently running Kitty windows.
- Kitty loads its palette from the local `~/.config/kitty/themes/tokyonight-night.conf`, so new windows spawn with the current theme intact.
- Upon focus, if the state file changes, Neovim automatically switches to the correct active theme so multiple instances stay perfectly in sync.

> **Omarchy include is commented out.** `kitty.conf` originally included `~/.local/state/omarchy/current/theme/kitty.conf`, which only exists on systems using [Omarchy](https://omarchy.org). That line is now commented out; Kitty uses the local `themes/tokyonight-night.conf` instead. On an Omarchy system you can re-enable the include (and disable the local one) if you want themes to follow `omarchy theme set`.

## Installation

The installer is written in **Python 3** (standard library only) and is interactive. It detects your Linux distribution, picks the appropriate package manager, checks every dependency and installs whatever is missing one by one. The scripts and their modules live in the `install/` directory.

1. **Prerequisites**
   - Python 3
   - `git` and `curl`
   - `sudo` access (needed for system packages)

2. **Clone the repository**
   ```bash
   git clone https://github.com/blade/dots.git ~/dots
   cd ~/dots
   ```

3. **Run the installer**
   ```bash
   ./install/install.sh
   ```
   It will:
   - detect your distro and package manager (`pacman`, `apt`, `dnf`, `zypper`, `apk`, `xbps` or `brew`)
   - show a status table for every dependency
   - install missing ones one at a time with a progress indicator
   - set up Oh My Zsh and the zsh plugins
   - link (or copy) the dotfiles into `$HOME`

Existing files are backed up as `<name>.bak.<timestamp>` before being replaced.

### Options

```bash
./install/install.sh --check         # only show what is installed/missing
./install/install.sh --yes           # non-interactive
./install/install.sh --copy          # copy dotfiles instead of symlinking
./install/install.sh --config-only   # only apply dotfiles
./install/install.sh --only eza,fzf  # restrict to specific dependencies
./install/install.sh --skip nerd-font
./install/install.sh --dry-run       # print the plan, change nothing
./install/install.sh --no-sudo       # never run sudo
./install/install.sh --list-deps     # list dependency keys
```

Dependencies include `zsh`, `git`, `curl`, `neovim`, `kitty`, `starship`, `eza`, `fzf`, `fastfetch`, `ripgrep`, `fd`, `unzip`, Oh My Zsh, `zsh-autosuggestions`, `zsh-syntax-highlighting`, `zsh-completions`, plus optional `make`, Node.js and the JetBrainsMono Nerd Font.

### Uninstall

```bash
./install/uninstall.sh --check      # show what would be removed
./install/uninstall.sh              # interactive
./install/uninstall.sh --yes        # non-interactive
./install/uninstall.sh --force      # also remove copied files/directories
./install/uninstall.sh --keep-backups  # leave .bak files in place
```

The uninstaller removes only symlinks that point into this repository (or copies, with `--force`) and restores the newest `<name>.bak.<timestamp>` backup when one exists. Packages, Oh My Zsh and fonts installed by the installer are left untouched.

### Themes

- `.config/theme/current_theme` holds the active theme name — currently `tokyonight-night`.
- The matching Kitty palette lives in `.config/kitty/themes/tokyonight-night.conf` and is included from `kitty.conf`.
- The Omarchy include (`~/.local/state/omarchy/current/theme/kitty.conf`) is **commented out** because that path only exists on Omarchy systems. The local theme file keeps Kitty themed everywhere else.

### Fastfetch

Run `fastfetch` manually when you want it; it no longer launches on shell startup. Its config is linked from `.config/fastfetch`.

- The logo uses `"type": "auto"`, so fastfetch picks the logo for the detected OS/distro.
- Details use cross-platform built-in modules (`os`, `kernel`, `de`, `wm`, `terminal`, `shell`, `packages`, `wmtheme`, `theme`, `terminalfont`, `uptime`).
- `scripts/os-age.sh` handles GNU (`stat -c`) vs BSD/macOS (`stat -f`) birth time, and `scripts/updates.sh` counts pending updates with whichever package manager is installed (`pacman`, `apt`, `dnf`, `zypper`, `apk`, `xbps` or `brew`).

> GNU Stow is still supported if you prefer it; the installer simply symlinks the same files for you.
