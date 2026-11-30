#!/usr/bin/env bash
# Run from the checkout: bash install-mod.sh
set -euo pipefail
cd "$(dirname "$0")"
fail(){ printf '%s\n' "$*" >&2; exit 1; }
[[ -f Dockerfile.builder && -f Dockerfile ]] || fail "Extract or clone the full JA2 Web repository first."
os="$(uname -s)"
arch="$(uname -m)"
case "$os/$arch" in
  Linux/x86_64|Darwin/x86_64|Darwin/arm64) ;;
  *) fail "The pinned JA2 builder requires x86-64 Linux or Intel/Apple silicon macOS." ;;
esac
unset DOCKER_HOST DOCKER_CONTEXT
DOCKER=(docker)
docker_ready(){
  local endpoint
  endpoint="$("${DOCKER[@]}" context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null)" || return 1
  [[ "$endpoint" == unix://* ]] || return 1
  [[ "$("${DOCKER[@]}" info --format '{{.OSType}}' 2>/dev/null)" == linux ]]
}
install_linux_docker(){
  command -v curl >/dev/null || fail "curl is required to download Docker."
  echo "Installing Docker Engine using Docker's official development installer."
  local tmp
  tmp="$(mktemp -d)"
  (
    trap 'rm -rf "$tmp"' EXIT
    curl --fail --show-error --location --proto '=https' --tlsv1.2 https://get.docker.com -o "$tmp/get-docker.sh"
    sudo sh "$tmp/get-docker.sh"
  )
}
install_mac_docker(){
  local tmp docker_arch=amd64
  [[ "$arch" != arm64 ]] || docker_arch=arm64
  tmp="$(mktemp -d)"
  (
    trap 'hdiutil detach "$tmp/mount" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
    mkdir "$tmp/mount"
    echo "Downloading official Docker Desktop for macOS..."
    curl --fail --show-error --location --proto '=https' --tlsv1.2 "https://desktop.docker.com/mac/main/$docker_arch/Docker.dmg" -o "$tmp/Docker.dmg"
    hdiutil attach "$tmp/Docker.dmg" -nobrowse -readonly -mountpoint "$tmp/mount"
    spctl --assess --type execute --verbose "$tmp/mount/Docker.app"
    sudo "$tmp/mount/Docker.app/Contents/MacOS/install"
  )
}
if [[ "$os" == Darwin ]]; then
  export PATH="$HOME/.docker/bin:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin:$PATH"
  if ! docker_ready; then
    [[ -d /Applications/Docker.app ]] || install_mac_docker
    open -a /Applications/Docker.app
    echo "Waiting for Docker Desktop. Complete any first-run and license prompts."
    for ((attempt=0; attempt<180; attempt++)); do
      if docker context inspect desktop-linux >/dev/null 2>&1; then
        export DOCKER_CONTEXT=desktop-linux
      fi
      docker_ready && break
      sleep 5
    done
  fi
else
  if ! docker_ready; then
    export DOCKER_CONTEXT=default
    if ! command -v docker >/dev/null; then
      install_linux_docker
    fi
    if ! docker_ready; then
      if command -v systemctl >/dev/null && sudo systemctl enable --now docker; then
        :
      elif command -v service >/dev/null; then
        sudo service docker start
      else
        fail "Could not start Docker Engine using systemd or service."
      fi
      if ! docker_ready; then
        DOCKER=(sudo docker --context default)
      fi
      for ((attempt=0; attempt<60; attempt++)); do
        docker_ready && break
        sleep 2
      done
    fi
  fi
fi
docker_ready || fail "Docker Linux engine is not ready. Finish any setup prompts or check its service, then rerun."
echo "Docker is ready. Compiling JA2 Web..."
if ! "${DOCKER[@]}" image inspect ja2-builder:1 >/dev/null 2>&1; then
  "${DOCKER[@]}" build --platform linux/amd64 -t ja2-builder:1 -f Dockerfile.builder .
fi
"${DOCKER[@]}" build --platform linux/amd64 --build-arg CLOUD_LOCKER=0 -t ja2-web-mod:local .
if "${DOCKER[@]}" container inspect ja2-web-mod >/dev/null 2>&1; then
  "${DOCKER[@]}" rm -f ja2-web-mod
fi
"${DOCKER[@]}" run -d --platform linux/amd64 --restart unless-stopped --name ja2-web-mod -p 127.0.0.1:8795:80 ja2-web-mod:local
url=http://127.0.0.1:8795/
desktop="$(xdg-user-dir DESKTOP 2>/dev/null || printf '%s/Desktop' "$HOME")"
mkdir -p "$desktop"
if [[ "$os" == Darwin ]]; then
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
