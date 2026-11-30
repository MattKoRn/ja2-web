#!/usr/bin/env python3
"""Native Windows WASM toolchain bootstrap and incremental build."""
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import winreg

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ["LOCALAPPDATA"]) / "ja2-web-build"
SDK_VERSION = "6.0.1"
RUST_VERSION = "nightly-2026-07-02-x86_64-pc-windows-msvc"
TARGET = "wasm32-unknown-emscripten"
ENV = os.environ.copy()


def run(*args, cwd=None, **kwargs):
    return subprocess.run([str(a) for a in args], cwd=cwd, env=ENV,
                          check=True, **kwargs)


def prepend_paths(paths):
    valid = [str(p) for p in paths if p.is_dir()]
    ENV["PATH"] = os.pathsep.join(valid + [ENV.get("PATH", "")])


def refresh_paths():
    # Installers change the registry, not the running process's environment.
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE,
                       r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(hive, key) as k:
                value, _ = winreg.QueryValueEx(k, "Path")
            ENV["PATH"] += os.pathsep + os.path.expandvars(value)
        except OSError:
            pass
    local = Path(os.environ["LOCALAPPDATA"])
    program = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    prepend_paths([Path.home() / ".cargo" / "bin", program / "Git" / "cmd",
                   program / "CMake" / "bin", local / "Programs" / "Git" / "cmd",
                   local / "Programs" / "CMake" / "bin",
                   local / "Microsoft" / "WinGet" / "Links"])
    packages = local / "Microsoft" / "WinGet" / "Packages"
    prepend_paths([p.parent for p in packages.glob("Ninja-build.Ninja*/**/ninja.exe")])


def find(name):
    return shutil.which(name, path=ENV.get("PATH"))


def install(package, extra=()):
    winget = find("winget.exe")
    if not winget:
        raise RuntimeError("Windows Package Manager is needed to install " + package +
                           ". Install App Installer from Microsoft Store, then relaunch.")
    print("Installing Windows build prerequisite:", package, flush=True)
    run(winget, "install", "--id", package, "--exact", "--source", "winget",
        "--accept-source-agreements", "--accept-package-agreements", *extra)
    refresh_paths()


def require(name, package):
    path = find(name)
    if not path:
        install(package)
        path = find(name)
    if not path:
        raise RuntimeError("Cannot find " + name + " after installation. Restart the launcher.")
    return path


def batch_environment(directory, command):
    # Commands are fixed strings; paths are passed as cwd, not interpolated.
    # /u makes SET output UTF-16, including non-ASCII Windows usernames.
    result = run(os.environ.get("COMSPEC", "cmd.exe"), "/d", "/u", "/c",
                 command + " >nul && set", cwd=directory, stdout=subprocess.PIPE)
    for line in result.stdout.decode("utf-16-le", errors="replace").splitlines():
        if "=" in line and not line.startswith("="):
            key, value = line.split("=", 1)
            ENV[key.upper()] = value


def visual_studio():
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    vswhere = installer / "vswhere.exe"

    def locate():
        if not vswhere.is_file():
            return None
        result = run(vswhere, "-latest", "-products", "*", "-requires",
                     "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                     "-property", "installationPath", "-utf8", stdout=subprocess.PIPE)
        value = result.stdout.decode("utf-8").strip()
        return Path(value) / "Common7" / "Tools" if value else None

    directory = locate()
    if directory is None:
        install("Microsoft.VisualStudio.2022.BuildTools", (
            "--override", "--passive --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"))
        directory = locate()
    if directory is None:
        raise RuntimeError("Install the Desktop development with C++ workload in Visual Studio Installer, then relaunch.")
    batch_environment(directory, "call VsDevCmd.bat -arch=x64 -host_arch=x64")
    if not find("cl.exe") or not find("link.exe"):
        raise RuntimeError("Microsoft C++ compiler/linker environment could not be initialized.")


def setup():
    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("The pinned native Windows build currently requires x64 Windows.")
    CACHE.mkdir(parents=True, exist_ok=True)
    refresh_paths()
    git = require("git.exe", "Git.Git")
    cmake = require("cmake.exe", "Kitware.CMake")
    ninja = require("ninja.exe", "Ninja-build.Ninja")
    visual_studio()
    rustup = require("rustup.exe", "Rustlang.Rustup")
    run(rustup, "toolchain", "install", RUST_VERSION, "--profile", "minimal",
        "--component", "rust-src", "--target", TARGET)
    ENV["RUSTUP_TOOLCHAIN"] = RUST_VERSION
    ENV["RUSTFLAGS"] = "-Ctarget-feature=+atomics,+bulk-memory,+mutable-globals,+simd128"
    ENV["EMCC_CFLAGS"] = "-pthread -fexceptions -msimd128"

    sdk = CACHE / ("emsdk-" + SDK_VERSION)
    if not (sdk / "emsdk.py").is_file():
        run(git, "clone", "--depth", "1", "https://github.com/emscripten-core/emsdk.git", sdk)
    if not (sdk / "upstream" / "emscripten" / "emcc.bat").is_file():
        run(sys.executable, sdk / "emsdk.py", "install", SDK_VERSION, cwd=sdk)
    run(sys.executable, sdk / "emsdk.py", "activate", SDK_VERSION, cwd=sdk)
    batch_environment(sdk, "call emsdk_env.bat")
    ENV["RUSTUP_TOOLCHAIN"] = RUST_VERSION
    toolchain = sdk / "upstream" / "emscripten" / "cmake" / "Modules" / "Platform" / "Emscripten.cmake"
    if not toolchain.is_file():
        raise RuntimeError("Emscripten CMake toolchain missing")
    return cmake, ninja, toolchain


def mirror(work):
    # Copy source only. Keep generated objects in the separate build directory.
    # robocopy returns 0..7 for successful operations including changes.
    exclusions = {"source-ja2": [str(ROOT / "source-ja2" / "assets" / "mods")],
                  "fsroot": ["gamedata", "simplified-chinese-localization", "o-fortuna"]}
    for name in ("source-ja2", "fsroot"):
        source = ROOT / name
        dest = work / name
        dest.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["robocopy", str(source), str(dest), "/MIR", "/XJ",
                                 "/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS",
                                 "/XD", ".git", "target", "__pycache__", "build", "build-wasm",
                                 *exclusions[name], *[str(p) for p in source.glob("build*") if p.is_dir()],
                                 *(["/XF", "*.slf", "*.SLF"] if name == "fsroot" else [])],
                                env=ENV)
        if result.returncode >= 8:
            raise RuntimeError("Source copy failed (robocopy exit %d)" % result.returncode)
    (work / "source-ja2" / "assets" / "mods").mkdir(parents=True, exist_ok=True)


