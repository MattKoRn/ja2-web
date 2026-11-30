#!/usr/bin/env bash
# Build the pinned fork without containers. Windows uses build-windows.py.
set -eo pipefail
src="$(cd "${2:-$(dirname "$0")/..}" && pwd)"
out="$1"
emscripten=6.0.1
rust=nightly-2026-07-02
tools="$HOME/.cache/ja2-web/toolchain"
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
mkdir -p "$tools" "$out"

case "$(uname -s)" in
  Linux)
    missing=0
    for cmd in git curl cmake ninja pkg-config cc c++ python3; do
      command -v "$cmd" >/dev/null || missing=1
    done
    if [ "$missing" = 1 ]; then
      if ! command -v apt-get >/dev/null; then
        echo "Install Git, curl, CMake, Ninja, pkg-config, a C/C++ compiler, Python 3 using your package manager." >&2
        exit 1
      fi
      echo "Installing missing build prerequisites through apt (sudo may ask for your password)."
      sudo apt-get update
      sudo apt-get install git curl ca-certificates cmake ninja-build pkg-config build-essential python3
    fi
    ;;
  Darwin)
    if ! xcode-select -p >/dev/null 2>&1; then
      xcode-select --install
      echo "Complete Apple Command Line Tools setup and relaunch." >&2
      exit 1
    fi
    missing=0
    for cmd in git curl cmake ninja pkg-config python3; do
      command -v "$cmd" >/dev/null || missing=1
    done
    if [ "$missing" = 1 ]; then
      if ! command -v brew >/dev/null; then
        echo "Install Homebrew from https://brew.sh/ and relaunch." >&2
        exit 1
      fi
      brew install cmake ninja pkg-config
    fi
    ;;
  *) echo "Build requires Linux or macOS." >&2; exit 1 ;;
esac

if ! command -v rustup >/dev/null; then
  echo "Installing Rust's official rustup toolchain manager..."
  installer="$(mktemp)"
  curl --fail --show-error --location --proto '=https' --tlsv1.2 https://sh.rustup.rs -o "$installer"
  sh "$installer" -y --profile minimal --default-toolchain none
  rm -f "$installer"
fi
if ! rustup run "$rust" rustc --version >/dev/null 2>&1; then
  rustup toolchain install "$rust" --profile minimal
fi
if ! rustup component list --installed --toolchain "$rust" | grep -qx rust-src; then
  rustup component add --toolchain "$rust" rust-src
fi
if ! rustup target list --installed --toolchain "$rust" | grep -qx wasm32-unknown-emscripten; then
  rustup target add --toolchain "$rust" wasm32-unknown-emscripten
fi

sdk="$tools/emsdk-$emscripten"
if [ ! -d "$sdk/.git" ]; then
  git clone --depth 1 https://github.com/emscripten-core/emsdk.git "$sdk"
fi
if [ ! -f "$sdk/.emscripten" ]; then
  "$sdk/emsdk" install "$emscripten"
  "$sdk/emsdk" activate "$emscripten"
fi
. "$sdk/emsdk_env.sh"
emcc --version
rustup run "$rust" rustc --version
export JA2_RUST_TOOLCHAIN="$rust"

# Keep objects on the host filesystem.
# Mirror source inputs only, excluding commercial game data and build caches.
key="$(printf '%s' "$src" | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest()[:16])')"
work="$HOME/.cache/ja2-web/work-$key"
mkdir -p "$work"
python3 "$src/wasm-build/incremental.py" "$src" "$work"
mkdir -p "$work/wasm-build"
python3 - "$src" "$work" <<'PY'
import sys
from pathlib import Path
root, work = map(Path, sys.argv[1:])
sys.path.insert(0, str(root / "wasm-build"))
from incremental import write_changed
for name in ("env.sh", "configure-ja2.sh"):
    write_changed(work / "wasm-build" / name, (root / "wasm-build" / name).read_bytes().replace(b"\r\n", b"\n"))
PY
cd "$work"
bash wasm-build/configure-ja2.sh "-DJA2_PRELOAD_STAMP=$work/ja2-preload.stamp"
. wasm-build/env.sh
jobs="${JA2_BUILD_JOBS:-4}"
ninja -C build-wasm -j "$jobs" ja2
for name in ja2.js ja2.wasm ja2.data; do
  test -s "build-wasm/$name"
done
grep -q '_ja2_auto_combat_protocol' build-wasm/ja2.js
cp build-wasm/ja2.js build-wasm/ja2.wasm build-wasm/ja2.data "$out/"
echo "Compatible fork engine built successfully."
