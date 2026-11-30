#!/usr/bin/env bash
# Build the pinned fork without containers. Windows invokes this inside WSL.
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
    for cmd in git curl cmake ninja pkg-config cc c++ python3 rsync; do
      command -v "$cmd" >/dev/null || missing=1
    done
    if [ "$missing" = 1 ]; then
      if ! command -v apt-get >/dev/null; then
        echo "Install Git, curl, CMake, Ninja, pkg-config, a C/C++ compiler, Python 3 and rsync using your package manager." >&2
        exit 1
      fi
      echo "Installing missing build prerequisites through apt (sudo may ask for your password)."
      sudo apt-get update
      sudo apt-get install git curl ca-certificates cmake ninja-build pkg-config build-essential python3 rsync
    fi
    ;;
  Darwin)
    if ! xcode-select -p >/dev/null 2>&1; then
      xcode-select --install
      echo "Complete Apple Command Line Tools setup and relaunch." >&2
      exit 1
    fi
    missing=0
    for cmd in git curl cmake ninja pkg-config python3 rsync; do
      command -v "$cmd" >/dev/null || missing=1
    done
    if [ "$missing" = 1 ]; then
      if ! command -v brew >/dev/null; then
        echo "Install Homebrew from https://brew.sh/ and relaunch." >&2
        exit 1
      fi
      brew install cmake ninja pkg-config rsync
    fi
    ;;
  *) echo "Build requires Linux, macOS or WSL Ubuntu." >&2; exit 1 ;;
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
rustup component add --toolchain "$rust" rust-src
rustup target add --toolchain "$rust" wasm32-unknown-emscripten

sdk="$tools/emsdk-$emscripten"
if [ ! -d "$sdk/.git" ]; then
  git clone --depth 1 https://github.com/emscripten-core/emsdk.git "$sdk"
fi
if [ ! -f "$sdk/.emscripten" ]; then
  "$sdk/emsdk" install "$emscripten"
fi
"$sdk/emsdk" activate "$emscripten"
. "$sdk/emsdk_env.sh"
emcc --version
rustup run "$rust" rustc --version
export JA2_RUST_TOOLCHAIN="$rust"

# Keep objects on the host filesystem (especially WSL, not /mnt/c).
# Mirror source inputs only, excluding commercial game data and build caches.
key="$(printf '%s' "$src" | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest()[:16])')"
work="$HOME/.cache/ja2-web/work-$key"
mkdir -p "$work"
rsync -a --delete \
  --exclude '/source-ja2/build*/' --exclude '/source-ja2/assets/mods/' \
  --exclude 'target/' --exclude '__pycache__/' --exclude '.git/' \
  --exclude '/fsroot/gamedata/' --exclude '/fsroot/*.slf' --exclude '/fsroot/mods/simplified-chinese-localization/' \
  --exclude '/fsroot/mods/o-fortuna/' \
  --exclude '/wasm-build/smoke/' --exclude '/wasm-build/smoke2/' \
  --exclude '/wasm-build/fltk-release-*/' --exclude '/wasm-build/fltk.tar.gz' \
  "$src/source-ja2" "$src/fsroot" "$src/wasm-build" "$work/"
mkdir -p "$work/source-ja2/assets/mods"
find "$work/wasm-build" -type f -name '*.sh' -exec python3 -c 'import pathlib,sys; p=pathlib.Path(sys.argv[1]); b=p.read_bytes(); n=b.replace(b"\r\n",b"\n"); p.write_bytes(n) if n!=b else None' {} \;
cd "$work"
bash wasm-build/configure-ja2.sh
. wasm-build/env.sh
jobs="${JA2_BUILD_JOBS:-4}"
ninja -C build-wasm -j "$jobs" ja2
for name in ja2.js ja2.wasm ja2.data; do
  test -s "build-wasm/$name"
done
grep -q '_ja2_auto_combat_protocol' build-wasm/ja2.js
cp build-wasm/ja2.js build-wasm/ja2.wasm build-wasm/ja2.data "$out/"
echo "Compatible fork engine built successfully."
