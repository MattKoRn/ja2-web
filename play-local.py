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
import tempfile

ROOT = Path(__file__).resolve().parent
PLAY = ROOT / "play"
CACHE = ROOT / ".ja2-local"
SITE = CACHE / "site"
ENGINE = ("ja2.js", "ja2.wasm", "ja2.data")
ENGINE_EXPORT = b"_ja2_auto_combat_protocol"
sys.path.insert(0, str(ROOT / "wasm-build"))
from incremental import copy_changed, write_changed, file_hash, files


def check_loader(loader):
    if ENGINE_EXPORT not in loader:
        raise ValueError("This engine does not support the fork's auto-combat. "
                         "Run play-local.py --build-engine.")


def build_command(output=None):
    output = output or SITE
    if os.name == "nt":
        return [sys.executable, str(ROOT / "wasm-build" / "build-windows.py"), str(output)]
    return ["bash", str(ROOT / "wasm-build" / "build-local.sh"), str(output)]


def validate_engine(directory):
    if any(not (directory / name).is_file() or not (directory / name).stat().st_size for name in ENGINE):
        raise ValueError("Engine files missing or empty")
    check_loader((directory / "ja2.js").read_bytes())
    with (directory / "ja2.wasm").open("rb") as wasm:
        if wasm.read(4) != b"\0asm":
            raise ValueError("Invalid WebAssembly engine")


def stage_native_engine(output):
    print("Incremental engine build: Ninja will compile only outdated dependencies.", flush=True)
    subprocess.run(build_command(output), cwd=ROOT, check=True)
    validate_engine(output)


def engine_source_key():
    digest = hashlib.sha256()
    for rel, path in files(ROOT, ("source-ja2", "fsroot", "wasm-build")):
        # Harnesses, docs and tests are not compiler inputs.
        if rel.parts[0] == "wasm-build" and rel.name not in (
                "env.sh", "configure-ja2.sh", "build-local.sh", "build-windows.py", "incremental.py"):
            continue
        digest.update(rel.as_posix().encode() + b"\0" + file_hash(path).encode())
    return digest.hexdigest()


def stage_cached_fork(force=False):
    key = engine_source_key()
    cached = CACHE / "fork-engine" / key
    if not force:
        try:
            validate_engine(cached)
            print("Engine unchanged: skipping tool installation and compilation.", flush=True)
            return cached
        except (OSError, ValueError):
            pass
    cached.mkdir(parents=True, exist_ok=True)
    # Stage to a temporary directory so interrupted builds cannot poison the cache.
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        output = Path(tmp)
        try:
            stage_native_engine(output)
        except FileNotFoundError as exc:
            raise ValueError("Build tool missing. On Windows check Windows Package Manager; "
                             "on Linux/macOS install bash.") from exc
        for name in ENGINE:
            copy_changed(output / name, cached / name)
    return cached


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


def publish_engine(source):
    validate_engine(source)
    # All three assets determine the immutable URL, including data-only edits.
    digest = hashlib.sha256()
    for name in ENGINE:
        digest.update(name.encode() + b"\0" + file_hash(source / name).encode())
    version = digest.hexdigest()[:12]
    engine_dir = SITE / "e" / version
    for name in ENGINE:
        copy_changed(source / name, engine_dir / name)
    return engine_dir


def prepare(args):
    SITE.mkdir(parents=True, exist_ok=True)
    if args.engine_dir is not None:
        engine_dir = publish_engine(args.engine_dir)
    elif args.bundle is not None:
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp, zipfile.ZipFile(args.bundle) as archive:
            source = Path(tmp)
            members = engine_members(archive)
            for name, info in members.items():
                with archive.open(info) as stream, (source / name).open("wb") as dest:
                    shutil.copyfileobj(stream, dest)
            engine_dir = publish_engine(source)
    else:
        engine_dir = publish_engine(stage_cached_fork(force=args.build_engine))
    # Only publish static files after a valid engine is available. Transform
    # HTML in memory; never copy an unstamped page over the installed version.
    changed = 0
    for name in ("settings.html", "privacy.html", "ja2-mov.mp4", "og.png",
                 "data-manifests.json", "server.py"):
        changed += copy_changed(PLAY / name, SITE / name)
    html = (PLAY / "index.html").read_text(encoding="utf-8")
    if "__ENGINE_VERSION__" not in html:
        raise ValueError("Local index.html does not have the expected engine version marker")
    changed += write_changed(SITE / "index.html", html.replace("__ENGINE_VERSION__", engine_dir.name).encode("utf-8"))
    html = (PLAY / "launcher.html").read_text(encoding="utf-8")
    html = html.replace('id="card-cloud" role="button" tabindex="0">',
                        'id="card-cloud" role="button" tabindex="0" hidden>')
    changed += write_changed(SITE / "launcher.html", html.encode("utf-8"))
    print("Website files updated:", changed, flush=True)
    return engine_dir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--bundle", type=Path, help="Path to a matching prebuilt release ZIP")
    group.add_argument("--engine-dir", type=Path, help="Directory containing the three engine files")
    group.add_argument("--build-engine", action="store_true", help="Check and rebuild outdated engine dependencies")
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
