#!/usr/bin/env bash
# =============================================================================
#  Bambino installer -- Debian, Linux Mint and Ubuntu
#
#    git clone <repo> && cd bambino && ./install.sh
#  or
#    curl -fsSL <raw-url>/install.sh | bash
#
#  What it does, in order:
#    1. checks you are on Debian, Mint or Ubuntu
#    2. checks you have enough disk space and memory
#    3. installs the bits it needs, quietly, with apt
#    4. downloads the model (the one slow step -- you get a progress bar)
#    5. sets Bambino up and shows you the first-run screen
#
#  It asks for your password once, for apt. Nothing is sent anywhere except the
#  model download from Hugging Face, and after that Bambino never uses the
#  network again.
# =============================================================================

set -euo pipefail

BAMBINO_REPO="${BAMBINO_REPO:-https://github.com/1-warner/bambino.git}"

DATA_DIR="${BAMBINO_DATA_DIR:-$HOME/.local/share/bambino}"
CONFIG_DIR="${BAMBINO_CONFIG_DIR:-$HOME/.config/bambino}"
BIN_DIR="$HOME/.local/bin"
VENV_DIR="$DATA_DIR/venv"
MODEL_DIR="$DATA_DIR/models"

MIN_DISK_MB=6000
MIN_RAM_MB=4500
RECOMMENDED_RAM_MB=8000

if [ -t 1 ]; then
  BOLD=$'\033[1m'; DIM=$'\033[2m'; GREEN=$'\033[32m'; YELLOW=$'\033[33m'
  RED=$'\033[31m'; RESET=$'\033[0m'
else
  BOLD=""; DIM=""; GREEN=""; YELLOW=""; RED=""; RESET=""
fi

STEP=0
TOTAL=5

step()  { STEP=$((STEP + 1)); printf '\n%s[%d/%d] %s%s\n' "$BOLD" "$STEP" "$TOTAL" "$1" "$RESET"; }
info()  { printf '      %s\n' "$1"; }
ok()    { printf '      %s%s%s\n' "$GREEN" "$1" "$RESET"; }
warn()  { printf '      %s%s%s\n' "$YELLOW" "$1" "$RESET"; }
die()   { printf '\n%serror%s %s\n\n' "$RED" "$RESET" "$1" >&2; exit 1; }

printf '\n%sBambino%s -- a Linux helper that runs entirely on your own computer.\n' "$BOLD" "$RESET"
printf '%sThis takes about ten minutes, most of it downloading.%s\n' "$DIM" "$RESET"

# -----------------------------------------------------------------------------
step "Checking your system"
# -----------------------------------------------------------------------------

[ "$(uname -s)" = "Linux" ] || die "Bambino is for Linux. This looks like $(uname -s)."

[ -r /etc/os-release ] || die "cannot tell which Linux this is (no /etc/os-release)."
# shellcheck disable=SC1091
. /etc/os-release

case "${ID:-unknown}" in
  ubuntu|linuxmint|debian) ;;
  *)
    die "$(cat <<EOF
Bambino v1.1 supports Debian, Linux Mint and Ubuntu only.
This machine reports: ${PRETTY_NAME:-${ID:-unknown}}

Other Debian-family systems will very likely work, but nobody has tried them
yet and this installer will not claim otherwise. Fedora and the rest are for a
later version. Nothing has been changed on your computer.
EOF
)"
    ;;
esac
ok "${PRETTY_NAME:-$ID} -- supported."

command -v apt-get >/dev/null 2>&1 || die "apt was not found, which should not happen on $ID."

# -----------------------------------------------------------------------------
step "Checking disk space and memory"
# -----------------------------------------------------------------------------

mkdir -p "$DATA_DIR"
FREE_MB=$(df -Pm "$DATA_DIR" | awk 'NR==2 {print $4}')
if [ "${FREE_MB:-0}" -lt "$MIN_DISK_MB" ]; then
  die "not enough disk space: $(( FREE_MB / 1000 ))GB free, about $(( MIN_DISK_MB / 1000 ))GB needed."
