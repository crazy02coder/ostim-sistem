#!/usr/bin/env bash
# Firma sitesi okuma araçları (sunucuda bir kez): OCR (Tesseract + Türkçe), PDF (poppler), Node 24 LTS, REA, Chromium.
# Çalıştır: bash kurulum/okuma-araclari.sh   (ostim klasöründe, sudo yetkili kullanıcıyla)
set -euo pipefail
cd "$(dirname "$0")/.."
NODE_SURUM=v24.22.3

echo "== OCR ve PDF araçları"
sudo apt-get update -y -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q tesseract-ocr tesseract-ocr-tur poppler-utils

echo "== Node.js $NODE_SURUM (nodejs.org, SHA256 doğrulamalı)"
if ! node -v 2>/dev/null | grep -q "^$NODE_SURUM$"; then
  case "$(uname -m)" in aarch64|arm64) MIMARI=arm64 ;; x86_64) MIMARI=x64 ;; *) echo "desteklenmeyen mimari"; exit 1 ;; esac
  AD="node-$NODE_SURUM-linux-$MIMARI.tar.xz"
  GECICI=$(mktemp -d)
  curl -fsSL -o "$GECICI/$AD" "https://nodejs.org/dist/$NODE_SURUM/$AD"
  curl -fsSL -o "$GECICI/SHASUMS256.txt" "https://nodejs.org/dist/$NODE_SURUM/SHASUMS256.txt"
  (cd "$GECICI" && grep " $AD\$" SHASUMS256.txt | sha256sum -c -)
  sudo rm -rf "/opt/node-$NODE_SURUM"
  sudo mkdir -p "/opt/node-$NODE_SURUM"
  sudo tar -xJf "$GECICI/$AD" -C "/opt/node-$NODE_SURUM" --strip-components=1
  for b in node npm npx; do sudo ln -sf "/opt/node-$NODE_SURUM/bin/$b" "/usr/local/bin/$b"; done
  rm -rf "$GECICI"
fi
node -v

echo "== REA (npm, kilit dosyasındaki sürümler; kurulum betikleri çalıştırılmaz)"
npm ci --ignore-scripts --no-audit --no-fund

echo "== Chromium (REA'nın kullandığı playwright-core sürümüyle)"
node node_modules/playwright-core/cli.js install chromium
sudo env "PATH=$PATH" node node_modules/playwright-core/cli.js install-deps chromium

echo "== Python paketleri (görsel ve PDF okuma)"
.venv/bin/pip install -q pillow==12.3.0 pypdf==7.2.0

echo "== Kontrol"
tesseract --version | head -1
tesseract --list-langs | tr '\n' ' '; echo
pdftoppm -v 2>&1 | head -1
node_modules/.bin/rea --version || true
ls -d ~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome 2>/dev/null || true
echo "bitti"
