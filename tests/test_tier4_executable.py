"""
Tier 4: Real-World Standalone Executable & Silent Execution Harness Test Suite.
Verifies the production standalone portable binary (dist/ordex_launcher.exe):
1. PE Subsystem Parser validation (verifying GUI vs Console detection)
2. Win32 console window watchdog functionality
3. Standalone binary existence check (graceful skip if not yet compiled)
4. PE header subsystem == 2 (IMAGE_SUBSYSTEM_WINDOWS_GUI) verification
5. Clean environment / PATH isolation (running without Python in PATH)
6. Real-time Win32 console window watchdog (verifying zero ConsoleWindowClass windows)
7. Non-interactive CLI launch flag (--test-launch <timeout>) verification
8. Non-interactive environment variable smoke launch (ORDEX_SMOKE_TEST=1) verification
"""

import os
import sys
import time
import subprocess
import unittest

from tests.qt_test_base import (
    QtTestCase,
    get_pe_subsystem,
    check_process_for_consoles,
)


class TestTier4Executable(QtTestCase):
    """Tier 4: Standalone Executable & Silent Execution Tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        cls.dist_dir = os.path.join(cls.base_dir, "dist")
        cls.exe_path = os.path.join(cls.dist_dir, "ordex_launcher.exe")

    def require_binary(self):
        """Helper to skip test gracefully when binary has not yet been compiled."""
        if not os.path.isfile(self.exe_path):
            raise unittest.SkipTest(f"Executable not found at {self.exe_path}. Milestone M2 build pending.")

    # -------------------------------------------------------------------------
    # Verification Utilities Validation (runs in dev mode)
    # -------------------------------------------------------------------------

    def test_e0_pe_subsystem_parser_against_windows_binaries(self):
        """Verify the pure Python PE parser accurately distinguishes GUI (2) vs Console (3)."""
        if sys.platform != "win32":
            raise unittest.SkipTest("PE parser verification requires Windows OS")

        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        cmd_path = os.path.join(system_root, "System32", "cmd.exe")
        notepad_path = os.path.join(system_root, "System32", "notepad.exe")

        if os.path.isfile(cmd_path):
            self.assertEqual(get_pe_subsystem(cmd_path), 3, "cmd.exe must have PE Subsystem 3 (CUI)")
        if os.path.isfile(notepad_path):
            self.assertEqual(get_pe_subsystem(notepad_path), 2, "notepad.exe must have PE Subsystem 2 (GUI)")

    def test_e0_win32_console_watchdog_capability(self):
        """Verify that check_process_for_consoles runs without error on current system."""
        if sys.platform != "win32":
            raise unittest.SkipTest("Win32 console watchdog requires Windows OS")

        # Check current process PID
        consoles = check_process_for_consoles(os.getpid())
        self.assertIsInstance(consoles, list)

    # -------------------------------------------------------------------------
    # Standalone Binary Tests (dist/ordex_launcher.exe)
    # -------------------------------------------------------------------------

    def test_e1_binary_existence_and_size(self):
        """Verify compiled standalone binary exists and has expected size (>15MB)."""
        self.require_binary()
        self.assertTrue(os.path.isfile(self.exe_path))
        file_size = os.path.getsize(self.exe_path)
        self.assertGreater(file_size, 15_000_000, f"Executable should be bundled standalone (>15MB), found {file_size} bytes")

    def test_e2_pe_header_subsystem_is_windows_gui(self):
        """Verify PE Subsystem == 2 (IMAGE_SUBSYSTEM_WINDOWS_GUI) to prevent OS console allocation."""
        self.require_binary()
        subsystem = get_pe_subsystem(self.exe_path)
        self.assertEqual(
            subsystem, 2,
            f"PE Subsystem must be 2 (IMAGE_SUBSYSTEM_WINDOWS_GUI), got {subsystem}. "
            "Subsystem 3 causes CMD window flash at startup!"
        )

    def test_e3_clean_environment_path_isolation(self):
        """Verify binary executes cleanly in an isolated environment without Python in PATH."""
        self.require_binary()

        # Construct minimal isolated PATH without Python
        clean_path = r"C:\Windows\System32;C:\Windows;C:\Windows\System32\Wbem"
        isolated_env = {
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
            "SystemDrive": os.environ.get("SystemDrive", "C:"),
            "TEMP": os.environ.get("TEMP", r"C:\Windows\Temp"),
            "TMP": os.environ.get("TMP", r"C:\Windows\Temp"),
            "PATH": clean_path,
            "QT_QPA_PLATFORM": "offscreen",
        }

        creationflags = 0x08000000 if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            [self.exe_path, "--test-launch", "2"],
            env=isolated_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creationflags
        )

        try:
            stdout_data, stderr_data = proc.communicate(timeout=15)
            self.assertEqual(
                proc.returncode, 0,
                f"Binary failed with isolated PATH. Return code: {proc.returncode}, "
                f"stderr: {stderr_data.decode('utf-8', errors='replace')}"
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            self.fail("Binary timed out under clean PATH isolation")

    def test_e4_silent_execution_watchdog_zero_consoles(self):
        """Verify zero ConsoleWindowClass windows are created during application execution."""
        self.require_binary()
        if sys.platform != "win32":
            raise unittest.SkipTest("Console window watchdog requires Windows OS")

        creationflags = 0x08000000
        proc = subprocess.Popen(
            [self.exe_path, "--test-launch", "3"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creationflags
        )

        detected_consoles = []
        start_time = time.time()

        # Poll for 2.5 seconds during startup and initial rendering
        while proc.poll() is None and (time.time() - start_time) < 3.0:
            consoles = check_process_for_consoles(proc.pid)
            if consoles:
                detected_consoles.extend(consoles)
            time.sleep(0.05)

        try:
            stdout_data, stderr_data = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            self.fail("Binary failed to exit within expected test launch timeout")

        self.assertEqual(
            len(detected_consoles), 0,
            f"Detected flashing console window during execution: {detected_consoles}"
        )
        self.assertEqual(proc.returncode, 0, f"Expected returncode 0, got {proc.returncode}")

    def test_e5_cli_test_launch_clean_exit(self):
        """Verify --test-launch non-interactive argument exits cleanly with return code 0."""
        self.require_binary()

        creationflags = 0x08000000 if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            [self.exe_path, "--test-launch", "1.5"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creationflags
        )

        try:
            stdout_data, stderr_data = proc.communicate(timeout=10)
            self.assertEqual(
                proc.returncode, 0,
                f"Binary did not exit cleanly on --test-launch. Stderr: {stderr_data.decode('utf-8', errors='replace')}"
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            self.fail("Binary timed out on --test-launch")

    def test_e6_env_var_smoke_launch(self):
        """Verify ORDEX_SMOKE_TEST=1 environment variable triggers non-interactive exit with code 0."""
        self.require_binary()

        smoke_env = os.environ.copy()
        smoke_env["ORDEX_SMOKE_TEST"] = "1"
        smoke_env["QT_QPA_PLATFORM"] = "offscreen"

        creationflags = 0x08000000 if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            [self.exe_path],
            env=smoke_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creationflags
        )

        try:
            stdout_data, stderr_data = proc.communicate(timeout=10)
            self.assertEqual(
                proc.returncode, 0,
                f"Binary did not exit cleanly on ORDEX_SMOKE_TEST=1. Stderr: {stderr_data.decode('utf-8', errors='replace')}"
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            self.fail("Binary timed out on ORDEX_SMOKE_TEST=1")


if __name__ == "__main__":
    unittest.main()
