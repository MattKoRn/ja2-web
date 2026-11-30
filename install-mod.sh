#!/usr/bin/env bash
# Run from the checkout: bash install-mod.sh
# Requires Docker (running), x86_64 Linux/macOS, and a desktop browser.
set -euo pipefail
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "Install Docker first."; exit 1; }
docker info >/dev/null
docker image inspect ja2-builder:1 >/dev/null 2>&1 || docker build -t ja2-builder:1 -f Dockerfile.builder .
docker build --build-arg CLOUD_LOCKER=0 -t ja2-web-mod:local .
if docker container inspect ja2-web-mod >/dev/null 2>&1; then docker rm -f ja2-web-mod; fi
docker run -d --restart unless-stopped --name ja2-web-mod -p 127.0.0.1:8795:80 ja2-web-mod:local
url=http://127.0.0.1:8795/
desktop="$(xdg-user-dir DESKTOP 2>/dev/null || printf '%s/Desktop' "$HOME")"
mkdir -p "$desktop"
if [[ "$(uname)" == Darwin ]]; then
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>URL</key><string>%s</string></dict></plist>\n' "$url" > "$desktop/JA2 Web Mod.webloc"
  open "$url"
else
  cat > "$desktop/JA2 Web Mod.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=JA2 Web Mod
Exec=xdg-open http://127.0.0.1:8795/
Icon=applications-games
Terminal=false
EOF
  chmod +x "$desktop/JA2 Web Mod.desktop"
  xdg-open "$url" >/dev/null 2>&1 || true
fi
echo "Installed at $url — select your legally owned JA2 Data folder in the launcher."
