#!/usr/bin/env python3
"""
build_exe.py — Turnkey Packaging Automation Script for ördex Launcher
Builds, verifies, and audits dist/ordex_launcher.exe as a standalone portable binary.

Usage:
    python build_exe.py
    python build_exe.py --skip-tests
    python build_exe.py --no-clean
"""

import os
import sys
import time
import shutil
import struct
import argparse
import subprocess
from pathlib import Path


# -----------------------------------------------------------------------------
# Configuration Constants
# -----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / "dist"
BUILD_DIR = BASE_DIR / "build"
SPEC_FILE = BASE_DIR / "ordex.spec"
TARGET_EXE = DIST_DIR / "ordex_launcher.exe"
LAUNCHER_SCRIPT = BASE_DIR / "launcher.pyw"
ASSETS_DIR = BASE_DIR / "mc" / "assets"
ICON_FILE = ASSETS_DIR / "ordex.ico"

REQUIRED_ASSETS = [
    ASSETS_DIR / "ordex.ico",
    ASSETS_DIR / "ordex_logo.png",
    ASSETS_DIR / "ordex.png",
    ASSETS_DIR / "bg.jpg",
    ASSETS_DIR / "steve.png",
    ASSETS_DIR / "steve_skin.png",
    ASSETS_DIR / "grass.png",
]


def print_banner():
    banner = """
======================================================================
  🦆 ördex Launcher — Standalone Packaging Automation (M2)
======================================================================
  Target Binary : dist/ordex_launcher.exe
  Subsystem     : Windows GUI (Subsystem 2 — Zero Console Flashing)
  UPX Packer    : Disabled (Zero AV Heuristic False Positives)
  Mode          : Standalone Single-File Bundle (--onefile)
======================================================================
"""
    print(banner)


def check_prerequisites():
    """Verify Python version, required modules, and project source assets."""
    print("[1/6] Checking build prerequisites and environment...")

    if sys.version_info < (3, 10):
        print(f"[ERROR] Python 3.10+ required. Current version: {sys.version}")
        sys.exit(1)
    print(f"  [OK] Python: {sys.version.split()[0]} ({sys.executable})")

    try:
        import PyQt6
        from PyQt6 import QtCore, QtGui, QtWidgets
        print(f"  [OK] PyQt6: {QtCore.PYQT_VERSION_STR} found at {Path(PyQt6.__file__).parent}")
    except ImportError as e:
        print(f"[ERROR] PyQt6 is required but not installed: {e}")
        sys.exit(1)

    try:
        import PyInstaller
        print(f"  [OK] PyInstaller: {PyInstaller.__version__}")
    except ImportError:
        print("  [!] PyInstaller not found in active environment. Attempting pip installation...")
        cmd = [sys.executable, "-m", "pip", "install", "pyinstaller==6.22.3"]
        ret = subprocess.run(cmd)
        if ret.returncode != 0:
            print("[ERROR] Failed to install PyInstaller via pip.")
            sys.exit(1)
        import PyInstaller
        print(f"  [OK] Successfully installed PyInstaller: {PyInstaller.__version__}")

    if not LAUNCHER_SCRIPT.is_file():
        print(f"[ERROR] Main entry script not found: {LAUNCHER_SCRIPT}")
        sys.exit(1)
    print(f"  [OK] Entry script: {LAUNCHER_SCRIPT.name} ({LAUNCHER_SCRIPT.stat().st_size:,} bytes)")

    for asset in REQUIRED_ASSETS:
        if not asset.is_file():
            print(f"[ERROR] Required asset missing: {asset}")
            sys.exit(1)
        print(f"  [OK] Asset verified: {asset.relative_to(BASE_DIR)} ({asset.stat().st_size:,} bytes)")


def clean_workspace():
    """Clean previous build artifacts safely."""
    print("[2/6] Cleaning workspace and removing stale build artifacts...")
    if BUILD_DIR.exists():
        try:
            shutil.rmtree(BUILD_DIR)
            print(f"  [OK] Removed stale build cache: {BUILD_DIR}")
        except Exception as e:
            print(f"  [WARN] Could not completely remove build dir: {e}")

    if TARGET_EXE.exists():
        try:
            TARGET_EXE.unlink()
            print(f"  [OK] Removed previous binary: {TARGET_EXE}")
        except PermissionError:
            print(f"[ERROR] Cannot delete {TARGET_EXE}. The application is likely currently running.")
            print("Please close any running instances of ordex_launcher.exe and retry.")
            sys.exit(1)
        except Exception as e:
            print(f"  [WARN] Could not remove previous binary: {e}")


def verify_spec_file():
    """Ensure ordex.spec exists."""
    print("[3/6] Verifying PyInstaller specification file...")
    if not SPEC_FILE.is_file():
        print(f"[ERROR] Spec file not found at: {SPEC_FILE}")
        sys.exit(1)
    print(f"  [OK] Spec file confirmed: {SPEC_FILE.name}")


