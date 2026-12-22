"""Generate Swiss International Style BMP artwork for Inno Setup wizard pages (pure PySide6, zero Pillow)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen

PACKAGING_DIR = Path(__file__).resolve().parent


def _draw_glance_mark(
    p: QPainter,
    ox: float,
    oy: float,
    size: float,
    slab_color: str,
    accent_color: str,
    plate_color: str | None = None,
    border_color: str | None = None,
) -> None:
    s = size / 100.0
    p.setPen(Qt.PenStyle.NoPen)
    if plate_color:
        plate = QRectF(ox + 2 * s, oy + 2 * s, 96 * s, 96 * s)
        p.fillRect(plate, QColor(plate_color))
        if border_color:
            p.setPen(QPen(QColor(border_color), max(1.0, 2.0 * s)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(plate)
            p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(QRectF(ox + 15 * s, oy + 24 * s, 48 * s, 19 * s), QColor(slab_color))
        p.fillRect(QRectF(ox + 69 * s, oy + 28 * s, 15 * s, 15 * s), QColor(accent_color))
        p.fillRect(QRectF(ox + 36 * s, oy + 57 * s, 48 * s, 19 * s), QColor(slab_color))
    else:
        p.fillRect(QRectF(ox + 10 * s, oy + 20 * s, 58 * s, 22 * s), QColor(slab_color))
        p.fillRect(QRectF(ox + 74 * s, oy + 26 * s, 16 * s, 16 * s), QColor(accent_color))
        p.fillRect(QRectF(ox + 32 * s, oy + 58 * s, 58 * s, 22 * s), QColor(slab_color))


def generate_wizard_images() -> None:
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv)

    # 1. Left Sidebar Banner (328x628 @ 200% HiDPI)
    w, h = 328, 628
    side = QImage(w, h, QImage.Format.Format_RGB32)
    side.fill(QColor("#111111"))
    p = QPainter(side)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    # Architectural Swiss grid hairlines
    p.setPen(QPen(QColor("#222220"), 1))
    p.drawLine(28, 0, 28, h)
    p.drawLine(w - 28, 0, w - 28, h)
    p.setPen(QPen(QColor("#262624"), 1))
    p.drawLine(0, 260, w, 260)
    p.drawLine(0, 520, w, 520)

    # Top Swiss Vermilion signal bar
    p.fillRect(0, 0, w, 10, QColor("#E1261C"))

    # Minimal Glance mark
    _draw_glance_mark(p, ox=84, oy=68, size=160, slab_color="#F6F6F3", accent_color="#E1261C")

    # Swiss typography
    f_title = QFont("Segoe UI", 34, QFont.Weight.Bold)
    p.setFont(f_title)
    p.setPen(QColor("#F6F6F3"))
    p.drawText(QRectF(38, 284, w - 76, 56), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Glance")

    f_sub = QFont("Microsoft YaHei UI", 15)
    p.setFont(f_sub)
    p.setPen(QColor("#A6A6A0"))
    p.drawText(QRectF(38, 344, w - 76, 32), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "瞬译 · Windows")

    p.fillRect(38, 396, 48, 4, QColor("#E1261C"))

    f_meta = QFont("Microsoft YaHei UI", 12)
    p.setFont(f_meta)
    p.setPen(QColor("#D6D6D0"))
    p.drawText(QRectF(38, 416, w - 76, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "01  悬停即译 · 划选即译")
    p.drawText(QRectF(38, 446, w - 76, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "02  系统离线 OCR · 4 大协议")
    p.drawText(QRectF(38, 476, w - 76, 26), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "03  瑞士极简 · 零打扰弹窗")

    f_tag = QFont("Segoe UI", 11, QFont.Weight.Bold)
    p.setFont(f_tag)
    p.setPen(QColor("#E1261C"))
    p.drawText(QRectF(38, 540, w - 76, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "VERSION 1.0.0")

    f_foot = QFont("Segoe UI", 10)
    p.setFont(f_foot)
    p.setPen(QColor("#7A7A75"))
    p.drawText(QRectF(38, 566, w - 76, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "WINDOWS X64 SETUP")
    p.end()
    side.save(str(PACKAGING_DIR / "wizard_side.bmp"), "BMP")

    # 2. Small Header Icon (110x116 @ 200% HiDPI)
    small = QImage(110, 116, QImage.Format.Format_RGB32)
    small.fill(QColor("#F6F6F3"))
    ps = QPainter(small)
    ps.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    _draw_glance_mark(
        ps,
        ox=11,
        oy=14,
        size=88,
        slab_color="#F6F6F3",
        accent_color="#E1261C",
        plate_color="#111111",
        border_color="#383834",
    )
    ps.end()
    small.save(str(PACKAGING_DIR / "wizard_small.bmp"), "BMP")
    print("Generated crisp Swiss wizard_side.bmp and wizard_small.bmp (pure Qt).")


if __name__ == "__main__":
    generate_wizard_images()
