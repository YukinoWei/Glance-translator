"""Swiss International Style + LeiBox Spring Motion custom widgets for PySide6.

Includes:
- SwissDropdown: bespoke custom-painted, spring-unfolding dropdown (supports both select & editable model input)
- SwissToggle: sharp rectangular mechanical toggle with spring thumb
- SwissSegmentedControl: architectural segmented bar with LeiBox nav-bouncy-bar spring indicator
- SwissEffortSelector: tactile 4-step thinking-effort bar inspired by LeiBox reasoning-effort-slider
- SwissAccordion: smooth spring-animated collapsible drawer (LeiBox SpringDisclosure / knoll-morph-menu)
- SwissNavRail: left index navigation with spring-gliding Swiss Red indicator bar
- DotMatrixPulse: 3x3 micro Swiss LED status matrix inspired by LeiBox dot-status
- HotkeyRecorderEdit: monospace global shortcut capture input
- ServiceResultCard: ultra-clean translation output block
"""

from __future__ import annotations

import math
import time
from typing import Any, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QTimer, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.config import PROTOCOL_SHORT, THINKING_SHORT, ServiceProfile
from .icons import render_icon
from .motion import SpringDriver, clamp, expo_out, lerp, lerp_color
from .theme import FONT_STACK, MONO_STACK, ThemeTokens


# ── Custom Swiss Dropdown Menu Popup ─────────────────────────────────────────


