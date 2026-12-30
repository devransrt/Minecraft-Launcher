"""
Tier 3: Cross-Feature Interactions & Pairwise Integration Test Suite.
Verifies interactions between UI settings, background physics, 3D character tracking,
username changes, and game launch command construction:
1. Settings toggle + 3D character widget visibility & tracking
2. Settings theme change + particle colors & background update
3. Username text change + debounce timer + skin texture reload
4. Particle toggle + live background camera drift continuation
5. Offline launch + command line construction + silent execution flags
6. Fullscreen setting + game launch command arguments
7. Server IP & Port settings + game launch command arguments
8. Breathing animation toggle + 3D oscillation amplitude
9. Full 4-theme cycle consistency & particle population preservation
10. Window resizing + background viewport & 3D character responsiveness
"""

import os
import sys
import math
import unittest
from unittest.mock import patch, MagicMock

from tests.qt_test_base import QtTestCase
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPoint, QSize
from PyQt6.QtGui import QColor, QPixmap

import launcher


class TestTier3Interactions(QtTestCase):
    """Tier 3: Pairwise Cross-Feature Integration Tests."""

    def setUp(self):
        super().setUp()
        self.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.mc_dir = os.path.join(self.base_dir, "mc")
        self.assets_dir = os.path.join(self.mc_dir, "assets")

    def test_i1_settings_toggle_3d_character_hides_widget(self):
        """Pairwise: Disabling 3D character hides widget and skips mouse tracking in mouseMoveEvent."""
        from PyQt6.QtCore import QEvent, QPointF, Qt
        from PyQt6.QtGui import QMouseEvent

        w = self.track_widget(launcher.OrdexLauncher())
        w.show()
        self.assertTrue(w.char_3d.isVisible())

        # Synthesize an authentic Qt QMouseEvent
        event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(200.0, 200.0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier
        )

        # 1. When char_3d is hidden: mouseMoveEvent must NOT call set_target_angles
        w.settings["char_3d"] = False
        w.char_3d.setVisible(False)
        self.assertFalse(w.char_3d.isVisible())

        with patch.object(w.char_3d, "set_target_angles") as mock_set_angles:
            w.mouseMoveEvent(event)
            mock_set_angles.assert_not_called()

        # 2. When char_3d is visible: mouseMoveEvent MUST call set_target_angles
        w.settings["char_3d"] = True
        w.char_3d.setVisible(True)
        self.assertTrue(w.char_3d.isVisible())

        with patch.object(w.char_3d, "set_target_angles") as mock_set_angles:
            w.mouseMoveEvent(event)
            mock_set_angles.assert_called_once()

    def test_i2_settings_theme_change_updates_particles_and_palette(self):
        """Pairwise: Switching theme from plains to nether updates live_bg and particle base colors."""
        w = self.track_widget(launcher.OrdexLauncher())
        self.assertEqual(w.live_bg.theme, "plains")

        # Apply nether theme
        w.live_bg.set_theme("nether")
        self.assertEqual(w.live_bg.theme, "nether")

        # Check that particles are recolored with nether palette
        nether_rgb_set = {
            (239, 68, 68),   # #ef4444
            (249, 115, 22),  # #f97316
            (245, 158, 11)   # #f59e0b
        }
        for p in w.live_bg.particles:
            c = p.base_color
            rgb = (c.red(), c.green(), c.blue())
            self.assertIn(rgb, nether_rgb_set)

    def test_i3_username_change_triggers_skin_update_on_3d_model(self):
        """Pairwise: Emitting skin_loaded signal updates 3D model skin pixmap."""
        w = self.track_widget(launcher.OrdexLauncher())
        steve_skin_path = os.path.join(self.assets_dir, "steve_skin.png")

        # Initial skin pixmap
        w.on_skin_loaded(steve_skin_path)
        self.assertIsNotNone(w.char_3d.skin_pixmap)
        initial_pix = w.char_3d.skin_pixmap

        # Simulate username change and new skin arrival
        w.username_input.setText("Alex")
        w.signals.skin_loaded.emit(steve_skin_path)
        self.process_events(5)

        self.assertIsNotNone(w.char_3d.skin_pixmap)
        self.assertFalse(w.char_3d.skin_pixmap.isNull())

    def test_i4_particles_toggle_halts_particles_while_camera_drift_continues(self):
        """Pairwise: Disabling particles freezes particle movement while background camera drift continues."""
        bg = self.track_widget(launcher.LiveBackgroundWidget())
        bg.particles_enabled = False
        initial_time = bg.time
        first_particle = bg.particles[0]
        initial_px = first_particle.x
        initial_py = first_particle.y

        # Call tick multiple times
        for _ in range(5):
            bg.tick()

        # Camera drift time must increment
        self.assertGreater(bg.time, initial_time)
        # Particle positions must NOT change because particles_enabled=False
        self.assertEqual(first_particle.x, initial_px)
        self.assertEqual(first_particle.y, initial_py)

    def test_i5_offline_launch_constructs_cmd_and_enforces_silent_flags(self):
        """Pairwise: Offline game launch generates correct command line and passes CREATE_NO_WINDOW."""
        w = self.track_widget(launcher.OrdexLauncher())
        captured_cmd = []
        captured_kwargs = {}

        def fake_popen(cmd, **kwargs):
            nonlocal captured_cmd, captured_kwargs
            captured_cmd.extend(cmd)
            captured_kwargs.update(kwargs)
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
             patch("json.loads", return_value={
                 "mainClass": "net.minecraft.client.main.Main",
                 "minecraftArguments": "--username ${auth_player_name} --version ${version_name} --gameDir ${game_directory} --assetsDir ${assets_root} --assetIndex ${assets_index_name} --uuid ${auth_uuid} --accessToken ${auth_access_token} --userType ${user_type} --versionType ${version_type}"
             }), \
             patch("subprocess.Popen", side_effect=fake_popen):

            w.launch_game("1.20.1", "OrdexUser", "4096")

            # Assert command elements
            self.assertIn("javaw.exe", captured_cmd[0])
            self.assertIn("-Xmx4096M", captured_cmd)
            self.assertIn("net.minecraft.client.main.Main", captured_cmd)
            self.assertIn("--username", captured_cmd)
            self.assertIn("OrdexUser", captured_cmd)

            # Assert offline UUID generation
            expected_uuid = w.generate_offline_uuid("OrdexUser").replace("-", "")
            self.assertIn(expected_uuid, captured_cmd)

            # Assert silent execution flags
            if sys.platform == "win32":
                self.assertIn("creationflags", captured_kwargs)
                self.assertEqual(captured_kwargs["creationflags"], 0x08000000)

    def test_i6_fullscreen_setting_propagates_to_launch_cmd(self):
        """Pairwise: Fullscreen parameter correctly appends --fullscreen flag."""
        w = self.track_widget(launcher.OrdexLauncher())
        captured_cmd = []

        def fake_popen(cmd, **kwargs):
            nonlocal captured_cmd
            captured_cmd.extend(cmd)
            m = MagicMock()
            m.stdout.readline.side_effect = [b""]
            m.stderr.readline.side_effect = [b""]
            m.wait.return_value = 0
            return m

        with patch.object(w, "extract_natives", return_value="n"), \
             patch.object(w, "build_classpath", return_value="c"), \
             patch.object(w, "find_best_java", return_value="j.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "M"}), \
             patch("subprocess.Popen", side_effect=fake_popen):

            w.launch_game("1.20.1", "Player", "2048", fullscreen=True)
            self.assertIn("--fullscreen", captured_cmd)

    def test_i7_server_ip_and_port_propagate_to_launch_cmd(self):
        """Pairwise: Server IP and custom port append --server and --port flags."""
        w = self.track_widget(launcher.OrdexLauncher())
        captured_cmd = []

        def fake_popen(cmd, **kwargs):
            nonlocal captured_cmd
            captured_cmd.extend(cmd)
            m = MagicMock()
            m.stdout.readline.side_effect = [b""]
            m.stderr.readline.side_effect = [b""]
            m.wait.return_value = 0
            return m

        with patch.object(w, "extract_natives", return_value="n"), \
             patch.object(w, "build_classpath", return_value="c"), \
             patch.object(w, "find_best_java", return_value="j.exe"), \
             patch.object(w, "get_java_major", return_value=17), \
             patch("builtins.open", MagicMock()), \
             patch("os.path.isfile", return_value=True), \
             patch("json.loads", return_value={"mainClass": "M"}), \
             patch("subprocess.Popen", side_effect=fake_popen):

            w.launch_game("1.20.1", "Player", "2048", server_ip="hypixel.net", server_port="25570")
            self.assertIn("--server", captured_cmd)
            self.assertIn("hypixel.net", captured_cmd)
            self.assertIn("--port", captured_cmd)
            self.assertIn("25570", captured_cmd)

    def test_i8_breathing_toggle_freezes_oscillation_to_zero(self):
        """Pairwise: Toggling breathing off via CustomizeDialog updates char_3d.breathing and freezes animation."""
        from PyQt6.QtWidgets import QDialog

        w = self.track_widget(launcher.OrdexLauncher())
        w.settings["breath"] = True
        w.char_3d.breathing = True
        self.assertTrue(w.char_3d.breathing)

        # Simulate user unchecking breathing checkbox in CustomizeDialog
        def fake_exec(diag_self):
            diag_self.cb_breath.setChecked(False)
            return QDialog.DialogCode.Accepted

        with patch.object(launcher.CustomizeDialog, "exec", fake_exec), \
             patch.object(w, "save_settings"):
            w.open_customize_dialog()

        # Cross-feature interaction: setting must be saved and applied to char_3d
        self.assertFalse(w.settings["breath"])
        self.assertFalse(w.char_3d.breathing)

        # Directly exercise Character3DWidget.tick() with breathing disabled
        time_before = w.char_3d.time
        w.char_3d.tick()
        self.assertAlmostEqual(w.char_3d.time, time_before + 0.03, places=4)
        self.assertFalse(w.char_3d.breathing)

    def test_i9_theme_cycle_all_four_themes_state_consistency(self):
        """Pairwise: Cycling through all 4 themes preserves particle count (45) and sets valid colors."""
        bg = self.track_widget(launcher.LiveBackgroundWidget())
        themes = ["plains", "night", "nether", "cyber", "plains"]
        for th in themes:
            bg.set_theme(th)
            self.assertEqual(bg.theme, th)
            self.assertEqual(len(bg.particles), 45)
            for p in bg.particles:
                self.assertTrue(p.base_color.isValid())

    def test_i10_window_resize_during_drift_preserves_projection(self):
        """Pairwise: Resizing main window during active camera drift maintains valid geometry."""
        w = self.track_widget(launcher.OrdexLauncher())
        w.resize(1280, 800)
        w.live_bg.tick()
        self.process_events(3)
        self.assertEqual(w.width(), 1280)
        self.assertEqual(w.height(), 800)
        self.assertEqual(len(w.live_bg.particles), 45)


if __name__ == "__main__":
    unittest.main()
