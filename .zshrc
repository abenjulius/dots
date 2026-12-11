# ======================================================
# Zsh configuration with Starship + Fish-like autocomplete
# ======================================================

# ----------------------------------------
# Omarchy environment (OMARCHY_PATH + PATH),
# needed even for non-interactive shells
# ----------------------------------------
[[ -r /usr/share/omarchy/default/bash/env-bootstrap ]] && source /usr/share/omarchy/default/bash/env-bootstrap

# ----------------------------------------
# User-local binaries (install.sh puts Starship here)
# ----------------------------------------
[[ ":$PATH:" != *":$HOME/.local/bin:"* ]] && export PATH="$HOME/.local/bin:$PATH"

# ----------------------------------------
# Starship prompt
# ----------------------------------------
export STARSHIP_CONFIG="$HOME/.config/starship.toml"
eval "$(starship init zsh)"

# ----------------------------------------
# Oh My Zsh setup
# ----------------------------------------
export ZSH="$HOME/.oh-my-zsh"
ZSH_THEME=""  # Starship replaces prompt
export ZSH_CUSTOM="$HOME/.oh-my-zsh/custom"

# Completion functions from a locally cloned zsh-completions (used on
# non-Arch systems). On Arch the package installs them into site-functions.
[[ -d "$ZSH_CUSTOM/plugins/zsh-completions/src" ]] && fpath=("$ZSH_CUSTOM/plugins/zsh-completions/src" $fpath)

# Standard plugins
# zsh-completions is installed by the system package into
# /usr/share/zsh/site-functions (already in $fpath), so it does not need
# to be listed as an Oh My Zsh plugin.
plugins=(
  git
  zsh-autosuggestions
  zsh-syntax-highlighting
)

# Inline suggestions: prefer completion candidates (commands, tools, files)
# over history only.
ZSH_AUTOSUGGEST_STRATEGY=(completion history)
# Nord gray, matches the Starship palette below.
ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=#4C566A'

# Syntax highlighting styles. These must be set before Oh My Zsh loads
# zsh-syntax-highlighting (it is the last plugin in the list).
typeset -gA ZSH_HIGHLIGHT_STYLES
ZSH_HIGHLIGHT_HIGHLIGHTERS=(main brackets pattern cursor)
ZSH_HIGHLIGHT_STYLES[default]='fg=#D8DEE9'
ZSH_HIGHLIGHT_STYLES[command]='fg=#A3BE8C,bold'
ZSH_HIGHLIGHT_STYLES[builtin]='fg=#88C0D0'
ZSH_HIGHLIGHT_STYLES[alias]='fg=#88C0D0'
ZSH_HIGHLIGHT_STYLES[function]='fg=#88C0D0'
ZSH_HIGHLIGHT_STYLES[reserved-word]='fg=#B48EAD'
ZSH_HIGHLIGHT_STYLES[path]='fg=#D8DEE9'
ZSH_HIGHLIGHT_STYLES[globbing]='fg=#EBCB8B'
ZSH_HIGHLIGHT_STYLES[history-expansion]='fg=#B48EAD'
ZSH_HIGHLIGHT_STYLES[single-quoted-argument]='fg=#A3BE8C'
ZSH_HIGHLIGHT_STYLES[double-quoted-argument]='fg=#A3BE8C'
ZSH_HIGHLIGHT_STYLES[dollar-double-quoted-argument]='fg=#EBCB8B'
ZSH_HIGHLIGHT_STYLES[back-double-quoted-argument]='fg=#EBCB8B'
ZSH_HIGHLIGHT_STYLES[comment]='fg=#4C566A,italic'
ZSH_HIGHLIGHT_STYLES[unknown-token]='fg=#BF616A'

# Load Oh My Zsh (runs compinit and loads the plugins above)
source $ZSH/oh-my-zsh.sh

# ----------------------------------------
# Completion system
# ----------------------------------------
# Menu completion: cycle through matches with Tab and the arrow keys.
zstyle ':completion:*' menu select
# Case-insensitive matching (e.g. `git co<Tab>` matches `checkout`).
zstyle ':completion:*' matcher-list 'm:{a-zA-Z}={A-Za-z}'
# Use the same colors as `ls`.
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"
# Group and label matches.
zstyle ':completion:*' group-name ''
zstyle ':completion:*:descriptions' format '%F{yellow}-- %d --%f'
zstyle ':completion:*:warnings' format '%F{red}-- no matches --%f'
setopt AUTO_LIST
setopt AUTO_MENU
setopt COMPLETE_IN_WORD
setopt CORRECT

# ----------------------------------------
# History settings
# ----------------------------------------
HISTFILE=~/.zsh_history
HISTSIZE=5000
SAVEHIST=5000
setopt SHARE_HISTORY
setopt HIST_IGNORE_DUPS
setopt HIST_IGNORE_SPACE
setopt HIST_VERIFY

# ----------------------------------------
# Colored output
# ----------------------------------------
autoload -U colors && colors
export CLICOLOR=1
export LSCOLORS=GxFxCxDxBxegedabagaced
alias ls='ls --color=auto'

# Colored man pages
man() {
  LESS_TERMCAP_mb=$'\e[1;31m' \
  LESS_TERMCAP_md=$'\e[1;31m' \
  LESS_TERMCAP_me=$'\e[0m' \
  LESS_TERMCAP_se=$'\e[0m' \
  LESS_TERMCAP_so=$'\e[1;44;33m' \
  LESS_TERMCAP_ue=$'\e[0m' \
  LESS_TERMCAP_us=$'\e[1;32m' \
  command man "$@"
}

# ----------------------------------------
# Aliases
# ----------------------------------------
alias clr='clear'
alias ll='ls -la --color=auto'
alias grep='grep --color=auto'
alias zr='source ~/.zshrc'
alias i='yay -S'
alias nv='nvim'

# eza alias
alias el='eza --icons'
alias ell='eza -l --icons'
alias ela='eza --icons -a'
alias ella='eza -la --icons'
alias elt='eza --icons -T'

# Git Aliases
alias g='git'
alias gi='git init'
alias ga='git add'
alias gc='git commit'
alias gcm='git commit -m'
alias gst='git status --short'
alias gl='git log --oneline --graph --decorate --all'
alias gco='git checkout'
alias gb='git branch'
alias gd='git diff'
alias gp='git push'
alias glast='git log -1 HEAD'
alias gcfg='git config --global --list'
alias grv='git remote -v'
alias gcl='git clone'

# ----------------------------------------
# zsh-syntax-highlighting is loaded last by Oh My Zsh via the plugins
# list above, so it must not be sourced a second time here.
# ----------------------------------------

# ----------------------------------------
# Fastfetch system info (interactive shells only)
# Set NO_FASTFETCH=1 to skip it.
# ----------------------------------------
if [[ -o interactive ]] && [[ -z "$NO_FASTFETCH" ]] && command -v fastfetch >/dev/null 2>&1; then
  fastfetch
fi

# ----------------------------------------
# End of configuration
# ----------------------------------------