class _SwissDropdownPopup(QWidget):
    """Frameless custom-painted dropdown panel with LeiBox spring unfold,
    staggered item entrance (blister-dropdown / SpringSurface), and spring-gliding hover rail."""

    item_chosen = Signal(int)
    closed = Signal()

    ITEM_HEIGHT = 34
    MAX_VISIBLE = 8
    PADDING_V = 4

    def __init__(self, owner: "SwissDropdown", theme: ThemeTokens) -> None:
        super().__init__(
            owner,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self._owner = owner
        self._theme = theme
        self._items: List[Tuple[str, Any]] = []
        self._current_index = -1
        self._hover_index = -1
        self._scroll_offset = 0.0
        self._max_scroll = 0.0
        self._target_height = 0
        self._open_upward = False
        self._anchor_bottom_y = 0
        self._anchor_x = 0
        self._open_ts = 0.0
        self._closing = False

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)

        # LeiBox Knoll spring unfold + nav-bouncy-bar sliding hover rail
        self._driver = SpringDriver(self._on_spring_frame, parent=self, on_settled=self._on_settled)
        self._sp_open = self._driver.add(0.0, stiffness=400.0, damping=34.0, precision=0.003)
        self._sp_hover_y = self._driver.add(0.0, stiffness=480.0, damping=36.0, precision=0.2)
        self._sp_hover_alpha = self._driver.add(0.0, stiffness=420.0, damping=36.0, precision=0.01)

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self.update()

    def open_for(
        self,
        items: List[Tuple[str, Any]],
        current_index: int,
        anchor_rect: QRect,
    ) -> None:
        self._items = list(items)
        self._current_index = current_index
        self._hover_index = current_index if 0 <= current_index < len(self._items) else -1
        self._closing = False

        count = len(self._items)
        vis_count = max(1, min(count, self.MAX_VISIBLE))
        content_h = vis_count * self.ITEM_HEIGHT + self.PADDING_V * 2 + 2
        self._target_height = content_h

        total_content_h = count * self.ITEM_HEIGHT
        viewport_h = vis_count * self.ITEM_HEIGHT
        self._max_scroll = float(max(0, total_content_h - viewport_h))

        # Ensure current selection is visible
        if 0 <= current_index < count:
            item_top = current_index * self.ITEM_HEIGHT
            if item_top + self.ITEM_HEIGHT > viewport_h:
                self._scroll_offset = clamp(
                    float(item_top - viewport_h // 2 + self.ITEM_HEIGHT // 2),
                    0.0,
                    self._max_scroll,
                )
            else:
                self._scroll_offset = 0.0
        else:
            self._scroll_offset = 0.0

        # Compute menu width (at least trigger width; widen subtly if needed while staying on screen)
        fm = QFontMetrics(self._item_font(bold=True))
        max_text_w = max((fm.horizontalAdvance(lbl) for lbl, _ in self._items), default=80)
        desired_w = max(anchor_rect.width(), min(420, max_text_w + 54))

        screen = QGuiApplication.screenAt(anchor_rect.center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        x = anchor_rect.left()
        # If wider than trigger, align right edge inside the parent top-level window when near right border
        top_win = self._owner.window()
        if top_win is not None and desired_w > anchor_rect.width():
            win_right = top_win.frameGeometry().right() - 12
            if x + desired_w > win_right:
                x = anchor_rect.right() - desired_w + 1
        if x + desired_w > avail.right() - 8:
            x = max(avail.left() + 8, avail.right() - desired_w - 8)
        if x < avail.left() + 8:
            x = avail.left() + 8

        space_below = avail.bottom() - anchor_rect.bottom() - 8
        space_above = anchor_rect.top() - avail.top() - 8
        self._open_upward = space_below < content_h and space_above > space_below

        self._anchor_x = x
        if self._open_upward:
            self._anchor_bottom_y = anchor_rect.top() + 1  # flush 1px shared rule
        else:
            self._anchor_bottom_y = anchor_rect.bottom() - 1  # flush 1px shared rule

        # Snap hover rail to initial selected item (LeiBox first-frame snap rule)
        if self._hover_index >= 0:
            self._sp_hover_y.snap(self._item_y(self._hover_index))
            self._sp_hover_alpha.snap(1.0)
        else:
            self._sp_hover_y.snap(float(self.PADDING_V + 1))
            self._sp_hover_alpha.snap(0.0)

        self._sp_open.snap(0.05)
        self._sp_open.target = 1.0
        self._open_ts = time.perf_counter()

        init_h = max(12, int(round(self._target_height * 0.25)))
        y = self._anchor_bottom_y - init_h if self._open_upward else self._anchor_bottom_y
        self.setGeometry(self._anchor_x, y, desired_w, init_h)
        self.setWindowOpacity(0.15)
        self.show()
        self.raise_()
        self.setFocus()
        self._driver.start()

    def _item_font(self, bold: bool = False) -> QFont:
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(13)
        f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        return f

    def _item_y(self, index: int) -> float:
        return float(1 + self.PADDING_V + index * self.ITEM_HEIGHT) - self._scroll_offset

    def _on_spring_frame(self) -> None:
        p = clamp(self._sp_open.value, 0.0, 1.04)
        cur_h = max(12, int(round(self._target_height * clamp(p, 0.15, 1.0))))
        if cur_h != self.height():
            y = self._anchor_bottom_y - cur_h if self._open_upward else self._anchor_bottom_y
            self.setGeometry(self._anchor_x, y, self.width(), cur_h)
        self.setWindowOpacity(clamp(p * 1.45, 0.0, 1.0))
        self.update()

        # Keep animation alive while staggered rows finish revealing
        elapsed = time.perf_counter() - self._open_ts
        if elapsed < 0.28 and not self._driver.is_running():
            self._driver.start()

    def _on_settled(self) -> None:
        elapsed = time.perf_counter() - self._open_ts
        if elapsed < 0.26 and self.isVisible():
            # Let final staggered item opacity complete cleanly
            QTimer.singleShot(16, self._tick_stagger_tail)

    def _tick_stagger_tail(self) -> None:
        if not self.isVisible():
            return
        self.update()
        if time.perf_counter() - self._open_ts < 0.28:
            QTimer.singleShot(16, self._tick_stagger_tail)

    def _set_hover(self, idx: int) -> None:
        if idx == self._hover_index:
            return
        self._hover_index = idx
        if 0 <= idx < len(self._items):
            target_y = self._item_y(idx)
            if self._sp_hover_alpha.value < 0.05:
                self._sp_hover_y.snap(target_y)
            self._sp_hover_y.target = target_y
            self._sp_hover_alpha.target = 1.0
        else:
            self._sp_hover_alpha.target = 0.0
        self._driver.start()

    def _ensure_index_visible(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._items):
            return
        vis_h = self._target_height - self.PADDING_V * 2 - 2
        top = idx * self.ITEM_HEIGHT
        bot = top + self.ITEM_HEIGHT
        if top < self._scroll_offset:
            self._scroll_offset = float(top)
        elif bot > self._scroll_offset + vis_h:
            self._scroll_offset = clamp(float(bot - vis_h), 0.0, self._max_scroll)
        self._sp_hover_y.target = self._item_y(idx)
        self._driver.start()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor(t.surface))

        # Clip content region inside 1px architectural frame
        inner = QRect(1, 1 + self.PADDING_V, w - 2, max(0, h - 2 - self.PADDING_V * 2))
        p.save()
        p.setClipRect(inner)

        if not self._items:
            p.setPen(QColor(t.ink_muted))
            p.setFont(self._item_font(False))
            p.drawText(inner, Qt.AlignmentFlag.AlignCenter, "无可用选项")
        else:
            # 1) Spring-gliding Swiss hover highlight + 3px Vermilion Red left accent bar
            ha = clamp(self._sp_hover_alpha.value, 0.0, 1.0)
            if ha > 0.01:
                hy = self._sp_hover_y.value
                fill = QColor(t.hover_fill)
                fill.setAlphaF(ha)
                p.fillRect(QRectF(1, hy, w - 2, self.ITEM_HEIGHT), fill)

                bar = QColor(t.accent)
                bar.setAlphaF(ha)
                p.fillRect(QRectF(1, hy, 3.0, self.ITEM_HEIGHT), bar)

            # 2) Render visible rows with LeiBox adaptive stagger reveal
            elapsed = time.perf_counter() - self._open_ts
            vis_count = min(len(self._items), self.MAX_VISIBLE)
            stagger = min(0.020, 0.12 / max(1, vis_count))

            first_vis = max(0, int(self._scroll_offset // self.ITEM_HEIGHT))
            last_vis = min(len(self._items) - 1, first_vis + self.MAX_VISIBLE + 1)

            for i in range(first_vis, last_vis + 1):
                label, _data = self._items[i]
                base_y = self._item_y(i)
                rel_i = i - first_vis
                raw_t = (elapsed - rel_i * stagger) / 0.17
                anim = expo_out(raw_t)
                dy = (1.0 - anim) * -4.0

                row_rect = QRectF(1, base_y + dy, w - 2, self.ITEM_HEIGHT)
                is_selected = i == self._current_index
                is_hovered = i == self._hover_index

                # Subtle horizontal architectural hairline between items
                if i > first_vis:
                    hair = QColor(t.hairline)
                    hair.setAlphaF(0.65 * anim)
                    p.fillRect(QRectF(12, base_y, w - 24, 1.0), hair)

                # Selected square marker (Swiss 5x5px vermilion square)
                if is_selected:
                    sq = QColor(t.accent)
                    sq.setAlphaF(anim)
                    p.fillRect(
                        QRectF(12, row_rect.center().y() - 2.5, 5.0, 5.0),
                        sq,
                    )

                # Text (elided cleanly, high contrast)
                text_left = 24.0 if is_selected else 14.0
                text_right = w - (28.0 if is_selected else 14.0)
                text_rect = QRectF(text_left, row_rect.top(), max(20.0, text_right - text_left), self.ITEM_HEIGHT)

                font = self._item_font(bold=is_selected or is_hovered)
                p.setFont(font)
                ink = QColor(t.ink if (is_selected or is_hovered) else t.ink_secondary)
                ink.setAlphaF(anim)
                p.setPen(ink)
                fm = QFontMetrics(font)
                elided = fm.elidedText(label, Qt.TextElideMode.ElideRight, int(text_rect.width()))
                p.drawText(
                    text_rect,
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    elided,
                )

                # Geometric check mark on right for selected item
                if is_selected:
                    ck_pen = QPen(
                        QColor(t.accent),
                        1.7,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.FlatCap,
                        Qt.PenJoinStyle.MiterJoin,
                    )
                    p.setPen(ck_pen)
                    cx = w - 18.0
                    cy = row_rect.center().y()
                    p.drawLine(QPointF(cx - 3.5, cy + 0.2), QPointF(cx - 0.8, cy + 3.0))
                    p.drawLine(QPointF(cx - 0.8, cy + 3.0), QPointF(cx + 4.2, cy - 2.8))

            # 3) Razor-thin Swiss scroll thumb when scrollable
            if self._max_scroll > 0 and inner.height() > 20:
                total_h = len(self._items) * self.ITEM_HEIGHT
                ratio = inner.height() / float(total_h)
                thumb_h = max(22.0, inner.height() * ratio)
                track_travel = inner.height() - thumb_h
                thumb_y = inner.top() + (self._scroll_offset / self._max_scroll) * track_travel
                p.fillRect(QRectF(w - 5.0, thumb_y, 3.0, thumb_h), QColor(t.border))

        p.restore()

        # Outer razor-sharp 1px Swiss ink frame
        p.setPen(QPen(QColor(t.border_strong), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0))

    def _index_at_pos(self, pos: QPoint) -> int:
        rel_y = pos.y() - (1 + self.PADDING_V) + self._scroll_offset
        if rel_y < 0:
            return -1
        idx = int(rel_y // self.ITEM_HEIGHT)
        if 0 <= idx < len(self._items):
            return idx
        return -1

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        idx = self._index_at_pos(event.position().toPoint())
        self._set_hover(idx)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if idx >= 0 else Qt.CursorShape.ArrowCursor
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if not self.rect().contains(event.position().toPoint()):
            self.hide()
            return
        idx = self._index_at_pos(event.position().toPoint())
        if idx >= 0:
            self.hide()
            self.item_chosen.emit(idx)

    def wheelEvent(self, event: QWheelEvent) -> None:  # type: ignore[override]
        if self._max_scroll <= 0:
            return
        delta = event.angleDelta().y()
        step = -42.0 if delta > 0 else 42.0
        self._scroll_offset = clamp(self._scroll_offset + step, 0.0, self._max_scroll)
        if 0 <= self._hover_index < len(self._items):
            self._sp_hover_y.snap(self._item_y(self._hover_index))
        self.update()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        key = event.key()
        count = len(self._items)
        if key == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        if count == 0:
            return
        if key == Qt.Key.Key_Down:
            nxt = (self._hover_index + 1) % count if self._hover_index >= 0 else 0
            self._set_hover(nxt)
            self._ensure_index_visible(nxt)
            event.accept()
        elif key == Qt.Key.Key_Up:
            nxt = (self._hover_index - 1) % count if self._hover_index >= 0 else count - 1
            self._set_hover(nxt)
            self._ensure_index_visible(nxt)
            event.accept()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            idx = self._hover_index if self._hover_index >= 0 else self._current_index
            if 0 <= idx < count:
                self.hide()
                self.item_chosen.emit(idx)
            event.accept()
        else:
            super().keyPressEvent(event)

    def hideEvent(self, event) -> None:  # type: ignore[override]
        self._driver.stop()
        super().hideEvent(event)
        self.closed.emit()


# ── Custom Swiss Dropdown Trigger Control ────────────────────────────────────


class SwissDropdown(QWidget):
    """Unified Swiss architectural dropdown control with custom spring popup and rotating chevron.

    Drop-in replacement for QComboBox supporting both read-only select and editable mode.
    """

    currentIndexChanged = Signal(int)
    currentTextChanged = Signal(str)
    activated = Signal(int)

    def __init__(
        self,
        theme: ThemeTokens,
        editable: bool = False,
        compact: bool = False,
        placeholder: str = "请选择…",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._editable = editable
        self._compact = compact
        self._placeholder = placeholder
        self._items: List[Tuple[str, Any]] = []
        self._current_index = -1
        self._hovered = False
        self._is_open = False
        self._last_close_ts = 0.0

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(26 if compact else 34)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        # Spring channels: chevron angle (0 -> 180 deg) & active left bar (0 -> 1)
        self._driver = SpringDriver(self.update, parent=self)
        self._sp_chevron = self._driver.add(0.0, stiffness=320.0, damping=30.0, precision=0.4)
        self._sp_focus = self._driver.add(0.0, stiffness=380.0, damping=34.0, precision=0.01)

        # Inline QLineEdit when editable=True (for Model selector)
        self._line_edit: Optional[QLineEdit] = None
        if editable:
            self._line_edit = QLineEdit(self)
            self._line_edit.setFrame(False)
            self._line_edit.setPlaceholderText(placeholder)
            self._line_edit.textChanged.connect(self._on_edit_text_changed)
            self._line_edit.installEventFilter(self)
            self._apply_edit_style()

        self._popup = _SwissDropdownPopup(self, theme)
        self._popup.item_chosen.connect(self._on_popup_chosen)
        self._popup.closed.connect(self._on_popup_closed)

    def _apply_edit_style(self) -> None:
        if self._line_edit is None:
            return
        t = self._theme
        fs = 12 if self._compact else 13
        self._line_edit.setStyleSheet(
            f"""
            QLineEdit {{
                background: transparent;
                border: none;
                padding: 0px 2px;
                color: {t.ink};
                font-family: {FONT_STACK};
                font-size: {fs}px;
                selection-background-color: {t.accent};
                selection-color: #FFFFFF;
            }}
            """
        )

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self._line_edit is not None:
            arrow_zone = 26 if self._compact else 32
            self._line_edit.setGeometry(8, 2, max(20, self.width() - arrow_zone - 8), self.height() - 4)

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self._apply_edit_style()
        self._popup.apply_theme(theme)
        self.update()

    # ── QComboBox-compatible API ──────────────────────────────────────────

    def clear(self) -> None:
        self._items.clear()
        self._current_index = -1
        if self._line_edit is not None:
            self._line_edit.blockSignals(True)
            self._line_edit.clear()
            self._line_edit.blockSignals(False)
        self.update()

    def addItem(self, text: str, userData: Any = None) -> None:
        self._items.append((str(text), userData))
        if self._current_index < 0 and not self._editable:
            self._current_index = 0
        self.update()

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:
        return self._current_index

    def currentText(self) -> str:
        if self._line_edit is not None:
            return self._line_edit.text()
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][0]
        return ""

    def setCurrentText(self, text: str) -> None:
        idx = self.findText(text)
        if idx >= 0:
            self.setCurrentIndex(idx)
            return
        if self._line_edit is not None:
            self._current_index = -1
            if self._line_edit.text() != text:
                self._line_edit.setText(text)
        self.update()

    def currentData(self) -> Any:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][1]
        return None

    def itemData(self, index: int) -> Any:
        if 0 <= index < len(self._items):
            return self._items[index][1]
        return None

    def itemText(self, index: int) -> str:
        if 0 <= index < len(self._items):
            return self._items[index][0]
        return ""

    def findData(self, data: Any) -> int:
        for i, (_lbl, val) in enumerate(self._items):
            if val == data:
                return i
        return -1

    def findText(self, text: str) -> int:
        for i, (lbl, _val) in enumerate(self._items):
            if lbl == text:
                return i
        return -1

    def setCurrentIndex(self, index: int) -> None:
        if index < -1 or index >= len(self._items):
            return
        changed = index != self._current_index
        self._current_index = index
        txt = self._items[index][0] if index >= 0 else ""
        if self._line_edit is not None and self._line_edit.text() != txt:
            self._line_edit.blockSignals(True)
            self._line_edit.setText(txt)
            self._line_edit.blockSignals(False)
        self.update()
        if changed and not self.signalsBlocked():
            self.currentIndexChanged.emit(index)
            self.currentTextChanged.emit(txt)

    def setPlaceholderText(self, text: str) -> None:
        self._placeholder = text
        if self._line_edit is not None:
            self._line_edit.setPlaceholderText(text)
        self.update()

    def lineEdit(self) -> Optional[QLineEdit]:
        return self._line_edit

    # ── Popup Control ─────────────────────────────────────────────────────

    def open_popup(self) -> None:
        if not self.isEnabled():
            return
        if self._is_open:
            self._popup.hide()
            return
        # Guard against clicking trigger immediately after Qt.Popup auto-closed on press
        if time.perf_counter() - self._last_close_ts < 0.18:
            return
        self._is_open = True
        self._sp_chevron.target = 180.0
        self._sp_focus.target = 1.0
        self._driver.start()

        top_left = self.mapToGlobal(QPoint(0, 0))
        anchor_rect = QRect(top_left, self.size())
        self._popup.open_for(self._items, self._current_index, anchor_rect)

    def close_popup(self) -> None:
        if self._popup.isVisible():
            self._popup.hide()

    def _on_popup_chosen(self, index: int) -> None:
        prev = self._current_index
        self._current_index = index
        txt = self._items[index][0] if 0 <= index < len(self._items) else ""
        if self._line_edit is not None:
            self._line_edit.blockSignals(True)
            self._line_edit.setText(txt)
            self._line_edit.blockSignals(False)
        self.update()
        if not self.signalsBlocked():
            if index != prev or self._editable:
                self.currentIndexChanged.emit(index)
                self.currentTextChanged.emit(txt)
            self.activated.emit(index)

    def _on_popup_closed(self) -> None:
        self._is_open = False
        self._last_close_ts = time.perf_counter()
        self._sp_chevron.target = 0.0
        has_focus = self.hasFocus() or (self._line_edit is not None and self._line_edit.hasFocus())
        self._sp_focus.target = 1.0 if has_focus else 0.0
        self._driver.start()

    def _on_edit_text_changed(self, text: str) -> None:
        idx = self.findText(text)
        self._current_index = idx
        if not self.signalsBlocked():
            self.currentTextChanged.emit(text)

    # ── Events & Swiss Custom Painting ────────────────────────────────────

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        if obj is self._line_edit:
            if event.type() == QEvent.Type.FocusIn:
                self._sp_focus.target = 1.0
                self._driver.start()
            elif event.type() == QEvent.Type.FocusOut and not self._is_open:
                self._sp_focus.target = 0.0
                self._driver.start()
        return super().eventFilter(obj, event)

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # type: ignore[override]
        self._sp_focus.target = 1.0
        self._driver.start()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # type: ignore[override]
        if not self._is_open:
            self._sp_focus.target = 0.0
            self._driver.start()
        super().focusOutEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_popup()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.open_popup()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        bg = QColor(t.input_bg if self.isEnabled() else t.input_locked)
        p.fillRect(0, 0, w, h, bg)

        # Architectural 1px border (crisp transition to ink black on hover / open)
        focus_k = clamp(self._sp_focus.value, 0.0, 1.0)
        if self._is_open or focus_k > 0.35:
            border_col = QColor(t.border_strong)
        elif self._hovered:
            border_col = QColor(t.ink_secondary)
        else:
            border_col = QColor(t.border)

        p.setPen(QPen(border_col, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0))

        # LeiBox-animated 2px Swiss Vermilion Red left bar when open/focused
        if focus_k > 0.02:
            bar_h = (h - 2.0) * focus_k
            bar_y = (h - bar_h) / 2.0
            p.fillRect(QRectF(0.0, bar_y, 2.5, bar_h), QColor(t.accent))

        # Divider + rotating geometric chevron on right
        arrow_zone = 26 if self._compact else 32
        div_x = w - arrow_zone
        if self._editable:
            p.fillRect(QRectF(div_x, 5.0, 1.0, h - 10.0), QColor(t.hairline))

        # Draw displayed label when non-editable
        if not self._editable:
            txt = self.currentText()
            is_placeholder = not txt
            show_txt = txt if txt else self._placeholder
            f = QFont("Microsoft YaHei UI")
            f.setPixelSize(12 if self._compact else 13)
            f.setWeight(QFont.Weight.Medium if not is_placeholder else QFont.Weight.Normal)
            p.setFont(f)
            p.setPen(QColor(t.ink_muted if (is_placeholder or not self.isEnabled()) else t.ink))
            text_rect = QRectF(10.0, 0.0, max(16.0, div_x - 12.0), float(h))
            fm = QFontMetrics(f)
            elided = fm.elidedText(show_txt, Qt.TextElideMode.ElideRight, int(text_rect.width()))
            p.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                elided,
            )

        # Spring-rotated minimalist geometric chevron (Knoll / Swiss precision)
        cx = w - arrow_zone / 2.0
        cy = h / 2.0
        p.save()
        p.translate(cx, cy)
        p.rotate(self._sp_chevron.value)
        chev_col = QColor(t.accent if self._is_open else (t.ink if self._hovered else t.ink_muted))
        p.setPen(
            QPen(
                chev_col,
                1.5,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.FlatCap,
                Qt.PenJoinStyle.MiterJoin,
            )
        )
        sz = 3.4 if self._compact else 4.0
        p.drawLine(QPointF(-sz, -sz * 0.45), QPointF(0.0, sz * 0.55))
        p.drawLine(QPointF(0.0, sz * 0.55), QPointF(sz, -sz * 0.45))
        p.restore()


# ── Swiss Mechanical Toggle Switch ───────────────────────────────────────────


class SwissToggle(QAbstractButton):
    """Sharp Braun / Swiss rectangular mechanical toggle with LeiBox spring thumb."""

    def __init__(
        self,
        theme: ThemeTokens,
        checked: bool = False,
        accent_color: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._accent_override = accent_color
        self._driver = SpringDriver(self.update, parent=self)
        self._sp = self._driver.add(1.0 if checked else 0.0, stiffness=400.0, damping=32.0)

        self.setCheckable(True)
        super().setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 20)
        self.toggled.connect(self._on_toggled)

    def _on_toggled(self, state: bool) -> None:
        self._sp.target = 1.0 if state else 0.0
        self._driver.start()

    def setChecked(self, checked: bool) -> None:  # type: ignore[override]
        was_blocked = self.signalsBlocked()
        super().setChecked(checked)
        if was_blocked:
            # First-frame / programmatic sync snaps cleanly without jarring animation
            self._sp.snap(1.0 if checked else 0.0)
            self.update()
        else:
            self._sp.target = 1.0 if checked else 0.0
            self._driver.start()

    def apply_theme(self, t: ThemeTokens) -> None:
        self._theme = t
        self.update()

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(40, 20)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        k = clamp(self._sp.value, 0.0, 1.0)
        on_col = self._accent_override or t.accent
        track_col = lerp_color(t.switch_off, on_col, k)
        if not self.isEnabled():
            track_col.setAlpha(110)

        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, track_col)

        # Crisp 1px outer rule
        border_col = lerp_color(t.border, on_col, k)
        p.setPen(QPen(border_col, 1.0))
        p.drawRect(0, 0, w - 1, h - 1)

        # Tiny Swiss mechanical slit indicator on left when ON
        if k > 0.4:
            slit = QColor("#FFFFFF")
            slit.setAlphaF((k - 0.4) / 0.6 * 0.85)
            p.fillRect(QRectF(7.0, 6.0, 1.5, h - 12.0), slit)

        # Sharp 14x14px square mechanical thumb
        thumb_w = 14.0
        thumb_x = lerp(3.0, float(w) - thumb_w - 3.0, k)
        thumb_col = QColor("#FFFFFF")
        p.fillRect(QRectF(thumb_x, 3.0, thumb_w, float(h) - 6.0), thumb_col)


# ── Swiss Segmented Control (LeiBox nav-bouncy-bar Spring Slide) ─────────────


class SwissSegmentedControl(QWidget):
    """Architectural horizontal segmented bar with LeiBox spring-gliding inverted active block."""

    changed = Signal(str)

    def __init__(
        self,
        options: List[Tuple[str, str]],
        theme: ThemeTokens,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._options = list(options)
        self._theme = theme
        self._selected_idx = 0
        self._hover_idx = -1

        self.setFixedHeight(34)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._driver = SpringDriver(self.update, parent=self)
        # LeiBox nav-bouncy-bar spring (crisp subtle bounce & settle)
        self._sp_pos = self._driver.add(0.0, stiffness=360.0, damping=30.0, precision=0.002)

    def value(self) -> str:
        if 0 <= self._selected_idx < len(self._options):
            return self._options[self._selected_idx][0]
        return ""

    def set_value(self, value: str, animate: bool = False) -> None:
        for i, (code, _lbl) in enumerate(self._options):
            if code == value:
                self._selected_idx = i
                if animate:
                    self._sp_pos.target = float(i)
                    self._driver.start()
                else:
                    self._sp_pos.snap(float(i))
                    self.update()
                return

    def apply_theme(self, t: ThemeTokens) -> None:
        self._theme = t
        self.update()

    def _index_at_x(self, x: float) -> int:
        n = len(self._options)
        if n <= 0 or self.width() <= 0:
            return -1
        seg_w = self.width() / float(n)
        return int(clamp(math.floor(x / seg_w), 0, n - 1))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        idx = self._index_at_x(event.position().x())
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.update()

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover_idx = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._index_at_x(event.position().x())
            if 0 <= idx < len(self._options) and idx != self._selected_idx:
                self._selected_idx = idx
                self._sp_pos.target = float(idx)
                self._driver.start()
                self.changed.emit(self._options[idx][0])
            event.accept()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        n = len(self._options)
        if n == 0:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        p.fillRect(QRectF(0, 0, w, h), QColor(t.segment_track))

        seg_w = (w - 2.0) / n

        # Subtle hover tint on inactive cell
        if 0 <= self._hover_idx < n and self._hover_idx != self._selected_idx:
            hx = 1.0 + self._hover_idx * seg_w
            p.fillRect(QRectF(hx, 1.0, seg_w, h - 2.0), QColor(t.hover_fill))

        # Internal 1px grid hairlines between segments
        hair = QColor(t.hairline)
        for i in range(1, n):
            gx = 1.0 + i * seg_w
            p.fillRect(QRectF(gx, 6.0, 1.0, h - 12.0), hair)

        # Spring-gliding solid high-contrast Swiss block
        pos = clamp(self._sp_pos.value, -0.06, float(n - 1) + 0.06)
        thumb_x = 2.0 + pos * seg_w
        thumb_w = seg_w - 2.0
        p.fillRect(QRectF(thumb_x, 2.0, thumb_w, h - 4.0), QColor(t.segment_thumb))
        # Subtle 2px Swiss Vermilion Red bottom accent strip on active block
        p.fillRect(QRectF(thumb_x, h - 4.0, thumb_w, 2.0), QColor(t.accent))

        # Draw crisp segment labels with live color interpolation
        for i, (_code, label) in enumerate(self._options):
            dist = abs(self._sp_pos.value - float(i))
            active_k = clamp(1.0 - dist, 0.0, 1.0)
            col = lerp_color(t.ink_secondary, t.segment_thumb_ink, active_k)
            f = QFont("Microsoft YaHei UI")
            f.setPixelSize(12)
            f.setWeight(QFont.Weight.Bold if active_k > 0.5 else QFont.Weight.Medium)
            p.setFont(f)
            p.setPen(col)
            cell = QRectF(1.0 + i * seg_w, 0.0, seg_w, h - 1.0)
            p.drawText(cell, Qt.AlignmentFlag.AlignCenter, label)

        # Outer 1px architectural frame
        p.setPen(QPen(QColor(t.border), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0))


# ── Swiss Effort Selector (LeiBox reasoning-effort-slider inspired) ──────────


class SwissEffortSelector(QWidget):
    """Tactile 4-stop thinking effort selector (关 / 低 / 中 / 高) with LeiBox spring thumb
    and live Swiss Vermilion intensity bars."""

    changed = Signal(str)

    _STOPS: List[Tuple[str, str, int, str]] = [
        ("off", "关", 0, "零思考 · 最低延迟"),
        ("low", "低", 1, "默认 · 速度与准确度兼顾"),
        ("medium", "中", 2, "均衡 · 适合长难句"),
        ("high", "高", 3, "深度推理 · 延迟较高"),
    ]

    def __init__(self, theme: ThemeTokens, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._index = 1  # default "low"
        self._hover_idx = -1

        self.setFixedHeight(34)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._driver = SpringDriver(self.update, parent=self)
        self._sp = self._driver.add(1.0, stiffness=360.0, damping=30.0, precision=0.002)

    def value(self) -> str:
        return self._STOPS[self._index][0]

    def set_value(self, code: str, animate: bool = False) -> None:
        for i, (c, _, _, _) in enumerate(self._STOPS):
            if c == code:
                self._index = i
                if animate:
                    self._sp.target = float(i)
                    self._driver.start()
                else:
                    self._sp.snap(float(i))
                    self.update()
                return

    def apply_theme(self, t: ThemeTokens) -> None:
        self._theme = t
        self.update()

    def _bar_width(self) -> float:
        # Left 210px = 4 tactile stops; remaining right = clean tabular hint
        return min(216.0, self.width() * 0.56)

    def _index_at_x(self, x: float) -> int:
        bw = self._bar_width()
        if x < 0 or x > bw:
            return -1
        return int(clamp(math.floor(x / (bw / 4.0)), 0, 3))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        idx = self._index_at_x(event.position().x())
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.setCursor(
                Qt.CursorShape.PointingHandCursor if idx >= 0 else Qt.CursorShape.ArrowCursor
            )
            self.update()

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover_idx = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._index_at_x(event.position().x())
            if idx >= 0 and idx != self._index:
                self._index = idx
                self._sp.target = float(idx)
                self._driver.start()
                self.changed.emit(self._STOPS[idx][0])
            event.accept()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        bw = self._bar_width()
        seg_w = (bw - 2.0) / 4.0

        # Track box
        p.fillRect(QRectF(0, 0, bw, h), QColor(t.segment_track))
        if 0 <= self._hover_idx < 4 and self._hover_idx != self._index:
            p.fillRect(QRectF(1.0 + self._hover_idx * seg_w, 1.0, seg_w, h - 2.0), QColor(t.hover_fill))

        # Spring-gliding solid thumb
        pos = clamp(self._sp.value, -0.05, 3.05)
        tx = 2.0 + pos * seg_w
        p.fillRect(QRectF(tx, 2.0, seg_w - 2.0, h - 4.0), QColor(t.segment_thumb))

        for i, (_code, label, bars, _hint) in enumerate(self._STOPS):
            dist = abs(self._sp.value - float(i))
            active_k = clamp(1.0 - dist, 0.0, 1.0)
            cx = 1.0 + i * seg_w
            txt_col = lerp_color(t.ink_secondary, t.segment_thumb_ink, active_k)

            f = QFont("Microsoft YaHei UI")
            f.setPixelSize(12)
            f.setWeight(QFont.Weight.Bold if active_k > 0.5 else QFont.Weight.Medium)
            p.setFont(f)
            p.setPen(txt_col)
            p.drawText(
                QRectF(cx, 0.0, seg_w - 14.0 if bars > 0 else seg_w, h),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

            # Mini vertical Swiss signal bars representing reasoning effort
            if bars > 0:
                bx0 = cx + seg_w - 15.0
                for b in range(3):
                    bh = 4.0 + b * 2.5
                    by = h / 2.0 + 4.5 - bh
                    lit = b < bars
                    if lit:
                        bar_col = QColor(t.accent) if active_k > 0.4 else QColor(t.ink_muted)
                    else:
                        bar_col = QColor(t.hairline)
                        bar_col.setAlpha(120)
                    p.fillRect(QRectF(bx0 + b * 3.5, by, 2.0, bh), bar_col)

        p.setPen(QPen(QColor(t.border), 1.0))
        p.drawRect(QRectF(0.5, 0.5, bw - 1.0, h - 1.0))

        # Right-side clean hint label
        hint = self._STOPS[self._index][3]
        hf = QFont("Microsoft YaHei UI")
        hf.setPixelSize(11)
        p.setFont(hf)
        p.setPen(QColor(t.ink_muted))
        p.drawText(
            QRectF(bw + 12.0, 0.0, max(0.0, w - bw - 12.0), h),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            hint,
        )


# ── Swiss Collapsible Accordion (LeiBox SpringDisclosure) ────────────────────


class SwissAccordion(QFrame):
    """Smooth spring-expanding architectural drawer with rotating chevron."""

    toggled = Signal(bool)

    def __init__(
        self,
        title: str,
        theme: ThemeTokens,
        expanded: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GridBlock")
        self._theme = theme
        self._title = title
        self._summary = ""
        self._expanded = expanded

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Custom-painted interactive header bar
        self._header = _AccordionHeader(title, theme, expanded, self)
        self._header.clicked.connect(self.toggle)
        outer.addWidget(self._header)

        # Clipped spring-animated body container
        self._clip = QWidget(self)
        self._clip.setObjectName("DrawerBody")
        self._clip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        clip_l = QVBoxLayout(self._clip)
        clip_l.setContentsMargins(0, 0, 0, 0)
        clip_l.setSpacing(0)

        self._body = QWidget(self._clip)
        self._body.setObjectName("DrawerBody")
        clip_l.addWidget(self._body)
        outer.addWidget(self._clip)

        self._driver = SpringDriver(self._on_frame, parent=self, on_settled=self._on_settled)
        self._sp_h = self._driver.add(
            1.0 if expanded else 0.0,
            stiffness=340.0,
            damping=34.0,
            precision=0.004,
        )

        if not expanded:
            self._clip.setMaximumHeight(0)
            self._clip.setVisible(False)

    @property
    def body(self) -> QWidget:
        return self._body

    def is_expanded(self) -> bool:
        return self._expanded

    def set_title(self, text: str) -> None:
        self._title = text
        self._header.set_title(text)

    def set_summary(self, text: str) -> None:
        self._summary = text
        self._header.set_summary(text)

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self._header.apply_theme(theme)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded, animate=True)

    def refresh_layout(self) -> None:
        """Recompute body size after dynamic form fields are shown/hidden."""
        if self._body.layout() is not None:
            self._body.layout().invalidate()
            self._body.layout().activate()
        self._body.adjustSize()
        self._body.updateGeometry()
        if self._expanded and not self._driver.is_running:
            self._clip.setVisible(True)
            self._clip.setMaximumHeight(16777215)
        self._clip.updateGeometry()
        self.updateGeometry()

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        self._expanded = expanded
        self._header.set_expanded(expanded, animate=animate)
        if self._body.layout() is not None:
            self._body.layout().activate()
        target_h = max(1, self._body.sizeHint().height())

        if not animate:
            self._driver.stop()
            self._sp_h.snap(1.0 if expanded else 0.0)
            if expanded:
                self._clip.setVisible(True)
                self._clip.setMaximumHeight(16777215)
            else:
                self._clip.setMaximumHeight(0)
                self._clip.setVisible(False)
            self._clip.updateGeometry()
            self.updateGeometry()
            self.toggled.emit(expanded)
            return

        if expanded:
            self._clip.setVisible(True)
            if self._clip.maximumHeight() > target_h:
                self._clip.setMaximumHeight(0)
            self._sp_h.target = 1.0
        else:
            self._clip.setMaximumHeight(self._clip.height())
            self._sp_h.target = 0.0
        self._driver.start()
        self.toggled.emit(expanded)

    def _on_frame(self) -> None:
        target_h = max(1, self._body.sizeHint().height())
        frac = clamp(self._sp_h.value, 0.0, 1.0)
        self._clip.setMaximumHeight(int(round(target_h * frac)))

    def _on_settled(self) -> None:
        if self._expanded:
            self._clip.setMaximumHeight(16777215)
        else:
            self._clip.setMaximumHeight(0)
            self._clip.setVisible(False)


class _AccordionHeader(QWidget):
    clicked = Signal()

    def __init__(self, title: str, theme: ThemeTokens, expanded: bool, parent: QWidget) -> None:
        super().__init__(parent)
        self._title = title
        self._summary = ""
        self._theme = theme
        self._expanded = expanded
        self._hovered = False

        self.setFixedHeight(44)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._driver = SpringDriver(self.update, parent=self)
        self._sp_angle = self._driver.add(90.0 if expanded else 0.0, stiffness=320.0, damping=30.0, precision=0.5)

    def set_title(self, text: str) -> None:
        self._title = text
        self.update()

    def set_summary(self, text: str) -> None:
        self._summary = text
        self.update()

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        self._expanded = expanded
        deg = 90.0 if expanded else 0.0
        if animate:
            self._sp_angle.target = deg
            self._driver.start()
        else:
            self._sp_angle.snap(deg)
            self.update()

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        if self._hovered:
            p.fillRect(QRectF(0, 0, w, h), QColor(t.hover_fill))

        # Left 3px Swiss Red bar when expanded
        if self._expanded:
            p.fillRect(QRectF(0, 0, 3.0, h), QColor(t.accent))

        # Rotating geometric chevron on left
        p.save()
        p.translate(20.0, h / 2.0)
        p.rotate(self._sp_angle.value)
        p.setPen(
            QPen(
                QColor(t.accent if self._expanded else t.ink),
                1.6,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.FlatCap,
                Qt.PenJoinStyle.MiterJoin,
            )
        )
        p.drawLine(QPointF(-2.2, -4.0), QPointF(2.5, 0.0))
        p.drawLine(QPointF(2.5, 0.0), QPointF(-2.2, 4.0))
        p.restore()

        # Title
        tf = QFont("Microsoft YaHei UI")
        tf.setPixelSize(13)
        tf.setWeight(QFont.Weight.Bold)
        p.setFont(tf)
        p.setPen(QColor(t.ink))
        p.drawText(QRectF(36.0, 0.0, w * 0.55, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._title)

        # Right-side summary
        if self._summary:
            sf = QFont("Microsoft YaHei UI")
            sf.setPixelSize(11)
            p.setFont(sf)
            p.setPen(QColor(t.ink_muted))
            p.drawText(
                QRectF(w * 0.45, 0.0, w * 0.55 - 16.0, h),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._summary,
            )

        # Bottom hairline when expanded
        if self._expanded:
            p.fillRect(QRectF(0, h - 1.0, w, 1.0), QColor(t.hairline))


# ── Swiss Navigation Index Rail (LeiBox nav-bouncy-bar Vertical Spring) ──────


class SwissNavRail(QWidget):
    """Minimalist numbered Swiss index navigation with spring-gliding Vermilion Red indicator."""

    current_changed = Signal(int)

    ITEM_H = 40

    def __init__(
        self,
        items: List[Tuple[str, str]],  # (index_tag, label)
        theme: ThemeTokens,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._items = list(items)
        self._theme = theme
        self._current = 0
        self._hover = -1

        self.setFixedHeight(len(self._items) * self.ITEM_H)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._driver = SpringDriver(self.update, parent=self)
        self._sp_y = self._driver.add(0.0, stiffness=340.0, damping=30.0, precision=0.15)

    def set_current(self, index: int, animate: bool = True) -> None:
        if index < 0 or index >= len(self._items):
            return
        self._current = index
        target_y = float(index * self.ITEM_H)
        if animate:
            self._sp_y.target = target_y
            self._driver.start()
        else:
            self._sp_y.snap(target_y)
            self.update()

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self.update()

    def _idx_at_y(self, y: float) -> int:
        idx = int(y // self.ITEM_H)
        return idx if 0 <= idx < len(self._items) else -1

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        idx = self._idx_at_y(event.position().y())
        if idx != self._hover:
            self._hover = idx
            self.update()

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._idx_at_y(event.position().y())
            if idx >= 0 and idx != self._current:
                self.set_current(idx, animate=True)
                self.current_changed.emit(idx)
            event.accept()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        active_y = self._sp_y.value

        # Active sliding highlight surface + crisp 3px Swiss Vermilion Red left bar
        p.fillRect(QRectF(0.0, active_y, w, float(self.ITEM_H)), QColor(t.surface))
        p.fillRect(QRectF(0.0, active_y, 3.0, float(self.ITEM_H)), QColor(t.accent))

        for i, (num, label) in enumerate(self._items):
            y = float(i * self.ITEM_H)
            is_active = i == self._current
            if i == self._hover and not is_active:
                p.fillRect(QRectF(0.0, y, w, float(self.ITEM_H)), QColor(t.hover_fill))

            # Monospace index number (01, 02, 03, 04)
            nf = QFont("Cascadia Mono")
            nf.setPixelSize(11)
            nf.setWeight(QFont.Weight.Bold)
            p.setFont(nf)
            p.setPen(QColor(t.accent if is_active else t.ink_muted))
            p.drawText(
                QRectF(16.0, y, 26.0, float(self.ITEM_H)),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                num,
            )

            # Label
            lf = QFont("Microsoft YaHei UI")
            lf.setPixelSize(13)
            lf.setWeight(QFont.Weight.Bold if is_active else QFont.Weight.Medium)
            p.setFont(lf)
            p.setPen(QColor(t.ink if is_active else t.ink_secondary))
            p.drawText(
                QRectF(44.0, y, w - 52.0, float(self.ITEM_H)),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )


# ── Dot-Matrix Micro Status Indicator (LeiBox dot-status inspired) ───────────


class DotMatrixPulse(QWidget):
    """3x3 micro Swiss LED dot-matrix status indicator (0% CPU when idle/complete)."""

    _RING_ORDER = [0, 1, 2, 5, 8, 7, 6, 3]

    def __init__(self, theme: ThemeTokens, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._state = "idle"  # idle | active | loading | done | cached | error
        self._phase = 0
        self.setFixedSize(11, 11)

        self._timer = QTimer(self)
        self._timer.setInterval(85)
        self._timer.timeout.connect(self._tick)

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self.update()

    def set_state(self, state: str) -> None:
        self._state = state
        if state == "loading":
            if not self._timer.isActive():
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 1) % len(self._RING_ORDER)
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        # 3x3 cells (2px square + 2px gap -> 10px total inside 11x11)
        for idx in range(9):
            r, c = divmod(idx, 3)
            x = 1 + c * 4
            y = 1 + r * 4

            if self._state == "loading":
                if idx == 4:
                    col = QColor(t.accent)
                else:
                    ring_pos = self._RING_ORDER.index(idx)
                    dist = (self._phase - ring_pos) % len(self._RING_ORDER)
                    col = QColor(t.accent)
                    col.setAlphaF(1.0 if dist == 0 else (0.55 if dist == 1 else (0.25 if dist == 2 else 0.12)))
            elif self._state == "active":
                col = QColor(t.accent) if idx in (1, 3, 4, 5, 7) else QColor(t.hairline)
            elif self._state == "done":
                col = QColor(t.green) if idx in (0, 2, 4, 6, 8, 1, 3, 5, 7) else QColor(t.hairline)
                if idx in (0, 2, 6, 8):
                    col.setAlphaF(0.35)
            elif self._state == "cached":
                col = QColor(t.amber) if idx in (1, 3, 4, 5, 7) else QColor(t.hairline)
            elif self._state == "error":
                col = QColor(t.red) if idx in (0, 2, 4, 6, 8) else QColor(t.hairline)
            else:  # idle
                col = QColor(t.ink_muted) if idx == 4 else QColor(t.hairline)

            p.fillRect(x, y, 2, 2, col)


# ── Hotkey Recorder Input ────────────────────────────────────────────────────


class HotkeyRecorderEdit(QLineEdit):
    """Monospace Swiss shortcut recorder. Focus pauses global hotkeys."""

    hotkey_captured = Signal(str)
    recording_active = Signal(bool)

    _QT_SPECIAL = {
        Qt.Key.Key_Space: "Space",
        Qt.Key.Key_Tab: "Tab",
        Qt.Key.Key_Return: "Enter",
        Qt.Key.Key_Enter: "Enter",
        Qt.Key.Key_Insert: "Insert",
        Qt.Key.Key_Delete: "Delete",
        Qt.Key.Key_Home: "Home",
        Qt.Key.Key_End: "End",
        Qt.Key.Key_PageUp: "PageUp",
        Qt.Key.Key_PageDown: "PageDown",
        Qt.Key.Key_Up: "Up",
        Qt.Key.Key_Down: "Down",
        Qt.Key.Key_Left: "Left",
        Qt.Key.Key_Right: "Right",
        Qt.Key.Key_QuoteLeft: "`",
        Qt.Key.Key_Minus: "-",
        Qt.Key.Key_Equal: "=",
        Qt.Key.Key_BracketLeft: "[",
        Qt.Key.Key_BracketRight: "]",
        Qt.Key.Key_Backslash: "\\",
        Qt.Key.Key_Semicolon: ";",
        Qt.Key.Key_Apostrophe: "'",
        Qt.Key.Key_Comma: ",",
        Qt.Key.Key_Period: ".",
        Qt.Key.Key_Slash: "/",
    }

    def __init__(self, initial: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(initial, parent)
        self.setReadOnly(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setPlaceholderText("点击按下组合键")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedWidth(136)
        self.setStyleSheet(f"font-family: {MONO_STACK}; font-weight: 700; font-size: 12px;")

    def focusInEvent(self, event) -> None:  # type: ignore[override]
        super().focusInEvent(event)
        self.recording_active.emit(True)

    def focusOutEvent(self, event) -> None:  # type: ignore[override]
        super().focusOutEvent(event)
        self.recording_active.emit(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        key = event.key()
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
            Qt.Key.Key_unknown,
        ):
            return
        if key == Qt.Key.Key_Escape:
            self.clearFocus()
            return

        mods = event.modifiers()
        parts: list[str] = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if mods & Qt.KeyboardModifier.MetaModifier:
            parts.append("Win")

        key_name = ""
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            key_name = chr(key)
        elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            key_name = f"F{key - Qt.Key.Key_F1 + 1}"
        elif key in self._QT_SPECIAL:
            key_name = self._QT_SPECIAL[key]

        if not key_name or (not parts and not key_name.startswith("F")):
            return

        parts.append(key_name)
        combo = "+".join(parts)
        self.setText(combo)
        self.hotkey_captured.emit(combo)
        event.accept()


# ── Swiss Translation Result Block ───────────────────────────────────────────


class ServiceResultCard(QFrame):
    """Minimalist Swiss translation output block with DotMatrixPulse telemetry and sharp borders."""

    retry_requested = Signal(str)

    def __init__(
        self,
        service: ServiceProfile,
        theme: ThemeTokens,
        font_size: int = 14,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.service_id = service.id
        self._service = service
        self._theme = theme
        self._font_size = font_size
        self._text = ""

        self._copy_timer = QTimer(self)
        self._copy_timer.setSingleShot(True)
        self._copy_timer.timeout.connect(self._reset_copy_icon)

        self.setObjectName("ResultCard")
        self._build_ui()
        self.apply_theme(theme, font_size)

    def _build_ui(self) -> None:
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 9, 12, 11)
        v.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(7)

        self._matrix = DotMatrixPulse(self._theme, self)

        self._title_lbl = QLabel(self._service.name, self)
        self._title_lbl.setObjectName("CardTitle")

        self._meta_lbl = QLabel(self._service.short_meta(), self)
        self._meta_lbl.setObjectName("CardMeta")

        self._status_lbl = QLabel("…", self)
        self._status_lbl.setObjectName("CardStatus")

        self._retry_btn = QPushButton(self)
        self._retry_btn.setObjectName("CardIconBtn")
        self._retry_btn.setFixedSize(22, 22)
        self._retry_btn.setToolTip("重新翻译")
        self._retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._retry_btn.clicked.connect(lambda: self.retry_requested.emit(self.service_id))

        self._copy_btn = QPushButton(self)
        self._copy_btn.setObjectName("CardIconBtn")
        self._copy_btn.setFixedSize(22, 22)
        self._copy_btn.setToolTip("复制译文")
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.setEnabled(False)
        self._copy_btn.clicked.connect(self._copy)

        hdr.addWidget(self._matrix)
        hdr.addWidget(self._title_lbl)
        hdr.addWidget(self._meta_lbl)
        hdr.addStretch(1)
        hdr.addWidget(self._status_lbl)
        hdr.addWidget(self._retry_btn)
        hdr.addWidget(self._copy_btn)
        v.addLayout(hdr)

        self._body = QLabel("正在连接…", self)
        self._body.setObjectName("CardBody")
        self._body.setWordWrap(True)
        self._body.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        v.addWidget(self._body)

    def apply_theme(self, t: ThemeTokens, font_size: int) -> None:
        self._theme = t
        self._font_size = font_size
        self._matrix.apply_theme(t)
        self.setStyleSheet(
            f"""
            QFrame#ResultCard {{
                background-color: {t.popup_card};
                border: 1px solid {t.hairline};
                border-radius: 0px;
            }}
            QLabel#CardTitle {{
                color: {t.ink};
                font-weight: 700;
                font-size: 12px;
                background: transparent;
            }}
            QLabel#CardMeta {{
                color: {t.ink_muted};
                font-family: {MONO_STACK};
                font-size: 10.5px;
                background: transparent;
            }}
            QLabel#CardStatus {{
                color: {t.ink_muted};
                font-family: {MONO_STACK};
                font-size: 10.5px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#CardBody {{
                color: {t.ink};
                font-family: {FONT_STACK};
                font-size: {font_size}px;
                background: transparent;
            }}
            QPushButton#CardIconBtn {{
                background: transparent;
                border: none;
                border-radius: 0px;
            }}
            QPushButton#CardIconBtn:hover {{
                background: {t.hover_fill};
            }}
            """
        )
        self._retry_btn.setIcon(render_icon("refresh", t.ink_muted, 13))
        self._copy_btn.setIcon(render_icon("copy", t.ink_muted, 13))

    def set_loading(self) -> None:
        self._text = ""
        self._copy_btn.setEnabled(False)
        self._reset_copy_icon()
        self._matrix.set_state("loading")
        self._status_lbl.setText("RUN")
        self._body.setStyleSheet(
            f'color: {self._theme.ink_muted}; font-family: {FONT_STACK}; font-size: {self._font_size - 1}px; background: transparent;'
        )
        self._body.setText("正在生成译文…")

    def set_streaming(self, text: str) -> None:
        self._text = text
        self._copy_btn.setEnabled(bool(text.strip()))
        self._matrix.set_state("loading")
        self._body.setStyleSheet(
            f'color: {self._theme.ink}; font-family: {FONT_STACK}; font-size: {self._font_size}px; background: transparent;'
        )
        self._body.setText(text)

    def set_completed(self, text: str, from_cache: bool, elapsed_ms: int) -> None:
        self._text = text
        self._copy_btn.setEnabled(bool(text.strip()))
        if from_cache:
            self._matrix.set_state("cached")
            self._status_lbl.setText("CACHE")
        else:
            self._matrix.set_state("done")
            self._status_lbl.setText(f"{elapsed_ms / 1000.0:.2f}s" if elapsed_ms > 0 else "OK")
        self._body.setStyleSheet(
            f'color: {self._theme.ink}; font-family: {FONT_STACK}; font-size: {self._font_size}px; background: transparent;'
        )
        self._body.setText(text)

    def set_error(self, message: str) -> None:
        self._text = ""
        self._copy_btn.setEnabled(False)
        self._matrix.set_state("error")
        self._status_lbl.setText("ERR")
        self._body.setStyleSheet(
            f'color: {self._theme.red}; font-family: {FONT_STACK}; font-size: {self._font_size - 1}px; background: transparent;'
        )
        self._body.setText(message)

    def _copy(self) -> None:
        if not self._text:
            return
        QApplication.clipboard().setText(self._text)
        self._copy_btn.setIcon(render_icon("check", self._theme.green, 13))
        self._copy_timer.start(1200)

    def _reset_copy_icon(self) -> None:
        self._copy_btn.setIcon(render_icon("copy", self._theme.ink_muted, 13))
