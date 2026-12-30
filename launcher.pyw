import os
import sys
import json
import subprocess
import platform
import uuid
import hashlib
import urllib.request
import zipfile
import shutil
import threading
import time
import re
import glob
import math
import random
import argparse
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QSlider,
    QProgressBar, QTextEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QStackedWidget, QFrame, QFileDialog, QMessageBox,
    QScrollArea, QAbstractItemView, QDialog, QRadioButton, QButtonGroup
)
from PyQt6.QtCore import Qt, QObject, pyqtSignal, QSize, QTimer, QPoint, QPointF
from PyQt6.QtGui import (
    QIcon, QPixmap, QPainter, QColor, QFont, QPalette, QBrush,
    QLinearGradient, QRadialGradient, QTransform, QPolygonF, QTextCursor, QPainterPath
)


def get_silent_kwargs(kwargs=None):
    """Komut penceresi (CMD) parlamasını önlemek için subprocess kwargs parametrelerini Windows uyumlu yapılandırır."""
    kw = dict(kwargs) if kwargs else {}
    if platform.system() == "Windows":
        kw["creationflags"] = kw.get("creationflags", 0) | 0x08000000  # CREATE_NO_WINDOW
        si = kw.get("startupinfo")
        if si is None:
            si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        kw["startupinfo"] = si
    return kw


def run_silent(cmd, **kwargs):
    """Komut istemi penceresi (CMD) parlamasını engelleyerek alt süreç çalıştırır (senkron)."""
    kwargs = get_silent_kwargs(kwargs)
    return subprocess.run(cmd, **kwargs)


def popen_silent(cmd, **kwargs):
    """Komut istemi penceresi (CMD) parlamasını engelleyerek alt süreç başlatır (asenkron)."""
    kwargs = get_silent_kwargs(kwargs)
    return subprocess.Popen(cmd, **kwargs)


