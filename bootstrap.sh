#!/usr/bin/env bash
# Install nasctl and Ansible into .venv so this machine (the NAS or a workstation) can run it
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly REPO_DIR
readonly VENV_DIR="${REPO_DIR}/.venv"

main() {
  if ! python3 -c 'import ensurepip, venv' 2>/dev/null; then
    echo "Installing python3-venv (needs sudo)"
    sudo apt-get update
    sudo apt-get install -y python3-venv
  fi
  python3 -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install --quiet --upgrade pip
  "$VENV_DIR/bin/pip" install --quiet -e "$REPO_DIR"

  cat <<EOF
nasctl is installed. Next:
  source .venv/bin/activate
  nasctl init            # then edit nas.toml
  nasctl validate
  nasctl secrets edit
  nasctl plan -K         # add --local when running on the NAS itself
  nasctl apply -K
EOF
}

main "$@"
