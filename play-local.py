#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serve this checkout's static pages using a precompiled JA2 engine."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
PLAY = ROOT / "play"
CACHE = ROOT / ".ja2-local"
SITE = CACHE / "site"
ENGINE = ("ja2.js", "ja2.wasm", "ja2.data")
RELEASE_API = "https://api.github.com/repos/Virtastic/ja2-web/releases/latest"


def request(url):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": "ja2-web-local"}),
        timeout=120,
    )


def default_bundle():
    CACHE.mkdir(parents=True, exist_ok=True)
    bundle = CACHE / "engine-release.zip"
    if bundle.is_file():
        return bundle
    print("Downloading the official upstream prebuilt JA2 engine (one time)...", flush=True)
    with request(RELEASE_API) as response:
        release = json.load(response)
    assets = [
        a for a in release["assets"]
        if re.fullmatch(r"ja2-web-v[^/]+\.zip", a["name"])
    ]
    if len(assets) != 1:
        raise ValueError("No unique prebuilt release ZIP. Download one from "
                         "https://github.com/Virtastic/ja2-web/releases "
                         "and pass --bundle PATH.")
    tmp = bundle.with_suffix(".part")
    try:
        with request(assets[0]["browser_download_url"]) as response, tmp.open("wb") as out:
            shutil.copyfileobj(response, out)
        with zipfile.ZipFile(tmp) as z:
            engine_members(z)
        tmp.replace(bundle)
    finally:
        tmp.unlink(missing_ok=True)
    print("Cached release:", release["tag_name"], flush=True)
    return bundle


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
    # Prefer an explicitly supplied build, then a complete local build, otherwise
    # the cached upstream release. No Docker, Emscripten or Rust on the player PC.
    local = args.engine_dir
    if local is None and args.bundle is None and all((PLAY / name).is_file() for name in ENGINE):
        local = PLAY
    if local is not None:
        print("Using local engine:", local, flush=True)
        for name in ENGINE:
            shutil.copyfile(local / name, SITE / name)
    else:
        bundle = args.bundle or default_bundle()
        print("Using prebuilt engine:", bundle, flush=True)
        with zipfile.ZipFile(bundle) as archive:
            for name, info in engine_members(archive).items():
                with archive.open(info) as source, (SITE / name).open("wb") as dest:
                    shutil.copyfileobj(source, dest)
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
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError) as exc:
        print(f"JA2 Web could not start: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