fi
ok "disk: $(( FREE_MB / 1000 ))GB free."

RAM_MB=$(awk '/MemTotal/ {printf "%d", $2 / 1024}' /proc/meminfo)
if [ "${RAM_MB:-0}" -lt "$MIN_RAM_MB" ]; then
  die "not enough memory: ${RAM_MB}MB. Bambino needs about $(( MIN_RAM_MB / 1000 ))GB."
fi
if [ "$RAM_MB" -lt "$RECOMMENDED_RAM_MB" ]; then
  warn "memory: ${RAM_MB}MB. That works, but answers will be slow."
  warn "'bambino pause' frees it all up again when you need the memory back."
else
  ok "memory: $(( RAM_MB / 1000 ))GB."
fi

# -----------------------------------------------------------------------------
step "Installing what Bambino needs"
# -----------------------------------------------------------------------------

# A stock Debian install often has no sudo at all, and frequently leaves the
# first user out of the sudo group. Mint and Ubuntu users will never see either
# of these; Debian users would otherwise hit a dead end with no way forward.
ME="$(id -un)"
if ! command -v sudo >/dev/null 2>&1; then
  die "$(cat <<EOF
this computer does not have 'sudo' installed, so Bambino cannot install the
packages it needs.

To fix it, become the root user and add yourself to the sudo group:

    su -
    apt install sudo
    usermod -aG sudo $ME
    exit

Then log out and back in -- that last part matters, the group only takes
effect on a fresh login -- and run ./install.sh again.
EOF
)"
fi

info "asking for your password so apt can install a few packages..."
if ! sudo -v; then
  die "$(cat <<EOF
cannot continue without permission to install packages.

If it said '$ME is not in the sudoers file', become the root user and add
yourself to the sudo group:

    su -
    usermod -aG sudo $ME
    exit

Then log out and back in, and run ./install.sh again.
EOF
)"
fi

APT_PACKAGES="python3 python3-venv python3-pip python3-dev build-essential cmake curl ca-certificates"

sudo apt-get update -qq >/dev/null 2>&1 || warn "apt update had trouble; carrying on."
# shellcheck disable=SC2086
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $APT_PACKAGES >/dev/null 2>&1 \
  || die "apt could not install: $APT_PACKAGES"
ok "system packages ready."

# Where is the source? Either we are inside the clone, or we fetch it.
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ ! -f "$SOURCE_DIR/pyproject.toml" ]; then
  info "downloading Bambino itself..."
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git >/dev/null 2>&1 || true
  SOURCE_DIR="$DATA_DIR/src"
  rm -rf "$SOURCE_DIR"
  git clone --depth 1 "$BAMBINO_REPO" "$SOURCE_DIR" >/dev/null 2>&1 \
    || die "could not download Bambino from $BAMBINO_REPO"
fi

python3 -m venv "$VENV_DIR" >/dev/null 2>&1 || die "could not create a Python environment."
"$VENV_DIR/bin/pip" install --quiet --upgrade pip wheel setuptools >/dev/null 2>&1 || true

info "building the model runtime (this part is quiet and takes a few minutes)..."
if "$VENV_DIR/bin/pip" install --quiet --no-cache-dir llama-cpp-python >/dev/null 2>&1; then
  ok "model runtime ready."
else
  warn "the model runtime could not be built on this machine."
  warn "Bambino will still install and your terminal will work as normal,"
  warn "but the helper will not answer until this is fixed. See the README."
fi

"$VENV_DIR/bin/pip" install --quiet "$SOURCE_DIR" >/dev/null 2>&1 \
  || die "could not install Bambino itself."

mkdir -p "$CONFIG_DIR" "$MODEL_DIR" "$BIN_DIR"
for f in bambino.conf safety_rules.conf; do
  if [ -f "$CONFIG_DIR/$f" ]; then
    info "keeping your existing $f"
  else
    cp "$SOURCE_DIR/config/$f" "$CONFIG_DIR/$f"
  fi
