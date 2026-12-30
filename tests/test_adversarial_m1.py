"""
Adversarial Stress Test Suite for Milestone 1 (M1: Dual-Path & Runtime Hardening).
Author: Empirical Challenger 1

Stress-tests:
1. Dual-Path Asset Resolution (edge paths, slashes, prefixes, whitespace, traversal, missing files)
2. Frozen Environment Simulation (sys.frozen, sys._MEIPASS, override precedence, fallbacks, non-existent directories)
3. CLI Argument Parsing & Env Interaction (tricky numeric inputs, negative/zero values, Qt args interleaving, env precedence)
4. Headless Offscreen Process Execution (live subprocess execution, exit codes, component assertion corruptions)
"""

import os
import sys
import tempfile
import shutil
import subprocess
import unittest
from unittest.mock import patch, MagicMock

# Enforce headless Qt offscreen platform
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from tests.qt_test_base import QtTestCase
import launcher


class TestAdversarialDualPath(QtTestCase):
    """Adversarial stress testing for get_ui_asset, get_base_dir, and get_portable_dir."""

    def setUp(self):
        super().setUp()
        self.workspace_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.orig_frozen = getattr(sys, "frozen", None)
        self.orig_meipass = getattr(sys, "_MEIPASS", None)
        self.orig_executable = sys.executable

    def tearDown(self):
        # Restore sys state
        if self.orig_frozen is None:
            if hasattr(sys, "frozen"):
                delattr(sys, "frozen")
        else:
            sys.frozen = self.orig_frozen

        if self.orig_meipass is None:
            if hasattr(sys, "_MEIPASS"):
                delattr(sys, "_MEIPASS")
        else:
            sys._MEIPASS = self.orig_meipass

        sys.executable = self.orig_executable
        super().tearDown()

    # -------------------------------------------------------------------------
    # 1. Dual-Path Asset Resolution Edge Cases
    # -------------------------------------------------------------------------

    def test_adv_asset_empty_string(self):
        """Stress: Empty string relative path should not throw unhandled exceptions."""
        res = launcher.get_ui_asset("")
        self.assertIsInstance(res, str)
        self.assertTrue(len(res) > 0)

    def test_adv_asset_whitespace_string(self):
        """Stress: Whitespace-only string should resolve without throwing uncaught exceptions."""
        res = launcher.get_ui_asset("   ")
        self.assertIsInstance(res, str)
        self.assertTrue(len(res) > 0)

    def test_adv_asset_tab_newline_string(self):
        """Stress: String with tab and newline characters."""
        res = launcher.get_ui_asset("\t\n")
        self.assertIsInstance(res, str)

    def test_adv_asset_forward_and_backward_slashes(self):
        """Stress: Mixed forward and backward slashes should resolve identically to normalized path."""
        p1 = launcher.get_ui_asset("assets/ordex_logo.png")
        p2 = launcher.get_ui_asset("assets\\ordex_logo.png")
        p3 = launcher.get_ui_asset("/assets/ordex_logo.png")
        p4 = launcher.get_ui_asset("\\assets\\ordex_logo.png")
        p5 = launcher.get_ui_asset("assets//ordex_logo.png")
        p6 = launcher.get_ui_asset("assets\\\\ordex_logo.png")

        self.assertTrue(os.path.isfile(p1), f"p1 not found: {p1}")
        self.assertEqual(os.path.normpath(p1), os.path.normpath(p2))
        self.assertEqual(os.path.normpath(p1), os.path.normpath(p3))
        self.assertEqual(os.path.normpath(p1), os.path.normpath(p4))
        self.assertEqual(os.path.normpath(p1), os.path.normpath(p5))
        self.assertEqual(os.path.normpath(p1), os.path.normpath(p6))

    def test_adv_asset_relative_prefixes(self):
        """Stress: Stripping 'mc/' and '/mc/' prefixes correctly."""
        p_plain = launcher.get_ui_asset("assets/ordex_logo.png")
        p_mc = launcher.get_ui_asset("mc/assets/ordex_logo.png")
        p_slash_mc = launcher.get_ui_asset("/mc/assets/ordex_logo.png")
        p_backslash_mc = launcher.get_ui_asset("\\mc\\assets\\ordex_logo.png")

        self.assertEqual(os.path.normpath(p_plain), os.path.normpath(p_mc))
        self.assertEqual(os.path.normpath(p_plain), os.path.normpath(p_slash_mc))
        self.assertEqual(os.path.normpath(p_plain), os.path.normpath(p_backslash_mc))

    def test_adv_asset_nested_and_traversal_paths(self):
        """Stress: Path traversal and nested directory structures."""
        # Traversal within tree
        p_traversal = launcher.get_ui_asset("mc/../mc/assets/ordex_logo.png")
        p_norm = launcher.get_ui_asset("assets/ordex_logo.png")
        self.assertTrue(os.path.isfile(p_traversal))
        self.assertEqual(os.path.normpath(p_traversal), os.path.normpath(p_norm))

    def test_adv_asset_missing_file_fallback(self):
        """Stress: Missing asset returns fallback candidate path without throwing."""
        res = launcher.get_ui_asset("assets/definitely_nonexistent_test_asset_12345.png")
        self.assertIsInstance(res, str)
        # Should point under BUNDLE_DIR/mc/...
        expected = os.path.normpath(os.path.join(launcher.get_base_dir(), "mc", "assets", "definitely_nonexistent_test_asset_12345.png"))
        self.assertEqual(os.path.normpath(res), expected)
        self.assertFalse(os.path.isfile(res))

    def test_adv_asset_deeply_nested_missing(self):
        """Stress: Deeply nested non-existent path."""
        res = launcher.get_ui_asset("very/deeply/nested/nonexistent/subfolder/file.dat")
        self.assertIsInstance(res, str)
        self.assertFalse(os.path.isfile(res))

    # -------------------------------------------------------------------------
    # 2. Frozen Environment Simulation & Override Precedence
    # -------------------------------------------------------------------------

    def test_adv_frozen_override_precedence(self):
        """Stress: User overrides in PORTABLE_DIR/mc/ must strictly take precedence over BUNDLE_DIR/mc/."""
        with tempfile.TemporaryDirectory() as bundle_dir, tempfile.TemporaryDirectory() as portable_dir:
            # Create bundled asset
            b_mc_assets = os.path.join(bundle_dir, "mc", "assets")
            os.makedirs(b_mc_assets, exist_ok=True)
            with open(os.path.join(b_mc_assets, "logo.png"), "w") as f:
                f.write("BUNDLED_VERSION")

            # Create portable user override asset
            p_mc_assets = os.path.join(portable_dir, "mc", "assets")
            os.makedirs(p_mc_assets, exist_ok=True)
            with open(os.path.join(p_mc_assets, "logo.png"), "w") as f:
                f.write("USER_OVERRIDE_VERSION")

            # Simulate PyInstaller frozen state
            sys.frozen = True
            sys._MEIPASS = bundle_dir
            sys.executable = os.path.join(portable_dir, "ordex_launcher.exe")

            resolved = launcher.get_ui_asset("assets/logo.png")
            self.assertEqual(os.path.normpath(resolved), os.path.normpath(os.path.join(p_mc_assets, "logo.png")))
            with open(resolved, "r") as f:
                content = f.read()
            self.assertEqual(content, "USER_OVERRIDE_VERSION")

    def test_adv_frozen_bundle_fallback_when_portable_missing(self):
        """Stress: When portable override is absent, bundle BUNDLE_DIR/mc/ is loaded."""
        with tempfile.TemporaryDirectory() as bundle_dir, tempfile.TemporaryDirectory() as portable_dir:
            b_mc_assets = os.path.join(bundle_dir, "mc", "assets")
            os.makedirs(b_mc_assets, exist_ok=True)
            with open(os.path.join(b_mc_assets, "theme.jpg"), "w") as f:
                f.write("BUNDLED_THEME")

            sys.frozen = True
            sys._MEIPASS = bundle_dir
            sys.executable = os.path.join(portable_dir, "ordex_launcher.exe")

            resolved = launcher.get_ui_asset("assets/theme.jpg")
            self.assertEqual(os.path.normpath(resolved), os.path.normpath(os.path.join(b_mc_assets, "theme.jpg")))
            with open(resolved, "r") as f:
                content = f.read()
            self.assertEqual(content, "BUNDLED_THEME")

    def test_adv_frozen_secondary_bundle_fallback_without_mc(self):
        """Stress: Fallback #3 when assets are bundled directly under BUNDLE_DIR/<rel> (without 'mc')."""
        with tempfile.TemporaryDirectory() as bundle_dir, tempfile.TemporaryDirectory() as portable_dir:
            # Asset is placed in bundle_dir/assets/direct.png instead of bundle_dir/mc/assets/direct.png
            b_assets = os.path.join(bundle_dir, "assets")
            os.makedirs(b_assets, exist_ok=True)
            with open(os.path.join(b_assets, "direct.png"), "w") as f:
                f.write("DIRECT_BUNDLE")

            sys.frozen = True
            sys._MEIPASS = bundle_dir
            sys.executable = os.path.join(portable_dir, "ordex_launcher.exe")

            resolved = launcher.get_ui_asset("assets/direct.png")
            self.assertEqual(os.path.normpath(resolved), os.path.normpath(os.path.join(b_assets, "direct.png")))
            with open(resolved, "r") as f:
                self.assertEqual(f.read(), "DIRECT_BUNDLE")

    def test_adv_frozen_both_directories_nonexistent(self):
        """Stress: Simulated frozen mode where both portable and bundle directories do not exist on disk."""
        sys.frozen = True
        sys._MEIPASS = "C:\\definitely_ghost_bundle_dir_xyz987"
        sys.executable = "C:\\definitely_ghost_portable_dir_xyz987\\ordex.exe"

        res = launcher.get_ui_asset("assets/test.png")
        self.assertIsInstance(res, str)
        self.assertEqual(
            os.path.normpath(res),
            os.path.normpath("C:\\definitely_ghost_bundle_dir_xyz987\\mc\\assets\\test.png")
        )

    def test_adv_frozen_without_meipass_attribute(self):
        """Stress: sys.frozen is True but sys._MEIPASS is absent or removed."""
        sys.frozen = True
        if hasattr(sys, "_MEIPASS"):
            delattr(sys, "_MEIPASS")
        with tempfile.TemporaryDirectory() as portable_dir:
            sys.executable = os.path.join(portable_dir, "ordex.exe")
            # get_base_dir() should safely fall back to script directory without raising AttributeError
            base = launcher.get_base_dir()
            self.assertEqual(os.path.normpath(base), os.path.normpath(os.path.dirname(os.path.abspath(launcher.__file__))))

    def test_adv_frozen_persistent_data_isolation(self):
        """Stress: Verify persistent mutable directories strictly isolate to PORTABLE_DIR and never BUNDLE_DIR."""
        with tempfile.TemporaryDirectory() as bundle_dir, tempfile.TemporaryDirectory() as portable_dir:
            sys.frozen = True
            sys._MEIPASS = bundle_dir
            sys.executable = os.path.join(portable_dir, "ordex_launcher.exe")

            inst = self.track_widget(launcher.OrdexLauncher())
            # Portable data paths must be rooted under portable_dir
            self.assertTrue(inst.mc_dir.startswith(portable_dir))
            self.assertTrue(inst.versions_dir.startswith(portable_dir))
            self.assertTrue(inst.skins_dir.startswith(portable_dir))
            self.assertTrue(inst.logs_dir.startswith(portable_dir))
            self.assertTrue(inst.mods_dir.startswith(portable_dir))

            # Ensure NONE point to bundle_dir
            self.assertFalse(inst.mc_dir.startswith(bundle_dir))
            self.assertFalse(inst.versions_dir.startswith(bundle_dir))
            self.assertFalse(inst.skins_dir.startswith(bundle_dir))
            self.assertFalse(inst.logs_dir.startswith(bundle_dir))
            self.assertFalse(inst.mods_dir.startswith(bundle_dir))

            # Verify settings write to portable_dir
            inst.settings["username"] = "AdversarialTester"
            inst.save_settings()
            expected_settings_path = os.path.join(inst.mc_dir, "launcher_settings.json")
            self.assertTrue(os.path.isfile(expected_settings_path))
            self.assertTrue(expected_settings_path.startswith(portable_dir))
            self.assertFalse(expected_settings_path.startswith(bundle_dir))


