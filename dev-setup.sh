#!/bin/bash
#===============================================================================
# Windows Dev Environment Setup Script (run inside WSL2 Ubuntu)
#===============================================================================
# Prerequisites:
#   1. Install WSL2:        wsl --install          (from PowerShell as Admin)
#   2. Install Ubuntu:      wsl --install -d Ubuntu (from PowerShell as Admin)
#   3. Open Ubuntu terminal and run this script:
#      chmod +x dev-setup.sh && ./dev-setup.sh
#===============================================================================

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

step() { echo -e "\n${GREEN}[✓] $1${NC}"; }
info() { echo -e "  ${CYAN}→ $1${NC}"; }
warn() { echo -e "  ${YELLOW}⚠ $1${NC}"; }

echo -e "${GREEN}"
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║         Windows Dev Environment Setup (WSL2)                ║"
echo "║    Python • GCP • Docker • DBT • Git • Dev Tools            ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

#---------------------------------------------------------------
# 1. System Update & Essential Packages
#---------------------------------------------------------------
step "Updating system packages..."
sudo apt update && sudo apt upgrade -y

step "Installing essential build tools & utilities..."
sudo apt install -y \
    build-essential \
    curl \
    wget \
    git \
    unzip \
    zip \
    jq \
    bat \
    tree \
    htop \
    ripgrep \
    fd-find \
    tmux \
    libssl-dev \
    zlib1g-dev \
    libbz2-dev \
    libreadline-dev \
    libsqlite3-dev \
    libncursesw5-dev \
    xz-utils \
    tk-dev \
    libxml2-dev \
    libxmlsec1-dev \
    libffi-dev \
    liblzma-dev \
    ca-certificates \
    gnupg \
    apt-transport-https

#---------------------------------------------------------------
# 2. Directory Structure
#---------------------------------------------------------------
step "Creating project directory structure..."
mkdir -p ~/projects/{personal,work}
mkdir -p ~/tools
mkdir -p ~/.local/bin
info "~/projects/personal  → side projects, learning"
info "~/projects/work      → LBG repos"
info "~/tools              → standalone tools & binaries"

#---------------------------------------------------------------
# 3. pyenv + Python
#---------------------------------------------------------------
step "Installing pyenv..."
if [ ! -d "$HOME/.pyenv" ]; then
    curl -fsSL https://pyenv.run | bash
else
    info "pyenv already installed, skipping"
fi

# Add pyenv to current shell (will also be in .bashrc later)
export PYENV_ROOT="$HOME/.pyenv"
export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init -)"

PYTHON_VERSION="3.11.9"
step "Installing Python ${PYTHON_VERSION} via pyenv..."
if pyenv versions | grep -q "$PYTHON_VERSION"; then
    info "Python ${PYTHON_VERSION} already installed"
else
    pyenv install "$PYTHON_VERSION"
fi
pyenv global "$PYTHON_VERSION"
info "Python $(python --version) set as global default"

#---------------------------------------------------------------
# 4. uv (fast Python package manager)
#---------------------------------------------------------------
step "Installing uv (Astral)..."
if ! command -v uv &> /dev/null; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
else
    info "uv already installed: $(uv --version)"
fi

