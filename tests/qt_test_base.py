"""
Centralized Qt Test Base & Fixture Harness.
Enforces headless offscreen Qt platform execution and manages singleton QApplication.
Provides zero-dependency PE header inspection and Win32 console window watchdog.
"""

import os
import sys
import unittest
import struct

# GUARANTEE headless execution before ANY Qt import
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import QCoreApplication

_qapp_instance = None


def get_qapp():
    """Returns the existing QApplication instance or initializes a headless singleton."""
    global _qapp_instance
    if _qapp_instance is None:
        _qapp_instance = QApplication.instance()
        if _qapp_instance is None:
            _qapp_instance = QApplication(sys.argv)
    return _qapp_instance


class QtTestCase(unittest.TestCase):
    """Base test case providing a headless QApplication and cleanup fixtures."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = get_qapp()

    def setUp(self):
        super().setUp()
        self.app = get_qapp()
        self._tracked_widgets = []

    def track_widget(self, widget: QWidget):
        """Track a widget to ensure proper cleanup and deletion in tearDown."""
        self._tracked_widgets.append(widget)
        return widget

    def process_events(self, iterations: int = 5):
        """Process pending Qt events to simulate event loop cycles."""
        for _ in range(iterations):
            self.app.processEvents()

    def tearDown(self):
        for widget in self._tracked_widgets:
            try:
                if hasattr(widget, "timer") and hasattr(widget.timer, "stop"):
                    widget.timer.stop()
                if hasattr(widget, "avatar_debounce_timer") and hasattr(widget.avatar_debounce_timer, "stop"):
                    widget.avatar_debounce_timer.stop()
                if hasattr(widget, "live_bg") and hasattr(widget.live_bg, "timer"):
                    widget.live_bg.timer.stop()
                if hasattr(widget, "char_3d") and hasattr(widget.char_3d, "timer"):
                    widget.char_3d.timer.stop()
                widget.close()
                widget.deleteLater()
            except Exception:
                pass
        self._tracked_widgets.clear()
        self.process_events(3)
        super().tearDown()


def get_pe_subsystem(filepath: str) -> int:
    """
    Parses PE header of a Windows executable without external dependencies.
    Returns:
        2 for IMAGE_SUBSYSTEM_WINDOWS_GUI (Windowed, zero console)
        3 for IMAGE_SUBSYSTEM_WINDOWS_CUI (Console application)
    """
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
        # Offset to Subsystem in Optional Header: 68 bytes from start of Optional Header
        # COFF header length = 20 bytes; Magic = 2 bytes
        f.seek(e_lfanew + 24 + 68)
        subsystem = struct.unpack("<H", f.read(2))[0]
        return subsystem


def check_process_for_consoles(pid: int) -> list:
    """
    Enumerates all visible top-level Windows and checks if any ConsoleWindowClass
    belongs to the specified process ID.
    Returns a list of (hwnd, class_name) tuples.
    """
    import ctypes
    from ctypes import wintypes

    if sys.platform != "win32":
        return []

    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    consoles = []

    def enum_cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            wpid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            if wpid.value == pid:
                cls_buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls_buf, 256)
                if cls_buf.value == "ConsoleWindowClass":
                    consoles.append((hwnd, cls_buf.value))
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    return consoles