def run_pyinstaller_build():
    """Execute PyInstaller compilation."""
    print("[4/6] Executing PyInstaller build pipeline...")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        str(SPEC_FILE),
    ]
    print(f"  Executing command: {' '.join(cmd)}")
    start_time = time.time()

    proc = subprocess.Popen(
        cmd,
        cwd=str(BASE_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    for line in proc.stdout:
        stripped = line.rstrip()
        if stripped:
            print(f"    [PyInstaller] {stripped}")

    proc.wait()
    duration = time.time() - start_time

    if proc.returncode != 0:
        print(f"\n[ERROR] PyInstaller build failed with exit code: {proc.returncode}")
        sys.exit(proc.returncode)

    print(f"  [OK] PyInstaller build completed successfully in {duration:.1f}s")


def get_pe_subsystem(filepath: Path) -> int:
    """Directly inspects the PE Optional Header Subsystem field without third-party dependencies."""
    with open(filepath, "rb") as f:
        magic = f.read(2)
        if magic != b"MZ":
            raise ValueError(f"Invalid PE file: missing MZ header, got {magic}")
        f.seek(0x3C)
        e_lfanew = struct.unpack("<I", f.read(4))[0]
        f.seek(e_lfanew)
        pe_sig = f.read(4)
        if pe_sig != b"PE\0\0":
            raise ValueError(f"Invalid PE file: missing PE signature, got {pe_sig}")
        # Offset to Subsystem in Optional Header: 68 bytes (0x44) from start of Optional Header (e_lfanew + 24)
        # Total offset from e_lfanew: 24 + 68 = 92 = 0x5C
        f.seek(e_lfanew + 0x5C)
        subsystem = struct.unpack("<H", f.read(2))[0]
        return subsystem


def verify_binary():
    """Verify binary existence, file size (>25 MB), and PE header subsystem == 2."""
    print("[5/6] Verifying binary architecture and PE headers...")

    if not TARGET_EXE.is_file():
        print(f"[ERROR] Compiled executable not found at: {TARGET_EXE}")
        sys.exit(1)

    file_size = TARGET_EXE.stat().st_size
    file_size_mb = file_size / (1024 * 1024)
    print(f"  [OK] Binary exists: {TARGET_EXE.name} ({file_size_mb:.2f} MB, {file_size:,} bytes)")

    if file_size < 25_000_000:
        print(f"[ERROR] Binary size is unusually small ({file_size_mb:.2f} MB < 25 MB). Bundle may be incomplete.")
        sys.exit(1)
    print("  [OK] Binary size check passed (> 25 MB).")

    subsystem = get_pe_subsystem(TARGET_EXE)
    subsystem_names = {1: "NATIVE", 2: "WINDOWS_GUI", 3: "WINDOWS_CUI"}
    subsystem_str = subsystem_names.get(subsystem, f"UNKNOWN({subsystem})")
    print(f"  [OK] PE Optional Header Subsystem: {subsystem} (IMAGE_SUBSYSTEM_{subsystem_str})")

    if subsystem != 2:
        print(f"[ERROR] Expected Subsystem 2 (IMAGE_SUBSYSTEM_WINDOWS_GUI), got {subsystem}!")
        print("Subsystem 3 causes a command prompt window to flash on startup.")
        sys.exit(1)
    print("  [OK] Subsystem 2 strictly verified: Windows kernel will allocate ZERO console windows!")


def run_smoke_launch():
    """Execute non-interactive headless smoke launch."""
    print("[6/6] Executing headless smoke launch verification...")
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"

    creationflags = 0x08000000 if sys.platform == "win32" else 0
    si = None
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE

    cmd = [str(TARGET_EXE), "--test-launch", "2.0", "-platform", "offscreen"]
    print(f"  Running smoke launch: {' '.join(cmd)}")
    start_t = time.time()

    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=creationflags,
        startupinfo=si,
        text=True,
    )

    try:
        stdout_data, stderr_data = proc.communicate(timeout=30)
        elapsed = time.time() - start_t
        print(f"  Smoke launch completed in {elapsed:.2f}s with returncode {proc.returncode}")
        if stdout_data.strip():
            print(f"    Stdout: {stdout_data.strip()}")
        if stderr_data.strip():
            print(f"    Stderr: {stderr_data.strip()}")

        if proc.returncode != 0:
            print(f"[ERROR] Smoke launch failed with returncode {proc.returncode}")
            sys.exit(1)
        print("  [OK] Smoke test passed cleanly: UI initialized, verified invariants, and exited cleanly.")
    except subprocess.TimeoutExpired:
        proc.kill()
        print("[ERROR] Smoke launch timed out after 30 seconds.")
        sys.exit(1)


def run_e2e_tests():
    """Run project test suite Tier 4 executable tests."""
    print("\n[VERIFICATION] Running Tier 4 Executable & Silent Execution Tests...")
    test_runner = BASE_DIR / "run_tests.py"
    if not test_runner.is_file():
        print(f"  [WARN] Test runner {test_runner.name} not found. Skipping E2E test runner.")
        return

    cmd = [sys.executable, str(test_runner), "--tier", "4"]
    ret = subprocess.run(cmd, cwd=str(BASE_DIR))
    if ret.returncode != 0:
        print(f"[ERROR] Tier 4 tests failed with exit code: {ret.returncode}")
        sys.exit(ret.returncode)
    print("  [OK] 100% of Tier 4 Executable Tests Passed!")


def main():
    parser = argparse.ArgumentParser(description="ördex Launcher Standalone Packaging Automation")
    parser.add_argument("--skip-tests", action="store_true", help="Skip E2E Tier 4 test runner")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip headless smoke launch")
    parser.add_argument("--no-clean", action="store_true", help="Do not clean build cache before compiling")
    args = parser.parse_args()

    print_banner()
    check_prerequisites()

    if not args.no_clean:
        clean_workspace()

    verify_spec_file()
    run_pyinstaller_build()
    verify_binary()

    if not args.skip_smoke:
        run_smoke_launch()

    if not args.skip_tests:
        run_e2e_tests()

    print("\n" + "=" * 70)
    print("  🎉 BUILD & PACKAGING COMPLETE — STANDALONE BINARY READY FOR RELEASE!")
    print(f"  Location: {TARGET_EXE}")
    print(f"  Size    : {TARGET_EXE.stat().st_size / (1024 * 1024):.2f} MB")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
