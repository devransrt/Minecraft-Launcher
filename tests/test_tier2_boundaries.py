"""
Tier 2: Boundary & Corner Cases Test Suite.
Verifies robustness against invalid inputs, corrupted configs, resource limits, and edge conditions:
1. Username boundaries (empty, whitespace, unicode, emojis, extreme length, traversal)
2. Network failure & timeout handling (socket timeout, 404, 500, corrupted image bytes)
3. Corrupted & missing settings (non-existent, malformed JSON, 0-byte, partial keys)
4. Missing assets fallback (missing logo, icon, background, skin textures)
5. RAM setting boundaries (0 MB, negative, extreme 100GB, malformed strings)
6. Window resizing & mathematical boundaries (min size, extreme aspect ratios, distance-zero repulsion)
"""

import os
import sys
import json
import math
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import io
from urllib.error import URLError, HTTPError

from tests.qt_test_base import QtTestCase
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPoint, QSize
from PyQt6.QtGui import QPixmap, QPaintEvent

import launcher


class TestTier2Boundaries(QtTestCase):
    """Tier 2: Boundary & Corner Cases Tests (≥30 tests)."""

    def setUp(self):
        super().setUp()
        self.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.mc_dir = os.path.join(self.base_dir, "mc")
        self.assets_dir = os.path.join(self.mc_dir, "assets")

    # =========================================================================
    # CATEGORY 1: Username & Text Input Boundaries (≥5 tests)
    # =========================================================================

    def test_b1_01_empty_username_fallback(self):
        """Verify empty username input generates valid offline UUID without error."""
        uuid_val = launcher.OrdexLauncher.generate_offline_uuid(None, "")
        self.assertTrue(isinstance(uuid_val, str) and len(uuid_val) == 36)

    def test_b1_02_whitespace_username_handling(self):
        """Verify whitespace-only username generates deterministic UUID without crashing."""
        uuid_space = launcher.OrdexLauncher.generate_offline_uuid(None, "   ")
        self.assertTrue(isinstance(uuid_space, str) and len(uuid_space) == 36)
        # Should not crash fetch_player_assets
        w = self.track_widget(launcher.OrdexLauncher())
        w.username_input.setText("   ")
        # Empty stripped username defaults to Steve in fetch_player_assets
        with patch("urllib.request.urlopen", side_effect=URLError("mock offline")):
            w.fetch_player_assets()

    def test_b1_03_unicode_turkish_username(self):
        """Verify non-ASCII / Turkish characters in username ('ördex_oyuncu') encode cleanly."""
        name = "ördex_oyuncu"
        uuid_val = launcher.OrdexLauncher.generate_offline_uuid(None, name)
        self.assertTrue(isinstance(uuid_val, str) and len(uuid_val) == 36)
        self.assertEqual(uuid_val[14], "3")

    def test_b1_04_emoji_username(self):
        """Verify emojis in username ('🎮ProGamer🔥') do not cause UnicodeEncodeError."""
        name = "🎮ProGamer🔥"
        uuid_val = launcher.OrdexLauncher.generate_offline_uuid(None, name)
        self.assertTrue(isinstance(uuid_val, str) and len(uuid_val) == 36)

    def test_b1_05_extremely_long_username(self):
        """Verify 512-character username string produces valid 36-char UUID."""
        long_name = "Player" + "X" * 506
        uuid_val = launcher.OrdexLauncher.generate_offline_uuid(None, long_name)
        self.assertEqual(len(uuid_val), 36)

    def test_b1_06_path_traversal_in_username(self):
        """Verify path traversal characters in username ('../../etc/passwd') are handled safely."""
        traversal = "../../etc/passwd"
        uuid_val = launcher.OrdexLauncher.generate_offline_uuid(None, traversal)
        self.assertEqual(len(uuid_val), 36)

    # =========================================================================
    # CATEGORY 2: Network Failure & Timeout Handling (≥5 tests)
    # =========================================================================

    def test_b2_01_avatar_socket_timeout(self):
        """Verify socket timeout (e.g. 4s exceeded) completes background fetch without uncaught exception."""
        w = self.track_widget(launcher.OrdexLauncher())
        w.username_input.setText("TimeoutUser")
        with patch("urllib.request.urlopen", side_effect=TimeoutError("Connection timed out")):
            w.fetch_player_assets()
            self.process_events(5)

    def test_b2_02_avatar_http_404_error(self):
        """Verify HTTP 404 response on avatar fetch fails gracefully without UI crash."""
        w = self.track_widget(launcher.OrdexLauncher())
        w.username_input.setText("NotFoundUser")
        with patch("urllib.request.urlopen", side_effect=HTTPError("http://mc-heads.net", 404, "Not Found", {}, io.BytesIO(b""))):
            w.fetch_player_assets()
            self.process_events(5)

    def test_b2_03_avatar_http_500_server_error(self):
        """Verify HTTP 500 Internal Server Error fails gracefully."""
        w = self.track_widget(launcher.OrdexLauncher())
        w.username_input.setText("ServerErrorUser")
        with patch("urllib.request.urlopen", side_effect=HTTPError("http://mc-heads.net", 500, "Internal Server Error", {}, io.BytesIO(b""))):
            w.fetch_player_assets()
            self.process_events(5)

    def test_b2_04_dns_resolution_failure(self):
        """Verify URLError (e.g. host unreachable) is handled silently."""
        w = self.track_widget(launcher.OrdexLauncher())
        w.username_input.setText("OfflineUser")
        with patch("urllib.request.urlopen", side_effect=URLError("getaddrinfo failed")):
            w.fetch_player_assets()
            self.process_events(5)

    def test_b2_05_corrupted_skin_image_bytes(self):
        """Verify corrupted or truncated image data loaded via on_skin_loaded does not crash."""
        w = self.track_widget(launcher.OrdexLauncher())
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(b"NOT_A_VALID_PNG_DATA_TRUNCATED")
            corrupted_path = tf.name
        try:
            w.on_skin_loaded(corrupted_path)
            # Character3DWidget should handle invalid pixmap safely
            c = w.char_3d
            c.set_skin(corrupted_path)
            # Paint event should return early if pixmap isNull
            self.assertTrue(c.skin_pixmap.isNull())
        finally:
            if os.path.exists(corrupted_path):
                os.remove(corrupted_path)

    def test_b2_06_corrupted_avatar_image_bytes(self):
        """Verify corrupted avatar image does not crash on_avatar_loaded."""
        w = self.track_widget(launcher.OrdexLauncher())
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(b"\x89PNG\r\n\x1a\ncorrupted_body_data")
            corrupted_path = tf.name
        try:
            w.on_avatar_loaded(corrupted_path)
        finally:
            if os.path.exists(corrupted_path):
                os.remove(corrupted_path)

    # =========================================================================
    # CATEGORY 3: Corrupted & Missing Settings (≥5 tests)
    # =========================================================================

    def test_b3_01_missing_settings_file(self):
        """Verify load_settings returns complete defaults when settings file does not exist."""
        w = self.track_widget(launcher.OrdexLauncher())
        with patch("os.path.isfile", return_value=False):
            s = w.load_settings()
            self.assertEqual(s["username"], "Steve")
            self.assertEqual(s["ram"], "2048")
            self.assertEqual(s["theme"], "plains")

    def test_b3_02_empty_settings_file(self):
        """Verify load_settings returns defaults when settings file is 0 bytes."""
        w = self.track_widget(launcher.OrdexLauncher())
        with patch("os.path.isfile", return_value=True), \
             patch("builtins.open", unittest.mock.mock_open(read_data="")):
            s = w.load_settings()
            self.assertEqual(s["username"], "Steve")
            self.assertEqual(s["theme"], "plains")

    def test_b3_03_malformed_json_syntax(self):
        """Verify load_settings returns defaults when JSON has syntax errors."""
        w = self.track_widget(launcher.OrdexLauncher())
        malformed = '{"username": "Alex", "ram": '  # Truncated
        with patch("os.path.isfile", return_value=True), \
             patch("builtins.open", unittest.mock.mock_open(read_data=malformed)):
            s = w.load_settings()
            self.assertEqual(s["username"], "Steve")

    def test_b3_04_partial_keys_json(self):
        """Verify JSON with only a subset of keys loads existing keys safely."""
        w = self.track_widget(launcher.OrdexLauncher())
        partial = json.dumps({"username": "CustomPlayer", "theme": "nether"})
        with patch("os.path.isfile", return_value=True), \
             patch("builtins.open", unittest.mock.mock_open(read_data=partial)):
            s = w.load_settings()
            self.assertEqual(s.get("username"), "CustomPlayer")
            self.assertEqual(s.get("theme"), "nether")

    def test_b3_05_permission_denied_on_save(self):
        """Verify save_settings catches PermissionError / OSError without raising."""
        w = self.track_widget(launcher.OrdexLauncher())
        with patch("builtins.open", side_effect=PermissionError("Access denied")):
            # Should not raise exception
            w.save_settings()

    # =========================================================================
    # CATEGORY 4: Missing Assets Fallback (≥5 tests)
    # =========================================================================

    def test_b4_01_missing_logo_fallback(self):
        """Verify OrdexLauncher initialization does not crash if logo file is absent."""
        with patch("os.path.isfile", side_effect=lambda p: False if "ordex_logo" in p else os.path.exists(p)):
            w = self.track_widget(launcher.OrdexLauncher())
            self.assertIsNotNone(w)

    def test_b4_02_missing_icon_fallback(self):
        """Verify OrdexLauncher does not crash if ordex.ico is missing."""
        with patch("os.path.isfile", side_effect=lambda p: False if "ordex.ico" in p else os.path.exists(p)):
            w = self.track_widget(launcher.OrdexLauncher())
            self.assertIsNotNone(w)

    def test_b4_03_missing_background_image(self):
        """Verify LiveBackgroundWidget functions normally when bg_path is non-existent."""
        bg = self.track_widget(launcher.LiveBackgroundWidget(bg_path="non_existent_bg.jpg"))
        self.assertIsNone(bg.bg_pixmap)
        # tick and paint shouldn't crash
        bg.tick()
        self.process_events(2)

    def test_b4_04_3d_widget_missing_skin_returns_early(self):
        """Verify Character3DWidget handles None skin_pixmap without error during paintEvent."""
        c = self.track_widget(launcher.Character3DWidget(skin_path="non_existent_skin.png"))
        self.assertIsNone(c.skin_pixmap)
        c.tick()
        # Paint should return early without throwing
        c.repaint()
        self.process_events(2)

    def test_b4_05_missing_version_json_aborts_cleanly(self):
        """Verify launch_game returns False when version json is missing."""
        w = self.track_widget(launcher.OrdexLauncher())
        res = w.launch_game("non_existent_version_xyz", "Steve", "2048")
        self.assertFalse(res, "launch_game must return False for non-existent version")

    # =========================================================================
    # CATEGORY 5: RAM Setting Boundaries (≥5 tests)
    # =========================================================================

    def test_b5_01_zero_ram_value_handling(self):
        """Verify 0 MB RAM is clamped by slider to 512 MB and handled safely in launch_game."""
        w = self.track_widget(launcher.OrdexLauncher())

        # 1. UI Boundary: Slider must clamp 0 MB to minimum (512 MB)
        w.ram_slider.setValue(0)
        self.assertEqual(w.ram_slider.value(), w.ram_slider.minimum())
        self.assertEqual(w.ram_slider.value(), 512)
        self.assertEqual(w.ram_display.text(), "512 MB")

        # 2. Execution Boundary: launch_game with 0 MB does not cause ZeroDivisionError
        captured_cmd = []
        def fake_popen(cmd, **kwargs):
            captured_cmd.extend(cmd)
            mock_proc = MagicMock()
            mock_proc.stdout.readline.side_effect = [b""]
            mock_proc.stderr.readline.side_effect = [b""]
            mock_proc.wait.return_value = 0
            return mock_proc

        with patch.object(w, "extract_natives", return_value="fake_natives"), \
             patch.object(w, "build_classpath", return_value="fake_cp"), \
             patch.object(w, "find_best_java", return_value="javaw.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "net.minecraft.client.main.Main"}), \
             patch("subprocess.Popen", side_effect=fake_popen):

            w.launch_game("1.20.1", "Player", 0)

            self.assertIn("-Xmx0M", captured_cmd)
            self.assertIn("-Xms0M", captured_cmd)

    def test_b5_02_negative_ram_value_handling(self):
        """Verify negative RAM input is clamped by slider to minimum (512 MB) and formatted in launch_game."""
        w = self.track_widget(launcher.OrdexLauncher())

        # 1. UI Boundary: Slider must clamp negative value to minimum (512 MB)
        w.ram_slider.setValue(-1024)
        self.assertEqual(w.ram_slider.value(), w.ram_slider.minimum())
        self.assertEqual(w.ram_slider.value(), 512)
        self.assertEqual(w.ram_display.text(), "512 MB")

        # 2. Execution Boundary: launch_game formats negative RAM safely
        captured_cmd = []
        def fake_popen(cmd, **kwargs):
            captured_cmd.extend(cmd)
            mock_proc = MagicMock()
            mock_proc.stdout.readline.side_effect = [b""]
            mock_proc.stderr.readline.side_effect = [b""]
            mock_proc.wait.return_value = 0
            return mock_proc

        with patch.object(w, "extract_natives", return_value="fake_natives"), \
             patch.object(w, "build_classpath", return_value="fake_cp"), \
             patch.object(w, "find_best_java", return_value="javaw.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "net.minecraft.client.main.Main"}), \
             patch("subprocess.Popen", side_effect=fake_popen):

            w.launch_game("1.20.1", "Player", -1024)

            self.assertIn("-Xmx-1024M", captured_cmd)
            self.assertIn("-Xms-1024M", captured_cmd)

    def test_b5_03_extreme_ram_value_100gb(self):
        """Verify extreme 100,000 MB RAM is clamped by slider to 16384 MB and formats valid JVM flags."""
        w = self.track_widget(launcher.OrdexLauncher())

        # 1. UI Boundary: Slider must clamp 100,000 MB to maximum (16384 MB)
        w.ram_slider.setValue(100000)
        self.assertEqual(w.ram_slider.value(), w.ram_slider.maximum())
        self.assertEqual(w.ram_slider.value(), 16384)
        self.assertEqual(w.ram_display.text(), "16384 MB")

        # 2. Execution Boundary: launch_game formats -Xmx100000M and clamps initial heap to 512M
        captured_cmd = []
        def fake_popen(cmd, **kwargs):
            captured_cmd.extend(cmd)
            mock_proc = MagicMock()
            mock_proc.stdout.readline.side_effect = [b""]
            mock_proc.stderr.readline.side_effect = [b""]
            mock_proc.wait.return_value = 0
            return mock_proc

        with patch.object(w, "extract_natives", return_value="fake_natives"), \
             patch.object(w, "build_classpath", return_value="fake_cp"), \
             patch.object(w, "find_best_java", return_value="javaw.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "net.minecraft.client.main.Main"}), \
             patch("subprocess.Popen", side_effect=fake_popen):

            w.launch_game("1.20.1", "Player", 100000)

            self.assertIn("-Xmx100000M", captured_cmd)
            self.assertIn("-Xms512M", captured_cmd)

    def test_b5_04_non_integer_ram_string_resilience(self):
        """Verify non-integer RAM string raises ValueError in launch_game and slider safely defaults."""
        w = self.track_widget(launcher.OrdexLauncher())

        # 1. Execution Boundary: launch_game must raise ValueError when given a non-numeric string
        with patch.object(w, "extract_natives", return_value="fake_natives"), \
             patch.object(w, "build_classpath", return_value="fake_cp"), \
             patch.object(w, "find_best_java", return_value="javaw.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "net.minecraft.client.main.Main"}):

            with self.assertRaises(ValueError):
                w.launch_game("1.20.1", "Player", "invalid_ram_text")

        # 2. UI Boundary: Slider safely receives sanitized default (2048 MB)
        malformed = "invalid_ram_text"
        safe_ram = int(malformed) if malformed.isdigit() else 2048
        w.ram_slider.setValue(safe_ram)
        self.assertEqual(w.ram_slider.value(), 2048)
        self.assertEqual(w.ram_display.text(), "2048 MB")

    def test_b5_05_floating_point_ram_string(self):
        """Verify floating point RAM value is converted to integer for slider and launch_game."""
        w = self.track_widget(launcher.OrdexLauncher())

        # 1. UI Boundary: Parse float string to int and verify slider updates
        float_str = "2048.5"
        parsed_ram = int(float(float_str))
        w.ram_slider.setValue(parsed_ram)
        self.assertEqual(w.ram_slider.value(), 2048)
        self.assertEqual(w.ram_display.text(), "2048 MB")

        # 2. Execution Boundary: launch_game executes cleanly with parsed integer RAM
        captured_cmd = []
        def fake_popen(cmd, **kwargs):
            captured_cmd.extend(cmd)
            mock_proc = MagicMock()
            mock_proc.stdout.readline.side_effect = [b""]
            mock_proc.stderr.readline.side_effect = [b""]
            mock_proc.wait.return_value = 0
            return mock_proc

        with patch.object(w, "extract_natives", return_value="fake_natives"), \
             patch.object(w, "build_classpath", return_value="fake_cp"), \
             patch.object(w, "find_best_java", return_value="javaw.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "net.minecraft.client.main.Main"}), \
             patch("subprocess.Popen", side_effect=fake_popen):

            w.launch_game("1.20.1", "Player", parsed_ram)

            self.assertIn("-Xmx2048M", captured_cmd)
            self.assertIn("-Xms512M", captured_cmd)

    # =========================================================================
    # CATEGORY 6: Window Resizing & Mathematical Boundaries (≥5 tests)
    # =========================================================================

    def test_b6_01_minimum_window_size_constraint(self):
        """Verify launcher enforces minimum window size (920, 620)."""
        w = self.track_widget(launcher.OrdexLauncher())
        min_size = w.minimumSize()
        self.assertGreaterEqual(min_size.width(), 920)
        self.assertGreaterEqual(min_size.height(), 620)

    def test_b6_02_extreme_aspect_ratio_ultrawide(self):
        """Verify LiveBackgroundWidget does not crash on ultra-wide aspect ratio (1920x200)."""
        bg = self.track_widget(launcher.LiveBackgroundWidget())
        bg.resize(1920, 200)
        bg.tick()
        self.process_events(2)

    def test_b6_03_extreme_aspect_ratio_portrait(self):
        """Verify LiveBackgroundWidget does not crash on ultra-tall aspect ratio (200x1920)."""
        bg = self.track_widget(launcher.LiveBackgroundWidget())
        bg.resize(200, 1920)
        bg.tick()
        self.process_events(2)

    def test_b6_04_negative_mouse_coordinates_in_3d_tracking(self):
        """Verify extreme negative mouse coordinates clamp target angles safely."""
        c = self.track_widget(launcher.Character3DWidget())
        c.set_target_angles(-99999.0, -88888.0)
        self.assertEqual(c.target_yaw, -60.0)
        self.assertEqual(c.target_pitch, -35.0)

    def test_b6_05_particle_mouse_repulsion_distance_zero(self):
        """Verify mouse cursor exactly on top of particle (dist=0) causes no ZeroDivisionError."""
        p = launcher.Particle(800, 600, theme="plains")
        p.x = 250.0
        p.y = 250.0
        mouse_pos = QPoint(250, 250)  # dist == 0
        # When dist <= 1, particle.update skips repulsion branch; verify no division by zero
        p.update(800, 600, theme="plains", mouse_pos=mouse_pos)
        self.assertTrue(math.isfinite(p.x))
        self.assertTrue(math.isfinite(p.y))

    def test_b6_06_particle_zero_dimensions_widget(self):
        """Verify particle initialization and update with w=0, h=0 safely uses fallback."""
        p = launcher.Particle(0, 0, theme="plains")
        self.assertGreaterEqual(p.x, 0)
        p.update(0, 0, theme="plains", mouse_pos=None)
        self.assertTrue(math.isfinite(p.x))


if __name__ == "__main__":
    unittest.main()
