"""Swiss International Style Pot & Hover Floating Translation Window.

- Hover mode: razor-clean non-activating panel right below mouse cursor
- Pot mode: draggable interactive panel with editable source, custom SwissDropdown API & language switchers,
  clipboard listen, screenshot OCR trigger, and parallel ServiceResultCards
- Smooth LeiBox Expo-Out entrance fade without stealing focus in Hover mode
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.config import TARGET_LANGUAGES, AppConfig, ServiceProfile
from .icons import render_icon
from .motion import SpringDriver, clamp
from .theme import FONT_STACK, MONO_STACK, ThemeTokens, get_theme
from .widgets import ServiceResultCard, SwissDropdown


class _SourceTextEdit(QPlainTextEdit):
    submit_requested = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.submit_requested.emit()
                event.accept()
                return
        super().keyPressEvent(event)


class TranslateWindow(QWidget):
    translate_requested = Signal(str)
    retry_service_requested = Signal(str, str)
    service_switched = Signal(str)
    target_language_changed = Signal(str)
    clipboard_listen_toggled = Signal(bool)
    screenshot_requested = Signal()
    open_settings_requested = Signal()
    closed_by_user = Signal()

    CURSOR_OFFSET_Y = 20
    COMPACT_WIDTH = 416
    FULL_WIDTH = 468

    def __init__(self, config: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._config = config.clone()
        self._theme = get_theme(config.theme)
        self._is_pinned = False
        self._is_compact = True
        self._is_auto_select = False
        self._anchor_pos = QPoint(400, 300)
        self._source_text = ""
        self._cards: Dict[str, ServiceResultCard] = {}
        self._drag_offset: Optional[QPoint] = None
        self._syncing = False

        self._apply_window_flags(interactive=False)

        # Subtle LeiBox entrance spring (opacity 0.15 -> 1.0)
        self._enter_driver = SpringDriver(self._on_enter_frame, parent=self)
        self._sp_alpha = self._enter_driver.add(1.0, stiffness=440.0, damping=36.0, precision=0.01)

        self._build_ui()
        self.apply_theme(self._theme, self._config.font_size)
        self.sync_controls(self._config)

    def _apply_window_flags(self, interactive: bool) -> None:
        was_visible = self.isVisible()
        if interactive:
            flags = (
                Qt.WindowType.Tool
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
            )
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        else:
            flags = (
                Qt.WindowType.ToolTip
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.WindowDoesNotAcceptFocus
            )
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowFlags(flags)
        if was_visible:
            self.show()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._shell = QFrame(self)
        self._shell.setObjectName("TranslateShell")

        shell_v = QVBoxLayout(self._shell)
        shell_v.setContentsMargins(0, 0, 0, 0)
        shell_v.setSpacing(0)

        # Top 2px Swiss Vermilion Red accent line
        self._top_accent = QFrame(self._shell)
        self._top_accent.setObjectName("TopAccentBar")
        self._top_accent.setFixedHeight(2)
        shell_v.addWidget(self._top_accent)

        body = QWidget(self._shell)
        body.setObjectName("PopupBody")
        v = QVBoxLayout(body)
        v.setContentsMargins(12, 9, 12, 12)
        v.setSpacing(8)

        # ── Top Draggable Swiss Header Bar ──
        self._header_bar = QFrame(body)
        self._header_bar.setObjectName("HeaderBar")
        self._header_bar.installEventFilter(self)
        hdr = QHBoxLayout(self._header_bar)
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(6)

        self._mode_badge = QLabel("HOVER", self._header_bar)
        self._mode_badge.setObjectName("ModeBadge")

        self._service_combo = SwissDropdown(self._theme, editable=False, compact=True, parent=self._header_bar)
        self._service_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._service_combo.setMinimumWidth(132)
        self._service_combo.setToolTip("快速切换已保存的翻译服务")
        self._service_combo.currentIndexChanged.connect(self._on_service_combo_changed)

        self._pin_btn = self._make_icon_btn("置顶并展开完整翻译面板", checkable=True)
        self._pin_btn.clicked.connect(self._on_pin_toggled)

        self._clip_btn = self._make_icon_btn("剪贴板监听（Ctrl+C 自动翻译）", checkable=True)
        self._clip_btn.clicked.connect(self._on_clip_toggled)

        self._ocr_btn = self._make_icon_btn("截图 OCR 翻译", checkable=False)
        self._ocr_btn.clicked.connect(self.screenshot_requested.emit)

        self._settings_btn = self._make_icon_btn("设置中心", checkable=False)
        self._settings_btn.clicked.connect(self.open_settings_requested.emit)

        self._close_btn = self._make_icon_btn("关闭 (Esc)", checkable=False)
        self._close_btn.clicked.connect(self._on_close_clicked)

        hdr.addWidget(self._mode_badge)
        hdr.addWidget(self._service_combo, 1)
        hdr.addWidget(self._pin_btn)
        hdr.addWidget(self._clip_btn)
        hdr.addWidget(self._ocr_btn)
        hdr.addWidget(self._settings_btn)
        hdr.addWidget(self._close_btn)
        v.addWidget(self._header_bar)

        # ── Compact Hover Source Preview ──
        self._compact_source_lbl = QLabel("", body)
        self._compact_source_lbl.setObjectName("CompactSource")
        self._compact_source_lbl.setWordWrap(True)
        v.addWidget(self._compact_source_lbl)

        # ── Full Pot Interactive Source & Language Bar ──
        self._full_input_panel = QWidget(body)
        self._full_input_panel.setObjectName("FullInputPanel")
        fi_v = QVBoxLayout(self._full_input_panel)
        fi_v.setContentsMargins(0, 0, 0, 0)
        fi_v.setSpacing(7)

        self._source_edit = _SourceTextEdit(self._full_input_panel)
        self._source_edit.setObjectName("SourceEdit")
        self._source_edit.setPlaceholderText("输入或粘贴文本，按 Ctrl+Enter 立即翻译…")
        self._source_edit.setFixedHeight(74)
        self._source_edit.submit_requested.connect(self._on_submit_source)
        fi_v.addWidget(self._source_edit)

        lang_row = QHBoxLayout()
        lang_row.setContentsMargins(0, 0, 0, 0)
        lang_row.setSpacing(6)

        auto_lbl = QLabel("AUTO →", self._full_input_panel)
        auto_lbl.setObjectName("LangArrow")

        self._lang_combo = SwissDropdown(self._theme, editable=False, compact=True, parent=self._full_input_panel)
        self._lang_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for code, label in TARGET_LANGUAGES:
            self._lang_combo.addItem(label, code)
        self._lang_combo.currentIndexChanged.connect(self._on_lang_changed)

        self._copy_src_btn = self._make_icon_btn("复制原文", checkable=False)
        self._copy_src_btn.clicked.connect(
            lambda: QApplication.clipboard().setText(self._source_edit.toPlainText().strip())
        )

        self._clear_src_btn = QPushButton("清空", self._full_input_panel)
        self._clear_src_btn.setObjectName("PopupSubtleBtn")
        self._clear_src_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_src_btn.clicked.connect(self._source_edit.clear)

        self._go_btn = QPushButton("翻译", self._full_input_panel)
        self._go_btn.setObjectName("PopupPrimaryBtn")
        self._go_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._go_btn.clicked.connect(self._on_submit_source)

        lang_row.addWidget(auto_lbl)
        lang_row.addWidget(self._lang_combo, 1)
        lang_row.addWidget(self._copy_src_btn)
        lang_row.addWidget(self._clear_src_btn)
        lang_row.addWidget(self._go_btn)
        fi_v.addLayout(lang_row)

        v.addWidget(self._full_input_panel)

        # ── Parallel Result Cards Scroll Area ──
        self._results_scroll = QScrollArea(body)
        self._results_scroll.setObjectName("ResultsScroll")
        self._results_scroll.setWidgetResizable(True)
        self._results_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._results_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._results_container = QWidget()
        self._results_container.setObjectName("ResultsContainer")
        self._results_layout = QVBoxLayout(self._results_container)
        self._results_layout.setContentsMargins(0, 0, 0, 0)
        self._results_layout.setSpacing(6)
        self._results_scroll.setWidget(self._results_container)
        v.addWidget(self._results_scroll)

        shell_v.addWidget(body)
        outer.addWidget(self._shell)

    def _on_enter_frame(self) -> None:
        self.setWindowOpacity(clamp(self._sp_alpha.value, 0.0, 1.0))

    def _play_entrance(self) -> None:
        self._sp_alpha.snap(0.18)
        self._sp_alpha.target = 1.0
        self.setWindowOpacity(0.18)
        self._enter_driver.start()

    def _make_icon_btn(self, tooltip: str, checkable: bool) -> QPushButton:
        btn = QPushButton(self._header_bar)
        btn.setObjectName("IconToolBtn")
        btn.setFixedSize(26, 26)
        btn.setIconSize(QSize(13, 13))
        btn.setCheckable(checkable)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _refresh_toolbar_icons(self) -> None:
        t = self._theme
        self._pin_btn.setIcon(
            render_icon("pin_filled" if self._pin_btn.isChecked() else "pin",
                        t.accent if self._pin_btn.isChecked() else t.ink_muted, 13)
        )
        self._clip_btn.setIcon(
            render_icon("clipboard", t.accent if self._clip_btn.isChecked() else t.ink_muted, 13)
        )
        self._ocr_btn.setIcon(render_icon("screenshot", t.ink_muted, 13))
        self._settings_btn.setIcon(render_icon("settings", t.ink_muted, 13))
        self._close_btn.setIcon(render_icon("close", t.ink_muted, 12))
        self._copy_src_btn.setIcon(render_icon("copy", t.ink_muted, 12))

    def apply_theme(self, t: ThemeTokens, font_size: int = 14) -> None:
        self._theme = t
        self._config.font_size = font_size
        self._shell.setStyleSheet(
            f"""
            QFrame#TranslateShell {{
                background-color: {t.popup_bg};
                border: 1px solid {t.popup_border};
                border-radius: 0px;
                font-family: {FONT_STACK};
            }}
            QFrame#TopAccentBar {{
                background-color: {t.accent};
                border: none;
            }}
            QWidget#PopupBody, QFrame#HeaderBar, QWidget#FullInputPanel, QWidget#ResultsContainer {{
                background: transparent;
                border: none;
            }}
            QScrollArea#ResultsScroll {{
                background: transparent;
                border: none;
            }}
            QLabel#ModeBadge {{
                color: {t.ink_invert};
                background-color: {t.ink};
                border: none;
                border-radius: 0px;
                padding: 4px 7px;
                font-family: {MONO_STACK};
                font-size: 10px;
                font-weight: 700;
            }}
            QLabel#CompactSource {{
                color: {t.ink_muted};
                background-color: {t.surface_alt};
                border-left: 2px solid {t.border};
                padding: 5px 8px;
                font-size: 11.5px;
            }}
            QLabel#LangArrow {{
                color: {t.ink_muted};
                font-family: {MONO_STACK};
                font-size: 10.5px;
                font-weight: 700;
                background: transparent;
            }}
            QPlainTextEdit#SourceEdit {{
                background-color: {t.input_bg};
                color: {t.ink};
                border: 1px solid {t.border};
                border-radius: 0px;
                padding: 6px 8px;
                font-family: {FONT_STACK};
                font-size: 13px;
                selection-background-color: {t.accent};
                selection-color: #FFFFFF;
            }}
            QPlainTextEdit#SourceEdit:focus {{
                border: 1px solid {t.border_strong};
                border-left: 2px solid {t.accent};
            }}
            QPushButton#IconToolBtn {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 0px;
            }}
            QPushButton#IconToolBtn:hover {{
                background-color: {t.hover_fill};
                border-color: {t.hairline};
            }}
            QPushButton#IconToolBtn:checked {{
                background-color: {t.accent_soft};
                border-color: {t.accent};
            }}
            QPushButton#PopupSubtleBtn {{
                background: {t.surface};
                color: {t.ink_secondary};
                border: 1px solid {t.border};
                border-radius: 0px;
                padding: 4px 9px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#PopupSubtleBtn:hover {{
                background: {t.ink};
                color: {t.ink_invert};
                border-color: {t.ink};
            }}
            QPushButton#PopupPrimaryBtn {{
                background: {t.ink};
                color: {t.ink_invert};
                border: 1px solid {t.ink};
                border-radius: 0px;
                padding: 4px 12px;
                font-size: 12px;
                font-weight: 700;
            }}
            QPushButton#PopupPrimaryBtn:hover {{
                background: {t.accent};
                border-color: {t.accent};
                color: #FFFFFF;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {t.border};
                border-radius: 0px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent;
                height: 0px;
            }}
            """
        )
        self._service_combo.apply_theme(t)
        self._lang_combo.apply_theme(t)
        self._refresh_toolbar_icons()
        for card in self._cards.values():
            card.apply_theme(t, font_size)

    def sync_controls(self, config: AppConfig) -> None:
        self._config = config.clone()
        self._syncing = True
        try:
            self._clip_btn.setChecked(config.clipboard_listen)
            self._service_combo.clear()
            active = config.get_active_service()
            if active is not None:
                active_idx = 0
                for i, svc in enumerate(config.services):
                    self._service_combo.addItem(svc.name, svc.id)
                    if svc.id == active.id:
                        active_idx = i
                self._service_combo.setCurrentIndex(active_idx)

            lidx = self._lang_combo.findData(config.target_language)
            if lidx >= 0:
                self._lang_combo.setCurrentIndex(lidx)
        finally:
            self._syncing = False
        self._refresh_toolbar_icons()

    @property
    def is_pinned(self) -> bool:
        return self._is_pinned

    @property
    def is_compact_hover(self) -> bool:
        return self._is_compact and not self._is_pinned and not self._is_auto_select

    @property
    def is_auto_select(self) -> bool:
        return self._is_auto_select and not self._is_pinned

    def is_cursor_in_safe_zone(self, global_pos: QPoint) -> bool:
        """Keep hover popup alive while cursor is over popup or traveling down from anchor."""
        if not self.isVisible():
            return False
        geo = self.frameGeometry()
        expanded = geo.adjusted(-16, -16, 16, 16)
        if expanded.contains(global_pos):
            return True
        # Safe downward corridor between anchor cursor and popup top edge
        if (
            min(self._anchor_pos.x(), geo.left()) - 20
            <= global_pos.x()
            <= max(self._anchor_pos.x(), geo.right()) + 20
            and min(self._anchor_pos.y(), geo.top()) - 14
            <= global_pos.y()
            <= geo.top() + 8
        ):
            return True
        return False

    def _rebuild_cards(self, services: List[ServiceProfile]) -> None:
        self._cards.clear()
        while self._results_layout.count():
            item = self._results_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        for svc in services:
            card = ServiceResultCard(
                svc, self._theme, self._config.font_size, self._results_container
            )
            card.retry_requested.connect(
                lambda sid: self.retry_service_requested.emit(sid, self._source_text)
            )
            self._results_layout.addWidget(card)
            self._cards[svc.id] = card

    def show_hover_translation(
        self,
        anchor_pos: QPoint,
        source_text: str,
        engine: str,
        services: List[ServiceProfile],
        show_source: bool = True,
    ) -> None:
        was_hidden = not self.isVisible()
        self._anchor_pos = QPoint(anchor_pos)
        self._source_text = source_text
        self._is_auto_select = False
        self._is_compact = not self._is_pinned

        if self._is_compact:
            self._apply_window_flags(interactive=False)
            self._full_input_panel.setVisible(False)
            self._mode_badge.setText("OCR" if engine == "OCR" else "HOVER")
            if show_source and source_text.strip():
                preview = source_text.replace("\n", " ").strip()
                if len(preview) > 90:
                    preview = preview[:88] + "…"
                self._compact_source_lbl.setText(preview)
                self._compact_source_lbl.setVisible(True)
            else:
                self._compact_source_lbl.setVisible(False)
        else:
            self._source_edit.setPlainText(source_text)

        self._rebuild_cards(services)
        for card in self._cards.values():
            card.set_loading()

        self._reflow_and_position(reposition=not self._is_pinned)
        self.show()
        self.raise_()
        if was_hidden:
            self._play_entrance()

    def show_selection_popup(
        self,
        anchor_pos: QPoint,
        source_text: str,
        services: List[ServiceProfile],
        show_source: bool = True,
    ) -> None:
        """Compact non-activating popup right below cursor for automatic mouse text selection."""
        was_hidden = not self.isVisible()
        self._anchor_pos = QPoint(anchor_pos)
        self._source_text = source_text
        self._is_auto_select = not self._is_pinned
        self._is_compact = not self._is_pinned

        if self._is_compact:
            self._apply_window_flags(interactive=False)
            self._full_input_panel.setVisible(False)
            self._mode_badge.setText("SELECT")
            if show_source and source_text.strip():
                preview = source_text.replace("\n", " ").strip()
                if len(preview) > 120:
                    preview = preview[:118] + "…"
                self._compact_source_lbl.setText(preview)
                self._compact_source_lbl.setVisible(True)
            else:
                self._compact_source_lbl.setVisible(False)
        else:
            self._source_edit.setPlainText(source_text)

        self._rebuild_cards(services)
        for card in self._cards.values():
            card.set_loading()

        self._reflow_and_position(reposition=not self._is_pinned)
        self.show()
        self.raise_()
        if was_hidden:
            self._play_entrance()

    def show_full_mode(
        self,
        anchor_pos: QPoint,
        source_text: str,
        mode_label: str,
        services: List[ServiceProfile],
        focus_input: bool = False,
    ) -> None:
        was_hidden = not self.isVisible()
        self._anchor_pos = QPoint(anchor_pos)
        self._source_text = source_text
        self._is_auto_select = False
        self._is_compact = False
        self._apply_window_flags(interactive=True)

        tag_map = {
            "划词": "SELECT",
            "划词翻译": "SELECT",
            "选中翻译": "SELECT",
            "截图 OCR": "OCR",
            "输入": "INPUT",
            "输入翻译": "INPUT",
            "剪贴板": "CLIP",
        }
        self._mode_badge.setText(tag_map.get(mode_label, mode_label.upper()[:6]))
        self._compact_source_lbl.setVisible(False)
        self._full_input_panel.setVisible(True)
        self._source_edit.setPlainText(source_text)

        self._rebuild_cards(services)
        if source_text.strip():
            for card in self._cards.values():
                card.set_loading()
        else:
            for card in self._cards.values():
                card.set_completed("在上方输入文本，按 Ctrl+Enter 立即翻译。", False, 0)

        self._reflow_and_position(reposition=not self._is_pinned)
        self.show()
        self.raise_()
        self.activateWindow()
        if was_hidden:
            self._play_entrance()
        if focus_input:
            self._source_edit.setFocus()
            self._source_edit.selectAll()

    def update_service_chunk(self, service_id: str, text: str) -> None:
        card = self._cards.get(service_id)
        if card is not None:
            card.set_streaming(text)
            self._reflow_and_position(reposition=False)

    def complete_service(
        self, service_id: str, text: str, from_cache: bool, elapsed_ms: int
    ) -> None:
        card = self._cards.get(service_id)
        if card is not None:
            card.set_completed(text, from_cache, elapsed_ms)
            self._reflow_and_position(reposition=False)

    def fail_service(self, service_id: str, error_msg: str) -> None:
        card = self._cards.get(service_id)
        if card is not None:
            card.set_error(error_msg)
            self._reflow_and_position(reposition=False)

    def _reflow_and_position(self, reposition: bool) -> None:
        width = self.COMPACT_WIDTH if self._is_compact else self.FULL_WIDTH
        self.setFixedWidth(width)

        self._results_container.adjustSize()
        cards_h = max(62, self._results_container.sizeHint().height() + 14)
        max_scroll_h = 280 if self._is_compact else 380
        self._results_scroll.setFixedHeight(min(cards_h, max_scroll_h))

        self._shell.adjustSize()
        self.adjustSize()

        if reposition:
            self._position_below_anchor()
        else:
            screen = QGuiApplication.screenAt(self.pos()) or QGuiApplication.primaryScreen()
            if screen is not None:
                avail = screen.availableGeometry()
                nx = max(avail.left() + 8, min(self.x(), avail.right() - self.width() - 8))
                ny = max(avail.top() + 8, min(self.y(), avail.bottom() - self.height() - 8))
                if nx != self.x() or ny != self.y():
                    self.move(nx, ny)

    def _position_below_anchor(self) -> None:
        screen = (
            QGuiApplication.screenAt(self._anchor_pos)
            or QGuiApplication.primaryScreen()
        )
        if screen is None:
            self.move(self._anchor_pos.x(), self._anchor_pos.y() + self.CURSOR_OFFSET_Y)
            return

        avail = screen.availableGeometry()
        w, h = self.width(), self.height()

        x = self._anchor_pos.x() - 28
        y = self._anchor_pos.y() + self.CURSOR_OFFSET_Y

        if x + w > avail.right() - 8:
            x = avail.right() - w - 8
        if x < avail.left() + 8:
            x = avail.left() + 8

        if y + h > avail.bottom() - 8:
            above_y = self._anchor_pos.y() - h - 14
            if above_y >= avail.top() + 8:
                y = above_y
            else:
                y = max(avail.top() + 8, avail.bottom() - h - 8)

        self.move(int(x), int(y))

    # ── Dragging & Keyboard ───────────────────────────────────────────────

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        if obj is self._header_bar:
            et = event.type()
            if et == QEvent.Type.MouseButtonPress:
                me: QMouseEvent = event  # type: ignore[assignment]
                if me.button() == Qt.MouseButton.LeftButton:
                    self._drag_offset = me.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    return True
            elif et == QEvent.Type.MouseMove and self._drag_offset is not None:
                me = event  # type: ignore[assignment]
                self.move(me.globalPosition().toPoint() - self._drag_offset)
                return True
            elif et == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self._on_close_clicked()
            event.accept()
            return
        super().keyPressEvent(event)

    # ── Slots ─────────────────────────────────────────────────────────────

    def _on_pin_toggled(self, checked: bool) -> None:
        self._is_pinned = checked
        self._refresh_toolbar_icons()
        if checked:
            self._is_compact = False
            self._is_auto_select = False
            self._apply_window_flags(interactive=True)
            self._compact_source_lbl.setVisible(False)
            self._full_input_panel.setVisible(True)
            self._source_edit.setPlainText(self._source_text)
            self._reflow_and_position(reposition=False)
            self.activateWindow()
        else:
            self._apply_window_flags(interactive=False)

    def _on_clip_toggled(self, checked: bool) -> None:
        self._refresh_toolbar_icons()
        if not self._syncing:
            self.clipboard_listen_toggled.emit(checked)

    def _on_service_combo_changed(self, index: int) -> None:
        if self._syncing or index < 0:
            return
        sid = str(self._service_combo.itemData(index) or "")
        if sid:
            self.service_switched.emit(sid)

    def _on_lang_changed(self, index: int) -> None:
        if self._syncing or index < 0:
            return
        code = str(self._lang_combo.itemData(index) or "auto")
        self.target_language_changed.emit(code)

    def _on_submit_source(self) -> None:
        txt = self._source_edit.toPlainText().strip()
        if txt:
            self._source_text = txt
            self.translate_requested.emit(txt)

    def _on_close_clicked(self) -> None:
        self._service_combo.close_popup()
        self._lang_combo.close_popup()
        self._is_pinned = False
        self._is_auto_select = False
        self._pin_btn.setChecked(False)
        self._refresh_toolbar_icons()
        self.hide()
        self.closed_by_user.emit()
