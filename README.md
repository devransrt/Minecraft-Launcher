# Ordex Launcher (Minecraft Launcher)

**English** | [Türkçe](README.tr.md)

A desktop Minecraft launcher UI and test suite built with Python and PyQt6.

> **Disclaimer:** This project is not affiliated with, endorsed by, or associated with Mojang AB or Microsoft. No copyrighted Minecraft game files (`jar`, `assets`, `libraries`, `versions`, `natives`, `mods`, etc.) are included in this repository.

## Features

- **PyQt6 GUI (`launcher.pyw`):** Launch the game with version selection, resolution, and memory (RAM) options.
- **Java Detection:** Automatically checks the installed Java version.
- **Directory Management:** Organizes `versions`, `assets`, `libraries`, `mods`, `resourcepacks`, `shaderpacks`, and `skins` inside a local `mc/` directory.
- **Packaging (`build_exe.py` / `ordex.spec`):** Builds a standalone `.exe` via PyInstaller.
- **Test Suite (`run_tests.py`, `tests/`):** Unit and integration tests covering interactions and launch flows.

## Installation & Usage

```bash
pip install PyQt6
python launcher.pyw
```

### Run Tests

```bash
python run_tests.py
```

### Build Executable

```bash
python build_exe.py
```
