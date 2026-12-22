"""Swiss precision fullscreen region selector overlay for Pot Screenshot OCR Translate."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QWidget


class ScreenshotOverlay(QWidget):
    """Swiss architectural crosshair & Vermilion Red crop frame for OCR translation."""

    region_captured = Signal(object, QPoint)
    cancelled = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

        self._screen_pixmap: Optional[QPixmap] = None
        self._screen_dpr: float = 1.0
        self._origin = QPoint()
        self._current = QPoint()
        self._dragging = False

    def begin_capture(self) -> bool:
        cursor_pos = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor_pos) or QGuiApplication.primaryScreen()
        if screen is None:
            return False

        pix = screen.grabWindow(0)
        if pix.isNull():
            return False

        self._screen_pixmap = pix
        self._screen_dpr = float(pix.devicePixelRatio() or screen.devicePixelRatio() or 1.0)
        self._dragging = False
        self._origin = QPoint()
        self._current = QPoint()

        geo = screen.geometry()
        self.setGeometry(geo)
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.update()
        return True

    def _selection_rect(self) -> QRect:
        return QRect(self._origin, self._current).normalized()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        if self._screen_pixmap is None:
            return

        p = QPainter(self)
        p.drawPixmap(self.rect(), self._screen_pixmap)
        p.fillRect(self.rect(), QColor(12, 12, 12, 118))

        if self._dragging:
            sel = self._selection_rect()
            if sel.width() > 3 and sel.height() > 3:
                src_rect = QRect(
                    int(sel.x() * self._screen_dpr),
                    int(sel.y() * self._screen_dpr),
                    int(sel.width() * self._screen_dpr),
                    int(sel.height() * self._screen_dpr),
                )
                p.drawPixmap(sel, self._screen_pixmap, src_rect)

                # Swiss Vermilion Red 1px crop frame + architectural corner L-brackets
                red = QColor("#E1261C")
                p.setPen(QPen(red, 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(sel)

                d = min(10, sel.width() // 3, sel.height() // 3)
                p.setPen(QPen(red, 3.0))
                p.drawLine(sel.left(), sel.top(), sel.left() + d, sel.top())
                p.drawLine(sel.left(), sel.top(), sel.left(), sel.top() + d)
                p.drawLine(sel.right(), sel.top(), sel.right() - d, sel.top())
                p.drawLine(sel.right(), sel.top(), sel.right(), sel.top() + d)
                p.drawLine(sel.left(), sel.bottom(), sel.left() + d, sel.bottom())
                p.drawLine(sel.left(), sel.bottom(), sel.left(), sel.bottom() - d)
                p.drawLine(sel.right(), sel.bottom(), sel.right() - d, sel.bottom())
                p.drawLine(sel.right(), sel.bottom(), sel.right(), sel.bottom() - d)

                # Inverted Swiss monospace pixel readout badge
                pw = int(sel.width() * self._screen_dpr)
                ph = int(sel.height() * self._screen_dpr)
                badge = f"{pw} × {ph} PX"
                bf = QFont("Cascadia Mono")
                bf.setPixelSize(11)
                bf.setWeight(QFont.Weight.Bold)
                p.setFont(bf)
                bw = 104
                bh = 22
                bx = sel.left()
                by = sel.top() - bh - 4 if sel.top() >= bh + 8 else sel.top() + 6
                p.fillRect(bx, by, bw, bh, QColor("#111111"))
                p.fillRect(bx, by, 3, bh, red)
                p.setPen(QColor("#F6F6F3"))
                p.drawText(QRect(bx + 8, by, bw - 10, bh), Qt.AlignmentFlag.AlignVCenter, badge)
        else:
            # Minimal Swiss instruction bar at top center
            msg = "OCR CROP  ·  拖拽框选翻译区域  ·  ESC / 右键取消"
            f = QFont("Microsoft YaHei UI")
            f.setPixelSize(12)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            bw, bh = 370, 32
            bx = (self.width() - bw) // 2
            by = 28
            p.fillRect(bx, by, bw, bh, QColor("#111111"))
            p.fillRect(bx, by, 4, bh, QColor("#E1261C"))
            p.setPen(QColor("#F6F6F3"))
            p.drawText(QRect(bx + 10, by, bw - 14, bh), Qt.AlignmentFlag.AlignCenter, msg)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.RightButton:
            self.hide()
            self.cancelled.emit()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self._dragging = True
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self._dragging:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            return
        self._dragging = False
        sel = self._selection_rect()
        self.hide()

        if self._screen_pixmap is None or sel.width() < 8 or sel.height() < 8:
            self.cancelled.emit()
            return

        src_rect = QRect(
            int(sel.x() * self._screen_dpr),
            int(sel.y() * self._screen_dpr),
            int(sel.width() * self._screen_dpr),
            int(sel.height() * self._screen_dpr),
        )
        cropped = self._screen_pixmap.copy(src_rect).toImage().convertToFormat(
            QImage.Format.Format_ARGB32
        )

        anchor = self.mapToGlobal(QPoint(sel.left() + sel.width() // 2, sel.bottom()))
        self.region_captured.emit(cropped, anchor)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.cancelled.emit()
