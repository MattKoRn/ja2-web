#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build and serve the local JA2 Web fork without containers."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
PLAY = ROOT / "play"
CACHE = ROOT / ".ja2-local"
SITE = CACHE / "site"
ENGINE = ("ja2.js", "ja2.wasm", "ja2.data")
ENGINE_EXPORT = b"_ja2_auto_combat_protocol"


def check_loader(loader):
    if ENGINE_EXPORT not in loader:
        raise ValueError("This engine does not support the fork's auto-combat. "
                         "Run play-local.py --build-engine.")


def build_command():
    script = ROOT / "wasm-build" / "build-local.sh"
    if os.name != "nt":
        return ["bash", str(script), str(SITE)]
    try:
        result = subprocess.run(["wsl.exe", "--list", "--quiet"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError as exc:
        raise ValueError("Install Ubuntu with wsl --install -d Ubuntu in an Administrator terminal, "
                         "finish Ubuntu setup, then double-click Play-JA2.cmd.") from exc
    raw = result.stdout
    listing = raw.decode("utf-16-le" if b"\0" in raw else "utf-8-sig", errors="replace")
    names = [line.strip().lstrip("\ufeff") for line in listing.splitlines()]
    distros = [name for name in names if name.startswith("Ubuntu") or name == "Debian"]
    if result.returncode or not distros:
        raise ValueError("Install Ubuntu once with wsl --install -d Ubuntu in an "
                         "Administrator terminal. Open Ubuntu and finish username/password "
                         "setup before relaunching Play-JA2.cmd. Docker is not needed.")
    distro = "Ubuntu" if "Ubuntu" in distros else distros[0]
    return ["wsl.exe", "--distribution", distro, "--exec", "bash", "-c",
            'set -e -o pipefail; script=$(wslpath -a "$1"); output=$(wslpath -a "$2"); '
            'tr -d "\\r" < "$script" | bash -s -- "$output" "$(dirname "$script")/.."',
            "ja2-build", str(script), str(SITE)]


def stage_native_engine():
    print("Building the compatible JA2 fork engine (no containers)...", flush=True)
    subprocess.run(build_command(), cwd=ROOT, check=True)
    check_loader((SITE / "ja2.js").read_bytes())


def engine_source_key():
    # Cache compiled engines by contents of the actual build inputs, not by
    # upstream release or by a potentially stale local HTML file.
    digest = hashlib.sha256()
    for folder in ("source-ja2", "fsroot", "wasm-build"):
        for path in sorted((ROOT / folder).rglob("*")):
            rel = path.relative_to(ROOT)
            if not path.is_file() or any(p in (".git", "target", "build", "__pycache__") for p in rel.parts):
                continue
            if any(rel.as_posix().startswith(prefix) for prefix in (
                "fsroot/gamedata/", "fsroot/mods/simplified-chinese-localization/",
                "fsroot/mods/o-fortuna/", "source-ja2/assets/mods/",
                "wasm-build/smoke/", "wasm-build/smoke2/", "wasm-build/fltk-release-",
                "wasm-build/fltk.tar.gz", "source-ja2/build"
            )):
                continue
            digest.update(rel.as_posix().encode() + b"\0")
            with path.open("rb") as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(chunk)
            digest.update(b"\0")
    digest.update(b"ja2-native-build-v1")
    return digest.hexdigest()


def stage_cached_fork(force=False):
    key = engine_source_key()
    cached = CACHE / "fork-engine" / key
    if not force and all((cached / name).is_file() for name in ENGINE):
        check_loader((cached / "ja2.js").read_bytes())
        for name in ENGINE:
            shutil.copyfile(cached / name, SITE / name)
        print("Using cached compatible fork engine:", cached, flush=True)
        return
    try:
        stage_native_engine()
    except FileNotFoundError as exc:
        raise ValueError("Build tool missing. On Windows install WSL Ubuntu; on Linux/macOS "
                         "install bash and rerun the launcher.") from exc
    cached.mkdir(parents=True, exist_ok=True)
    for name in ENGINE:
        shutil.copyfile(SITE / name, cached / name)


def engine_members(archive):
    # The release ships e/<hash>/ja2.{js,wasm,data}. Older bundles may be flat.
    # Require a complete trio in one directory; never mix builds or extract arbitrary paths.
    groups = {}
    for info in archive.infolist():
        path = PurePosixPath(info.filename)
        if not info.is_dir() and path.name in ENGINE:
            group = groups.setdefault(path.parent, {})
            if path.name in group:
                raise ValueError("Duplicate engine file in release ZIP")
            group[path.name] = info
    complete = [group for group in groups.values() if set(group) == set(ENGINE)]
    if len(complete) != 1:
        raise ValueError("ZIP must contain exactly one complete ja2.js/ja2.wasm/ja2.data set")
    return complete[0]


def prepare(args):
    SITE.mkdir(parents=True, exist_ok=True)
    # Keep fork HTML, not the upstream release's UI or backend configuration.
    for name in ("index.html", "launcher.html", "settings.html", "privacy.html",
                 "ja2-mov.mp4", "og.png", "data-manifests.json", "server.py"):
        shutil.copyfile(PLAY / name, SITE / name)
    # Default to a fork build; never silently load a vanilla upstream release.
    if args.build_engine:
        stage_cached_fork(force=True)
    elif args.engine_dir is not None:
        local = args.engine_dir
        check_loader((local / "ja2.js").read_bytes())
        for name in ENGINE:
            shutil.copyfile(local / name, SITE / name)
    elif args.bundle is not None:
        with zipfile.ZipFile(args.bundle) as archive:
            members = engine_members(archive)
            check_loader(archive.read(members["ja2.js"]))
            for name, info in members.items():
                with archive.open(info) as source, (SITE / name).open("wb") as dest:
                    shutil.copyfileobj(source, dest)
    else:
        stage_cached_fork()
    check_loader((SITE / "ja2.js").read_bytes())
    if any(not (SITE / name).stat().st_size for name in ENGINE):
        raise ValueError("Engine files must not be empty")
    with (SITE / "ja2.wasm").open("rb") as wasm:
        if wasm.read(4) != b"\0asm":
            raise ValueError("ja2.wasm is not a WebAssembly binary")
        wasm.seek(0)
        digest = hashlib.sha256()
        for block in iter(lambda: wasm.read(1024 * 1024), b""):
            digest.update(block)
    version = digest.hexdigest()[:12]
    engine_dir = SITE / "e" / version
    engine_dir.mkdir(parents=True, exist_ok=True)
    for name in ENGINE:
        (SITE / name).replace(engine_dir / name)
    index = SITE / "index.html"
    html = index.read_text(encoding="utf-8")
    if "__ENGINE_VERSION__" not in html:
        raise ValueError("Local index.html does not have the expected engine version marker")
    index.write_text(html.replace("__ENGINE_VERSION__", version), encoding="utf-8")
    launcher = SITE / "launcher.html"
    html = launcher.read_text(encoding="utf-8")
    html = html.replace('id="card-cloud" role="button" tabindex="0">',
                        'id="card-cloud" role="button" tabindex="0" hidden>')
    launcher.write_text(html, encoding="utf-8")
    return engine_dir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--bundle", type=Path, help="Path to a matching prebuilt release ZIP")
    group.add_argument("--engine-dir", type=Path, help="Directory containing the three engine files")
    group.add_argument("--build-engine", action="store_true", help="Force a fresh native fork build")
    parser.add_argument("--port", type=int, default=8795)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--prepare-only", action="store_true", help="Stage static HTML files without serving")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    try:
        engine_dir = prepare(args)
        print("Static website ready:", SITE, flush=True)
        print("Engine:", engine_dir, flush=True)
        if args.prepare_only:
            return 0
        os.environ.update(HOST="127.0.0.1", PORT=str(args.port),
                          OPENMW_LAUNCHER="1", CLOUD_API="",
                          JA2_OPEN_BROWSER="0" if args.no_browser else "1")
        print(f"Open http://localhost:{args.port}/ in Chrome or Edge (Ctrl+C to stop).", flush=True)
        runpy.run_path(str(SITE / "server.py"), run_name="__main__")
    except KeyboardInterrupt:
        print("\nJA2 Web stopped.")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"JA2 Web could not start: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
