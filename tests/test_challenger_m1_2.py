#!/usr/bin/env python3
"""
Adversarial Stress Test Suite for Subprocess Silent Execution and Win32 Window Hiding
Challenger 2 — Milestone 1 (M1: Dual-Path & Runtime Hardening)

Tests:
1. Subprocess Silent Flags Stress Testing:
   - Bitwise OR creationflags preservation across all Win32 creation flags
   - Custom STARTUPINFO dwFlags and wShowWindow merging
   - Input kwargs immutability
   - Concurrent get_silent_kwargs, run_silent, and popen_silent invocations
2. Win32 Console Window Flash Detection:
   - High-frequency Win32 window watchdog via EnumWindows (negative control + live verification)
   - Real-time monitoring of where.exe, java.exe, cmd.exe, and python.exe child processes
   - Concurrency stress under active window watchdog
   - Launcher smoke launches (offscreen, windowed, env-var, pythonw) under active window watchdog
"""

import sys
import os
import time
import subprocess
import threading
import unittest
import ctypes
from ctypes import wintypes
import concurrent.futures

# Add parent directory to path so launcher can be imported
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import launcher


# ==============================================================================
# WIN32 ACTIVE CONSOLE WINDOW WATCHDOG
# ==============================================================================

class Win32ConsoleWatchdog:
    """
    High-frequency Win32 top-level window watchdog using user32.EnumWindows.
    Samples all top-level visible windows every 2 to 5 milliseconds to detect
    any transient or flashing console window during subprocess / launcher execution.
    """

    def __init__(self, sample_interval_sec=0.005):
        self.sample_interval = sample_interval_sec
        self.stop_event = threading.Event()
        self.detected_consoles = []
        self._thread = None
        self.baseline_hwnds = set()

        if sys.platform == "win32":
            self.user32 = ctypes.windll.user32
            self.WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        else:
            self.user32 = None
            self.WNDENUMPROC = None

    def _snapshot_visible_windows(self):
        """Returns set of all currently visible top-level window HWNDs."""
        if not self.user32:
            return set()
        hwnds = set()

        def cb(hwnd, _):
            if self.user32.IsWindowVisible(hwnd):
                hwnds.add(hwnd)
            return True

        self.user32.EnumWindows(self.WNDENUMPROC(cb), 0)
        return hwnds

    def _monitor_loop(self):
        while not self.stop_event.is_set():
            def cb(hwnd, _):
                if not self.user32.IsWindowVisible(hwnd):
                    return True

                # If this window existed before the test started and is not a console, skip
                if hwnd in self.baseline_hwnds:
                    return True

                cls_buf = ctypes.create_unicode_buffer(256)
                self.user32.GetClassNameW(hwnd, cls_buf, 256)
                cname = cls_buf.value

                title_buf = ctypes.create_unicode_buffer(256)
                self.user32.GetWindowTextW(hwnd, title_buf, 256)
                title = title_buf.value

                wpid = wintypes.DWORD()
                self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))

                # Identify console windows
                is_console = (
                    cname == "ConsoleWindowClass" or
                    "cmd.exe" in title.lower() or
                    "conhost.exe" in title.lower() or
                    "c:\\windows\\system32\\cmd" in title.lower()
                )

                if is_console:
                    self.detected_consoles.append({
                        "timestamp": time.time(),
                        "hwnd": hwnd,
                        "class": cname,
                        "title": title,
                        "pid": wpid.value
                    })
                return True

            self.user32.EnumWindows(self.WNDENUMPROC(cb), 0)
            time.sleep(self.sample_interval)

    def start(self):
        if sys.platform != "win32":
            return
        self.stop_event.clear()
        self.detected_consoles.clear()
        self.baseline_hwnds = self._snapshot_visible_windows()
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

    def stop(self):
        if sys.platform != "win32":
            return []
        self.stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        return list(self.detected_consoles)


# ==============================================================================
# SUITE 1: SUBPROCESS SILENT FLAGS ADVERSARIAL STRESS TESTS
# ==============================================================================

