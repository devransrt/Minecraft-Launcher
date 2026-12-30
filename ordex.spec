# -*- mode: python ; coding: utf-8 -*-
"""
ordex.spec — PyInstaller Build Specification for ördex Launcher
Compiles launcher.pyw into a standalone portable PE Subsystem 2 Windows binary.

Architecture Guarantees:
1. Single-file bundle: onefile mode packing binaries and datas directly into EXE block.
2. Silent execution: console=False enforces IMAGE_SUBSYSTEM_WINDOWS_GUI (Subsystem 2).
3. Antivirus hygiene: upx=False disables UPX packer to eliminate heuristic false positives.
4. PyQt6 platform plugins: collect_all('PyQt6') bundles qwindows.dll, qoffscreen.dll, styles, imageformats.
5. Decompression optimization: Filters out unused QML/Quick bloat so startup takes ~1s instead of 30s.
6. Dual-path asset resolution: mc/assets embedded into sys._MEIPASS/mc/assets and sys._MEIPASS/assets.
7. Embedded application icon: mc/assets/ordex.ico embedded into PE resource table.
"""

import os
import sys
from PyInstaller.utils.hooks import collect_all

block_cipher = None

# Dynamically resolve absolute project root from spec location
spec_root = os.path.abspath(SPECPATH)
launcher_script = os.path.join(spec_root, "launcher.pyw")
assets_dir = os.path.join(spec_root, "mc", "assets")
icon_file = os.path.join(assets_dir, "ordex.ico")

# -----------------------------------------------------------------------------
# 1. PyQt6 Comprehensive Plugin & Binary Collection
# -----------------------------------------------------------------------------
pyqt6_datas, pyqt6_binaries, pyqt6_hiddenimports = collect_all("PyQt6")

# Filter out unused QML/Quick/Designer/Multimedia bloat
# This reduces extracted file count from 3,500+ files to <50 files,
# ensuring instant decompression on fresh machines without AV stalls.
clean_datas = [
    d for d in pyqt6_datas
    if "qml" not in d[0].lower() and not d[0].lower().endswith(".qm")
]

clean_binaries = [
    b for b in pyqt6_binaries
    if not any(k in b[0].lower() for k in [
        "quick", "qml", "designer", "multimedia", "avcodec", "avformat",
        "avutil", "swscale", "swresample", "opengl32sw", "shadertools",
        "spatialaudio", "gltf", "assimp"
    ])
]

# -----------------------------------------------------------------------------
# 2. Application Data & Asset Mapping
# -----------------------------------------------------------------------------
project_datas = [
    (assets_dir, "mc/assets"),
    (assets_dir, "assets"),
] + clean_datas

project_binaries = [] + clean_binaries

# -----------------------------------------------------------------------------
# 3. Explicit Hidden Imports
# -----------------------------------------------------------------------------
project_hiddenimports = [
    "PyQt6",
    "PyQt6.QtCore",
    "PyQt6.QtGui",
    "PyQt6.QtWidgets",
    "PyQt6.sip",
    "urllib.request",
    "json",
    "hashlib",
    "uuid",
    "subprocess",
    "platform",
    "pathlib",
    "shutil",
    "zipfile",
    "threading",
    "time",
    "math",
    "random",
    "argparse",
    "traceback",
] + [h for h in pyqt6_hiddenimports if not any(x in h.lower() for x in ["quick", "qml", "designer", "multimedia"])]

# -----------------------------------------------------------------------------
# 4. Module Excludes (Size Optimization & Antivirus Hygiene)
# -----------------------------------------------------------------------------
project_excludes = [
    "tkinter",
    "matplotlib",
    "scipy",
    "pandas",
    "IPython",
    "jupyter",
    "PIL",
    "customtkinter",
    "darkdetect",
    "edge_tts",
    "imageio",
    "imageio_ffmpeg",
    "numpy",
    "tabulate",
    "yt_dlp",
    "PyQt6.QtQuick",
    "PyQt6.QtQml",
    "PyQt6.QtDesigner",
    "PyQt6.QtMultimedia",
    "PyQt6.QtQuick3D",
]

# -----------------------------------------------------------------------------
# 5. Analysis
# -----------------------------------------------------------------------------
a = Analysis(
    [launcher_script],
    pathex=[spec_root],
    binaries=project_binaries,
    datas=project_datas,
    hiddenimports=list(set(project_hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=project_excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# -----------------------------------------------------------------------------
# 6. PYZ Archive
# -----------------------------------------------------------------------------
pyz = PYZ(
    a.pure,
    a.zipped_data,
    cipher=block_cipher,
)

# -----------------------------------------------------------------------------
# 7. Single-File Executable Assembly (EXE)
# -----------------------------------------------------------------------------
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ordex_launcher",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                      # Disable UPX: prevents AV false positives & decompression stalls
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,                  # IMAGE_SUBSYSTEM_WINDOWS_GUI (Subsystem 2) -> Zero console flashing
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_file,                 # Embeds ordex.ico into Windows PE resource directory
)