class TestAdversarialCLIArgs(unittest.TestCase):
    """Adversarial stress testing for parse_launcher_args and environment interactions."""

    def setUp(self):
        self.orig_env_smoke = os.environ.get("ORDEX_SMOKE_TEST")
        if "ORDEX_SMOKE_TEST" in os.environ:
            del os.environ["ORDEX_SMOKE_TEST"]

    def tearDown(self):
        if self.orig_env_smoke is not None:
            os.environ["ORDEX_SMOKE_TEST"] = self.orig_env_smoke
        elif "ORDEX_SMOKE_TEST" in os.environ:
            del os.environ["ORDEX_SMOKE_TEST"]

    # -------------------------------------------------------------------------
    # 1. Tricky Numeric Inputs to --test-launch
    # -------------------------------------------------------------------------

    def test_adv_cli_bare_flag(self):
        """Stress: Bare --test-launch should default to 1.5s timeout."""
        cfg = launcher.parse_launcher_args(["--test-launch"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)
        self.assertEqual(cfg["qt_args"], [])

    def test_adv_cli_zero_timeout(self):
        """Stress: --test-launch 0 should guard against 0s freeze and fallback to default 1.5s."""
        cfg = launcher.parse_launcher_args(["--test-launch", "0"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)

    def test_adv_cli_negative_space_timeout(self):
        """
        Stress: --test-launch -5 where '-5' is passed with space.
        Python argparse parses '-5' as float(-5.0) for --test-launch,
        and parse_launcher_args guards negative timeout, defaulting to 1.5s.
        """
        cfg = launcher.parse_launcher_args(["--test-launch", "-5"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)
        self.assertEqual(cfg["qt_args"], [])
        self.assertEqual(cfg["parsed"].test_launch, -5.0)

    def test_adv_cli_negative_equals_timeout(self):
        """Stress: --test-launch=-5 explicitly passes negative float."""
        cfg = launcher.parse_launcher_args(["--test-launch=-5"])
        self.assertTrue(cfg["test_mode"])
        # Negative timeout guarded to default 1.5
        self.assertEqual(cfg["timeout"], 1.5)

    def test_adv_cli_equals_float(self):
        """Stress: --test-launch=3.14 formatted with equals."""
        cfg = launcher.parse_launcher_args(["--test-launch=3.14"])
        self.assertTrue(cfg["test_mode"])
        self.assertAlmostEqual(cfg["timeout"], 3.14, places=2)

    def test_adv_cli_space_float(self):
        """Stress: --test-launch 3.14 formatted with space."""
        cfg = launcher.parse_launcher_args(["--test-launch", "3.14"])
        self.assertTrue(cfg["test_mode"])
        self.assertAlmostEqual(cfg["timeout"], 3.14, places=2)

    def test_adv_cli_tiny_positive_timeout(self):
        """Stress: Very small positive timeout e.g. 0.05 seconds."""
        cfg = launcher.parse_launcher_args(["--test-launch", "0.05"])
        self.assertTrue(cfg["test_mode"])
        self.assertAlmostEqual(cfg["timeout"], 0.05, places=3)

    def test_adv_cli_invalid_float_exits_code_2(self):
        """Stress: Invalid non-numeric input e.g. --test-launch abc must raise SystemExit(2)."""
        with patch("sys.stderr"):
            with self.assertRaises(SystemExit) as cm:
                launcher.parse_launcher_args(["--test-launch", "abc"])
            self.assertEqual(cm.exception.code, 2)

    # -------------------------------------------------------------------------
    # 2. Qt Argument Interleaving & Ordering
    # -------------------------------------------------------------------------

    def test_adv_cli_qt_args_interleaved_before(self):
        """Stress: Qt args appearing before launcher flag."""
        cfg = launcher.parse_launcher_args(["-platform", "offscreen", "--test-launch", "2.0"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 2.0)
        self.assertEqual(cfg["qt_args"], ["-platform", "offscreen"])

    def test_adv_cli_qt_args_interleaved_after(self):
        """Stress: Qt args appearing after launcher flag."""
        cfg = launcher.parse_launcher_args(["--test-launch", "2.0", "-platform", "offscreen"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 2.0)
        self.assertEqual(cfg["qt_args"], ["-platform", "offscreen"])

    def test_adv_cli_qt_args_no_value_flag(self):
        """
        Stress: When --test-launch is followed immediately by -platform,
        argparse must NOT consume '-platform' as the test-launch timeout!
        """
        cfg = launcher.parse_launcher_args(["--test-launch", "-platform", "offscreen"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)
        self.assertEqual(cfg["qt_args"], ["-platform", "offscreen"])

    def test_adv_cli_complex_mixed_qt_flags(self):
        """Stress: Multiple Qt flags interleaved before, between, and after."""
        raw = ["-style", "Fusion", "--test-launch=1.0", "-geometry", "1024x768", "-platform", "offscreen"]
        cfg = launcher.parse_launcher_args(raw)
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.0)
        self.assertEqual(cfg["qt_args"], ["-style", "Fusion", "-geometry", "1024x768", "-platform", "offscreen"])

    # -------------------------------------------------------------------------
    # 3. Environment Variable Interaction & Precedence
    # -------------------------------------------------------------------------

    def test_adv_env_smoke_test_standard(self):
        """Stress: ORDEX_SMOKE_TEST='1' activates smoke test mode."""
        os.environ["ORDEX_SMOKE_TEST"] = "1"
        cfg = launcher.parse_launcher_args([])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)

    def test_adv_env_smoke_test_custom_timeout(self):
        """Stress: ORDEX_SMOKE_TEST='3.5' parses custom float timeout."""
        os.environ["ORDEX_SMOKE_TEST"] = "3.5"
        cfg = launcher.parse_launcher_args([])
        self.assertTrue(cfg["test_mode"])
        self.assertAlmostEqual(cfg["timeout"], 3.5, places=2)

    def test_adv_env_smoke_test_zero(self):
        """Stress: ORDEX_SMOKE_TEST='0' defaults safely to 1.5."""
        os.environ["ORDEX_SMOKE_TEST"] = "0"
        cfg = launcher.parse_launcher_args([])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)

    def test_adv_env_smoke_test_negative(self):
        """Stress: ORDEX_SMOKE_TEST='-2.0' defaults safely to 1.5."""
        os.environ["ORDEX_SMOKE_TEST"] = "-2.0"
        cfg = launcher.parse_launcher_args([])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)

    def test_adv_env_smoke_test_non_numeric(self):
        """Stress: ORDEX_SMOKE_TEST='true' handles non-float strings safely without crashing."""
        os.environ["ORDEX_SMOKE_TEST"] = "true"
        cfg = launcher.parse_launcher_args([])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)

    def test_adv_env_smoke_test_empty(self):
        """Stress: ORDEX_SMOKE_TEST='' (empty string) does not trigger test mode."""
        os.environ["ORDEX_SMOKE_TEST"] = ""
        cfg = launcher.parse_launcher_args([])
        self.assertFalse(cfg["test_mode"])

    def test_adv_precedence_cli_over_env(self):
        """Stress: Explicit CLI flag overrides ORDEX_SMOKE_TEST value."""
        os.environ["ORDEX_SMOKE_TEST"] = "10.0"
        cfg = launcher.parse_launcher_args(["--test-launch", "2.5"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 2.5)

    def test_adv_precedence_cli_bare_over_env(self):
        """Stress: Explicit bare CLI flag overrides ORDEX_SMOKE_TEST value to 1.5."""
        os.environ["ORDEX_SMOKE_TEST"] = "10.0"
        cfg = launcher.parse_launcher_args(["--test-launch"])
        self.assertTrue(cfg["test_mode"])
        self.assertEqual(cfg["timeout"], 1.5)


class TestAdversarialOffscreenExecution(QtTestCase):
    """Adversarial stress testing for live offscreen launcher instantiation and smoke verification."""

    def test_adv_verify_smoke_test_clean_pass(self):
        """Stress: Verify OrdexLauncher passes full verify_smoke_test() contract without exceptions."""
        inst = self.track_widget(launcher.OrdexLauncher())
        self.assertTrue(inst.verify_smoke_test())

    def test_adv_verify_smoke_test_detects_corrupted_bg(self):
        """Stress: verify_smoke_test() must catch and fail on missing or corrupted live_bg."""
        inst = self.track_widget(launcher.OrdexLauncher())
        orig = inst.live_bg
        try:
            inst.live_bg = None
            with self.assertRaises(AssertionError) as cm:
                inst.verify_smoke_test()
            self.assertIn("live_bg", str(cm.exception))
        finally:
            inst.live_bg = orig

    def test_adv_verify_smoke_test_detects_corrupted_3d(self):
        """Stress: verify_smoke_test() must catch and fail on missing or corrupted char_3d."""
        inst = self.track_widget(launcher.OrdexLauncher())
        orig = inst.char_3d
        try:
            inst.char_3d = None
            with self.assertRaises(AssertionError) as cm:
                inst.verify_smoke_test()
            self.assertIn("char_3d", str(cm.exception))
        finally:
            inst.char_3d = orig

    def test_adv_verify_smoke_test_detects_corrupted_avatar_alias(self):
        """Stress: verify_smoke_test() must assert that avatar_label is self.avatar_lbl."""
        inst = self.track_widget(launcher.OrdexLauncher())
        orig = inst.avatar_label
        try:
            inst.avatar_label = None
            with self.assertRaises(AssertionError) as cm:
                inst.verify_smoke_test()
            self.assertIn("avatar_label", str(cm.exception))
        finally:
            inst.avatar_label = orig

    def test_adv_verify_smoke_test_detects_stopped_timer(self):
        """Stress: verify_smoke_test() must catch stopped live_bg animation timer."""
        inst = self.track_widget(launcher.OrdexLauncher())
        inst.live_bg.timer.stop()
        try:
            with self.assertRaises(AssertionError) as cm:
                inst.verify_smoke_test()
            self.assertIn("timer", str(cm.exception))
        finally:
            inst.live_bg.timer.start(16)

    def test_adv_live_subprocess_cli_launch(self):
        """Stress: Real subprocess execution of launcher.pyw with --test-launch and offscreen platform."""
        cmd = [sys.executable, "launcher.pyw", "--test-launch", "0.5", "-platform", "offscreen"]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        self.assertEqual(res.returncode, 0, f"Subprocess failed with stderr:\n{res.stderr}")

    def test_adv_live_subprocess_env_launch(self):
        """Stress: Real subprocess execution via ORDEX_SMOKE_TEST env var."""
        env = dict(os.environ)
        env["ORDEX_SMOKE_TEST"] = "0.5"
        cmd = [sys.executable, "launcher.pyw", "-platform", "offscreen"]
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(res.returncode, 0, f"Subprocess failed with stderr:\n{res.stderr}")

    def test_adv_live_subprocess_invalid_arg_exit_code(self):
        """Stress: Real subprocess with invalid --test-launch parameter terminates with exit code 2."""
        cmd = [sys.executable, "launcher.pyw", "--test-launch", "invalid_number", "-platform", "offscreen"]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        self.assertEqual(res.returncode, 2, f"Expected returncode 2, got {res.returncode}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