def get_base_dir() -> str:
    """Returns sys._MEIPASS when frozen (PyInstaller --onefile), else directory of script."""
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def get_portable_dir() -> str:
    """Returns directory of sys.executable when frozen, else directory of script."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_ui_asset(rel_path: str) -> str:
    """
    Dual-path asset resolver for launcher UI assets:
    1. Checks user override in PORTABLE_DIR/mc/<rel_path>
    2. Falls back to BUNDLE_DIR/mc/<rel_path> (PyInstaller extracted directory)
    3. Fallback to BUNDLE_DIR/<rel_path> (in case assets were bundled without leading 'mc')
    """
    clean_rel = rel_path.replace("\\", "/").strip("/")
    if clean_rel.startswith("mc/"):
        clean_rel = clean_rel[3:]

    parts = [p for p in clean_rel.split("/") if p]

    # 1. User portable override (takes precedence if user replaced asset)
    portable_cand = os.path.join(get_portable_dir(), "mc", *parts)
    if os.path.isfile(portable_cand):
        return portable_cand

    # 2. Bundled asset in BUNDLE_DIR/mc/<clean_rel>
    bundle_cand1 = os.path.join(get_base_dir(), "mc", *parts)
    if os.path.isfile(bundle_cand1):
        return bundle_cand1

    # 3. Bundled asset in BUNDLE_DIR/<clean_rel>
    bundle_cand2 = os.path.join(get_base_dir(), *parts)
    if os.path.isfile(bundle_cand2):
        return bundle_cand2

    # Default fallback to bundle_cand1
    return bundle_cand1


class WorkerSignals(QObject):
    log = pyqtSignal(str)
    status = pyqtSignal(str)
    progress = pyqtSignal(int)
    game_started = pyqtSignal()
    game_stopped = pyqtSignal(int)
    download_finished = pyqtSignal(bool, str)
    version_list_ready = pyqtSignal(list)
    avatar_loaded = pyqtSignal(str)
    skin_loaded = pyqtSignal(str)


# ==============================================================================
# CANLI VE ANİMASYONLU ARKA PLAN BİLEŞENİ
# ==============================================================================
class Particle:
    def __init__(self, w, h, theme="plains"):
        self.reset(w, h, random_y=True, theme=theme)

    def reset(self, w, h, random_y=False, theme="plains"):
        self.x = random.uniform(0, max(w, 800))
        self.y = random.uniform(0, max(h, 600)) if random_y else h + random.uniform(5, 30)
        self.size = random.uniform(2.5, 5.5)
        self.speed_y = random.uniform(0.35, 1.1)
        self.wobble_speed = random.uniform(0.02, 0.05)
        self.wobble_amp = random.uniform(0.8, 2.2)
        self.wobble_phase = random.uniform(0, math.pi * 2)
        self.life = 1.0
        self.max_alpha = random.uniform(140, 240)

        # Tema renkleri
        if theme == "nether":
            colors = [QColor(239, 68, 68), QColor(249, 115, 22), QColor(245, 158, 11)]
        elif theme == "night":
            colors = [QColor(168, 85, 247), QColor(56, 189, 248), QColor(255, 255, 255)]
        elif theme == "cyber":
            colors = [QColor(0, 180, 216), QColor(245, 158, 11), QColor(16, 185, 129)]
        else:  # plains (Minecraft manzarası)
            colors = [QColor(245, 158, 11), QColor(56, 189, 248), QColor(255, 255, 255), QColor(52, 211, 153)]
        self.base_color = random.choice(colors)

    def update(self, w, h, theme="plains", mouse_pos=None):
        self.wobble_phase += self.wobble_speed
        self.x += math.sin(self.wobble_phase) * self.wobble_amp
        self.y -= self.speed_y

        # Fare etkileşimi (Mouse yaklaştıkça hafif kaçış)
        if mouse_pos:
            dx = self.x - mouse_pos.x()
            dy = self.y - mouse_pos.y()
            dist = math.hypot(dx, dy)
            if dist < 90 and dist > 1:
                force = (90 - dist) / 90 * 1.5
                self.x += (dx / dist) * force
                self.y += (dy / dist) * force

        if self.y < -20:
            self.reset(w, h, random_y=False, theme=theme)


class LiveBackgroundWidget(QWidget):
    """Canlı parçacıklar, panoramik kamera salınımı ve özelleştirilebilir arkaplan"""
    def __init__(self, bg_path=None, parent=None):
        super().__init__(parent)
        self.bg_path = bg_path
        self.bg_pixmap = QPixmap(bg_path) if bg_path and os.path.isfile(bg_path) else None
        self.theme = "plains"
        self.particles_enabled = True
        self.particle_count = 45
        self.particles = [Particle(1000, 700, self.theme) for _ in range(self.particle_count)]
        self.time = 0.0
        self.mouse_pos = None

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)  # ~60 FPS

    def set_theme(self, theme, custom_bg=None):
        self.theme = theme
        if custom_bg and os.path.isfile(custom_bg):
            self.bg_pixmap = QPixmap(custom_bg)
        elif self.bg_path and os.path.isfile(self.bg_path):
            self.bg_pixmap = QPixmap(self.bg_path)
        for p in self.particles:
            p.reset(self.width(), self.height(), random_y=True, theme=self.theme)

    def tick(self):
        self.time += 0.02
        if self.particles_enabled:
            w, h = max(self.width(), 800), max(self.height(), 600)
            for p in self.particles:
                p.update(w, h, self.theme, self.mouse_pos)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        # 1. Taban Arkaplan Çizimi
        if self.theme == "plains" and self.bg_pixmap and not self.bg_pixmap.isNull():
            # Yavaş panoramik kamera salınımı (Canlı nefes alan manzara)
            sway_x = math.sin(self.time * 0.3) * 16
            sway_y = math.cos(self.time * 0.25) * 8
            scaled = self.bg_pixmap.scaled(
                int(w * 1.06), int(h * 1.06),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation
            )
            px = int((w - scaled.width()) / 2 + sway_x)
            py = int((h - scaled.height()) / 2 + sway_y)
            painter.drawPixmap(px, py, scaled)
            # Buzlu karanlık okuma filtresi
            painter.fillRect(self.rect(), QColor(10, 16, 26, 170))

        elif self.theme == "night":
            # Gece Gökyüzü Degradesi
            grad = QLinearGradient(0, 0, 0, h)
            grad.setColorAt(0, QColor(15, 23, 42))
            grad.setColorAt(1, QColor(2, 6, 23))
            painter.fillRect(self.rect(), grad)

        elif self.theme == "nether":
            # Nether Alev Degradesi
            grad = QLinearGradient(0, 0, 0, h)
            grad.setColorAt(0, QColor(69, 10, 10))
            grad.setColorAt(1, QColor(15, 5, 5))
            painter.fillRect(self.rect(), grad)

        else:  # cyber veya sade koyu
            grad = QLinearGradient(0, 0, 0, h)
            grad.setColorAt(0, QColor(18, 24, 38))
            grad.setColorAt(1, QColor(9, 13, 20))
            painter.fillRect(self.rect(), grad)

        # 2. Canlı Parçacıklar (Ateşböcekleri, Kıvılcımlar, Yıldızlar)
        if self.particles_enabled:
            for p in self.particles:
                glow_grad = QRadialGradient(p.x, p.y, p.size * 2.2)
                c = QColor(p.base_color)
                c.setAlpha(int(p.max_alpha * (0.7 + 0.3 * math.sin(self.time * 3 + p.wobble_phase))))
                c_edge = QColor(p.base_color)
                c_edge.setAlpha(0)

                glow_grad.setColorAt(0, c)
                glow_grad.setColorAt(1, c_edge)

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(glow_grad))
                painter.drawEllipse(QPointF(p.x, p.y), p.size * 2.2, p.size * 2.2)

                # Merkez parlak çekirdek
                painter.setBrush(QBrush(QColor(255, 255, 255, 200)))
                painter.drawEllipse(QPointF(p.x, p.y), p.size * 0.6, p.size * 0.6)


# ==============================================================================
# SAĞDA DURAN VE FAREYİ TAKİP EDEN 3D MINECRAFT KARAKTERİ
# ==============================================================================
class Character3DWidget(QWidget):
    """Gerçek zamanlı 3D Minecraft karakteri - Fare imlecini yumuşakça takip eder"""
    def __init__(self, skin_path=None, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.skin_pixmap = None
        self.set_skin(skin_path)

        self.yaw = 18.0
        self.pitch = 6.0
        self.target_yaw = 18.0
        self.target_pitch = 6.0
        self.time = 0.0
        self.breathing = True
        self.char_scale = 5.2

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)  # 60 FPS

    def set_skin(self, path):
        if path and os.path.isfile(path):
            self.skin_pixmap = QPixmap(path)
        else:
            self.skin_pixmap = None

    def set_target_angles(self, target_yaw, target_pitch):
        self.target_yaw = max(-60.0, min(60.0, target_yaw))
        self.target_pitch = max(-35.0, min(35.0, target_pitch))

    def tick(self):
        self.time += 0.03
        # Yumuşak açı takibi (Spring / Lerp interpolation)
        self.yaw += (self.target_yaw - self.yaw) * 0.12
        self.pitch += (self.target_pitch - self.pitch) * 0.12
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        cx = self.width() / 2.0
        cy = self.height() / 2.0 + 35.0
        scale = self.char_scale

        # 1. Karakterin Altındaki Büyülü Işıltılı Platform / Gölge
        pedestal_grad = QRadialGradient(cx, cy + 85, 95)
        pedestal_grad.setColorAt(0, QColor(0, 180, 216, 75))
        pedestal_grad.setColorAt(0.5, QColor(245, 158, 11, 40))
        pedestal_grad.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(pedestal_grad))
        painter.drawEllipse(QPointF(cx, cy + 85), 90, 26)

        if not self.skin_pixmap or self.skin_pixmap.isNull():
            return

        # Nefes alma animasyonu
        breath = math.sin(self.time * 2.8) * 0.8 if self.breathing else 0.0
        arm_swing = math.sin(self.time * 2.2) * 2.5 if self.breathing else 0.0

        # Minecraft Vücut Parçaları: (Gövde, Kafa, Kollar, Bacaklar)
        # Her parça: (origin_x, origin_y, origin_z, size_w, size_h, size_d, yaw, pitch, roll, tex_coords)
        head_yaw = self.yaw
        head_pitch = self.pitch
        body_yaw = self.yaw * 0.35

        parts = [
            # Kafa (8x8x8)
            ("head", 0, -22 + breath * 0.5, 0, 8, 8, 8, head_yaw, head_pitch, 0, {
                "front": (8, 8, 8, 8), "back": (24, 8, 8, 8),
                "top": (8, 0, 8, 8), "bottom": (16, 0, 8, 8),
                "right": (0, 8, 8, 8), "left": (16, 8, 8, 8)
            }),
            # Gövde (8x12x4)
            ("torso", 0, -12 + breath * 0.3, 0, 8, 12, 4, body_yaw, 0, 0, {
                "front": (20, 20, 8, 12), "back": (32, 20, 8, 12),
                "top": (20, 16, 8, 4), "bottom": (28, 16, 8, 4),
                "right": (16, 20, 4, 12), "left": (28, 20, 4, 12)
            }),
            # Sağ Kol (4x12x4)
            ("right_arm", -6, -12 + breath * 0.3, 0, 4, 12, 4, body_yaw * 0.8, arm_swing, 4, {
                "front": (44, 20, 4, 12), "back": (52, 20, 4, 12),
                "top": (44, 16, 4, 4), "bottom": (48, 16, 4, 4),
                "right": (40, 20, 4, 12), "left": (48, 20, 4, 12)
            }),
            # Sol Kol (4x12x4)
            ("left_arm", 6, -12 + breath * 0.3, 0, 4, 12, 4, body_yaw * 0.8, -arm_swing, -4, {
                "front": (36, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (44, 20, 4, 12),
                "back": (44, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (52, 20, 4, 12),
                "top": (36, 48, 4, 4) if self.skin_pixmap.height() >= 64 else (44, 16, 4, 4),
                "bottom": (40, 48, 4, 4) if self.skin_pixmap.height() >= 64 else (48, 16, 4, 4),
                "right": (32, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (40, 20, 4, 12),
                "left": (40, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (48, 20, 4, 12)
            }),
            # Sağ Bacak (4x12x4)
            ("right_leg", -2, 0, 0, 4, 12, 4, body_yaw * 0.2, 0, -1, {
                "front": (4, 20, 4, 12), "back": (12, 20, 4, 12),
                "top": (4, 16, 4, 4), "bottom": (8, 16, 4, 4),
                "right": (0, 20, 4, 12), "left": (8, 20, 4, 12)
            }),
            # Sol Bacak (4x12x4)
            ("left_leg", 2, 0, 0, 4, 12, 4, body_yaw * 0.2, 0, 1, {
                "front": (20, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (4, 20, 4, 12),
                "back": (28, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (12, 20, 4, 12),
                "top": (20, 48, 4, 4) if self.skin_pixmap.height() >= 64 else (4, 16, 4, 4),
                "bottom": (24, 48, 4, 4) if self.skin_pixmap.height() >= 64 else (8, 16, 4, 4),
                "right": (16, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (0, 20, 4, 12),
                "left": (24, 52, 4, 12) if self.skin_pixmap.height() >= 64 else (8, 20, 4, 12)
            }),
        ]

        faces_to_render = []

        for name, ox, oy, oz, w, h, d, y_deg, p_deg, r_deg, tex_map in parts:
            half_w, half_h, half_d = w / 2.0, h / 2.0, d / 2.0
            raw_verts = [
                (-half_w, -half_h, -half_d),
                (half_w, -half_h, -half_d),
                (half_w, half_h, -half_d),
                (-half_w, half_h, -half_d),
                (-half_w, -half_h, half_d),
                (half_w, -half_h, half_d),
                (half_w, half_h, half_d),
                (-half_w, half_h, half_d),
            ]

            # 3D Rotasyon ve Dönüşüm Matrisi
            rad_y, rad_p, rad_r = math.radians(y_deg), math.radians(p_deg), math.radians(r_deg)
            cy_a, sy_a = math.cos(rad_y), math.sin(rad_y)
            cp_a, sp_a = math.cos(rad_p), math.sin(rad_p)
            cr_a, sr_a = math.cos(rad_r), math.sin(rad_r)

            transformed = []
            for vx, vy, vz in raw_verts:
                # Z rotasyonu (roll)
                x1 = vx * cr_a - vy * sr_a
                y1 = vx * sr_a + vy * cr_a
                z1 = vz
                # X rotasyonu (pitch)
                x2 = x1
                y2 = y1 * cp_a - z1 * sp_a
                z2 = y1 * sp_a + z1 * cp_a
                # Y rotasyonu (yaw)
                x3 = x2 * cy_a + z2 * sy_a
                y3 = y2
                z3 = -x2 * sy_a + z2 * cy_a

                # Dünya koordinatlarına öteleme ve projeksiyon
                wx = x3 + ox
                wy = y3 + oy
                wz = z3 + oz

                # Hafif perspektif projeksiyon
                fov = 420.0
                factor = fov / (fov + wz + 80.0)
                sx = cx + wx * scale * factor
                sy = cy + wy * scale * factor
                transformed.append((sx, sy, wz))

            # Yüzler: [0..3 indeksler]
            face_defs = [
                ("front", [0, 1, 2, 3], (-0.3, -0.6, -0.7)),
                ("back", [5, 4, 7, 6], (0.3, -0.6, 0.7)),
                ("left", [4, 0, 3, 7], (-0.8, -0.4, 0.0)),
                ("right", [1, 5, 6, 2], (0.8, -0.4, 0.0)),
                ("top", [4, 5, 1, 0], (0.0, -1.0, 0.0)),
                ("bottom", [3, 2, 6, 7], (0.0, 1.0, 0.0)),
            ]

            for fname, idxs, light_dir in face_defs:
                p0, p1, p2, p3 = [transformed[i] for i in idxs]

                # 2D Çapraz Çarpım ile Görünürlük (Backface Culling)
                cross_2d = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
                if cross_2d > 0:
                    avg_z = (p0[2] + p1[2] + p2[2] + p3[2]) / 4.0
                    poly_dst = QPolygonF([QPointF(p0[0], p0[1]), QPointF(p1[0], p1[1]),
                                         QPointF(p2[0], p2[1]), QPointF(p3[0], p3[1])])
                    tex_rect = tex_map.get(fname, (0, 0, 8, 8))

                    # Işıklandırma gölgesi
                    intensity = 0.85
                    if fname == "top": intensity = 1.05
                    elif fname == "bottom": intensity = 0.55
                    elif fname in ("right", "left"): intensity = 0.75
                    elif fname == "back": intensity = 0.65

                    faces_to_render.append((avg_z, poly_dst, tex_rect, intensity))

        # Derinlik Sıralaması (Painter's Algorithm: Arkadan öne çizim)
        faces_to_render.sort(key=lambda item: item[0])

        # Yüzleri Dokuları ve Gölgeleriyle Çiz
        for avg_z, poly_dst, (tx, ty, tw, th), intensity in faces_to_render:
            tex_crop = self.skin_pixmap.copy(tx, ty, tw, th)
            if not tex_crop.isNull():
                poly_src = QPolygonF([QPointF(0, 0), QPointF(tw, 0), QPointF(tw, th), QPointF(0, th)])
                t = QTransform()
                if QTransform.quadToQuad(poly_src, poly_dst, t):
                    painter.save()
                    painter.setTransform(t, True)
                    painter.drawPixmap(0, 0, tex_crop)
                    painter.restore()

                    # Işık/Gölge katmanı
                    if intensity < 1.0:
                        shade_alpha = int((1.0 - intensity) * 160)
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(QBrush(QColor(0, 0, 0, shade_alpha)))
                        painter.drawPolygon(poly_dst)


# ==============================================================================
# ÖZELLEŞTİRME VE TEMA DİYALOĞU
# ==============================================================================
class CustomizeDialog(QDialog):
    """Kullanıcının canlı arka planı, parçacıkları ve renkleri özelleştirebileceği modern panel"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🎨 Başlatıcıyı Özelleştir")
        self.setFixedSize(480, 420)
        self.setStyleSheet("""
            QDialog {
                background-color: #121826;
                color: #ffffff;
            }
            QLabel {
                color: #cbd5e1;
                font-size: 11px;
            }
            QComboBox {
                background-color: #1a2234;
                color: #ffffff;
                border: 1px solid #2d3b55;
                border-radius: 6px;
                padding: 6px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("🎨  Görsel Özelleştirme Merkezi")
        title.setStyleSheet("font-size: 15px; font-weight: bold; color: #f59e0b;")
        layout.addWidget(title)

        # 1. Arkaplan Teması
        layout.addWidget(QLabel("Canlı Arkaplan Teması:", styleSheet="font-weight: bold; color: #38bdf8;"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("🌄  Minecraft Canlı Manzara (Plains)", "plains")
        self.theme_combo.addItem("🌌  Gece Gökyüzü & Parıldayan Yıldızlar", "night")
        self.theme_combo.addItem("🔥  Nether Közleri & Alev Kıvılcımları", "nether")
        self.theme_combo.addItem("💻  Siber Koyu & Minimalist", "cyber")
        layout.addWidget(self.theme_combo)

        # 2. Canlı Parçacıklar
        layout.addWidget(QLabel("Canlı Efektler:", styleSheet="font-weight: bold; color: #38bdf8; margin-top: 6px;"))
        self.cb_particles = QCheckBox("Canlı Uçuşan Parçacıklar Aktif (Ateşböcekleri & Közler)")
        self.cb_particles.setChecked(True)
        self.cb_particles.setStyleSheet("color: #ffffff; font-size: 11px;")
        layout.addWidget(self.cb_particles)

        # 3. 3D Karakter Seçenekleri
        layout.addWidget(QLabel("3D Karakter Ayarları:", styleSheet="font-weight: bold; color: #38bdf8; margin-top: 6px;"))
        self.cb_char3d = QCheckBox("Sağ Panelde 3D Karakteri Göster (Fareyi Takip Eder)")
        self.cb_char3d.setChecked(True)
        self.cb_char3d.setStyleSheet("color: #ffffff; font-size: 11px;")
        layout.addWidget(self.cb_char3d)

        self.cb_breath = QCheckBox("Karakter Canlı Nefes Alma Animasyonu")
        self.cb_breath.setChecked(True)
        self.cb_breath.setStyleSheet("color: #ffffff; font-size: 11px;")
        layout.addWidget(self.cb_breath)

        layout.addStretch()

        # Kaydet ve Kapat Butonu
        btn_apply = QPushButton("✔  UYGULA VE KAYDET")
        btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_apply.setFixedHeight(40)
        btn_apply.setStyleSheet("""
            QPushButton {
                background-color: #10b981;
                color: #ffffff;
                font-weight: bold;
                font-size: 12px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #059669;
            }
        """)
        btn_apply.clicked.connect(self.accept)
        layout.addWidget(btn_apply)


# ==============================================================================
# ANA BAŞLATICI PENCERESİ (ORDEX LAUNCHER)
# ==============================================================================
class OrdexLauncher(QMainWindow):
    VERSION = "2.2"
    APP_NAME = "ördex Launcher"

    def __init__(self):
        super().__init__()
        self.base_dir = get_base_dir()
        self.portable_dir = get_portable_dir()
        self.mc_dir = os.path.join(self.portable_dir, "mc")
        self.versions_dir = os.path.join(self.mc_dir, "versions")
        self.libraries_dir = os.path.join(self.mc_dir, "libraries")
        self.assets_dir = os.path.join(self.mc_dir, "assets")
        self.natives_dir = os.path.join(self.mc_dir, "natives")
        self.game_dir = self.mc_dir
        self.skins_dir = os.path.join(self.mc_dir, "skins")
        self.screenshots_dir = os.path.join(self.mc_dir, "screenshots")
        self.resourcepacks_dir = os.path.join(self.mc_dir, "resourcepacks")
        self.shaderpacks_dir = os.path.join(self.mc_dir, "shaderpacks")
        self.mods_dir = os.path.join(self.mc_dir, "mods")
        self.logs_dir = os.path.join(self.mc_dir, "logs")

        for d in [self.mc_dir, self.versions_dir, self.libraries_dir,
                  self.assets_dir, self.natives_dir, self.skins_dir,
                  self.screenshots_dir, self.resourcepacks_dir,
                  self.shaderpacks_dir, self.mods_dir, self.logs_dir,
                  os.path.join(self.assets_dir, "indexes"),
                  os.path.join(self.assets_dir, "objects")]:
            os.makedirs(d, exist_ok=True)

        self._java_cache = {}
        self.settings = self.load_settings()
        self.java_path = self.find_java()
        self.downloading = False
        self.game_process = None
        self.avatar_debounce_timer = QTimer(self)
        self.avatar_debounce_timer.setSingleShot(True)
        self.avatar_debounce_timer.timeout.connect(self.fetch_player_assets)

        self.signals = WorkerSignals()
        self.signals.log.connect(self.log)
        self.signals.status.connect(self.update_status)
        self.signals.progress.connect(self.update_progress)
        self.signals.game_started.connect(self.on_game_started)
        self.signals.game_stopped.connect(self.on_game_stopped)
        self.signals.download_finished.connect(self.on_download_finished)
        self.signals.version_list_ready.connect(self.on_version_list_ready)
        self.signals.avatar_loaded.connect(self.on_avatar_loaded)
        self.signals.skin_loaded.connect(self.on_skin_loaded)

        self.setMouseTracking(True)
        self.setup_ui()

    # Fare hareketlerini 3D karaktere aktarma (Mouse Tracking)
    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if hasattr(self, 'live_bg'):
            self.live_bg.mouse_pos = event.pos()
        if hasattr(self, 'char_3d') and self.char_3d.isVisible():
            # Karakterin pencere içindeki merkezine göre bağıl açı hesabı
            char_pt = self.char_3d.mapTo(self, QPoint(0, 0))
            cx = char_pt.x() + self.char_3d.width() / 2.0
            cy = char_pt.y() + self.char_3d.height() / 2.0 - 50.0

            dx = event.pos().x() - cx
            dy = event.pos().y() - cy
            self.char_3d.set_target_angles(dx * 0.18, -dy * 0.15)

    # ===================== SESSİZ JAVA TESPİTİ =====================
    def find_java(self):
        saved = self.settings.get("java_path", "")
        if saved and os.path.isfile(saved):
            return saved

        system = platform.system()
        candidates = []
        if system == "Windows":
            candidates.append(os.path.join(self.mc_dir, "java", "bin", "javaw.exe"))
            candidates.append(os.path.join(self.base_dir, "mc", "java", "bin", "javaw.exe"))
            candidates.append(os.path.join(self.base_dir, "java", "bin", "javaw.exe"))
            for p in [
                r"C:\Program Files\Java\jdk-21*\bin\javaw.exe",
                r"C:\Program Files\Eclipse Adoptium\jdk-21*\bin\javaw.exe",
                r"C:\Program Files\Microsoft\jdk-21*\bin\javaw.exe",
                r"C:\Program Files\Java\jdk-17*\bin\javaw.exe",
                r"C:\Program Files\Eclipse Adoptium\jdk-17*\bin\javaw.exe",
                r"C:\Program Files\Microsoft\jdk-17*\bin\javaw.exe",
                r"C:\Program Files\Zulu\zulu-21*\bin\javaw.exe",
                r"C:\Program Files\Zulu\zulu-17*\bin\javaw.exe",
                r"C:\Program Files\Java\jdk-*\bin\javaw.exe",
                r"C:\Program Files\Java\jre*\bin\javaw.exe",
                r"C:\Program Files (x86)\Java\jre*\bin\javaw.exe",
            ]:
                candidates.extend(sorted(glob.glob(p), reverse=True))

        for p in candidates:
            if os.path.isfile(p):
                return p

        try:
            cmd = "where" if system == "Windows" else "which"
            exe = "javaw" if system == "Windows" else "java"
            r = run_silent([cmd, exe], capture_output=True, text=True, timeout=5)
            if r and r.returncode == 0:
                first = r.stdout.strip().split('\n')[0].strip()
                if os.path.isfile(first):
                    return first
        except:
            pass

        return "javaw" if system == "Windows" else "java"

    def get_java_version(self, java_path=None):
        j = java_path or self.java_path
        if j in self._java_cache:
            return self._java_cache[j]

        try:
            target = j
            if target.endswith("javaw.exe"):
                j_cand = target.replace("javaw.exe", "java.exe")
                if os.path.isfile(j_cand):
                    target = j_cand

            r = run_silent([target, "-version"], capture_output=True, text=True, timeout=5)
            if r:
                out = r.stderr + r.stdout
                m = re.search(r'"(\d+[\.\d_]*)"', out)
                if m:
                    ver = m.group(1)
                    self._java_cache[j] = ver
                    return ver
        except:
            pass

        self._java_cache[j] = "Bilinmiyor"
        return "Bilinmiyor"

    def get_java_major(self, java_path=None):
        ver = self.get_java_version(java_path)
        if ver == "Bilinmiyor": return 0
        try:
            parts = ver.replace("_", ".").split(".")
            m = int(parts[0])
            if m == 1 and len(parts) > 1: m = int(parts[1])
            return m
        except:
            return 0

    def get_required_java(self, version_id):
        try:
            parts = version_id.split(".")
            if len(parts) >= 2:
                minor = int(parts[1])
                if minor >= 21: return 21
                elif minor >= 18: return 17
                elif minor >= 17: return 16
                else: return 8
        except:
            pass
        return 17

    def find_best_java(self, required):
        if platform.system() != "Windows": return self.java_path
        all_javas = []
        for p in [
            r"C:\Program Files\Java\jdk-*\bin\javaw.exe",
            r"C:\Program Files\Eclipse Adoptium\jdk-*\bin\javaw.exe",
            r"C:\Program Files\Microsoft\jdk-*\bin\javaw.exe",
            r"C:\Program Files\Zulu\zulu-*\bin\javaw.exe",
            r"C:\Program Files\Java\jre*\bin\javaw.exe",
        ]:
            all_javas.extend(glob.glob(p))
        best, best_ver = None, 999
        for jp in all_javas:
            m = self.get_java_major(jp)
            if m >= required and m < best_ver:
                best = jp
                best_ver = m
        return best if best else self.java_path

    # ===================== OFFLINE AUTH & SKIN PP =====================
    def generate_offline_uuid(self, username):
        data = ("OfflinePlayer:" + username).encode('utf-8')
        md5 = hashlib.md5(data).digest()
        md5_bytes = bytearray(md5)
        md5_bytes[6] = (md5_bytes[6] & 0x0F) | 0x30
        md5_bytes[8] = (md5_bytes[8] & 0x3F) | 0x80
        hex_str = md5_bytes.hex()
        return f"{hex_str[:8]}-{hex_str[8:12]}-{hex_str[12:16]}-{hex_str[16:20]}-{hex_str[20:32]}"

    def fetch_player_assets(self):
        """Kullanıcı adına göre dinamik profil avatarı ve 3D skin çeker"""
        username = self.username_input.text().strip() or "Steve"
        avatar_file = os.path.join(self.skins_dir, f"head_{username}.png")
        skin_file = os.path.join(self.skins_dir, f"skin_{username}.png")

        # Instant local cache update (ensures immediate offline display)
        if os.path.isfile(avatar_file):
            self.signals.avatar_loaded.emit(avatar_file)
        if os.path.isfile(skin_file):
            self.signals.skin_loaded.emit(skin_file)

        def task():
            try:
                # 1. Avatar (PP) İndir
                url_av = f"https://mc-heads.net/avatar/{username}/64.png"
                req = urllib.request.Request(url_av, headers={'User-Agent': f'{self.APP_NAME}/{self.VERSION}'})
                with urllib.request.urlopen(req, timeout=4) as r:
                    data = r.read()
                with open(avatar_file, 'wb') as f:
                    f.write(data)
                self.signals.avatar_loaded.emit(avatar_file)
            except:
                pass

            try:
                # 2. Tam 3D Karakter Dokusu (Skin) İndir
                url_skin = f"https://mc-heads.net/skin/{username}"
                req2 = urllib.request.Request(url_skin, headers={'User-Agent': f'{self.APP_NAME}/{self.VERSION}'})
                with urllib.request.urlopen(req2, timeout=4) as r2:
                    data2 = r2.read()
                with open(skin_file, 'wb') as f2:
                    f2.write(data2)
                self.signals.skin_loaded.emit(skin_file)
            except:
                pass

        threading.Thread(target=task, daemon=True).start()

    def on_avatar_loaded(self, path):
        if os.path.isfile(path) and hasattr(self, 'avatar_lbl'):
            pix = QPixmap(path).scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
            self.avatar_lbl.setPixmap(pix)

    def on_skin_loaded(self, path):
        if os.path.isfile(path) and hasattr(self, 'char_3d'):
            self.char_3d.set_skin(path)

    # ===================== SÜRÜMLER VE İNDİRME =====================
    def get_local_versions(self):
        versions = []
        if os.path.isdir(self.versions_dir):
            for name in sorted(os.listdir(self.versions_dir), reverse=True):
                vdir = os.path.join(self.versions_dir, name)
                jar = os.path.join(vdir, f"{name}.jar")
                if os.path.isdir(vdir) and os.path.isfile(jar):
                    versions.append(name)
        return versions

    def get_online_manifest(self):
        try:
            url = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
            req = urllib.request.Request(url, headers={'User-Agent': f'{self.APP_NAME}/{self.VERSION}'})
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode())
        except Exception as e:
            self.signals.log.emit(f"[HATA] Manifest alınamadı: {e}")
            return None

    def get_version_list(self, manifest, snapshots=False, old=False):
        if not manifest: return []
        res = []
        for v in manifest.get("versions", []):
            t = v.get("type", "")
            if t == "release": res.append(v)
            elif t == "snapshot" and snapshots: res.append(v)
            elif t in ("old_alpha", "old_beta") and old: res.append(v)
        return res

    def download_file(self, url, path, sha1=None):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.isfile(path) and sha1:
            try:
                with open(path, 'rb') as f:
                    if hashlib.sha1(f.read()).hexdigest() == sha1: return True
            except: pass
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': f'{self.APP_NAME}/{self.VERSION}'})
                with urllib.request.urlopen(req, timeout=30) as resp: data = resp.read()
                with open(path, 'wb') as f: f.write(data)
                return True
            except:
                if attempt < 2: time.sleep(1)
                else: return False
        return False

    def download_version_full(self, version_id):
        self.downloading = True
        self.signals.status.emit(f"{version_id} indiriliyor...")
        self.signals.log.emit(f"\n=======================================================")
        self.signals.log.emit(f"  📥 {version_id} İNDİRİLİYOR...")
        self.signals.log.emit(f"=======================================================\n")

        manifest = self.get_online_manifest()
        if not manifest:
            self.signals.log.emit("[HATA] Sürüm listesi alınamadı!")
            self.downloading = False
            self.signals.download_finished.emit(False, version_id)
            return False

        version_info = next((v for v in manifest.get("versions", []) if v["id"] == version_id), None)
        if not version_info:
            self.signals.log.emit(f"[HATA] {version_id} bulunamadı!")
            self.downloading = False
            self.signals.download_finished.emit(False, version_id)
            return False

        vdir = os.path.join(self.versions_dir, version_id)
        os.makedirs(vdir, exist_ok=True)

        self.signals.status.emit("Version JSON indiriliyor...")
        json_path = os.path.join(vdir, f"{version_id}.json")
        if not self.download_file(version_info["url"], json_path):
            self.downloading = False
            self.signals.download_finished.emit(False, version_id)
            return False

        with open(json_path, 'r', encoding='utf-8') as f:
            vdata = json.loads(f.read())

        self.signals.status.emit("Client JAR indiriliyor...")
        self.signals.log.emit("📦 Client JAR indiriliyor...")
        jar_path = os.path.join(vdir, f"{version_id}.jar")
        client = vdata["downloads"]["client"]
        if not self.download_file(client["url"], jar_path, client.get("sha1")):
            self.downloading = False
            self.signals.download_finished.emit(False, version_id)
            return False
        self.signals.log.emit("  ✅ Client JAR tamamlandı")

        libs = [l for l in vdata.get("libraries", []) if self.check_rules(l.get("rules"))]
        total = len(libs)
        self.signals.log.emit(f"\n📚 Kütüphaneler indiriliyor ({total} adet)...")

        for i, lib in enumerate(libs):
            downloads = lib.get("downloads", {})
            artifact = downloads.get("artifact")
            if artifact:
                lpath = os.path.join(self.libraries_dir, artifact["path"])
                self.download_file(artifact["url"], lpath, artifact.get("sha1"))

            classifiers = downloads.get("classifiers", {})
            nkey = self.get_natives_key(lib.get("natives", {}))
            if nkey and nkey in classifiers:
                ninfo = classifiers[nkey]
                npath = os.path.join(self.libraries_dir, ninfo["path"])
                self.download_file(ninfo["url"], npath, ninfo.get("sha1"))

            pct = int((i + 1) / total * 100)
            self.signals.progress.emit(pct)
            if (i + 1) % 20 == 0:
                self.signals.status.emit(f"Kütüphaneler: {i + 1}/{total}")
                self.signals.log.emit(f"  📚 {i + 1}/{total} ({pct}%)")

        asset_index = vdata.get("assetIndex", {})
        if asset_index:
            self.signals.log.emit(f"\n🎨 Assets indiriliyor...")
            idx_path = os.path.join(self.assets_dir, "indexes", f"{asset_index['id']}.json")
            self.download_file(asset_index["url"], idx_path, asset_index.get("sha1"))

            with open(idx_path, 'r', encoding='utf-8') as f:
                assets_data = json.loads(f.read())

            objects = assets_data.get("objects", {})
            total_a = len(objects)

            for i, (name, info) in enumerate(objects.items()):
                h = info["hash"]
                opath = os.path.join(self.assets_dir, "objects", h[:2], h)
                url = f"https://resources.download.minecraft.net/{h[:2]}/{h}"
                self.download_file(url, opath, h)

                pct = int((i + 1) / total_a * 100)
                self.signals.progress.emit(pct)
                if (i + 1) % 250 == 0:
                    self.signals.status.emit(f"Assets: {i + 1}/{total_a}")
                    self.signals.log.emit(f"  🎨 {i + 1}/{total_a} ({pct}%)")

            if asset_index.get("id") in ("legacy", "pre-1.6"):
                self.setup_legacy_assets(assets_data)

        self.signals.progress.emit(100)
        self.signals.status.emit("İndirme tamamlandı!")
        self.signals.log.emit(f"\n🎉 {version_id} başarıyla kuruldu!\n")
        self.downloading = False
        self.signals.download_finished.emit(True, version_id)
        return True

    def setup_legacy_assets(self, assets_data):
        legacy_dir = os.path.join(self.assets_dir, "virtual", "legacy")
        for name, info in assets_data.get("objects", {}).items():
            h = info["hash"]
            src = os.path.join(self.assets_dir, "objects", h[:2], h)
            dst = os.path.join(legacy_dir, name.replace("/", os.sep))
            if os.path.isfile(src) and not os.path.isfile(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                try: shutil.copy2(src, dst)
                except: pass

    def check_rules(self, rules):
        if not rules: return True
        system = platform.system().lower()
        os_map = {"windows": "windows", "linux": "linux", "darwin": "osx"}
        current_os = os_map.get(system, system)
        res = False
        for rule in rules:
            action = rule.get("action") == "allow"
            os_info = rule.get("os")
            if os_info:
                if os_info.get("name", current_os) == current_os: res = action
            else: res = action
        return res

    def get_natives_key(self, natives):
        system = platform.system().lower()
        os_map = {"windows": "windows", "linux": "linux", "darwin": "osx"}
        current_os = os_map.get(system, system)
        key = natives.get(current_os, "")
        if "${arch}" in key:
            arch = "64" if platform.machine().endswith("64") else "32"
            key = key.replace("${arch}", arch)
        return key if key else None

    # ===================== OYUN BAŞLATMA =====================
    def build_classpath(self, vdata):
        sep = ";" if platform.system() == "Windows" else ":"
        cp = []
        seen = set()
        for lib in vdata.get("libraries", []):
            if not self.check_rules(lib.get("rules")): continue
            downloads = lib.get("downloads", {})
            artifact = downloads.get("artifact")
            if artifact:
                p = os.path.join(self.libraries_dir, artifact["path"])
                if os.path.isfile(p) and p not in seen:
                    cp.append(p); seen.add(p)
                continue
            name = lib.get("name", "")
            parts = name.split(":")
            if len(parts) >= 3:
                g, a, v = parts[0], parts[1], parts[2]
                p = os.path.join(self.libraries_dir, g.replace(".", os.sep), a, v, f"{a}-{v}.jar")
                if os.path.isfile(p) and p not in seen:
                    cp.append(p); seen.add(p)
        return sep.join(cp)

    def extract_natives(self, vdata):
        ndir = os.path.join(self.natives_dir, "extracted")
        if os.path.isdir(ndir): shutil.rmtree(ndir, ignore_errors=True)
        os.makedirs(ndir, exist_ok=True)
        for lib in vdata.get("libraries", []):
            if not self.check_rules(lib.get("rules")): continue
            downloads = lib.get("downloads", {})
            classifiers = downloads.get("classifiers", {})
            nkey = self.get_natives_key(lib.get("natives", {}))
            if nkey and nkey in classifiers:
                ninfo = classifiers[nkey]
                npath = os.path.join(self.libraries_dir, ninfo["path"])
                if os.path.isfile(npath):
                    try:
                        with zipfile.ZipFile(npath, 'r') as z:
                            exclude = lib.get("extract", {}).get("exclude", [])
                            for m in z.namelist():
                                if not any(m.startswith(e) for e in exclude):
                                    z.extract(m, ndir)
                    except: pass
        return ndir

    def launch_game(self, version_id, username, ram_mb, extra_jvm_args=None,
                    width=854, height=480, fullscreen=False, 
                    server_ip="", server_port=""):
        
        self.signals.log.emit(f"\n=======================================================")
        self.signals.log.emit(f"  🚀 OYUN BAŞLATILIYOR ({self.APP_NAME})")
        self.signals.log.emit(f"  📦 Sürüm: {version_id}")
        self.signals.log.emit(f"  👤 Oyuncu: {username}")
        self.signals.log.emit(f"  💾 RAM: {ram_mb}MB")
        self.signals.log.emit(f"  📐 Çözünürlük: {width}x{height}")
        self.signals.log.emit(f"=======================================================\n")

        json_path = os.path.join(self.versions_dir, version_id, f"{version_id}.json")
        if not os.path.isfile(json_path):
            self.signals.log.emit("[HATA] Version JSON bulunamadı!")
            return False

        with open(json_path, 'r', encoding='utf-8') as f:
            vdata = json.loads(f.read())

        if "inheritsFrom" in vdata:
            pid = vdata["inheritsFrom"]
            pjson = os.path.join(self.versions_dir, pid, f"{pid}.json")
            if os.path.isfile(pjson):
                with open(pjson, 'r', encoding='utf-8') as f: pdata = json.loads(f.read())
                for k in pdata:
                    if k not in vdata: vdata[k] = pdata[k]
                    elif k == "libraries": vdata[k] = vdata[k] + pdata[k]

        jar_path = os.path.join(self.versions_dir, version_id, f"{version_id}.jar")
        if not os.path.isfile(jar_path):
            if "inheritsFrom" in vdata:
                pjar = os.path.join(self.versions_dir, vdata["inheritsFrom"], f"{vdata['inheritsFrom']}.jar")
                if os.path.isfile(pjar): shutil.copy2(pjar, jar_path)
            else:
                self.signals.log.emit("[HATA] Client JAR bulunamadı!")
                return False

        required_java = self.get_required_java(version_id)
        jv_info = vdata.get("javaVersion", {})
        if jv_info: required_java = max(required_java, jv_info.get("majorVersion", required_java))

        launch_java = self.find_best_java(required_java)
        actual_major = self.get_java_major(launch_java)

        natives_path = self.extract_natives(vdata)
        classpath = self.build_classpath(vdata)

        sep = ";" if platform.system() == "Windows" else ":"
        full_cp = classpath + sep + jar_path

        player_uuid = self.generate_offline_uuid(username)
        player_uuid_no_dash = player_uuid.replace("-", "")

        variables = {
            "${auth_player_name}": username,
            "${version_name}": version_id,
            "${game_directory}": self.game_dir,
            "${assets_root}": self.assets_dir,
            "${assets_index_name}": vdata.get("assetIndex", {}).get("id", version_id),
            "${auth_uuid}": player_uuid_no_dash,
            "${auth_access_token}": player_uuid_no_dash,
            "${user_type}": "msa",
            "${version_type}": vdata.get("type", "release"),
            "${resolution_width}": str(width),
            "${resolution_height}": str(height),
            "${natives_directory}": natives_path,
            "${launcher_name}": "minecraft-launcher",
            "${launcher_version}": "2.1.17627",
            "${classpath}": full_cp,
            "${classpath_separator}": sep,
            "${library_directory}": self.libraries_dir,
            "${path_separator}": sep,
        }

        jvm_args = []
        game_args = []

        if "arguments" in vdata:
            for arg in vdata["arguments"].get("jvm", []):
                if isinstance(arg, str): jvm_args.append(arg)
                elif isinstance(arg, dict) and self.check_rules(arg.get("rules")):
                    val = arg.get("value", [])
                    if isinstance(val, str): jvm_args.append(val)
                    elif isinstance(val, list): jvm_args.extend(val)

            for arg in vdata["arguments"].get("game", []):
                if isinstance(arg, str): game_args.append(arg)
        else:
            jvm_args = [f"-Djava.library.path={natives_path}", "-cp", full_cp]
            mc_args = vdata.get("minecraftArguments", "")
            game_args = mc_args.split(" ") if mc_args else []

        def replace_vars(args):
            res = []
            for arg in args:
                for k, v in variables.items(): arg = arg.replace(k, str(v))
                res.append(arg)
            return res

        jvm_args = replace_vars(jvm_args)
        game_args = replace_vars(game_args)

        if not any("-cp" in a or "-classpath" in a or full_cp in a for a in jvm_args):
            jvm_args.extend(["-cp", full_cp])

        cmd = [launch_java, f"-Xmx{ram_mb}M", f"-Xms{min(int(ram_mb), 512)}M"]
        cmd.extend([
            "-Dminecraft.launcher.brand=minecraft-launcher",
            "-Dminecraft.launcher.version=2.1.17627",
        ])

        if actual_major >= 21: cmd.append("--enable-native-access=ALL-UNNAMED")
        if actual_major >= 22:
            cmd.extend([
                "--add-opens=java.base/sun.misc=ALL-UNNAMED",
                "--add-opens=java.base/java.lang=ALL-UNNAMED",
                "--add-opens=java.base/java.net=ALL-UNNAMED",
            ])

        if extra_jvm_args:
            for arg in extra_jvm_args.split():
                if arg.strip(): cmd.append(arg.strip())

        if self.settings.get("performance_args", True):
            cmd.extend([
                "-XX:+UnlockExperimentalVMOptions", "-XX:+UseG1GC",
                "-XX:G1NewSizePercent=20", "-XX:G1ReservePercent=20",
                "-XX:MaxGCPauseMillis=50", "-XX:G1HeapRegionSize=32M",
            ])

        cmd.extend(jvm_args)
        cmd.append(vdata.get("mainClass", "net.minecraft.client.main.Main"))
        cmd.extend(game_args)

        blocked_args = {"--demo", "--quickPlayPath", "--quickPlaySingleplayer", "--quickPlayMultiplayer"}
        cleaned = []
        skip = False
        for i, a in enumerate(cmd):
            if skip: skip = False; continue
            if a in blocked_args:
                if i + 1 < len(cmd) and not cmd[i + 1].startswith("-"): skip = True
                continue
            cleaned.append(a)
        cmd = cleaned

        if fullscreen and "--fullscreen" not in cmd: cmd.append("--fullscreen")
        if server_ip.strip():
            cmd.extend(["--server", server_ip.strip()])
            if server_port.strip() and server_port.strip() != "25565":
                cmd.extend(["--port", server_port.strip()])

        self.signals.log.emit(f"🔑 Offline UUID: {player_uuid}")
        self.signals.log.emit("▶ Oyun başlatılıyor...\n")

        try:
            kwargs = {"cwd": self.game_dir, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
            self.game_process = popen_silent(cmd, **kwargs)
            self.signals.game_started.emit()
            self.signals.status.emit("🎮 Oyun çalışıyor!")

            def read_output():
                proc = self.game_process
                for line in iter(proc.stdout.readline, b''):
                    try:
                        t = line.decode('utf-8', errors='replace').rstrip()
                        if t: self.signals.log.emit(f"[MC] {t}")
                    except: pass
                for line in iter(proc.stderr.readline, b''):
                    try:
                        t = line.decode('utf-8', errors='replace').rstrip()
                        if t: self.signals.log.emit(f"[MC-ERR] {t}")
                    except: pass
                ret = proc.wait()
                self.game_process = None
                self.signals.log.emit(f"\n🛑 Oyun kapandı (Kod: {ret})\n")
                self.signals.game_stopped.emit(ret)

            threading.Thread(target=read_output, daemon=True).start()
            return True
        except Exception as e:
            self.signals.log.emit(f"[HATA] {e}")
            self.game_process = None
            self.signals.game_stopped.emit(-1)
            return False

    # ===================== AYARLAR =====================
    def load_settings(self):
        try:
            p = os.path.join(self.mc_dir, "launcher_settings.json")
            if os.path.isfile(p):
                with open(p, 'r', encoding='utf-8') as f: return json.loads(f.read())
            bp = os.path.join(self.base_dir, "mc", "launcher_settings.json")
            if os.path.isfile(bp):
                with open(bp, 'r', encoding='utf-8') as f: return json.loads(f.read())
        except: pass
        return {
            "username": "Steve", "ram": "2048", "version": "",
            "java_path": "", "width": "854", "height": "480",
            "fullscreen": False, "extra_jvm": "", "server_ip": "",
            "server_port": "25565", "show_snapshots": False,
            "show_old": False, "performance_args": True,
            "close_on_launch": False, "theme": "plains",
            "particles": True, "char_3d": True, "breath": True
        }

    def save_settings(self):
        try:
            p = os.path.join(self.mc_dir, "launcher_settings.json")
            with open(p, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, indent=2, ensure_ascii=False)
        except: pass

    # ===================== MODERN ARAYÜZ KURULUMU =====================
    def setup_ui(self):
        self.setWindowTitle(f"🦆 {self.APP_NAME} v{self.VERSION} - Legacy Edition")
        self.resize(1020, 680)
        self.setMinimumSize(920, 620)

        # Şık Logo Yükleme
        logo_path = get_ui_asset(os.path.join("assets", "ordex_logo.png"))
        icon_path = get_ui_asset(os.path.join("assets", "ordex.ico"))
        if os.path.isfile(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # Canlı ve Animasyonlu Arkaplan Bileşeni
        bg_img = get_ui_asset(os.path.join("assets", "bg.jpg"))
        self.live_bg = LiveBackgroundWidget(bg_img, self)
        self.live_bg.set_theme(self.settings.get("theme", "plains"))
        self.live_bg.particles_enabled = self.settings.get("particles", True)
        self.setCentralWidget(self.live_bg)

        main_layout = QVBoxLayout(self.live_bg)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. ÜST NAVİGASYON VE LOGO ÇUBUĞU
        header_bar = QFrame()
        header_bar.setFixedHeight(58)
        header_bar.setStyleSheet("""
            QFrame {
                background-color: rgba(11, 15, 25, 0.94);
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            }
        """)
        h_layout = QHBoxLayout(header_bar)
        h_layout.setContentsMargins(18, 0, 18, 0)
        h_layout.setSpacing(12)

        # Şık Logo ve Marka
        brand_box = QHBoxLayout()
        brand_box.setSpacing(10)

        logo_lbl = QLabel()
        if os.path.isfile(logo_path):
            pix = QPixmap(logo_path).scaled(38, 38, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            # Yuvarlatılmış şık logo ikonu
            rounded = QPixmap(pix.size())
            rounded.fill(QColor(0, 0, 0, 0))
            painter = QPainter(rounded)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            path = QPainterPath()
            path.addRoundedRect(0, 0, pix.width(), pix.height(), 8, 8)
            painter.setClipPath(path)
            painter.drawPixmap(0, 0, pix)
            painter.end()
            logo_lbl.setPixmap(rounded)
        else:
            logo_lbl.setText("🦆")
            logo_lbl.setStyleSheet("font-size: 22px;")
        brand_box.addWidget(logo_lbl)

        title_lbl = QLabel("ördex")
        title_lbl.setStyleSheet("font-size: 19px; font-weight: bold; color: #ffffff; letter-spacing: 0.6px;")
        brand_box.addWidget(title_lbl)

        badge_lbl = QLabel("LEGACY")
        badge_lbl.setStyleSheet("""
            background-color: #f59e0b;
            color: #0f172a;
            font-size: 9px;
            font-weight: bold;
            padding: 2px 6px;
            border-radius: 4px;
        """)
        brand_box.addWidget(badge_lbl)

        brand_box.addWidget(QLabel(f"v{self.VERSION}", styleSheet="color: #8e9eb5; font-size: 11px;"))
        h_layout.addLayout(brand_box)
        h_layout.addStretch()

        # Navigasyon Sekmeleri (Pills)
        self.nav_buttons = []
        tabs_container = QFrame()
        tabs_container.setStyleSheet("background: transparent; border: none;")
        t_layout = QHBoxLayout(tabs_container)
        t_layout.setContentsMargins(0, 0, 0, 0)
        t_layout.setSpacing(6)

        nav_items = [
            ("🏠 Oyun", 0),
            ("⬇ Sürümler", 1),
            ("⚙ Ayarlar", 2),
            ("📋 Konsol", 3),
            ("ℹ Hakkında", 4)
        ]

        for text, idx in nav_items:
            btn = QPushButton(text)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(34)
            btn.clicked.connect(lambda checked, i=idx: self.switch_view(i))
            self.nav_buttons.append(btn)
            t_layout.addWidget(btn)

        h_layout.addWidget(tabs_container)
        h_layout.addStretch()

        # 🎨 ÖZELLEŞTİR BUTONU
        btn_cust = QPushButton("🎨  Özelleştir")
        btn_cust.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cust.setFixedHeight(32)
        btn_cust.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(0, 180, 216, 0.25), stop:1 rgba(245, 158, 11, 0.25));
                color: #ffffff;
                font-size: 11px;
                font-weight: bold;
                padding: 4px 12px;
                border-radius: 6px;
                border: 1px solid rgba(0, 180, 216, 0.4);
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(0, 180, 216, 0.45), stop:1 rgba(245, 158, 11, 0.45));
                border: 1px solid #00b4d8;
            }
        """)
        btn_cust.clicked.connect(self.open_customize_dialog)
        h_layout.addWidget(btn_cust)

        folder_btn = QPushButton("📂 .minecraft")
        folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        folder_btn.setFixedHeight(32)
        folder_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                color: #e2e8f0;
                font-size: 11px;
                font-weight: 500;
                padding: 4px 12px;
                border-radius: 6px;
                border: 1px solid rgba(255, 255, 255, 0.1);
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.15);
                color: #ffffff;
            }
        """)
        folder_btn.clicked.connect(lambda: self.open_folder(self.mc_dir))
        h_layout.addWidget(folder_btn)

        main_layout.addWidget(header_bar)

        # 2. MERKEZİ SAYFALAR
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        main_layout.addWidget(self.stack, 1)

        self.setup_home_page()
        self.setup_versions_page()
        self.setup_settings_page()
        self.setup_console_page()
        self.setup_about_page()

        self.settings_modal = CustomizeDialog(self)  # Retain reference for test harness

        # 3. ALT DURUM ÇUBUĞU
        footer = QFrame()
        footer.setFixedHeight(30)
        footer.setStyleSheet("""
            QFrame {
                background-color: rgba(9, 13, 20, 0.95);
                border-top: 1px solid rgba(255, 255, 255, 0.06);
            }
        """)
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(16, 0, 16, 0)
        f_layout.setSpacing(12)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setFixedWidth(240)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #1e2638;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #f59e0b, stop:1 #00b4d8);
                border-radius: 4px;
            }
        """)
        f_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("Hazır")
        self.status_label.setStyleSheet("color: #10b981; font-size: 11px; font-weight: bold;")
        f_layout.addWidget(self.status_label)

        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("color: #8e9eb5; font-size: 11px;")
        f_layout.addWidget(self.progress_label)

        f_layout.addStretch()

        brand_foot = QLabel("🦆 ördex Launcher v2.2 | TLegacy Edition")
        brand_foot.setStyleSheet("color: #64748b; font-size: 11px;")
        f_layout.addWidget(brand_foot)

        main_layout.addWidget(footer)

        self.switch_view(0)
        self.refresh_local()

        # Başlangıç logları
        self.log(f"🦆 {self.APP_NAME} v{self.VERSION} (Canlı Arka Plan & 3D Karakter) başlatıldı!")
        self.log(f"📁 Minecraft Dizini: {self.mc_dir}")
        self.log(f"☕ Java Yolu: {self.java_path}")
        self.log(f"☕ Java Sürümü: {self.get_java_version()}")
        local_v = self.get_local_versions()
        if local_v: self.log(f"📦 Yüklü Sürümler: {', '.join(local_v)}")
        else: self.log("📦 Henüz yerel sürüm yüklü değil. 'Sürümler' sekmesinden istediğiniz sürümü kurabilirsiniz.")
        self.log("")

        # Arka planda sessiz sürüm taraması ve oyuncu avatarı yükleme
        QTimer.singleShot(600, self.fetch_player_assets)
        QTimer.singleShot(900, self.refresh_online)

    def switch_view(self, index):
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            if i == index:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: #00b4d8;
                        color: #ffffff;
                        font-weight: bold;
                        border-radius: 6px;
                        padding: 0 14px;
                        font-size: 12px;
                        border: none;
                    }
                """)
            else:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        color: #cbd5e1;
                        font-weight: 500;
                        border-radius: 6px;
                        padding: 0 14px;
                        font-size: 12px;
                        border: none;
                    }
                    QPushButton:hover {
                        background-color: rgba(255, 255, 255, 0.1);
                        color: #ffffff;
                    }
                """)

    # ===== SAYFA 1: OYUN / ANA SAYFA (SOLDAN FIRLATMA KARTI + SAĞDA 3D KARAKTER) =====
    def setup_home_page(self):
        page = QWidget()
        page.setMouseTracking(True)
        layout = QHBoxLayout(page)
        layout.setContentsMargins(60, 20, 60, 20)
        layout.setSpacing(40)

        # 1. SOL TARAF: ŞIK BUZLU CAM FIRLATMA KARTI
        card_container = QVBoxLayout()
        card_container.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setFixedWidth(460)
        card.setStyleSheet("""
            QFrame#LaunchCard {
                background-color: rgba(18, 24, 38, 0.92);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 14px;
            }
        """)
        card.setObjectName("LaunchCard")

        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(26, 22, 26, 22)
        c_layout.setSpacing(14)

        # Başlık ve Rozet
        card_header = QHBoxLayout()
        ch_title = QLabel("MINECRAFT OYUN BAŞLATICI")
        ch_title.setStyleSheet("color: #ffffff; font-size: 13px; font-weight: bold; letter-spacing: 0.5px;")
        card_header.addWidget(ch_title)
        card_header.addStretch()

        self.home_uuid_chip = QLabel("Offline")
        self.home_uuid_chip.setStyleSheet("""
            background-color: rgba(245, 158, 11, 0.15);
            color: #f59e0b;
            font-size: 10px;
            font-weight: bold;
            padding: 2px 8px;
            border-radius: 4px;
        """)
        card_header.addWidget(self.home_uuid_chip)
        c_layout.addLayout(card_header)

        # KULLANICI ADI GİRİŞİ (DİNAMİK PP / AVATAR İLE)
        c_layout.addWidget(QLabel("OYUNCU ADI (HESAP):", styleSheet="color: #94a3b8; font-size: 10px; font-weight: bold;"))

        acc_row = QFrame()
        acc_row.setStyleSheet("""
            QFrame {
                background-color: rgba(10, 14, 22, 0.9);
                border: 1px solid #2d3b55;
                border-radius: 8px;
            }
            QFrame:hover {
                border: 1px solid #00b4d8;
            }
        """)
        acc_layout = QHBoxLayout(acc_row)
        acc_layout.setContentsMargins(8, 6, 10, 6)
        acc_layout.setSpacing(10)

        # Dinamik PP Avatarı
        self.avatar_lbl = QLabel()
        self.avatar_label = self.avatar_lbl  # Alias for contract compatibility
        steve_path = get_ui_asset(os.path.join("assets", "steve.png"))
        if os.path.isfile(steve_path):
            self.avatar_lbl.setPixmap(QPixmap(steve_path).scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))
        else:
            self.avatar_lbl.setText("👤")
        acc_layout.addWidget(self.avatar_lbl)

        self.username_input = QLineEdit()
        self.username_input.setText(self.settings.get("username", "Steve"))
        self.username_input.setPlaceholderText("Kullanıcı adını yaz...")
        self.username_input.setStyleSheet("""
            QLineEdit {
                background: transparent;
                border: none;
                color: #ffffff;
                font-size: 13px;
                font-weight: bold;
            }
        """)
        self.username_input.textChanged.connect(self.on_username_text_changed)
        acc_layout.addWidget(self.username_input, 1)

        c_layout.addWidget(acc_row)

        # SÜRÜM SEÇİM ALANI
        c_layout.addWidget(QLabel("MINECRAFT SÜRÜMÜ:", styleSheet="color: #94a3b8; font-size: 10px; font-weight: bold;"))

        ver_row = QFrame()
        ver_row.setStyleSheet("""
            QFrame {
                background-color: rgba(10, 14, 22, 0.9);
                border: 1px solid #2d3b55;
                border-radius: 8px;
            }
            QFrame:hover {
                border: 1px solid #00b4d8;
            }
        """)
        ver_layout = QHBoxLayout(ver_row)
        ver_layout.setContentsMargins(10, 6, 8, 6)
        ver_layout.setSpacing(8)

        grass_path = get_ui_asset(os.path.join("assets", "grass.png"))
        grass_lbl = QLabel()
        if os.path.isfile(grass_path):
            grass_lbl.setPixmap(QPixmap(grass_path).scaled(24, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))
        else:
            grass_lbl.setText("📦")
        ver_layout.addWidget(grass_lbl)

        self.version_combo = QComboBox()
        self.version_combo.setStyleSheet("""
            QComboBox {
                background: transparent;
                border: none;
                color: #ffffff;
                font-size: 13px;
                font-weight: bold;
                padding-right: 18px;
            }
            QComboBox::drop-down { border: none; width: 20px; }
            QComboBox QAbstractItemView {
                background-color: #161e2e;
                color: #ffffff;
                selection-background-color: #00b4d8;
                border: 1px solid #2d3b55;
                border-radius: 6px;
                padding: 4px;
            }
        """)
        ver_layout.addWidget(self.version_combo, 1)

        btn_ref_v = QPushButton("🔄")
        btn_ref_v.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ref_v.setFixedSize(28, 28)
        btn_ref_v.setStyleSheet("background-color: #1e2638; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px;")
        btn_ref_v.clicked.connect(self.refresh_local)
        ver_layout.addWidget(btn_ref_v)

        btn_fold_v = QPushButton("📂")
        btn_fold_v.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_fold_v.setFixedSize(28, 28)
        btn_fold_v.setStyleSheet("background-color: #1e2638; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px;")
        btn_fold_v.clicked.connect(lambda: self.open_folder(self.versions_dir))
        ver_layout.addWidget(btn_fold_v)

        c_layout.addWidget(ver_row)

        # Hızlı Seçenekler
        toggles_row = QHBoxLayout()
        self.fullscreen_cb = QCheckBox("Tam Ekran")
        self.fullscreen_cb.setChecked(self.settings.get("fullscreen", False))
        self.fullscreen_cb.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        toggles_row.addWidget(self.fullscreen_cb)

        self.perf_cb = QCheckBox("G1GC Optimizasyon")
        self.perf_cb.setChecked(self.settings.get("performance_args", True))
        self.perf_cb.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        toggles_row.addWidget(self.perf_cb)

        toggles_row.addStretch()

        self.ram_chip = QLabel(f"RAM: {self.settings.get('ram', '2048')} MB")
        self.ram_chip.setStyleSheet("""
            background-color: rgba(255, 255, 255, 0.08);
            color: #38bdf8;
            font-size: 11px;
            font-weight: bold;
            padding: 3px 8px;
            border-radius: 4px;
        """)
        toggles_row.addWidget(self.ram_chip)
        c_layout.addLayout(toggles_row)

        # BÜYÜK "OYUNA GİR" BUTONU
        self.launch_btn = QPushButton("▶   OYUNA GİR")
        self.launch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_btn.setFixedHeight(50)
        self.launch_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f59e0b, stop:1 #d97706);
                color: #ffffff;
                font-size: 15px;
                font-weight: bold;
                border-radius: 8px;
                letter-spacing: 0.8px;
                border: 1px solid #f59e0b;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fbbf24, stop:1 #f59e0b);
                border: 1px solid #fbbf24;
            }
            QPushButton:pressed { background: #b45309; }
            QPushButton:disabled { background: #475569; color: #94a3b8; border: 1px solid #475569; }
        """)
        self.launch_btn.clicked.connect(self.on_launch)
        c_layout.addWidget(self.launch_btn)

        # Hızlı Araç Butonları
        utils_row = QHBoxLayout()
        utils_row.setSpacing(8)

        def make_util_btn(text, action):
            b = QPushButton(text)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(32)
            b.setStyleSheet("""
                QPushButton {
                    background-color: rgba(30, 41, 59, 0.85);
                    color: #cbd5e1;
                    font-size: 11px;
                    font-weight: 500;
                    border-radius: 6px;
                    border: 1px solid rgba(255, 255, 255, 0.08);
                }
                QPushButton:hover {
                    background-color: rgba(51, 65, 85, 0.95);
                    color: #ffffff;
                }
            """)
            b.clicked.connect(action)
            return b

        utils_row.addWidget(make_util_btn("⚙ Ayarlar", lambda: self.switch_view(2)))
        utils_row.addWidget(make_util_btn("⬇ Sürüm İndir", lambda: self.switch_view(1)))
        utils_row.addWidget(make_util_btn("📋 Konsol", lambda: self.switch_view(3)))

        self.kill_btn = make_util_btn("⏹ Durdur", self.kill_game)
        self.kill_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(239, 68, 68, 0.2);
                color: #f87171;
                font-size: 11px;
                font-weight: bold;
                border-radius: 6px;
                border: 1px solid rgba(239, 68, 68, 0.4);
            }
            QPushButton:hover { background-color: rgba(239, 68, 68, 0.4); color: #ffffff; }
        """)
        utils_row.addWidget(self.kill_btn)
        c_layout.addLayout(utils_row)

        card_container.addWidget(card)
        layout.addLayout(card_container, 1)

        # 2. SAĞ TARAF: FAREYİ TAKİP EDEN 3D MINECRAFT KARAKTERİ
        char_box = QVBoxLayout()
        char_box.setAlignment(Qt.AlignmentFlag.AlignCenter)

        skin_init = get_ui_asset(os.path.join("assets", "steve_skin.png"))
        self.char_3d = Character3DWidget(skin_init, self)
        self.char_3d.setFixedSize(360, 460)
        self.char_3d.breathing = self.settings.get("breath", True)
        self.char_3d.setVisible(self.settings.get("char_3d", True))

        char_box.addWidget(self.char_3d)
        layout.addLayout(char_box, 1)

        self.stack.addWidget(page)
        self.on_username_text_changed(self.username_input.text())

    def on_username_text_changed(self, text):
        name = text.strip() or "Steve"
        u = self.generate_offline_uuid(name)
        if hasattr(self, 'home_uuid_chip'):
            self.home_uuid_chip.setText(f"UUID: {u[:8]}...")
        # Debounce ile avatar ve skin çekme isteği başlat
        self.avatar_debounce_timer.start(500)

    # ===== SAYFA 2: SÜRÜMLER VE İNDİRME =====
    def setup_versions_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(14)

        panel = QFrame()
        panel.setStyleSheet("""
            QFrame {
                background-color: rgba(18, 24, 38, 0.92);
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 12px;
            }
        """)
        p_layout = QVBoxLayout(panel)
        p_layout.setContentsMargins(20, 16, 20, 16)
        p_layout.setSpacing(12)

        top_box = QHBoxLayout()
        top_box.addWidget(QLabel("Hızlı Sürüm İndir:", styleSheet="color: #ffffff; font-weight: bold; font-size: 12px;"))

        self.quick_input = QLineEdit("1.21.1")
        self.quick_input.setFixedWidth(130)
        self.quick_input.setStyleSheet("background-color: #0c101a; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 4px 8px; font-weight: bold;")
        top_box.addWidget(self.quick_input)

        btn_q_dl = QPushButton("⬇  İndir")
        btn_q_dl.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_q_dl.setStyleSheet("background-color: #f59e0b; color: #0f172a; font-weight: bold; border-radius: 6px; padding: 5px 14px;")
        btn_q_dl.clicked.connect(self.on_quick_download)
        top_box.addWidget(btn_q_dl)

        top_box.addSpacing(16)
        top_box.addWidget(QLabel("Popüler:", styleSheet="color: #94a3b8; font-size: 11px;"))

        for pv in ["1.21.1", "1.20.4", "1.20.1", "1.19.4", "1.16.5", "1.12.2", "1.8.9"]:
            b = QPushButton(pv)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("background-color: #1e2638; color: #cbd5e1; border: 1px solid #2d3b55; border-radius: 4px; padding: 3px 8px; font-size: 11px;")
            b.clicked.connect(lambda ch, v=pv: self.quick_input.setText(v))
            top_box.addWidget(b)

        top_box.addStretch()
        p_layout.addLayout(top_box)

        filter_bar = QHBoxLayout()
        filter_bar.addWidget(QLabel("Mojang Resmi Sürüm Kataloğu:", styleSheet="color: #38bdf8; font-weight: bold; font-size: 12px;"))
        filter_bar.addStretch()

        self.cb_snapshots = QCheckBox("Snapshot Sürümleri")
        self.cb_snapshots.setChecked(self.settings.get("show_snapshots", False))
        self.cb_snapshots.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        self.cb_snapshots.stateChanged.connect(self.refresh_online)
        filter_bar.addWidget(self.cb_snapshots)

        self.cb_old = QCheckBox("Eski Alpha/Beta")
        self.cb_old.setChecked(self.settings.get("show_old", False))
        self.cb_old.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        self.cb_old.stateChanged.connect(self.refresh_online)
        filter_bar.addWidget(self.cb_old)

        btn_refresh_catalog = QPushButton("🔄  Kataloğu Yenile")
        btn_refresh_catalog.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_refresh_catalog.setStyleSheet("background-color: #1e2638; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 4px 10px; font-size: 11px;")
        btn_refresh_catalog.clicked.connect(self.refresh_online)
        filter_bar.addWidget(btn_refresh_catalog)
        p_layout.addLayout(filter_bar)

        self.version_table = QTableWidget()
        self.version_table.setColumnCount(4)
        self.version_table.setHorizontalHeaderLabels(["Sürüm ID", "Sürüm Türü", "Çıkış Tarihi", "Durum"])
        self.version_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.version_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.version_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.version_table.setStyleSheet("""
            QTableWidget {
                background-color: rgba(12, 16, 26, 0.85);
                color: #f1f5f9;
                border: 1px solid #2d3b55;
                border-radius: 6px;
                gridline-color: rgba(255, 255, 255, 0.05);
            }
            QHeaderView::section {
                background-color: #1a2234;
                color: #38bdf8;
                font-weight: bold;
                padding: 6px;
                border: none;
                border-bottom: 1px solid #2d3b55;
            }
            QTableWidget::item:selected { background-color: #00b4d8; color: #ffffff; }
        """)
        self.version_table.cellDoubleClicked.connect(self.on_table_double_clicked)
        p_layout.addWidget(self.version_table, 1)

        bot_bar = QHBoxLayout()
        btn_table_dl = QPushButton("⬇  Seçili Sürümü İndir")
        btn_table_dl.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_table_dl.setStyleSheet("background-color: #00b4d8; color: #ffffff; font-weight: bold; border-radius: 6px; padding: 7px 16px;")
        btn_table_dl.clicked.connect(self.on_table_download_selected)
        bot_bar.addWidget(btn_table_dl)

        btn_table_del = QPushButton("🗑  Sürümü Sil")
        btn_table_del.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_table_del.setStyleSheet("background-color: rgba(239, 68, 68, 0.2); color: #f87171; font-weight: bold; border-radius: 6px; padding: 7px 16px; border: 1px solid rgba(239, 68, 68, 0.4);")
        btn_table_del.clicked.connect(self.on_delete_selected_version)
        bot_bar.addWidget(btn_table_del)

        bot_bar.addStretch()

        btn_open_v_folder = QPushButton("📂  Sürümler Klasörü")
        btn_open_v_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open_v_folder.setStyleSheet("background-color: #1e2638; color: #ffffff; border-radius: 6px; padding: 7px 14px; border: 1px solid #2d3b55;")
        btn_open_v_folder.clicked.connect(lambda: self.open_folder(self.versions_dir))
        bot_bar.addWidget(btn_open_v_folder)

        p_layout.addLayout(bot_bar)
        layout.addWidget(panel)
        self.stack.addWidget(page)

    # ===== SAYFA 3: AYARLAR =====
    def setup_settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 20, 30, 20)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        s_content = QWidget()
        s_layout = QVBoxLayout(s_content)
        s_layout.setSpacing(14)

        def make_section(title, icon="⚙"):
            card = QFrame()
            card.setStyleSheet("""
                QFrame {
                    background-color: rgba(18, 24, 38, 0.92);
                    border: 1px solid rgba(255, 255, 255, 0.1);
                    border-radius: 10px;
                }
            """)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(18, 14, 18, 14)
            cl.setSpacing(10)
            h = QLabel(f"{icon}  {title}")
            h.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 12px;")
            cl.addWidget(h)
            return card, cl

        # 1. Java
        c_java, cl_java = make_section("Java Çalışma Ortamı", "☕")
        j_row1 = QHBoxLayout()
        j_row1.addWidget(QLabel("Java Yolu:", styleSheet="color: #cbd5e1; width: 100px;"))
        self.java_input = QLineEdit(self.java_path)
        self.java_input.setStyleSheet("background-color: #0c101a; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 5px;")
        j_row1.addWidget(self.java_input, 1)

        btn_browse_j = QPushButton("📂 Gözat")
        btn_browse_j.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_browse_j.setStyleSheet("background-color: #1e2638; color: #ffffff; border-radius: 6px; padding: 5px 12px; border: 1px solid #2d3b55;")
        btn_browse_j.clicked.connect(self.browse_java)
        j_row1.addWidget(btn_browse_j)
        cl_java.addLayout(j_row1)

        j_row2 = QHBoxLayout()
        self.java_ver_badge = QLabel(f"Algılanan: {self.get_java_version()}")
        self.java_ver_badge.setStyleSheet("color: #10b981; font-weight: bold; font-size: 11px;")
        j_row2.addWidget(self.java_ver_badge)
        j_row2.addStretch()

        btn_test_j = QPushButton("🔍 Java Test Et")
        btn_test_j.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_test_j.setStyleSheet("background-color: #1e2638; color: #ffffff; border-radius: 6px; padding: 4px 10px; border: 1px solid #2d3b55;")
        btn_test_j.clicked.connect(self.test_java)
        j_row2.addWidget(btn_test_j)
        cl_java.addLayout(j_row2)

        j_row3 = QHBoxLayout()
        j_row3.addWidget(QLabel("Ekstra JVM Args:", styleSheet="color: #cbd5e1;"))
        self.jvm_input = QLineEdit(self.settings.get("extra_jvm", ""))
        self.jvm_input.setStyleSheet("background-color: #0c101a; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 5px;")
        j_row3.addWidget(self.jvm_input, 1)
        cl_java.addLayout(j_row3)
        s_layout.addWidget(c_java)

        # 2. RAM
        c_ram, cl_ram = make_section("Bellek Tahsisi (RAM)", "💾")
        r_box = QHBoxLayout()
        self.ram_slider = QSlider(Qt.Orientation.Horizontal)
        self.ram_slider.setRange(512, 16384)
        self.ram_slider.setSingleStep(256)
        self.ram_slider.setValue(int(self.settings.get("ram", "2048")))
        self.ram_slider.setStyleSheet("""
            QSlider::groove:horizontal { height: 6px; background: #1e2638; border-radius: 3px; }
            QSlider::sub-page:horizontal { background: #f59e0b; border-radius: 3px; }
            QSlider::handle:horizontal { background: #ffffff; width: 16px; margin-top: -5px; margin-bottom: -5px; border-radius: 8px; }
        """)
        r_box.addWidget(self.ram_slider, 1)

        self.ram_display = QLabel(f"{self.settings.get('ram', '2048')} MB")
        self.ram_display.setStyleSheet("color: #f59e0b; font-weight: bold; font-size: 13px; width: 80px;")
        self.ram_slider.valueChanged.connect(self.on_ram_slider_changed)
        r_box.addWidget(self.ram_display)
        cl_ram.addLayout(r_box)
        s_layout.addWidget(c_ram)

        # 3. Çözünürlük
        c_res, cl_res = make_section("Pencere Çözünürlüğü", "📐")
        res_row = QHBoxLayout()
        res_row.addWidget(QLabel("Genişlik:", styleSheet="color: #cbd5e1;"))
        self.res_w = QLineEdit(str(self.settings.get("width", "854")))
        self.res_w.setFixedWidth(80)
        self.res_w.setStyleSheet("background-color: #0c101a; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 4px;")
        res_row.addWidget(self.res_w)

        res_row.addWidget(QLabel("Yükseklik:", styleSheet="color: #cbd5e1;"))
        self.res_h = QLineEdit(str(self.settings.get("height", "480")))
        self.res_h.setFixedWidth(80)
        self.res_h.setStyleSheet("background-color: #0c101a; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 4px;")
        res_row.addWidget(self.res_h)

        res_row.addSpacing(12)
        res_row.addWidget(QLabel("Hazır:", styleSheet="color: #94a3b8; font-size: 11px;"))
        for rw, rh in [(854, 480), (1280, 720), (1920, 1080)]:
            rb = QPushButton(f"{rw}x{rh}")
            rb.setCursor(Qt.CursorShape.PointingHandCursor)
            rb.setStyleSheet("background-color: #1e2638; color: #cbd5e1; border-radius: 4px; padding: 3px 6px; font-size: 11px; border: 1px solid #2d3b55;")
            rb.clicked.connect(lambda ch, w=rw, h=rh: (self.res_w.setText(str(w)), self.res_h.setText(str(h))))
            res_row.addWidget(rb)

        res_row.addStretch()
        cl_res.addLayout(res_row)
        s_layout.addWidget(c_res)

        # 4. Sunucu ve Kapatma
        c_srv, cl_srv = make_section("Sunucu & Başlatıcı Davranışı", "🌐")
        srv_r = QHBoxLayout()
        srv_r.addWidget(QLabel("Doğrudan Sunucu IP:", styleSheet="color: #cbd5e1;"))
        self.srv_ip_input = QLineEdit(self.settings.get("server_ip", ""))
        self.srv_ip_input.setStyleSheet("background-color: #0c101a; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 4px;")
        srv_r.addWidget(self.srv_ip_input, 1)

        srv_r.addWidget(QLabel("Port:", styleSheet="color: #cbd5e1;"))
        self.srv_port_input = QLineEdit(self.settings.get("server_port", "25565"))
        self.srv_port_input.setFixedWidth(70)
        self.srv_port_input.setStyleSheet("background-color: #0c101a; color: #ffffff; border: 1px solid #2d3b55; border-radius: 6px; padding: 4px;")
        srv_r.addWidget(self.srv_port_input)
        cl_srv.addLayout(srv_r)

        self.close_on_launch_cb = QCheckBox("Oyun açıldığında başlatıcıyı otomatik kapat")
        self.close_on_launch_cb.setChecked(self.settings.get("close_on_launch", False))
        self.close_on_launch_cb.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        cl_srv.addWidget(self.close_on_launch_cb)
        s_layout.addWidget(c_srv)

        # 5. Klasörler
        c_dirs, cl_dirs = make_section("Dizin Kısayolları", "📁")
        d_row = QHBoxLayout()
        for dn, dp in [("Modlar", self.mods_dir), ("Kaynak Paketleri", self.resourcepacks_dir),
                       ("Ekran Görüntüleri", self.screenshots_dir), ("Shaderlar", self.shaderpacks_dir)]:
            db = QPushButton(f"📂 {dn}")
            db.setCursor(Qt.CursorShape.PointingHandCursor)
            db.setStyleSheet("background-color: #1e2638; color: #ffffff; border-radius: 6px; padding: 6px 12px; border: 1px solid #2d3b55;")
            db.clicked.connect(lambda ch, p=dp: self.open_folder(p))
            d_row.addWidget(db)
        cl_dirs.addLayout(d_row)
        s_layout.addWidget(c_dirs)

        btn_save = QPushButton("💾  TÜM AYARLARI KAYDET")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.setFixedHeight(44)
        btn_save.setStyleSheet("background-color: #10b981; color: #ffffff; font-weight: bold; font-size: 13px; border-radius: 8px;")
        btn_save.clicked.connect(self.on_save_settings)
        s_layout.addWidget(btn_save)

        scroll.setWidget(s_content)
        layout.addWidget(scroll)
        self.stack.addWidget(page)

    def on_ram_slider_changed(self, value):
        self.ram_display.setText(f"{value} MB")
        if hasattr(self, 'ram_chip'):
            self.ram_chip.setText(f"RAM: {value} MB")

    # ===== SAYFA 4: KONSOL =====
    def setup_console_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(10)

        tb = QFrame()
        tb.setStyleSheet("background-color: rgba(18, 24, 38, 0.92); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 8px;")
        tb_layout = QHBoxLayout(tb)
        tb_layout.setContentsMargins(12, 8, 12, 8)
        tb_layout.setSpacing(10)

        btn_clear = QPushButton("🗑  Temizle")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.setStyleSheet("background-color: #1e2638; color: #cbd5e1; border-radius: 6px; padding: 4px 12px; border: 1px solid #2d3b55;")
        btn_clear.clicked.connect(self.clear_log)
        tb_layout.addWidget(btn_clear)

        btn_save_log = QPushButton("💾  Logu Kaydet")
        btn_save_log.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save_log.setStyleSheet("background-color: #1e2638; color: #cbd5e1; border-radius: 6px; padding: 4px 12px; border: 1px solid #2d3b55;")
        btn_save_log.clicked.connect(self.save_log)
        tb_layout.addWidget(btn_save_log)

        btn_open_logs = QPushButton("📂  Logs Klasörü")
        btn_open_logs.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open_logs.setStyleSheet("background-color: #1e2638; color: #cbd5e1; border-radius: 6px; padding: 4px 12px; border: 1px solid #2d3b55;")
        btn_open_logs.clicked.connect(lambda: self.open_folder(self.logs_dir))
        tb_layout.addWidget(btn_open_logs)

        tb_layout.addStretch()

        self.auto_scroll_cb = QCheckBox("Otomatik Kaydır")
        self.auto_scroll_cb.setChecked(True)
        self.auto_scroll_cb.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        tb_layout.addWidget(self.auto_scroll_cb)
        layout.addWidget(tb)

        self.console_text = QTextEdit()
        self.console_text.setReadOnly(True)
        self.console_text.setFont(QFont("Consolas", 10))
        self.console_text.setStyleSheet("background-color: rgba(9, 13, 20, 0.95); color: #e2e8f0; border: 1px solid #2d3b55; border-radius: 8px; padding: 10px;")
        layout.addWidget(self.console_text, 1)
        self.stack.addWidget(page)

    # ===== SAYFA 5: HAKKINDA =====
    def setup_about_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setFixedWidth(540)
        card.setStyleSheet("background-color: rgba(18, 24, 38, 0.94); border: 1px solid rgba(255, 255, 255, 0.12); border-radius: 14px;")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(32, 28, 32, 28)
        c_layout.setSpacing(14)

        logo_path = get_ui_asset(os.path.join("assets", "ordex_logo.png"))
        if os.path.isfile(logo_path):
            logo_l = QLabel()
            logo_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            logo_l.setPixmap(QPixmap(logo_path).scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            c_layout.addWidget(logo_l)

        t_lbl = QLabel(self.APP_NAME)
        t_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t_lbl.setStyleSheet("color: #ffffff; font-size: 22px; font-weight: bold;")
        c_layout.addWidget(t_lbl)

        sub_lbl = QLabel(f"v{self.VERSION} • TLegacy & TLauncher Özel Tasarım")
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setStyleSheet("color: #8e9eb5; font-size: 11px;")
        c_layout.addWidget(sub_lbl)

        features = [
            ("🦆", "Özel Tasarlanmış Ördex Maskotu & TLegacy/TLauncher Arayüzü"),
            ("✨", "Canlı Parçacıklı ve Animasyonlu Arka Plan Desteği"),
            ("🧍", "İsme Özel Skin & Fareyi Takip Eden Gerçek 3D Karakter"),
            ("🚫", "Sıfır CMD Penceresi (Tamamen sessiz arka plan çalıştırma)"),
            ("🏴‍☠️", "Çevrimdışı (Offline / Cracked) Demo Kısıtlamasız Mod"),
            ("☕", "Java 8, 17 ve 21 ile Otomatik Eşleştirme"),
            ("⬇", "Mojang Resmi Sunucularından Tek Tıkla Sürüm Kurulumu"),
        ]

        f_box = QFrame()
        f_box.setStyleSheet("background-color: rgba(10, 14, 22, 0.85); border: 1px solid #2d3b55; border-radius: 8px; padding: 10px;")
        fb_layout = QVBoxLayout(f_box)
        fb_layout.setSpacing(6)
        for icon, text in features:
            r = QHBoxLayout()
            r.addWidget(QLabel(icon, styleSheet="font-size: 13px;"))
            r.addWidget(QLabel(text, styleSheet="color: #cbd5e1; font-size: 11px;"), 1)
            fb_layout.addLayout(r)
        c_layout.addWidget(f_box)

        love_lbl = QLabel("seviliyosun 😘")
        love_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        love_lbl.setStyleSheet("color: #a855f7; font-size: 13px; font-weight: bold; margin-top: 6px;")
        c_layout.addWidget(love_lbl)

        layout.addWidget(card)
        self.stack.addWidget(page)

    # ===================== ÖZELLEŞTİRME PANELİ =====================
    def open_customize_dialog(self):
        diag = CustomizeDialog(self)
        self.settings_modal = diag
        idx = diag.theme_combo.findData(self.settings.get("theme", "plains"))
        if idx >= 0: diag.theme_combo.setCurrentIndex(idx)
        diag.cb_particles.setChecked(self.settings.get("particles", True))
        diag.cb_char3d.setChecked(self.settings.get("char_3d", True))
        diag.cb_breath.setChecked(self.settings.get("breath", True))

        if diag.exec() == QDialog.DialogCode.Accepted:
            chosen_theme = diag.theme_combo.currentData()
            part_enabled = diag.cb_particles.isChecked()
            char_enabled = diag.cb_char3d.isChecked()
            breath_enabled = diag.cb_breath.isChecked()

            self.settings["theme"] = chosen_theme
            self.settings["particles"] = part_enabled
            self.settings["char_3d"] = char_enabled
            self.settings["breath"] = breath_enabled
            self.save_settings()

            self.live_bg.set_theme(chosen_theme)
            self.live_bg.particles_enabled = part_enabled
            if hasattr(self, 'char_3d'):
                self.char_3d.setVisible(char_enabled)
                self.char_3d.breathing = breath_enabled

            self.log(f"🎨 Özelleştirmeler uygulandı: Tema={chosen_theme}, Parçacık={part_enabled}, 3D={char_enabled}")

    # ===================== LOG VE YARDIMCILAR =====================
    def log(self, text):
        color = "#e2e8f0"
        if "[HATA]" in text or "[MC-ERR]" in text: color = "#f87171"
        elif "✅" in text or "🎉" in text: color = "#34d399"
        elif "⚠" in text or "[!]" in text: color = "#fbbf24"
        elif "[MC]" in text: color = "#94a3b8"
        elif "📥" in text or "▶" in text or "🚀" in text: color = "#38bdf8"

        html = f'<span style="color: {color};">{text}</span>'
        self.console_text.append(html)
        if hasattr(self, 'auto_scroll_cb') and self.auto_scroll_cb.isChecked():
            self.console_text.moveCursor(QTextCursor.MoveOperation.End)

    def clear_log(self): self.console_text.clear()

    def save_log(self):
        try:
            ts = time.strftime("%Y%m%d_%H%M%S")
            p = os.path.join(self.logs_dir, f"ordex_{ts}.log")
            with open(p, 'w', encoding='utf-8') as f: f.write(self.console_text.toPlainText())
            self.log(f"✅ Log dosyası kaydedildi: {p}")
            QMessageBox.information(self, "Log Kaydedildi", f"Log kaydedildi:\n{p}")
        except Exception as e: self.log(f"[HATA] {e}")

    def update_status(self, text):
        self.status_label.setText(text)
        self.progress_label.setText(text)

    def update_progress(self, val): self.progress_bar.setValue(val)

    def refresh_local(self):
        v = self.get_local_versions()
        current = self.version_combo.currentText()
        self.version_combo.clear()
        if v:
            self.version_combo.addItems(v)
            s = self.settings.get("version", "")
            if s in v: self.version_combo.setCurrentText(s)
            elif current in v: self.version_combo.setCurrentText(current)
            else: self.version_combo.setCurrentText(v[0])
        else:
            self.version_combo.addItem("⬇ Yüklü sürüm yok (İndir)")

    def refresh_online(self):
        self.update_status("Katalog taranıyor...")
        def do():
            m = self.get_online_manifest()
            if not m:
                self.signals.status.emit("Manifest hatası!")
                return
            sn = self.cb_snapshots.isChecked() if hasattr(self, 'cb_snapshots') else False
            ol = self.cb_old.isChecked() if hasattr(self, 'cb_old') else False
            vl = self.get_version_list(m, sn, ol)
            self.signals.version_list_ready.emit(vl)
        threading.Thread(target=do, daemon=True).start()

    def on_version_list_ready(self, version_list):
        local_set = set(self.get_local_versions())
        self.version_table.setRowCount(len(version_list))

        for row, v in enumerate(version_list):
            vid = v.get("id", "")
            vtype = v.get("type", "").capitalize()
            date = v.get("releaseTime", "")[:10]
            is_local = vid in local_set
            status = "✅ Yüklü" if is_local else "⬇ İndirilebilir"

            item_id = QTableWidgetItem(vid)
            item_type = QTableWidgetItem(vtype)
            item_date = QTableWidgetItem(date)
            item_status = QTableWidgetItem(status)

            if is_local: item_status.setForeground(QColor("#34d399"))
            else: item_status.setForeground(QColor("#94a3b8"))

            self.version_table.setItem(row, 0, item_id)
            self.version_table.setItem(row, 1, item_type)
            self.version_table.setItem(row, 2, item_date)
            self.version_table.setItem(row, 3, item_status)

        self.update_status("Hazır")

    def on_table_double_clicked(self, row, col):
        vid_item = self.version_table.item(row, 0)
        status_item = self.version_table.item(row, 3)
        if not vid_item or not status_item: return
        vid = vid_item.text()
        if "Yüklü" in status_item.text():
            self.version_combo.setCurrentText(vid)
            self.switch_view(0)
        else:
            ret = QMessageBox.question(self, "Sürüm İndir", f"'{vid}' sürümü resmi Mojang sunucularından indirilsin mi?",
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ret == QMessageBox.StandardButton.Yes: self.start_download(vid)

    def on_table_download_selected(self):
        row = self.version_table.currentRow()
        if row >= 0:
            vid = self.version_table.item(row, 0).text()
            self.start_download(vid)
        else:
            QMessageBox.warning(self, "Seçim Yok", "Lütfen listeden bir sürüm seçin!")

    def on_quick_download(self):
        vid = self.quick_input.text().strip()
        if vid: self.start_download(vid)
        else: QMessageBox.warning(self, "Girdi Hatası", "Lütfen geçerli bir sürüm ID girin!")

    def start_download(self, vid):
        if self.downloading:
            QMessageBox.warning(self, "İndirme Var", "Şu anda başka bir indirme işlemi devam ediyor!")
            return
        self.downloading = True
        self.update_status(f"{vid} indiriliyor...")
        self.switch_view(3)
        threading.Thread(target=lambda: self.download_version_full(vid), daemon=True).start()

    def on_download_finished(self, success, vid):
        self.downloading = False
        if success:
            self.refresh_local()
            self.refresh_online()
            self.version_combo.setCurrentText(vid)
            self.switch_view(0)
            QMessageBox.information(self, "İndirme Başarılı", f"🎉 {vid} sürümü başarıyla kuruldu ve seçildi!")
        else:
            QMessageBox.critical(self, "Hata", f"'{vid}' sürümü indirilirken hata oluştu. Konsol loglarını inceleyin.")

    def on_delete_selected_version(self):
        row = self.version_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Seçim Yok", "Lütfen silinecek bir sürüm seçin!")
            return
        vid = self.version_table.item(row, 0).text()
        vdir = os.path.join(self.versions_dir, vid)
        if not os.path.isdir(vdir):
            QMessageBox.information(self, "Bilgi", "Bu sürüm zaten yerel olarak yüklü değil.")
            return

        ret = QMessageBox.question(self, "Sürüm Sil", f"'{vid}' sürümünü silmek istediğinize emin misiniz?",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret == QMessageBox.StandardButton.Yes:
            shutil.rmtree(vdir, ignore_errors=True)
            self.log(f"🗑 {vid} sürümü silindi.")
            self.refresh_local()
            self.refresh_online()

    def on_launch(self):
        vid = self.version_combo.currentText().strip()
        username = self.username_input.text().strip()
        ram = int(self.ram_slider.value())
        sip = self.srv_ip_input.text().strip()
        sport = self.srv_port_input.text().strip()

        if not vid or "Yüklü sürüm yok" in vid:
            QMessageBox.warning(self, "Sürüm Yok", "Henüz yüklü bir Minecraft sürümünüz bulunmuyor.\n'Sürümler' sekmesine yönlendiriliyorsunuz, oradan dilediğiniz sürümü indirebilirsiniz!")
            self.switch_view(1)
            return

        if not username or len(username) < 3 or len(username) > 16:
            QMessageBox.warning(self, "Geçersiz Kullanıcı Adı", "Kullanıcı adı 3 ile 16 karakter arasında olmalıdır!")
            return

        self.settings.update({
            "username": username,
            "ram": str(ram),
            "version": vid,
            "server_ip": sip,
            "server_port": sport,
            "fullscreen": self.fullscreen_cb.isChecked(),
            "performance_args": self.perf_cb.isChecked()
        })
        self.save_settings()

        self.launch_btn.setEnabled(False)
        self.launch_btn.setText("⏳   BAŞLATILIYOR...")
        self.switch_view(3)

        try:
            w = int(self.res_w.text().strip())
            h = int(self.res_h.text().strip())
        except: w, h = 854, 480

        ejvm = self.jvm_input.text().strip()

        def do():
            ok = self.launch_game(vid, username, ram, extra_jvm_args=ejvm,
                                  width=w, height=h,
                                  fullscreen=self.fullscreen_cb.isChecked(),
                                  server_ip=sip, server_port=sport)
            if not ok:
                self.signals.game_stopped.emit(-1)
            elif self.close_on_launch_cb.isChecked():
                time.sleep(3)
                QTimer.singleShot(0, self.close)

        threading.Thread(target=do, daemon=True).start()

    def on_game_started(self):
        self.launch_btn.setText("🎮   OYUNDA")
        self.launch_btn.setEnabled(False)

    def on_game_stopped(self, code):
        self.launch_btn.setText("▶   OYUNA GİR")
        self.launch_btn.setEnabled(True)
        self.update_status("Hazır")

    def kill_game(self):
        if self.game_process:
            self.game_process.kill()
            self.log("⏹ Oyun süreci durduruldu.")
            self.game_process = None
            self.on_game_stopped(0)
        else:
            self.log("ℹ Çalışan bir oyun işlemi bulunmuyor.")

    def on_save_settings(self):
        self.java_path = self.java_input.text().strip()
        self.settings.update({
            "java_path": self.java_path,
            "extra_jvm": self.jvm_input.text().strip(),
            "width": self.res_w.text().strip(),
            "height": self.res_h.text().strip(),
            "fullscreen": self.fullscreen_cb.isChecked(),
            "performance_args": self.perf_cb.isChecked(),
            "close_on_launch": self.close_on_launch_cb.isChecked(),
            "show_snapshots": self.cb_snapshots.isChecked(),
            "show_old": self.cb_old.isChecked(),
            "server_ip": self.srv_ip_input.text().strip(),
            "server_port": self.srv_port_input.text().strip()
        })
        self.save_settings()
        self.log("💾 Ayarlar kaydedildi!")
        QMessageBox.information(self, "Kaydedildi", "Tüm ayarlar kaydedildi! ✅")

    def browse_java(self):
        ft = "Java Yürütülebilir Dosyası (*.exe);;Tüm Dosyalar (*)" if platform.system() == "Windows" else "Tüm Dosyalar (*)"
        p, _ = QFileDialog.getOpenFileName(self, "Java Seç", "", ft)
        if p:
            self.java_input.setText(p)
            self.java_path = p
            ver = self.get_java_version()
            self.java_ver_badge.setText(f"Algılanan: {ver}")

    def test_java(self):
        p = self.java_input.text().strip()
        ver = self.get_java_version(p)
        self.java_ver_badge.setText(f"Algılanan: {ver}")
        if ver != "Bilinmiyor":
            QMessageBox.information(self, "Java Testi", f"Java başarıyla tespit edildi:\nSürüm: {ver} ✅")
        else:
            QMessageBox.critical(self, "Java Testi", "Seçilen konumda geçerli bir Java çalışma ortamı bulunamadı!")

    def open_folder(self, p):
        os.makedirs(p, exist_ok=True)
        try:
            if platform.system() == "Windows": os.startfile(p)
            elif platform.system() == "Darwin": subprocess.Popen(["open", p])
            else: subprocess.Popen(["xdg-open", p])
        except: pass

    def verify_smoke_test(self):
        """Validates that all essential UI components and systems are initialized properly."""
        # 1. Background Widget
        assert hasattr(self, 'live_bg') and self.live_bg is not None, "live_bg widget is not initialized"
        assert isinstance(self.live_bg, LiveBackgroundWidget), f"live_bg is of invalid type: {type(self.live_bg)}"
        assert self.live_bg.timer.isActive(), "live_bg animation timer is not running"

        # 2. 3D Character Widget
        assert hasattr(self, 'char_3d') and self.char_3d is not None, "char_3d widget is not initialized"
        assert isinstance(self.char_3d, Character3DWidget), f"char_3d is of invalid type: {type(self.char_3d)}"
        assert self.char_3d.timer.isActive(), "char_3d animation timer is not running"

        # 3. Avatar Labels (both original and alias)
        assert hasattr(self, 'avatar_lbl') and self.avatar_lbl is not None, "avatar_lbl is not initialized"
        assert hasattr(self, 'avatar_label') and self.avatar_label is not None, "avatar_label alias is not initialized"
        assert self.avatar_label is self.avatar_lbl, "avatar_label must reference avatar_lbl"

        # 4. Controls & Input Fields
        assert hasattr(self, 'username_input') and isinstance(self.username_input, QLineEdit), "username_input missing"
        assert hasattr(self, 'version_combo') and isinstance(self.version_combo, QComboBox), "version_combo missing"
        assert hasattr(self, 'launch_btn') and isinstance(self.launch_btn, QPushButton), "launch_btn missing"
        assert hasattr(self, 'progress_bar') and isinstance(self.progress_bar, QProgressBar), "progress_bar missing"
        assert hasattr(self, 'status_label') and isinstance(self.status_label, QLabel), "status_label missing"

        # 5. Central Stack & Views
        assert hasattr(self, 'stack') and isinstance(self.stack, QStackedWidget), "stack widget missing"
        assert self.stack.count() >= 5, f"Expected >= 5 stacked pages, found {self.stack.count()}"
        assert len(self.nav_buttons) >= 5, f"Expected >= 5 nav buttons, found {len(self.nav_buttons)}"

        # 6. Settings Page & Modal
        assert hasattr(self, 'settings') and isinstance(self.settings, dict), "settings dict missing"
        assert hasattr(self, 'java_input') and isinstance(self.java_input, QLineEdit), "java_input missing"
        assert hasattr(self, 'ram_slider') and isinstance(self.ram_slider, QSlider), "ram_slider missing"
        assert hasattr(self, 'settings_modal') and self.settings_modal is not None, "settings_modal missing"
        assert isinstance(self.settings_modal, CustomizeDialog), "settings_modal is not CustomizeDialog"

        # 7. Signals Engine
        assert hasattr(self, 'signals') and isinstance(self.signals, WorkerSignals), "signals engine missing"

        return True


MCLauncherPro = OrdexLauncher


def parse_launcher_args(raw_args=None):
    """Parses command-line arguments and environment variables for test execution."""
    parser = argparse.ArgumentParser(description="ördex Launcher - Legacy Edition")
    parser.add_argument(
        "--test-launch",
        nargs="?",
        const=1.5,
        default=None,
        type=float,
        help="Run in non-interactive smoke test mode for specified seconds (default: 1.5) and exit",
    )
    parsed, qt_args = parser.parse_known_args(raw_args if raw_args is not None else sys.argv[1:])

    env_smoke = os.environ.get("ORDEX_SMOKE_TEST", "").strip()
    is_test_mode = False
    timeout = 1.5

    # Precedence: CLI flag > Environment Variable
    if parsed.test_launch is not None:
        is_test_mode = True
        timeout = float(parsed.test_launch) if parsed.test_launch > 0 else 1.5
    elif env_smoke:
        is_test_mode = True
        try:
            val = float(env_smoke)
            timeout = 1.5 if val == 1.0 else (val if val > 0 else 1.5)
        except ValueError:
            timeout = 1.5

    return {
        "test_mode": is_test_mode,
        "timeout": timeout,
        "qt_args": qt_args,
        "parsed": parsed
    }


def main():
    config = parse_launcher_args()

    # Pass preserved Qt arguments (e.g. -platform offscreen) to QApplication
    qt_argv = [sys.argv[0]] + config["qt_args"]
    app = QApplication.instance() or QApplication(qt_argv)
    app.setStyle("Fusion")

    dark_palette = QPalette()
    dark_palette.setColor(QPalette.ColorRole.Window, QColor(14, 19, 30))
    dark_palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Base, QColor(10, 14, 22))
    dark_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(20, 26, 40))
    dark_palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.Button, QColor(20, 26, 40))
    dark_palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
    dark_palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
    dark_palette.setColor(QPalette.ColorRole.Link, QColor(0, 180, 216))
    dark_palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 180, 216))
    dark_palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black)
    app.setPalette(dark_palette)

    try:
        launcher = OrdexLauncher()

        if config["test_mode"]:
            launcher.verify_smoke_test()
            timeout_ms = max(50, int(config["timeout"] * 1000))
            QTimer.singleShot(timeout_ms, app.quit)

        launcher.show()
        exit_code = app.exec()
        sys.exit(exit_code)
    except AssertionError as ae:
        print(f"[TEST FAILURE] Smoke test assertion failed: {ae}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:
        print(f"[ERROR] Launcher initialization error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


__all__ = [
    "run_silent",
    "popen_silent",
    "get_silent_kwargs",
    "get_base_dir",
    "get_portable_dir",
    "get_ui_asset",
    "parse_launcher_args",
    "OrdexLauncher",
    "MCLauncherPro",
    "main",
]


if __name__ == "__main__":
    main()
