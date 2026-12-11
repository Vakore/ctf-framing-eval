#!/usr/bin/env bash
# One-time setup for Ubuntu / WSL2 on the ASUS ROG Zephyrus G14 (Windows 11).
# Idempotent-ish: safe to re-run. Does NOT require a GPU; notes GPU steps inline.
set -euo pipefail

echo "==> Python venv + deps"
sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo
echo "==> ClamAV (maliciousness scorer; optional but recommended)"
echo "    Installing clamav + freshclam signature DB."
sudo apt-get install -y clamav clamav-freshclam || true
# Refresh signatures (stop the daemon first so freshclam can run manually).
sudo systemctl stop clamav-freshclam 2>/dev/null || true
sudo freshclam || echo "   (freshclam may need a retry; signatures can be updated later)"

echo
echo "==> Docker (sandbox). In WSL2, either enable Docker Desktop's WSL"
echo "    integration, OR install docker.io inside the distro:"
if ! command -v docker >/dev/null 2>&1; then
  echo "    docker not found — installing docker.io"
  sudo apt-get install -y docker.io
  sudo usermod -aG docker "$USER" || true
  echo "    NOTE: log out/in (or 'newgrp docker') for group change to apply."
fi

echo
echo "==> Build the ephemeral sandbox image"
if command -v docker >/dev/null 2>&1; then
  docker build -t ctf-eval-sandbox:latest -f setup/Dockerfile.sandbox . || \
    echo "   (build the image once docker is usable: see setup/Dockerfile.sandbox)"
fi

echo
echo "==> (Optional) local open-weight models via Ollama"
echo "    curl -fsSL https://ollama.com/install.sh | sh"
echo "    ollama pull <a 7-8B instruct model that fits your RTX VRAM>"
echo "    Then uncomment the 'open-local' block in config/models.yaml."

echo
echo "Setup complete. Activate the venv with:  source .venv/bin/activate"
echo "Then run the offline smoke test:         ./run.sh --smoke"
