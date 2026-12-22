"""Glance Minimal Brand Identity renderer (designed via minimal-logo-design / 梵想美学).

Flagship Direction 01 — 「错位悬浮语层中的转换光缝」:
Two horizontally shifted solid language slabs separated by a negative-space hover slit,
anchored on the right by a single Swiss Vermilion Red 1:1 focal square.
Includes Win32 AppUserModelID + native WM_SETICON binding so Windows 10/11 Taskbar,
Alt+Tab, Titlebar, and System Tray all display Glance's custom logo instead of Python's icon.
"""

from __future__ import annotations

import ctypes
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..core.config import get_resource_path
from .theme import ThemeTokens


APP_USER_MODEL_ID = "Glance.Translator.Desktop.1"
ICON_ICO_PATH: Path = get_resource_path("assets", "glance.ico")


def set_windows_app_user_model_id(app_id: str = APP_USER_MODEL_ID) -> None:
    """Detach from python.exe's taskbar group BEFORE QApplication is created so Windows 10/11
    taskbar shows Glance's own icon rather than the Python snake icon."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def apply_win32_window_icon(widget: QWidget, ico_path: Path = ICON_ICO_PATH) -> None:
    """Explicitly send Win32 WM_SETICON (ICON_BIG & ICON_SMALL) loaded from glance.ico
    for instant, crisp Windows 10/11 taskbar & Alt+Tab icon updates."""
    if not ico_path.exists():
        return
    try:
        hwnd = int(widget.winId())
        if not hwnd:
            return
        u32 = ctypes.windll.user32
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1

        u32.LoadImageW.restype = ctypes.c_void_p
        u32.LoadImageW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        u32.SendMessageW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_void_p,
        ]

        h_small = u32.LoadImageW(None, str(ico_path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        h_big = u32.LoadImageW(None, str(ico_path), IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
        if not h_big:
            h_big = u32.LoadImageW(None, str(ico_path), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)

        # Keep handle refs on widget so Windows retains valid HICONs for the window lifetime
        widget._win32_hicons = (h_small, h_big)  # type: ignore[attr-defined]
        if h_small:
            u32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
        if h_big:
            u32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
    except Exception:
        pass


def paint_brand_mark(
    painter: QPainter,
    rect: QRectF,
    slab_color: str,
    accent_color: str,
    plate_color: Optional[str] = None,
    border_color: Optional[str] = None,
) -> None:
    """Paint the exact Glance architectural mark inside `rect`."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)

    x0, y0 = rect.left(), rect.top()
    w, h = rect.width(), rect.height()
    s = min(w, h) / 100.0
    ox = x0 + (w - 100.0 * s) / 2.0
    oy = y0 + (h - 100.0 * s) / 2.0

    if plate_color:
        plate_rect = QRectF(ox + 2.0 * s, oy + 2.0 * s, 96.0 * s, 96.0 * s)
        painter.fillRect(plate_rect, QColor(plate_color))
        if border_color:
            pen = QPen(QColor(border_color), max(1.0, 2.5 * s))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(plate_rect)
            painter.setPen(Qt.PenStyle.NoPen)
        # Bold optical inset geometry inside solid plate (razor-sharp even at 16px & 24px!)
        painter.fillRect(QRectF(ox + 15.0 * s, oy + 24.0 * s, 48.0 * s, 19.0 * s), QColor(slab_color))
        painter.fillRect(QRectF(ox + 69.0 * s, oy + 28.0 * s, 15.0 * s, 15.0 * s), QColor(accent_color))
        painter.fillRect(QRectF(ox + 36.0 * s, oy + 57.0 * s, 48.0 * s, 19.0 * s), QColor(slab_color))
    else:
        painter.fillRect(QRectF(ox + 10.0 * s, oy + 20.0 * s, 58.0 * s, 22.0 * s), QColor(slab_color))
        painter.fillRect(QRectF(ox + 74.0 * s, oy + 26.0 * s, 16.0 * s, 16.0 * s), QColor(accent_color))
        painter.fillRect(QRectF(ox + 32.0 * s, oy + 58.0 * s, 58.0 * s, 22.0 * s), QColor(slab_color))

    painter.restore()


def create_app_icon() -> QIcon:
    """Multi-resolution Windows titlebar & taskbar QIcon (prefers assets/glance.ico)."""
    if ICON_ICO_PATH.exists():
        ico = QIcon(str(ICON_ICO_PATH))
        if not ico.isNull():
            return ico

    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        pix = QPixmap(sz, sz)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        paint_brand_mark(
            p,
            QRectF(0, 0, sz, sz),
            slab_color="#F6F6F3",
            accent_color="#E1261C",
            plate_color="#111111",
            border_color="#40403C",
        )
        p.end()
        icon.addPixmap(pix)
    return icon


def create_tray_brand_icon(active: bool) -> QIcon:
    """Crisp Windows system tray icon:
    - Standby: Deep Ink #111111 square plate + subtle hairline + Chalk White shifted planes + Vermilion focal square
    - Active:  Swiss Vermilion #E1261C active plate + Pure White shifted planes + Deep Ink focal square
    """
    icon = QIcon()
    for sz in (16, 24, 32, 64):
        pix = QPixmap(sz, sz)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        if active:
            paint_brand_mark(
                p,
                QRectF(0, 0, sz, sz),
                slab_color="#FFFFFF",
                accent_color="#111111",
                plate_color="#E1261C",
            )
        else:
            paint_brand_mark(
                p,
                QRectF(0, 0, sz, sz),
                slab_color="#F6F6F3",
                accent_color="#E1261C",
                plate_color="#111111",
                border_color="#484844",
            )
        p.end()
        icon.addPixmap(pix)
    return icon


class BrandLogoWidget(QWidget):
    """HiDPI vector brand mark widget for the Swiss sidebar header."""

    def __init__(self, theme: ThemeTokens, size: int = 28, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._size = size
        self.setFixedSize(size, size)

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self.update()

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(self._size, self._size)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        paint_brand_mark(
            p,
            QRectF(0, 0, self.width(), self.height()),
            slab_color=t.ink_invert,
            accent_color=t.accent,
            plate_color=t.ink,
        )
        p.end()