done
cp "$SOURCE_DIR/prompts/system_prompt.md" "$CONFIG_DIR/system_prompt.md"
ok "settings and safety rules are in $CONFIG_DIR"

cat > "$BIN_DIR/bambino" <<EOF
#!/usr/bin/env bash
# Bambino launcher -- written by install.sh
exec "$VENV_DIR/bin/python" -m bambino "\$@"
EOF
chmod +x "$BIN_DIR/bambino"

# -----------------------------------------------------------------------------
step "Downloading the helper model"
# -----------------------------------------------------------------------------

get_setting() {
  awk -F= -v key="$1" '$1 ~ "^[[:space:]]*"key"[[:space:]]*$" {
    sub(/^[[:space:]]+/, "", $2); sub(/[[:space:]]+$/, "", $2); print $2; exit
  }' "$CONFIG_DIR/bambino.conf"
}

MODEL_FILE="$(get_setting model_file)"
MODEL_URL="$(get_setting model_url)"
MODEL_SIZE_MB="$(get_setting model_size_mb)"
MODEL_PATH="$MODEL_DIR/$MODEL_FILE"

[ -n "$MODEL_FILE" ] && [ -n "$MODEL_URL" ] || die "the model settings in $CONFIG_DIR/bambino.conf look wrong."

EXISTING_MB=0
[ -f "$MODEL_PATH" ] && EXISTING_MB=$(( $(stat -c %s "$MODEL_PATH") / 1000000 ))

if [ "$EXISTING_MB" -ge "$(( MODEL_SIZE_MB - 50 ))" ]; then
  ok "already downloaded."
else
  info "$(get_setting model_name), about $(( MODEL_SIZE_MB / 1000 ))GB. This is the slow bit."
  info "It is safe to stop and re-run this script; the download picks up where it left off."
  if ! curl -fL --progress-bar -C - -o "$MODEL_PATH" "$MODEL_URL"; then
    rm -f "$MODEL_PATH"
    die "the download failed. Check your internet connection and run ./install.sh again."
  fi
  DOWNLOADED_MB=$(( $(stat -c %s "$MODEL_PATH") / 1000000 ))
  if [ "$DOWNLOADED_MB" -lt "$(( MODEL_SIZE_MB - 200 ))" ]; then
    rm -f "$MODEL_PATH"
    die "the download came back the wrong size (${DOWNLOADED_MB}MB). Please run ./install.sh again."
  fi
  ok "model downloaded."
fi

# -----------------------------------------------------------------------------
step "Setting up your terminal"
# -----------------------------------------------------------------------------

HOOK_START="# >>> bambino >>>"
HOOK_END="# <<< bambino <<<"
RC_FILE="$HOME/.bashrc"
[ -f "$RC_FILE" ] || touch "$RC_FILE"

if grep -qF "$HOOK_START" "$RC_FILE"; then
  info "your terminal is already set up."
else
  cp "$RC_FILE" "$RC_FILE.bambino-backup"
  cat >> "$RC_FILE" <<EOF

$HOOK_START
# Starts Bambino when you open a terminal. Delete this block to stop that;
# your terminal behaves exactly as it did before without it.
if [ -z "\${BAMBINO_ACTIVE:-}" ] && [ -x "$BIN_DIR/bambino" ]; then
  case \$- in
    *i*) BAMBINO_ACTIVE=1 "$BIN_DIR/bambino" ;;
  esac
fi
$HOOK_END
EOF
  ok "Bambino will start when you open a terminal (backup: $RC_FILE.bambino-backup)."
fi

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) warn "$BIN_DIR is not on your PATH; the launcher above uses the full path anyway." ;;
esac

printf '\n%sInstalled.%s\n' "$GREEN$BOLD" "$RESET"

# The first-run screen: pick a tier, then straight into a normal terminal.
BAMBINO_ACTIVE=1 "$BIN_DIR/bambino" setup

printf '\n  Open a new terminal to start using Bambino.\n'
printf '  Or type: %sbambino%s\n\n' "$BOLD" "$RESET"
