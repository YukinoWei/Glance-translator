"""Precision geometric Swiss vector icons rendered via QPainter (sharp miter/square geometry, zero emoji slop)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def render_icon(name: str, color: str, size: int = 16, stroke: float = 1.5) -> QIcon:
    """Render a crisp 2x HiDPI Swiss geometric line icon by name."""
    scale = 2
    px = size * scale
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)
    pix.setDevicePixelRatio(scale)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QColor(color)
    pen = QPen(c, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    m = s * 0.16

    if name == "overview":
        # Strict Swiss 2x2 architectural grid
        gap = 2.4
        box = (s - m * 2 - gap) / 2.0
        for r in range(2):
            for col in range(2):
                rect = QRectF(m + col * (box + gap), m + r * (box + gap), box, box)
                if r == 0 and col == 0:
                    p.fillRect(rect, c)
                else:
                    p.drawRect(rect)

    elif name == "services":
        # Stacked architectural horizontal planes
        w = s - m * 2
        h = s * 0.27
        p.drawRect(QRectF(m, m + 0.5, w, h))
        p.drawRect(QRectF(m, s - m - h - 0.5, w, h))
        p.fillRect(QRectF(m + 2.5, m + 0.5 + h * 0.35, 2.2, h * 0.3), c)
        p.fillRect(QRectF(m + 2.5, s - m - h - 0.5 + h * 0.35, 2.2, h * 0.3), c)

    elif name == "hotkeys":
        # Minimalist geometric key frame
        p.drawRect(QRectF(m, s * 0.24, s - m * 2, s * 0.52))
        p.drawLine(QPointF(s * 0.32, s * 0.45), QPointF(s * 0.68, s * 0.45))
        p.drawLine(QPointF(s * 0.38, s * 0.60), QPointF(s * 0.62, s * 0.60))

    elif name == "translate" or name == "preferences":
        # Swiss precision slider bars with square markers
        for frac, cx in ((0.27, 0.34), (0.50, 0.68), (0.73, 0.44)):
            y = s * frac
            p.drawLine(QPointF(m, y), QPointF(s - m, y))
            p.fillRect(QRectF(s * cx - 1.8, y - 2.4, 3.6, 4.8), c)

    elif name == "appearance":
        # Half-filled Bauhaus contrast square
        w = s - m * 2
        p.drawRect(QRectF(m, m, w, w))
        p.fillRect(QRectF(m, m, w / 2.0, w), c)

    elif name == "screenshot":
        # Swiss precision crop viewfinder
        d = s * 0.24
        p.drawLine(QPointF(m, m + d), QPointF(m, m))
        p.drawLine(QPointF(m, m), QPointF(m + d, m))
        p.drawLine(QPointF(s - m - d, m), QPointF(s - m, m))
        p.drawLine(QPointF(s - m, m), QPointF(s - m, m + d))
        p.drawLine(QPointF(m, s - m - d), QPointF(m, s - m))
        p.drawLine(QPointF(m, s - m), QPointF(m + d, s - m))
        p.drawLine(QPointF(s - m - d, s - m), QPointF(s - m, s - m))
        p.drawLine(QPointF(s - m, s - m), QPointF(s - m, s - m - d))
        p.fillRect(QRectF(s / 2 - 1.5, s / 2 - 1.5, 3.0, 3.0), c)

    elif name == "input":
        p.drawRect(QRectF(m, m + 0.5, s - m * 2, s - m * 2 - 1.0))
        p.drawLine(QPointF(s * 0.32, s * 0.39), QPointF(s * 0.68, s * 0.39))
        p.drawLine(QPointF(s * 0.32, s * 0.59), QPointF(s * 0.54, s * 0.59))

    elif name == "clipboard":
        p.drawRect(QRectF(s * 0.22, s * 0.24, s * 0.56, s * 0.60))
        p.drawRect(QRectF(s * 0.36, s * 0.14, s * 0.28, s * 0.12))

    elif name == "pin" or name == "pin_filled":
        if name == "pin_filled":
            p.setBrush(c)
        poly = QPainterPath()
        poly.moveTo(s * 0.58, s * 0.18)
        poly.lineTo(s * 0.82, s * 0.42)
        poly.lineTo(s * 0.64, s * 0.56)
        poly.lineTo(s * 0.64, s * 0.66)
        poly.lineTo(s * 0.34, s * 0.36)
        poly.lineTo(s * 0.44, s * 0.36)
        poly.closeSubpath()
        p.drawPath(poly)
        p.drawLine(QPointF(s * 0.48, s * 0.52), QPointF(s * 0.20, s * 0.80))

    elif name == "copy":
        p.drawRect(QRectF(s * 0.36, s * 0.34, s * 0.46, s * 0.48))
        p.drawLine(QPointF(s * 0.36, s * 0.64), QPointF(s * 0.20, s * 0.64))
        p.drawLine(QPointF(s * 0.20, s * 0.64), QPointF(s * 0.20, s * 0.20))
        p.drawLine(QPointF(s * 0.20, s * 0.20), QPointF(s * 0.64, s * 0.20))
        p.drawLine(QPointF(s * 0.64, s * 0.20), QPointF(s * 0.64, s * 0.34))

    elif name == "check":
        p.drawLine(QPointF(s * 0.20, s * 0.52), QPointF(s * 0.41, s * 0.73))
        p.drawLine(QPointF(s * 0.41, s * 0.73), QPointF(s * 0.80, s * 0.28))

    elif name == "refresh":
        rect = QRectF(m + 0.5, m + 0.5, s - (m + 0.5) * 2, s - (m + 0.5) * 2)
        p.drawArc(rect, 35 * 16, 285 * 16)
        p.drawLine(QPointF(s * 0.74, s * 0.17), QPointF(s * 0.78, s * 0.36))
        p.drawLine(QPointF(s * 0.60, s * 0.34), QPointF(s * 0.78, s * 0.36))

    elif name == "settings":
        cx, cy = s / 2.0, s / 2.0
        p.drawRect(QRectF(cx - s * 0.14, cy - s * 0.14, s * 0.28, s * 0.28))
        p.drawRect(QRectF(cx - s * 0.31, cy - s * 0.31, s * 0.62, s * 0.62))

    elif name == "close":
        d = s * 0.25
        p.drawLine(QPointF(d, d), QPointF(s - d, s - d))
        p.drawLine(QPointF(s - d, d), QPointF(d, s - d))

    elif name == "plus":
        c_pt = s / 2.0
        p.drawLine(QPointF(c_pt, s * 0.22), QPointF(c_pt, s * 0.78))
        p.drawLine(QPointF(s * 0.22, c_pt), QPointF(s * 0.78, c_pt))

    elif name == "chevron_right":
        p.drawLine(QPointF(s * 0.38, s * 0.25), QPointF(s * 0.63, s * 0.50))
        p.drawLine(QPointF(s * 0.63, s * 0.50), QPointF(s * 0.38, s * 0.75))

    elif name == "chevron_down":
        p.drawLine(QPointF(s * 0.25, s * 0.38), QPointF(s * 0.50, s * 0.63))
        p.drawLine(QPointF(s * 0.50, s * 0.63), QPointF(s * 0.75, s * 0.38))

    elif name == "eye":
        path = QPainterPath()
        path.moveTo(m, s / 2.0)
        path.quadTo(s / 2.0, s * 0.16, s - m, s / 2.0)
        path.quadTo(s / 2.0, s * 0.84, m, s / 2.0)
        p.drawPath(path)
        p.fillRect(QRectF(s / 2.0 - 1.8, s / 2.0 - 1.8, 3.6, 3.6), c)

    elif name == "eye_off":
        path = QPainterPath()
        path.moveTo(m, s / 2.0)
        path.quadTo(s / 2.0, s * 0.18, s - m, s / 2.0)
        path.quadTo(s / 2.0, s * 0.82, m, s / 2.0)
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.22, s * 0.22), QPointF(s * 0.78, s * 0.78))

    p.end()
    return QIcon(pix)
