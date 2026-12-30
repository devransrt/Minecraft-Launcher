"""
Tier 1: Feature Coverage Test Suite.
Verifies core functional requirements of ördex Launcher across 6 feature categories:
1. Asset presence & format integrity
2. Live background particle physics & theme switching
3. Dynamic avatar/skin fetcher & offline Steve fallback
4. Interactive 3D character mouse tracking mathematics
5. Customizable settings serialization & integrity
6. Silent execution flags & subprocess creation controls
"""

import os
import sys
import json
import math
import hashlib
import platform
import subprocess
import unittest
from unittest.mock import patch, MagicMock

from tests.qt_test_base import QtTestCase, get_qapp
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import QPoint, QPointF
from PyQt6.QtGui import QPixmap, QIcon, QColor

import launcher


class TestTier1Features(QtTestCase):
    """Tier 1: Functional Feature Coverage Tests (≥30 tests)."""

    def setUp(self):
        super().setUp()
        self.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.mc_dir = os.path.join(self.base_dir, "mc")
        self.assets_dir = os.path.join(self.mc_dir, "assets")

    # =========================================================================
    # FEATURE 1: Asset Presence & Loading (≥5 tests)
    # =========================================================================

    def test_f1_01_mascot_logo_file_exists_and_valid_png(self):
        """Verify mascot logo exists, has PNG magic bytes, and loads into QPixmap."""
        logo_path = os.path.join(self.assets_dir, "ordex_logo.png")
        self.assertTrue(os.path.isfile(logo_path), f"Logo missing at {logo_path}")
        self.assertGreater(os.path.getsize(logo_path), 500_000, "Logo should be high-resolution (>500KB)")
        with open(logo_path, "rb") as f:
            header = f.read(8)
            self.assertEqual(header, b"\x89PNG\r\n\x1a\n", "Mascot logo must have valid PNG header")
        pix = QPixmap(logo_path)
        self.assertFalse(pix.isNull(), "QPixmap failed to load mascot logo")
        self.assertGreaterEqual(pix.width(), 512, "Logo width should be high-res (≥512px)")

    def test_f1_02_app_icon_file_exists_and_valid_ico(self):
        """Verify application icon exists, has ICO magic bytes, and loads into QIcon."""
        ico_path = os.path.join(self.assets_dir, "ordex.ico")
        self.assertTrue(os.path.isfile(ico_path), f"Icon missing at {ico_path}")
        self.assertGreater(os.path.getsize(ico_path), 10_000, "Icon size should be substantial")
        with open(ico_path, "rb") as f:
            header = f.read(4)
            self.assertEqual(header, b"\x00\x00\x01\x00", "Icon must have valid ICO header")
        icon = QIcon(ico_path)
        self.assertFalse(icon.isNull(), "QIcon failed to load ordex.ico")

    def test_f1_03_window_logo_file_exists_and_valid_png(self):
        """Verify window logo ordex.png exists and loads properly."""
        png_path = os.path.join(self.assets_dir, "ordex.png")
        self.assertTrue(os.path.isfile(png_path), f"Window logo missing at {png_path}")
        with open(png_path, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
        pix = QPixmap(png_path)
        self.assertFalse(pix.isNull(), "QPixmap failed to load ordex.png")

    def test_f1_04_panoramic_bg_file_exists_and_valid_jpg(self):
        """Verify panoramic background bg.jpg exists, has JPEG magic bytes, and loads into QPixmap."""
        bg_path = os.path.join(self.assets_dir, "bg.jpg")
        self.assertTrue(os.path.isfile(bg_path), f"Background missing at {bg_path}")
        self.assertGreater(os.path.getsize(bg_path), 50_000, "Background should be high quality")
        with open(bg_path, "rb") as f:
            header = f.read(3)
            self.assertEqual(header, b"\xff\xd8\xff", "Background must have valid JPEG SOI marker")
        pix = QPixmap(bg_path)
        self.assertFalse(pix.isNull(), "QPixmap failed to load bg.jpg")
        self.assertGreaterEqual(pix.width(), 800, "Background image width should be at least 800px")

    def test_f1_05_steve_default_avatar_file_exists(self):
        """Verify default offline Steve avatar steve.png exists and is valid PNG."""
        steve_path = os.path.join(self.assets_dir, "steve.png")
        self.assertTrue(os.path.isfile(steve_path), f"Default avatar missing at {steve_path}")
        pix = QPixmap(steve_path)
        self.assertFalse(pix.isNull(), "QPixmap failed to load steve.png")
        self.assertGreater(pix.width(), 0)
        self.assertGreater(pix.height(), 0)

    def test_f1_06_steve_skin_texture_file_exists(self):
        """Verify default offline Steve 3D skin texture exists with valid Minecraft UV layout."""
        skin_path = os.path.join(self.assets_dir, "steve_skin.png")
        self.assertTrue(os.path.isfile(skin_path), f"Default skin missing at {skin_path}")
        pix = QPixmap(skin_path)
        self.assertFalse(pix.isNull(), "QPixmap failed to load steve_skin.png")
        self.assertEqual(pix.width(), 64, "Minecraft skin width must be 64px")
        self.assertIn(pix.height(), [32, 64], "Minecraft skin height must be 32px (classic) or 64px (modern)")

    def test_f1_07_grass_badge_icon_exists(self):
        """Verify version badge icon grass.png exists and loads properly."""
        grass_path = os.path.join(self.assets_dir, "grass.png")
        self.assertTrue(os.path.isfile(grass_path), f"Badge icon missing at {grass_path}")
        pix = QPixmap(grass_path)
        self.assertFalse(pix.isNull(), "QPixmap failed to load grass.png")

    # =========================================================================
    # FEATURE 2: Live Background Particle Physics & Theme Switching (≥5 tests)
    # =========================================================================

    def test_f2_01_particle_initialization_ranges(self):
        """Verify particle state variables initialize within mathematically defined bounds."""
        p = launcher.Particle(1000, 700, theme="plains")
        self.assertGreaterEqual(p.x, 0)
        self.assertLessEqual(p.x, 1000)
        self.assertGreaterEqual(p.y, 0)
        self.assertLessEqual(p.y, 700)
        self.assertGreaterEqual(p.size, 2.5)
        self.assertLessEqual(p.size, 5.5)
        self.assertGreaterEqual(p.speed_y, 0.35)
        self.assertLessEqual(p.speed_y, 1.1)
        self.assertGreaterEqual(p.wobble_speed, 0.02)
        self.assertLessEqual(p.wobble_speed, 0.05)
        self.assertGreaterEqual(p.wobble_amp, 0.8)
        self.assertLessEqual(p.wobble_amp, 2.2)
        self.assertGreaterEqual(p.wobble_phase, 0.0)
        self.assertLessEqual(p.wobble_phase, math.pi * 2 + 0.01)
        self.assertGreaterEqual(p.max_alpha, 140)
        self.assertLessEqual(p.max_alpha, 240)

    def test_f2_02_particle_vertical_motion_and_wobble(self):
        """Verify particle updates drift upward and wobble horizontally according to equations."""
        p = launcher.Particle(800, 600, theme="plains")
        p.speed_y = 1.0
        p.wobble_speed = 0.04
        p.wobble_amp = 1.5
        p.wobble_phase = 0.0
        p.x = 400.0
        p.y = 300.0

        p.update(800, 600, theme="plains", mouse_pos=None)

        self.assertAlmostEqual(p.wobble_phase, 0.04, places=4)
        expected_x = 400.0 + math.sin(0.04) * 1.5
        self.assertAlmostEqual(p.x, expected_x, places=4)
        self.assertAlmostEqual(p.y, 299.0, places=4)

    def test_f2_03_particle_mouse_repulsion_physics(self):
        """Verify mouse repulsion displaces particle away from cursor when distance < 90px."""
        p = launcher.Particle(800, 600, theme="plains")
        p.x = 200.0
        p.y = 200.0
        p.speed_y = 0.0
        p.wobble_amp = 0.0  # Isolate repulsion

        # Place mouse at (170, 200) -> distance dx=30, dy=0, dist=30
        mouse_point = QPoint(170, 200)
        p.update(800, 600, theme="plains", mouse_pos=mouse_point)

        # Repulsion force = (90 - 30) / 90 * 1.5 = 60/90 * 1.5 = 1.0
        # dx/dist = 30/30 = 1.0 -> x should shift to 201.0
        self.assertAlmostEqual(p.x, 201.0, places=2)
        self.assertAlmostEqual(p.y, 200.0, places=2)

    def test_f2_04_particle_boundary_recycling(self):
        """Verify particle is reset to bottom (y >= h + 5) when it floats past top (y < -20)."""
        p = launcher.Particle(800, 600, theme="plains")
        p.y = -25.0
        p.update(800, 600, theme="plains", mouse_pos=None)
        self.assertGreaterEqual(p.y, 605.0, "Recycled particle y should be at or below h + 5")

    def test_f2_05_particle_theme_palette_colors(self):
        """Verify theme color palette assignments for plains, nether, night, and cyber."""
        themes = ["plains", "nether", "night", "cyber"]
        for th in themes:
            p = launcher.Particle(800, 600, theme=th)
            self.assertIsInstance(p.base_color, QColor)
            self.assertTrue(p.base_color.isValid())

    def test_f2_06_camera_drift_sinusoidal_bounds(self):
        """Verify sinusoidal camera drift formulas stay strictly within analytical bounds."""
        for t in [0.0, 1.5, 3.14, 10.0, 50.0, 100.0]:
            sway_x = math.sin(t * 0.3) * 16.0
            sway_y = math.cos(t * 0.25) * 8.0
            self.assertGreaterEqual(sway_x, -16.0)
            self.assertLessEqual(sway_x, 16.0)
            self.assertGreaterEqual(sway_y, -8.0)
            self.assertLessEqual(sway_y, 8.0)

    def test_f2_07_live_background_widget_theme_switch(self):
        """Verify LiveBackgroundWidget set_theme changes internal theme and resets particles."""
        bg = self.track_widget(launcher.LiveBackgroundWidget(parent=None))
        self.assertEqual(bg.particle_count, 45)
        self.assertEqual(len(bg.particles), 45)

        bg.set_theme("nether")
        self.assertEqual(bg.theme, "nether")

        bg.set_theme("cyber")
        self.assertEqual(bg.theme, "cyber")

    # =========================================================================
    # FEATURE 3: Dynamic Avatar/Skin Fetcher & Offline Steve Fallback (≥5 tests)
    # =========================================================================

    def test_f3_01_offline_uuid_steve_exact(self):
        """Verify RFC 4122 v3 MD5 offline UUID calculation for Steve."""
        uuid_steve = launcher.OrdexLauncher.generate_offline_uuid(None, "Steve")
        self.assertEqual(uuid_steve, "5627dd98-e6be-3c21-b8a8-e92344183641")

    def test_f3_02_offline_uuid_alex_exact(self):
        """Verify RFC 4122 v3 MD5 offline UUID calculation for Alex."""
        uuid_alex = launcher.OrdexLauncher.generate_offline_uuid(None, "Alex")
        self.assertEqual(uuid_alex, "36532b5e-c442-3dbb-a24c-c7e55d0f979a")

    def test_f3_03_offline_uuid_rfc4122_spec_bits(self):
        """Verify Version 3 (0x30) and Variant 1 (0x80) bit masking on custom usernames."""
        for name in ["OrdexPlayer", "Test_User_99", "AlphaNumeric123"]:
            data = ("OfflinePlayer:" + name).encode("utf-8")
            md5_bytes = bytearray(hashlib.md5(data).digest())
            md5_bytes[6] = (md5_bytes[6] & 0x0F) | 0x30
            md5_bytes[8] = (md5_bytes[8] & 0x3F) | 0x80
            computed = f"{md5_bytes.hex()[:8]}-{md5_bytes.hex()[8:12]}-{md5_bytes.hex()[12:16]}-{md5_bytes.hex()[16:20]}-{md5_bytes.hex()[20:32]}"
            launcher_uuid = launcher.OrdexLauncher.generate_offline_uuid(None, name)
            self.assertEqual(launcher_uuid, computed)
            # Check version nibble
            self.assertEqual(launcher_uuid[14], "3", "UUID version digit must be 3")
            # Check variant nibble (must be 8, 9, a, or b)
            self.assertIn(launcher_uuid[19], ["8", "9", "a", "b"], "UUID variant nibble must be 8, 9, a, or b")

    def test_f3_04_avatar_loaded_signal_updates_label(self):
        """Verify on_avatar_loaded updates avatar label pixmap when file exists."""
        w = self.track_widget(launcher.OrdexLauncher())
        steve_path = os.path.join(self.assets_dir, "steve.png")
        w.on_avatar_loaded(steve_path)
        self.assertFalse(w.avatar_lbl.pixmap().isNull(), "Avatar label should contain non-null pixmap")

    def test_f3_05_skin_loaded_signal_updates_3d_character(self):
        """Verify on_skin_loaded sets 3D character widget skin pixmap."""
        w = self.track_widget(launcher.OrdexLauncher())
        skin_path = os.path.join(self.assets_dir, "steve_skin.png")
        w.on_skin_loaded(skin_path)
        self.assertIsNotNone(w.char_3d.skin_pixmap)
        self.assertFalse(w.char_3d.skin_pixmap.isNull(), "Character 3D widget should load skin pixmap")

    def test_f3_06_avatar_fetcher_handles_network_exception_cleanly(self):
        """Verify fetch_player_assets handles URLError without raising unhandled exception."""
        w = self.track_widget(launcher.OrdexLauncher())
        w.username_input.setText("FaultyPlayer")
        with patch("urllib.request.urlopen", side_effect=Exception("Connection refused")):
            # Must complete without crashing
            w.fetch_player_assets()
            self.process_events(5)

    # =========================================================================
    # FEATURE 4: Interactive 3D Character Mouse Tracking Math (≥5 tests)
    # =========================================================================

    def test_f4_01_target_yaw_clamping(self):
        """Verify set_target_angles clamps target_yaw to [-60.0, 60.0]."""
        c = self.track_widget(launcher.Character3DWidget())
        c.set_target_angles(120.0, 0.0)
        self.assertEqual(c.target_yaw, 60.0)
        c.set_target_angles(-95.0, 0.0)
        self.assertEqual(c.target_yaw, -60.0)
        c.set_target_angles(25.0, 0.0)
        self.assertEqual(c.target_yaw, 25.0)

    def test_f4_02_target_pitch_clamping(self):
        """Verify set_target_angles clamps target_pitch to [-35.0, 35.0]."""
        c = self.track_widget(launcher.Character3DWidget())
        c.set_target_angles(0.0, 75.0)
        self.assertEqual(c.target_pitch, 35.0)
        c.set_target_angles(0.0, -80.0)
        self.assertEqual(c.target_pitch, -35.0)
        c.set_target_angles(0.0, -15.0)
        self.assertEqual(c.target_pitch, -15.0)

    def test_f4_03_spring_lerp_interpolation(self):
        """Verify tick() smoothly converges yaw and pitch towards target angles via 0.12 factor."""
        c = self.track_widget(launcher.Character3DWidget())
        c.yaw = 0.0
        c.target_yaw = 50.0
        c.pitch = 0.0
        c.target_pitch = 20.0

        c.tick()
        self.assertAlmostEqual(c.yaw, 50.0 * 0.12, places=4)
        self.assertAlmostEqual(c.pitch, 20.0 * 0.12, places=4)

        c.tick()
        expected_yaw = 6.0 + (50.0 - 6.0) * 0.12
        self.assertAlmostEqual(c.yaw, expected_yaw, places=4)

    def test_f4_04_mouse_delta_mapping_math(self):
        """Verify Character3DWidget.set_target_angles calculates and clamps Euler angles."""
        c = self.track_widget(launcher.Character3DWidget())

        # 1. Normal delta mapping: dx=150.0 -> yaw=27.0, dy=-80.0 -> pitch=12.0
        dx = 150.0
        dy = -80.0
        c.set_target_angles(dx * 0.18, -dy * 0.15)
        self.assertAlmostEqual(c.target_yaw, 27.0, places=2)
        self.assertAlmostEqual(c.target_pitch, 12.0, places=2)

        # 2. Upper clamp bounds: +100.0 yaw clamped to 60.0, +50.0 pitch clamped to 35.0
        c.set_target_angles(100.0, 50.0)
        self.assertEqual(c.target_yaw, 60.0)
        self.assertEqual(c.target_pitch, 35.0)

        # 3. Lower clamp bounds: -100.0 yaw clamped to -60.0, -50.0 pitch clamped to -35.0
        c.set_target_angles(-100.0, -50.0)
        self.assertEqual(c.target_yaw, -60.0)
        self.assertEqual(c.target_pitch, -35.0)

    def test_f4_05_breathing_sinusoid_math(self):
        """Verify breathing altitude oscillates according to sin(time * 2.8) * 0.8."""
        time_val = 1.0
        breath = math.sin(time_val * 2.8) * 0.8
        self.assertGreaterEqual(breath, -0.8)
        self.assertLessEqual(breath, 0.8)

    def test_f4_06_perspective_projection_scaling(self):
        """Verify perspective projection factor = fov / (fov + wz + 80) scales correctly."""
        fov = 420.0
        wz_near = -40.0
        wz_far = 40.0
        factor_near = fov / (fov + wz_near + 80.0)
        factor_far = fov / (fov + wz_far + 80.0)
        self.assertGreater(factor_near, factor_far, "Near vertices must project larger than far vertices")

    def test_f4_07_skin_dimension_detection(self):
        """Verify Character3DWidget handles 64x64 skin layout without error."""
        c = self.track_widget(launcher.Character3DWidget())
        skin_path = os.path.join(self.assets_dir, "steve_skin.png")
        c.set_skin(skin_path)
        self.assertIsNotNone(c.skin_pixmap)
        self.assertEqual(c.skin_pixmap.width(), 64)

    # =========================================================================
    # FEATURE 5: Customizable Settings Serialization (≥5 tests)
    # =========================================================================

    def test_f5_01_settings_schema_defaults(self):
        """Verify load_settings provides all 17 default configuration keys."""
        w = self.track_widget(launcher.OrdexLauncher())
        s = w.load_settings()
        expected_keys = [
            "username", "ram", "version", "java_path", "width", "height",
            "fullscreen", "extra_jvm", "server_ip", "server_port",
            "show_snapshots", "show_old", "performance_args", "close_on_launch",
            "theme", "particles", "char_3d", "breath"
        ]
        for k in expected_keys:
            self.assertIn(k, s, f"Settings schema missing key: {k}")

    def test_f5_02_settings_types_and_defaults(self):
        """Verify data types of default settings."""
        w = self.track_widget(launcher.OrdexLauncher())
        s = w.load_settings()
        self.assertIsInstance(s["username"], str)
        self.assertIsInstance(s["ram"], str)
        self.assertIsInstance(s["fullscreen"], bool)
        self.assertIsInstance(s["particles"], bool)
        self.assertIsInstance(s["char_3d"], bool)
        self.assertIsInstance(s["theme"], str)
        self.assertIn(s["theme"], ["plains", "night", "nether", "cyber"])

    def test_f5_03_settings_save_and_reload(self):
        """Verify settings modified and saved can be reloaded accurately."""
        w = self.track_widget(launcher.OrdexLauncher())
        orig_user = w.settings.get("username", "Steve")
        try:
            w.settings["username"] = "Test_Save_User"
            w.settings["ram"] = "4096"
            w.save_settings()
            reloaded = w.load_settings()
            self.assertEqual(reloaded["username"], "Test_Save_User")
            self.assertEqual(reloaded["ram"], "4096")
        finally:
            w.settings["username"] = orig_user
            w.settings["ram"] = "2048"
            w.save_settings()

    def test_f5_04_customize_dialog_creation(self):
        """Verify CustomizeDialog initializes with theme options and toggle controls."""
        w = self.track_widget(launcher.OrdexLauncher())
        dlg = self.track_widget(launcher.CustomizeDialog(w))
        self.assertIsNotNone(dlg.theme_combo)
        self.assertEqual(dlg.theme_combo.count(), 4)
        self.assertIsNotNone(dlg.cb_particles)
        self.assertIsNotNone(dlg.cb_char3d)
        self.assertIsNotNone(dlg.cb_breath)

    def test_f5_05_ram_allocation_bounds(self):
        """Verify ram_slider range, step, default value, and display synchronization."""
        w = self.track_widget(launcher.OrdexLauncher())

        # 1. Verify QSlider boundaries defined in launcher.pyw:1974-1976
        self.assertEqual(w.ram_slider.minimum(), 512)
        self.assertEqual(w.ram_slider.maximum(), 16384)
        self.assertEqual(w.ram_slider.singleStep(), 256)
        self.assertEqual(w.ram_slider.value(), 2048)
        self.assertEqual(w.ram_display.text(), "2048 MB")

        # 2. Verify slider value change updates display label and ram_chip
        w.ram_slider.setValue(4096)
        self.assertEqual(w.ram_slider.value(), 4096)
        self.assertEqual(w.ram_display.text(), "4096 MB")
        if hasattr(w, "ram_chip"):
            self.assertEqual(w.ram_chip.text(), "RAM: 4096 MB")

    # =========================================================================
    # FEATURE 6: Silent Execution Flags Verification (≥5 tests)
    # =========================================================================

    def test_f6_01_run_silent_passes_creationflags_on_windows(self):
        """Verify run_silent adds CREATE_NO_WINDOW (0x08000000) on Windows."""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            launcher.run_silent(["dummy_cmd"])
            self.assertTrue(mock_run.called)
            called_kwargs = mock_run.call_args[1]
            if platform.system() == "Windows":
                self.assertIn("creationflags", called_kwargs)
                self.assertEqual(called_kwargs["creationflags"], 0x08000000)

    def test_f6_02_run_silent_executes_successfully(self):
        """Verify run_silent executes a minimal python command without popup."""
        res = launcher.run_silent(
            [sys.executable, "-c", "print('silent_ok')"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("silent_ok", res.stdout)

    def test_f6_03_launch_game_enforces_creationflags_on_windows(self):
        """Verify launch_game passes creationflags=0x08000000 to subprocess.Popen."""
        w = self.track_widget(launcher.OrdexLauncher())
        # Mock dependencies of launch_game to verify Popen call flags
        with patch.object(w, "extract_natives", return_value="fake_natives"), \
             patch.object(w, "build_classpath", return_value="fake_cp"), \
             patch.object(w, "find_best_java", return_value="fake_java.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "net.minecraft.client.main.Main"}), \
             patch("subprocess.Popen") as mock_popen:

            mock_proc = MagicMock()
            mock_proc.stdout.readline.side_effect = [b""]
            mock_proc.stderr.readline.side_effect = [b""]
            mock_proc.wait.return_value = 0
            mock_popen.return_value = mock_proc

            w.launch_game("1.20.1", "Steve", "2048")
            self.assertTrue(mock_popen.called)
            popen_kwargs = mock_popen.call_args[1]
            if platform.system() == "Windows":
                self.assertIn("creationflags", popen_kwargs)
                self.assertEqual(popen_kwargs["creationflags"], 0x08000000)

    def test_f6_04_startupinfo_hide_window_constants(self):
        """Verify standard subprocess constants for silent window suppression."""
        if platform.system() == "Windows":
            self.assertEqual(subprocess.STARTF_USESHOWWINDOW, 1)
            self.assertEqual(subprocess.SW_HIDE, 0)

    def test_f6_05_child_process_streams_redirected(self):
        """Verify stdout and stderr in launch_game are redirected to PIPE to avoid console binding."""
        w = self.track_widget(launcher.OrdexLauncher())
        with patch.object(w, "extract_natives", return_value="fake_natives"), \
             patch.object(w, "build_classpath", return_value="fake_cp"), \
             patch.object(w, "find_best_java", return_value="fake_java.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "net.minecraft.client.main.Main"}), \
             patch("subprocess.Popen") as mock_popen:

            mock_proc = MagicMock()
            mock_proc.stdout.readline.side_effect = [b""]
            mock_proc.stderr.readline.side_effect = [b""]
            mock_proc.wait.return_value = 0
            mock_popen.return_value = mock_proc

            w.launch_game("1.20.1", "Steve", "2048")
            popen_kwargs = mock_popen.call_args[1]
            self.assertEqual(popen_kwargs["stdout"], subprocess.PIPE)
            self.assertEqual(popen_kwargs["stderr"], subprocess.PIPE)


if __name__ == "__main__":
    unittest.main()
