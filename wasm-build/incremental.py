"""Content-aware staging shared by the launcher and native builders."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def copy_changed(source, dest):
    if dest.is_file() and source.stat().st_size == dest.stat().st_size:
        if file_hash(source) == file_hash(dest):
            return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Atomic replacement; retain destination mtime when contents are unchanged.
    fd, tmp = tempfile.mkstemp(dir=dest.parent)
    os.close(fd)
    try:
        shutil.copyfile(source, tmp)
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return True


def write_changed(dest, content):
    if dest.is_file() and dest.read_bytes() == content:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(content)
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return True


def excluded(rel):
    parts = rel.parts
    if any(part in (".git", "target", "build", "build-wasm", "__pycache__") for part in parts):
        return True
    name = rel.as_posix()
    return (any(name == p.rstrip("/") or name.startswith(p) for p in (
        "fsroot/gamedata/", "fsroot/mods/simplified-chinese-localization/",
        "fsroot/mods/o-fortuna/", "source-ja2/assets/mods/",
        "wasm-build/smoke/", "wasm-build/smoke2/", "wasm-build/fltk-release-",
        "wasm-build/fltk.tar.gz", "source-ja2/build"))
        or (parts[0] == "fsroot" and rel.suffix.lower() == ".slf"))


def files(root, folders):
    for folder in folders:
        for path in sorted((root / folder).rglob("*")):
            rel = path.relative_to(root)
            if not excluded(rel) and path.is_file():
                yield rel, path


def mirror(root, work):
    folders = ("source-ja2", "fsroot")
    expected = set()
    changed = 0
    for rel, source in files(root, folders):
        expected.add(rel)
        changed += copy_changed(source, work / rel)
    for rel, dest in files(work, folders):
        if rel not in expected:
            dest.unlink()
            changed += 1
    # Remove excluded game data/mods from old build mirrors; never touch user data.
    for rel in ("fsroot/gamedata", "fsroot/mods/simplified-chinese-localization",
                "fsroot/mods/o-fortuna"):
        if (work / rel).is_dir():
            shutil.rmtree(work / rel)
    for dest in (work / "fsroot").rglob("*"):
        if dest.is_file() and dest.suffix.lower() == ".slf":
            dest.unlink()
    (work / "source-ja2" / "assets" / "mods").mkdir(parents=True, exist_ok=True)
    print("Engine source files updated:", changed, flush=True)


def preload_stamp(work):
    # Explicit link dependency: changes/additions/deletions in preloaded data
    # must trigger a relink even when all C++ objects are up-to-date.
    lines = [rel.as_posix() + " " + file_hash(path)
             for rel, path in files(work, ("fsroot",))]
    dest = work / "ja2-preload.stamp"
    write_changed(dest, ("\n".join(lines) + "\n").encode())
    return dest


if __name__ == "__main__":
    import sys
    root, work = map(Path, sys.argv[1:3])
    mirror(root, work)
    preload_stamp(work)