def flags(work):
    # Read the same pinned flags used by the Unix build, not a divergent copy.
    source = (ROOT / "wasm-build" / "env.sh").read_text(encoding="utf-8")
    def extract(name):
        match = re.search(r'^export ' + name + r'="([^"]*)"', source, re.M)
        if not match:
            raise RuntimeError("Missing build flags: " + name)
        return match.group(1).replace("\\\n", " ").strip()
    common = extract("JA2_COMMON_FLAGS")
    # CMake separates these with UNIX_COMMAND; quote the full preload argument.
    link = extract("JA2_LINK_FLAGS").replace("$JA2WEB_ROOT/fsroot@/game",
                    '"' + (work / "fsroot").as_posix() + '@/game"')
    return common, link


def build(output):
    cmake, ninja, toolchain = setup()
    key = hashlib.sha256(str(ROOT).encode()).hexdigest()[:12]
    work = CACHE / ("work-" + key)
    work.mkdir(parents=True, exist_ok=True)
    mirror(work)
    build_dir = work / "build-wasm"
    common, link = flags(work)
    run(cmake, "-S", work / "source-ja2", "-B", build_dir, "-G", "Ninja",
        "-DCMAKE_TOOLCHAIN_FILE=" + toolchain.as_posix(),
        "-DCMAKE_MAKE_PROGRAM=" + Path(ninja).as_posix(),
        "-DCMAKE_BUILD_TYPE=Release", "-DWITH_UNITTESTS=OFF", "-DBUILD_LAUNCHER=OFF",
        "-DWITH_RUST_BINARIES=OFF", "-DWITH_EDITOR_SLF=OFF", "-DEXTRA_DATA_DIR=/game",
        "-DCMAKE_C_FLAGS=" + common, "-DCMAKE_CXX_FLAGS=" + common,
        "-DJA2_WASM_LINK_FLAGS=" + link, "-DCMAKE_POLICY_VERSION_MINIMUM=3.5")
    run(cmake, "--build", build_dir, "--target", "ja2", "--parallel",
        os.environ.get("JA2_BUILD_JOBS", "4"))
    names = ("ja2.js", "ja2.wasm", "ja2.data")
    if any(not (build_dir / name).is_file() or not (build_dir / name).stat().st_size for name in names):
        raise RuntimeError("Missing engine build outputs")
    if b"_ja2_auto_combat_protocol" not in (build_dir / "ja2.js").read_bytes():
        raise RuntimeError("Compiled engine lacks auto-combat support")
    with (build_dir / "ja2.wasm").open("rb") as f:
        if f.read(4) != b"\0asm":
            raise RuntimeError("Invalid WebAssembly output")
    output.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copyfile(build_dir / name, output / name)
    print("Compatible native Windows engine compiled successfully.", flush=True)


if __name__ == "__main__":
    try:
        build(Path(sys.argv[1]).resolve())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print("Windows engine build failed: " + str(exc), file=sys.stderr)
        sys.exit(1)