#---------------------------------------------------------------
# 5. Node.js via nvm
#---------------------------------------------------------------
step "Installing nvm + Node.js LTS..."
if [ ! -d "$HOME/.nvm" ]; then
    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.1/install.sh | bash
    export NVM_DIR="$HOME/.nvm"
    [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
else
    export NVM_DIR="$HOME/.nvm"
    [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
    info "nvm already installed"
fi
nvm install --lts
nvm use --lts
info "Node $(node --version) installed"

#---------------------------------------------------------------
# 6. fzf (fuzzy finder)
#---------------------------------------------------------------
step "Installing fzf..."
if [ ! -d "$HOME/.fzf" ]; then
    git clone --depth 1 https://github.com/junegunn/fzf.git ~/.fzf
    ~/.fzf/install --all --no-bash --no-zsh --no-fish
else
    info "fzf already installed"
fi

#---------------------------------------------------------------
# 7. direnv (auto-load .envrc per project)
#---------------------------------------------------------------
step "Installing direnv..."
if ! command -v direnv &> /dev/null; then
    sudo apt install -y direnv
fi
info "direnv installed: $(direnv version)"

#---------------------------------------------------------------
# 8. Git Configuration
#---------------------------------------------------------------
step "Configuring Git..."
read -p "  Git user name [Sachin]: " GIT_NAME
GIT_NAME=${GIT_NAME:-Sachin}
read -p "  Git email: " GIT_EMAIL

git config --global user.name "$GIT_NAME"
git config --global user.email "$GIT_EMAIL"
git config --global core.autocrlf input
git config --global init.defaultBranch main
git config --global pull.rebase true
git config --global fetch.prune true
git config --global diff.colorMoved zebra
git config --global core.editor "code --wait"
git config --global alias.st status
git config --global alias.co checkout
git config --global alias.br branch
git config --global alias.lg "log --oneline --graph --decorate -20"

# Separate git config for work repos
cat > ~/.gitconfig-work <<'EOF'
# Override for work repos — edit email/signing as needed
# [user]
#     email = sachin.work@company.com
EOF

# Add conditional include
git config --global includeIf."gitdir:~/projects/work/".path ~/.gitconfig-work

# Global gitignore
cat > ~/.gitignore_global <<'EOF'
# Python
__pycache__/
*.pyc
*.pyo
.venv/
venv/
*.egg-info/
dist/
build/

# IDE
.vscode/
.idea/
*.swp
*.swo

# OS
.DS_Store
Thumbs.db

# Env
.env
.env.local

# GCP
*-key.json
service-account*.json

# DBT
target/
dbt_packages/
logs/
EOF
git config --global core.excludesfile ~/.gitignore_global

# SSH key
if [ ! -f "$HOME/.ssh/id_ed25519" ]; then
    step "Generating SSH key..."
    ssh-keygen -t ed25519 -C "$GIT_EMAIL" -f "$HOME/.ssh/id_ed25519" -N ""
    echo ""
    warn "Add this public key to GitHub/GitLab:"
    echo -e "${CYAN}"
    cat ~/.ssh/id_ed25519.pub
    echo -e "${NC}"
else
    info "SSH key already exists"
fi

#---------------------------------------------------------------
# 9. Google Cloud SDK
#---------------------------------------------------------------
step "Installing Google Cloud SDK..."
if ! command -v gcloud &> /dev/null; then
    echo "deb [signed-by=/usr/share/keyrings/cloud.google.asc] https://packages.cloud.google.com/apt cloud-sdk main" | \
        sudo tee /etc/apt/sources.list.d/google-cloud-sdk.list
    curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg | \
        sudo tee /usr/share/keyrings/cloud.google.asc > /dev/null
    sudo apt update && sudo apt install -y google-cloud-cli
    info "Run 'gcloud init' after this script to authenticate"
else
    info "gcloud already installed: $(gcloud --version 2>&1 | head -1)"
fi

# Install additional gcloud components
step "Installing gcloud components (bq, kubectl, gke-gcloud-auth-plugin)..."
sudo apt install -y \
    google-cloud-cli-gke-gcloud-auth-plugin \
    kubectl 2>/dev/null || warn "Some gcloud components may need manual install"

#---------------------------------------------------------------
# 10. Core Python Packages (global via uv)
#---------------------------------------------------------------
step "Installing core Python packages..."
uv pip install --break-system-packages \
    dbt-bigquery \
    google-cloud-bigquery \
    google-cloud-storage \
    langgraph \
    langchain \
    langchain-google-vertexai \
    apache-airflow \
    ipython \
    black \
    ruff \
    mypy \
    pre-commit \
    httpx \
    rich \
    typer 2>/dev/null || {
    warn "Global pip install skipped — use project venvs instead"
    info "Example: uv venv .venv && source .venv/bin/activate && uv pip install ..."
}

#---------------------------------------------------------------
# 11. Bash Configuration
#---------------------------------------------------------------
step "Setting up .bashrc with aliases and config..."

# Backup existing
cp ~/.bashrc ~/.bashrc.backup.$(date +%Y%m%d) 2>/dev/null || true

cat >> ~/.bashrc <<'BASHRC'

#===============================================================================
# Custom Dev Environment Config
#===============================================================================

# --- pyenv ---
export PYENV_ROOT="$HOME/.pyenv"
[[ -d $PYENV_ROOT/bin ]] && export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init -)"

# --- uv ---
export PATH="$HOME/.local/bin:$PATH"

# --- nvm ---
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
[ -s "$NVM_DIR/bash_completion" ] && . "$NVM_DIR/bash_completion"

# --- fzf ---
[ -f ~/.fzf.bash ] && source ~/.fzf.bash

# --- direnv ---
eval "$(direnv hook bash)"

# --- GCP ---
export USE_GKE_GCLOUD_AUTH_PLUGIN=True

# --- Navigation ---
alias ll="ls -lah --color=auto"
alias ..="cd .."
alias ...="cd ../.."
alias ....="cd ../../.."

# --- Python ---
alias py="python3"
alias ipy="ipython"
alias act="source .venv/bin/activate"
alias mkvenv="uv venv .venv && source .venv/bin/activate"

# --- Git ---
alias gs="git status"
alias gl="git log --oneline --graph --decorate -20"
alias gp="git pull --rebase"
alias gd="git diff"
alias ga="git add"
alias gc="git commit"
alias gco="git checkout"
alias gb="git branch"
alias gst="git stash"

# --- Docker ---
alias dps="docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'"
alias dcu="docker compose up -d"
alias dcd="docker compose down"
alias dcl="docker compose logs -f"
alias dcp="docker compose ps"

# --- Kubernetes ---
alias k="kubectl"
alias kgp="kubectl get pods"
alias kgs="kubectl get svc"
alias kgd="kubectl get deployments"
alias kl="kubectl logs -f"
alias kctx="kubectl config use-context"
alias kns="kubectl config set-context --current --namespace"

# --- GCP / BigQuery ---
alias bqq="bq query --use_legacy_sql=false"
alias bqls="bq ls"
alias gcl="gcloud config configurations list"
alias gcs="gcloud config set project"

# --- DBT ---
alias dr="dbt run"
alias dt="dbt test"
alias dd="dbt debug"
alias db="dbt build"
alias dc="dbt compile"

# --- Utilities ---
# Use batcat (Ubuntu names it this) as bat
alias bat="batcat" 2>/dev/null
alias cat="batcat --paging=never" 2>/dev/null
alias fdf="fdfind"

# Quick project starters
newpy() {
    mkdir -p "$1" && cd "$1"
    uv venv .venv && source .venv/bin/activate
    echo "# $1" > README.md
    git init
    echo "Project '$1' ready with venv activated"
}

# Quick .envrc for direnv
mkenv() {
    echo 'source .venv/bin/activate' > .envrc
    echo 'export GOOGLE_CLOUD_PROJECT=your-project-id' >> .envrc
    direnv allow
    echo ".envrc created — edit GOOGLE_CLOUD_PROJECT as needed"
}

# Custom prompt with git branch
parse_git_branch() {
    git branch 2>/dev/null | sed -e '/^[^*]/d' -e 's/* \(.*\)/ (\1)/'
}
export PS1='\[\033[01;32m\]\u\[\033[00m\]:\[\033[01;34m\]\w\[\033[33m\]$(parse_git_branch)\[\033[00m\]\$ '

#===============================================================================
BASHRC

#---------------------------------------------------------------
# 12. tmux config (optional but handy)
#---------------------------------------------------------------
step "Creating tmux config..."
cat > ~/.tmux.conf <<'TMUX'
# Better prefix
set -g prefix C-a
unbind C-b
bind C-a send-prefix

# Mouse support
set -g mouse on

# Start windows/panes at 1
set -g base-index 1
setw -g pane-base-index 1

# Easy splits
bind | split-window -h -c "#{pane_current_path}"
bind - split-window -v -c "#{pane_current_path}"

# Easy reload
bind r source-file ~/.tmux.conf \; display "Config reloaded!"

# Status bar
set -g status-style 'bg=colour235 fg=colour136'
set -g status-left '#[fg=green]#S '
set -g status-right '#[fg=yellow]%H:%M'
TMUX

#---------------------------------------------------------------
# Summary
#---------------------------------------------------------------
echo ""
echo -e "${GREEN}"
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║                    Setup Complete!                          ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

echo -e "${CYAN}What's installed:${NC}"
echo "  Python $(python --version 2>&1 | awk '{print $2}') via pyenv"
echo "  Node $(node --version 2>/dev/null || echo 'check nvm') via nvm"
echo "  uv $(uv --version 2>/dev/null || echo '(restart shell)')"
echo "  fzf, jq, bat, ripgrep, fd, direnv, tmux"
echo "  gcloud CLI, kubectl, bq"
echo "  Git configured with SSH key + aliases"
echo ""

echo -e "${YELLOW}Next steps:${NC}"
echo "  1. Restart your shell:        source ~/.bashrc"
echo "  2. Authenticate GCP:          gcloud init"
echo "  3. Set default login:         gcloud auth application-default login"
echo "  4. Install Docker Desktop on Windows with WSL2 backend"
echo "  5. Add SSH key to GitHub:     cat ~/.ssh/id_ed25519.pub"
echo "  6. Install Cursor/VS Code and connect to WSL (Ctrl+Shift+P → WSL)"
echo ""

echo -e "${CYAN}Quick tricks to remember:${NC}"
echo "  newpy myproject    → create project with venv + git"
echo "  mkvenv             → create & activate venv in current dir"
echo "  act                → activate .venv"
echo "  mkenv              → create .envrc for direnv auto-activation"
echo "  Ctrl+R             → fzf fuzzy search through command history"
echo "  kctx <context>     → switch kubectl context"
echo ""
echo -e "${GREEN}Happy coding, Sachin! 🚀${NC}"