class TestSubprocessSilentFlagsStress(unittest.TestCase):
    """Adversarial stress testing of get_silent_kwargs, run_silent, popen_silent."""

    def test_c1_01_default_kwargs_enforces_create_no_window(self):
        """Verify default call produces CREATE_NO_WINDOW and SW_HIDE."""
        kw = launcher.get_silent_kwargs()
        if sys.platform == "win32":
            self.assertIn("creationflags", kw)
            self.assertEqual(kw["creationflags"] & 0x08000000, 0x08000000)
            self.assertIn("startupinfo", kw)
            self.assertIsNotNone(kw["startupinfo"])
            self.assertTrue(bool(kw["startupinfo"].dwFlags & subprocess.STARTF_USESHOWWINDOW))
            self.assertEqual(kw["startupinfo"].wShowWindow, subprocess.SW_HIDE)

    def test_c1_02_preserves_single_creationflags_via_bitwise_or(self):
        """Verify passing various standard creationflags preserves all existing bits."""
        test_flags = [
            ("CREATE_NEW_PROCESS_GROUP", 0x00000200),
            ("DETACHED_PROCESS", 0x00000008),
            ("CREATE_NEW_CONSOLE", 0x00000010),
            ("BELOW_NORMAL_PRIORITY_CLASS", 0x00004000),
            ("IDLE_PRIORITY_CLASS", 0x00000040),
            ("HIGH_PRIORITY_CLASS", 0x00000080),
            ("REALTIME_PRIORITY_CLASS", 0x00000100),
            ("CREATE_UNICODE_ENVIRONMENT", 0x00000400),
        ]
        for name, flag in test_flags:
            with self.subTest(flag=name):
                kw = launcher.get_silent_kwargs({"creationflags": flag})
                if sys.platform == "win32":
                    # Must contain the caller's flag
                    self.assertEqual(
                        kw["creationflags"] & flag, flag,
                        f"Failed to preserve caller's creationflag {name} (0x{flag:X})"
                    )
                    # Must also contain CREATE_NO_WINDOW
                    self.assertEqual(
                        kw["creationflags"] & 0x08000000, 0x08000000,
                        f"Missing CREATE_NO_WINDOW when merged with {name}"
                    )
                    # Total equals bitwise OR
                    self.assertEqual(kw["creationflags"], flag | 0x08000000)

    def test_c1_03_preserves_combined_creationflags(self):
        """Verify multi-flag bitwise combinations are preserved without bit loss."""
        combo = 0x00000200 | 0x00004000 | 0x00000400  # NEW_PROCESS_GROUP | BELOW_NORMAL | UNICODE_ENV
        kw = launcher.get_silent_kwargs({"creationflags": combo})
        if sys.platform == "win32":
            self.assertEqual(kw["creationflags"] & combo, combo)
            self.assertEqual(kw["creationflags"], combo | 0x08000000)

    def test_c1_04_idempotent_when_create_no_window_already_present(self):
        """Verify passing CREATE_NO_WINDOW already does not double or corrupt flags."""
        flags = 0x08000000 | 0x00000200
        kw = launcher.get_silent_kwargs({"creationflags": flags})
        if sys.platform == "win32":
            self.assertEqual(kw["creationflags"], flags)

    def test_c1_05_preserves_custom_startupinfo_dwflags(self):
        """Verify custom STARTUPINFO dwFlags (e.g. USESTDHANDLES) are merged with STARTF_USESHOWWINDOW."""
        si = subprocess.STARTUPINFO()
        custom_flag = 0x00000100  # STARTF_USESTDHANDLES
        si.dwFlags = custom_flag
        kw = launcher.get_silent_kwargs({"startupinfo": si})
        if sys.platform == "win32":
            res_si = kw["startupinfo"]
            # Both caller's custom dwFlags and STARTF_USESHOWWINDOW must be set
            self.assertEqual(res_si.dwFlags & custom_flag, custom_flag)
            self.assertEqual(res_si.dwFlags & subprocess.STARTF_USESHOWWINDOW, subprocess.STARTF_USESHOWWINDOW)
            self.assertEqual(res_si.wShowWindow, subprocess.SW_HIDE)

    def test_c1_06_caller_dict_immutability(self):
        """Verify that get_silent_kwargs does not mutate the caller's input dictionary."""
        caller_dict = {"creationflags": 0x00000200, "timeout": 10, "text": True}
        caller_dict_copy = dict(caller_dict)
        kw = launcher.get_silent_kwargs(caller_dict)

        # caller_dict should not have been mutated
        self.assertEqual(caller_dict, caller_dict_copy)
        self.assertIsNot(kw, caller_dict)

    def test_c1_07_startupinfo_none_handling(self):
        """Verify passing startupinfo=None explicitly does not crash and yields valid STARTUPINFO."""
        kw = launcher.get_silent_kwargs({"startupinfo": None})
        if sys.platform == "win32":
            self.assertIsNotNone(kw["startupinfo"])
            self.assertIsInstance(kw["startupinfo"], subprocess.STARTUPINFO)
            self.assertEqual(kw["startupinfo"].wShowWindow, subprocess.SW_HIDE)

    def test_c1_08_kwargs_none_and_empty_handling(self):
        """Verify passing None or empty dict works cleanly."""
        kw1 = launcher.get_silent_kwargs(None)
        kw2 = launcher.get_silent_kwargs({})
        if sys.platform == "win32":
            self.assertEqual(kw1["creationflags"], 0x08000000)
            self.assertEqual(kw2["creationflags"], 0x08000000)

    def test_c1_09_concurrency_stress_get_silent_kwargs(self):
        """Stress test: 50 concurrent threads calling get_silent_kwargs simultaneously."""
        def worker(thread_id):
            flags = (thread_id << 4) & 0x0000FFFF
            kw = launcher.get_silent_kwargs({"creationflags": flags, "id": thread_id})
            return (
                kw["id"] == thread_id and
                (kw["creationflags"] & 0x08000000 != 0) and
                (kw["creationflags"] & flags == flags)
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            futures = [pool.submit(worker, i) for i in range(50)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        self.assertTrue(all(results), f"Concurrency failure in get_silent_kwargs: {results.count(False)} failed")

    def test_c1_10_concurrent_run_and_popen_silent_execution(self):
        """Stress test: 20 concurrent threads running run_silent and popen_silent."""
        def run_worker(tid):
            cmd = [sys.executable, "-c", f"import sys; sys.stdout.write('run_{tid}')"]
            res = launcher.run_silent(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
            return res.returncode == 0 and res.stdout == f"run_{tid}"

        def popen_worker(tid):
            cmd = [sys.executable, "-c", f"import sys; sys.stdout.write('popen_{tid}')"]
            proc = launcher.popen_silent(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            out, err = proc.communicate(timeout=10)
            return proc.returncode == 0 and out == f"popen_{tid}"

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            f_run = [pool.submit(run_worker, i) for i in range(10)]
            f_popen = [pool.submit(popen_worker, i) for i in range(10)]
            all_futures = f_run + f_popen
            results = [f.result() for f in concurrent.futures.as_completed(all_futures)]

        self.assertTrue(all(results), f"Subprocess concurrency failed: {results.count(False)} failures")


# ==============================================================================
# SUITE 2: WIN32 CONSOLE WINDOW FLASH DETECTION HARNESS
# ==============================================================================

class TestWin32ConsoleWindowWatchdog(unittest.TestCase):
    """
    Adversarial verification of Win32 Console Window hiding using
    active EnumWindows continuous sampling.
    """

    @classmethod
    def setUpClass(cls):
        if sys.platform != "win32":
            raise unittest.SkipTest("Win32 window watchdog requires Windows OS")
        cls.watchdog = Win32ConsoleWatchdog(sample_interval_sec=0.003)

    def test_c2_01_oracle_validation_negative_control(self):
        """
        Oracle Validation: Ensure watchdog actively detects visible consoles
        when a process is intentionally spawned WITHOUT CREATE_NO_WINDOW
        and WITH CREATE_NEW_CONSOLE.
        """
        self.watchdog.start()
        try:
            # Intentionally spawn visible console
            proc = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(0.3)"],
                creationflags=subprocess.CREATE_NEW_CONSOLE
            )
            proc.wait(timeout=5)
        finally:
            detected = self.watchdog.stop()

        self.assertGreater(
            len(detected), 0,
            "Watchdog oracle failure: Failed to detect intentional visible ConsoleWindowClass!"
        )
        classes = [d["class"] for d in detected]
        self.assertIn("ConsoleWindowClass", classes)

    def test_c2_02_silent_where_javaw_zero_flashes(self):
        """Verify 'where javaw' executed via run_silent produces zero console windows."""
        self.watchdog.start()
        try:
            res = launcher.run_silent(["where", "javaw"], capture_output=True, text=True, timeout=5)
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Flashing console window detected during 'where javaw': {detected}"
        )

    def test_c2_03_silent_cmd_echo_zero_flashes(self):
        """Verify 'cmd.exe /c echo' executed via run_silent produces zero console windows."""
        self.watchdog.start()
        try:
            res = launcher.run_silent(["cmd.exe", "/c", "echo silent_execution_ok"], capture_output=True, text=True, timeout=5)
            self.assertEqual(res.returncode, 0)
            self.assertIn("silent_execution_ok", res.stdout)
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Flashing console window detected during 'cmd.exe /c echo': {detected}"
        )

    def test_c2_04_silent_python_child_zero_flashes(self):
        """Verify python console child process via popen_silent produces zero console windows."""
        self.watchdog.start()
        try:
            proc = launcher.popen_silent(
                [sys.executable, "-c", "import time; time.sleep(0.2); print('silent_done')"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            out, err = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0)
            self.assertIn("silent_done", out)
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Flashing console window detected during popen_silent python child: {detected}"
        )

    def test_c2_05_concurrent_subprocesses_zero_flashes(self):
        """Stress test: 10 concurrent subprocesses executing simultaneously produce zero console windows."""
        self.watchdog.start()
        try:
            def task(i):
                return launcher.run_silent(
                    ["cmd.exe", "/c", f"echo thread_{i}"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )

            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                futures = [pool.submit(task, i) for i in range(10)]
                results = [f.result() for f in concurrent.futures.as_completed(futures)]

            for r in results:
                self.assertEqual(r.returncode, 0)
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Console window flash detected during concurrent subprocesses: {detected}"
        )

    def test_c2_06_launcher_offscreen_smoke_launch_zero_flashes(self):
        """Verify launcher.pyw --test-launch 1.5 -platform offscreen produces zero console windows."""
        self.watchdog.start()
        try:
            proc = subprocess.Popen(
                [sys.executable, "launcher.pyw", "--test-launch", "1.5", "-platform", "offscreen"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=0x08000000
            )
            out, err = proc.communicate(timeout=10)
            self.assertEqual(
                proc.returncode, 0,
                f"Smoke launch failed with returncode {proc.returncode}. Stderr: {err}"
            )
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Console window flash detected during offscreen smoke launch: {detected}"
        )

    def test_c2_07_launcher_windowed_smoke_launch_zero_flashes(self):
        """
        Verify launcher.pyw --test-launch 1.5 with full GUI desktop rendering
        produces ZERO console windows while opening and rendering its Qt window.
        """
        self.watchdog.start()
        try:
            proc = subprocess.Popen(
                [sys.executable, "launcher.pyw", "--test-launch", "1.5"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=0x08000000
            )
            out, err = proc.communicate(timeout=10)
            self.assertEqual(
                proc.returncode, 0,
                f"Windowed smoke launch failed with code {proc.returncode}. Stderr: {err}"
            )
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Console window flash detected during windowed smoke launch: {detected}"
        )

    def test_c2_08_launcher_env_var_smoke_launch_zero_flashes(self):
        """Verify ORDEX_SMOKE_TEST=1 smoke launch produces zero console windows."""
        env = os.environ.copy()
        env["ORDEX_SMOKE_TEST"] = "1"
        env["QT_QPA_PLATFORM"] = "offscreen"

        self.watchdog.start()
        try:
            proc = subprocess.Popen(
                [sys.executable, "launcher.pyw"],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=0x08000000
            )
            out, err = proc.communicate(timeout=10)
            self.assertEqual(
                proc.returncode, 0,
                f"Env-var smoke launch failed with code {proc.returncode}. Stderr: {err}"
            )
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Console window flash detected during env-var smoke launch: {detected}"
        )

    def test_c2_09_launcher_pythonw_smoke_launch_zero_flashes(self):
        """
        Verify executing launcher via pythonw.exe (GUI subsystem) directly
        executes and exits cleanly without console allocation or flashing.
        """
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        if not os.path.isfile(pythonw):
            raise unittest.SkipTest("pythonw.exe not found")

        self.watchdog.start()
        try:
            proc = subprocess.Popen(
                [pythonw, "launcher.pyw", "--test-launch", "1.5", "-platform", "offscreen"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            proc.wait(timeout=10)
            self.assertEqual(proc.returncode, 0)
        finally:
            detected = self.watchdog.stop()

        self.assertEqual(
            len(detected), 0,
            f"Console window flash detected during pythonw smoke launch: {detected}"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
