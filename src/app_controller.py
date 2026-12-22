"""Central runtime orchestrator for Glance v1.0.0 (Windows Hover, Auto-Selection & Screenshot OCR LLM Translator)."""

from __future__ import annotations

import math
import threading
import time
from typing import List, Optional

from PySide6.QtCore import QObject, QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .core.config import (
    APP_DISPLAY_NAME,
    TRANSLATION_MODES,
    AppConfig,
    HotkeyConfig,
    ServiceProfile,
    is_llm_protocol,
)
from .core.extractor import (
    TextExtractor,
    are_command_modifiers_down,
    capture_selected_text,
    clean_extracted_text,
    get_physical_cursor_pos,
    get_window_at_point,
    get_window_rect,
    is_escape_down,
    is_left_mouse_down,
    is_mouse_button_down,
)
from .core.hotkeys import MultiHotkeyManager
from .core.translator import TranslationEngine
from .ui.brand import create_tray_brand_icon
from .ui.screenshot_overlay import ScreenshotOverlay
from .ui.settings_window import SettingsWindow
from .ui.theme import apply_app_palette, get_theme, menu_qss
from .ui.toast_hud import StatusToast
from .ui.translate_window import TranslateWindow


def create_tray_icon(active: bool) -> QIcon:
    return create_tray_brand_icon(active)


class GlanceController(QObject):
    """Coordinates hover capture, selection capture, screenshot OCR, input mode,
    clipboard listening, parallel LLM streaming, hotkeys, theming, and system tray."""

    _sig_hover_extracted = Signal(int, str, str, int, int)  # (req_id, text, engine, ax, ay)
    _sig_ocr_region_done = Signal(str, int, int)  # (text, ax, ay)
    _sig_selection_done = Signal(str, int, int)  # (text, ax, ay)
    _sig_auto_select_done = Signal(int, str, int, int)  # (req_id, text, ax, ay)
    _sig_service_chunk = Signal(int, str, str)  # (req_id, service_id, partial_text)
    _sig_service_done = Signal(int, str, str, bool, int)  # (req_id, sid, text, cached, ms)
    _sig_service_error = Signal(int, str, str)  # (req_id, sid, error_msg)
    _sig_api_test_done = Signal(bool, str)
    _sig_fetch_models_done = Signal(bool, object, str)

    POLL_INTERVAL_MS = 60
    DWELL_RADIUS_PX = 10
    DISMISS_DISTANCE_PX = 36

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self._app = app
        self._config = AppConfig.load()
        self._theme = apply_app_palette(app, self._config.theme)

        self._engine = TranslationEngine()
        self._extractor = TextExtractor()

        self._hover_enabled = False
        self._active_req_id = 0
        self._active_cancel: Optional[threading.Event] = None
        self._suppress_clipboard_until = 0.0
        self._last_clip_text = ""

        # Hover dwell tracking
        self._dwell_px = 0
        self._dwell_py = 0
        self._dwell_ts = time.monotonic()
        self._dwell_triggered = False
        self._trigger_px = 0
        self._trigger_py = 0
        self._last_hover_source = ""

        # Mouse auto-selection tracking (drag-select + double-click select)
        self._sel_prev_left_down = False
        self._sel_down_px = 0
        self._sel_down_py = 0
        self._sel_down_ts = 0.0
        self._sel_down_hwnd = 0
        self._sel_down_rect: Optional[tuple] = None
        self._sel_down_in_own_ui = False
        self._sel_last_click_up_ts = 0.0
        self._sel_last_click_x = 0
        self._sel_last_click_y = 0
        self._sel_recording_hotkey = False
        self._sel_seq_id = 0

        # Windows
        self._settings = SettingsWindow(self._config)
        self._popup = TranslateWindow(self._config)
        self._overlay = ScreenshotOverlay()
        self._toast = StatusToast()

        # Tray
        self._tray = QSystemTrayIcon(create_tray_icon(False), self)
        self._setup_tray()

        # Multi-hotkey manager
        self._hotkeys = MultiHotkeyManager(self._on_hotkey_action, on_activate=self.show_settings)
        self._app.installNativeEventFilter(self._hotkeys)
        self._register_configured_hotkeys()

        # Wire signals
        self._connect_signals()

        # Hover polling timer
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(self.POLL_INTERVAL_MS)
        self._poll_timer.timeout.connect(self._on_poll_tick)

        # Mouse selection auto-translate monitor (30ms, zero OS hook lag)
        self._sel_timer = QTimer(self)
        self._sel_timer.setInterval(30)
        self._sel_timer.timeout.connect(self._on_sel_tick)
        self._sync_selection_monitor()

        # Clipboard monitoring
        self._app.clipboard().dataChanged.connect(self._on_clipboard_changed)

    def start(self, minimized: bool = False) -> None:
        self._tray.show()
        if not minimized:
            self._settings.show()
            self._settings.raise_()
            self._settings.activateWindow()
        # Silently pre-warm Windows native offline OCR engine so first OCR call is instant
        QTimer.singleShot(800, self._extractor.warmup_ocr_async)

    # ── Tray Setup ────────────────────────────────────────────────────────

    def _setup_tray(self) -> None:
        self._tray_menu = QMenu()
        self._tray_menu.setStyleSheet(menu_qss(self._theme))

        self._act_hover = QAction(
            f"开启悬停翻译 ({self._config.hotkeys.hover_toggle})", self._tray_menu
        )
        self._act_hover.triggered.connect(self.toggle_hover_mode)

        self._act_selection = QAction(
            f"划词翻译 ({self._config.hotkeys.selection_translate})", self._tray_menu
        )
        self._act_selection.triggered.connect(self.trigger_selection_translate)

        self._act_screenshot = QAction(
            f"截图 OCR 翻译 ({self._config.hotkeys.screenshot_translate})", self._tray_menu
        )
        self._act_screenshot.triggered.connect(self.trigger_screenshot_translate)

        self._act_input = QAction(
            f"输入翻译窗口 ({self._config.hotkeys.input_translate})", self._tray_menu
        )
        self._act_input.triggered.connect(self.trigger_input_translate)

        self._act_auto_select = QAction("鼠标划选自动翻译", self._tray_menu)
        self._act_auto_select.setCheckable(True)
        self._act_auto_select.setChecked(self._config.auto_select_translate)
        self._act_auto_select.triggered.connect(self.set_auto_select_translate)

        self._act_clip = QAction("剪贴板监听（复制即翻）", self._tray_menu)
        self._act_clip.setCheckable(True)
        self._act_clip.setChecked(self._config.clipboard_listen)
        self._act_clip.triggered.connect(self.set_clipboard_listen)

        self._tray_mode_menu = QMenu("翻译方式", self._tray_menu)
        self._tray_mode_menu.setStyleSheet(menu_qss(self._theme))
        self._rebuild_tray_mode_menu()

        self._tray_services_menu = QMenu("切换已保存服务", self._tray_menu)
        self._tray_services_menu.setStyleSheet(menu_qss(self._theme))
        self._rebuild_tray_services_menu()

        act_settings = QAction("打开设置中心", self._tray_menu)
        act_settings.triggered.connect(self.show_settings)

        act_clear = QAction("清空翻译缓存", self._tray_menu)
        act_clear.triggered.connect(self.clear_cache)

        act_quit = QAction("退出 Glance", self._tray_menu)
        act_quit.triggered.connect(self.quit_app)

        self._tray_menu.addMenu(self._tray_mode_menu)
        self._tray_menu.addAction(self._act_hover)
        self._tray_menu.addSeparator()
        self._tray_menu.addAction(self._act_auto_select)
        self._tray_menu.addAction(self._act_selection)
        self._tray_menu.addAction(self._act_screenshot)
        self._tray_menu.addAction(self._act_input)
        self._tray_menu.addAction(self._act_clip)
        self._tray_menu.addSeparator()
        self._tray_menu.addMenu(self._tray_services_menu)
        self._tray_menu.addAction(act_settings)
        self._tray_menu.addAction(act_clear)
        self._tray_menu.addSeparator()
        self._tray_menu.addAction(act_quit)

        self._tray.setContextMenu(self._tray_menu)
        self._update_tray_labels()
        self._tray.activated.connect(self._on_tray_activated)

    def _rebuild_tray_mode_menu(self) -> None:
        self._tray_mode_menu.clear()
        cur = self._config.translation_mode
        for code, label in TRANSLATION_MODES:
            act = QAction(label, self._tray_mode_menu)
            act.setCheckable(True)
            act.setChecked(code == cur)
            act.triggered.connect(lambda _=False, m=code: self.set_translation_mode(m))
            self._tray_mode_menu.addAction(act)

    def _rebuild_tray_services_menu(self) -> None:
        self._tray_services_menu.clear()
        if not self._config.services:
            empty_act = QAction("（尚未配置接口服务）", self._tray_services_menu)
            empty_act.setEnabled(False)
            self._tray_services_menu.addAction(empty_act)
            return
        for svc in self._config.services:
            act = QAction(svc.display_label(), self._tray_services_menu)
            act.setCheckable(True)
            act.setChecked(svc.enabled)
            sid = svc.id
            act.triggered.connect(lambda _=False, s=sid: self.switch_service(s))
            self._tray_services_menu.addAction(act)

    def _update_tray_labels(self) -> None:
        hk = self._config.hotkeys
        self._act_hover.setText(
            f"{'暂停' if self._hover_enabled else '开启'}悬停翻译 ({hk.hover_toggle})"
        )
        self._act_selection.setText(f"划词翻译 ({hk.selection_translate})")
        self._act_screenshot.setText(f"截图 OCR 翻译 ({hk.screenshot_translate})")
        self._act_input.setText(f"输入翻译窗口 ({hk.input_translate})")
        self._act_auto_select.setChecked(self._config.auto_select_translate)
        self._act_clip.setChecked(self._config.clipboard_listen)
        enabled_svc = self._config.get_enabled_service()
        if enabled_svc is not None:
            svc_label = enabled_svc.name
        elif self._config.services:
            svc_label = "未启用 API"
        else:
            svc_label = "未配置 API"
        if self._hover_enabled:
            state = "悬停运行中"
        elif self._config.translation_mode in ("pot", "both") and self._config.auto_select_translate:
            state = "选中自动翻译"
        else:
            state = "待机"
        self._tray.setToolTip(f"{APP_DISPLAY_NAME}（{state} · {svc_label}）")

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_settings()

    def show_settings(self) -> None:
        self._settings.showNormal()
        self._settings.raise_()
        self._settings.activateWindow()

    # ── Signal Wiring ─────────────────────────────────────────────────────

    def _connect_signals(self) -> None:
        # Settings window -> controller
        self._settings.translation_mode_changed.connect(self.set_translation_mode)
        self._settings.toggle_hover_requested.connect(self.toggle_hover_mode)
        self._settings.toggle_auto_select_requested.connect(self.set_auto_select_translate)
        self._settings.toggle_clipboard_requested.connect(self.set_clipboard_listen)
        self._settings.trigger_selection_requested.connect(self.trigger_selection_translate)
        self._settings.trigger_screenshot_requested.connect(self.trigger_screenshot_translate)
        self._settings.trigger_input_requested.connect(self.trigger_input_translate)

        self._settings.switch_service_requested.connect(self.switch_service)
        self._settings.toggle_service_enabled_requested.connect(self.toggle_service_enabled)
        self._settings.quick_model_changed.connect(self.switch_active_model)
        self._settings.save_service_requested.connect(self.save_service)
        self._settings.delete_service_requested.connect(self.delete_service)
        self._settings.fetch_models_requested.connect(self.fetch_models)
        self._settings.test_service_requested.connect(self.test_service)

        self._settings.save_hotkeys_requested.connect(self.save_hotkeys)
        self._settings.hotkey_recording_changed.connect(self._on_hotkey_recording)
        self._settings.save_preferences_requested.connect(self.save_preferences)
        self._settings.theme_changed_requested.connect(self.change_theme)
        self._settings.clear_cache_requested.connect(self.clear_cache)
        self._settings.quit_requested.connect(self.quit_app)

        # Popup window -> controller
        self._popup.translate_requested.connect(self._on_popup_manual_translate)
        self._popup.retry_service_requested.connect(self._on_popup_retry_service)
        self._popup.service_switched.connect(self.switch_service)
        self._popup.target_language_changed.connect(self._on_popup_lang_changed)
        self._popup.clipboard_listen_toggled.connect(self.set_clipboard_listen)
        self._popup.screenshot_requested.connect(self.trigger_screenshot_translate)
        self._popup.open_settings_requested.connect(self.show_settings)
        self._popup.closed_by_user.connect(self._cancel_active_requests)

        # Screenshot overlay
        self._overlay.region_captured.connect(self._on_screenshot_region_captured)

        # Worker -> GUI thread signals
        self._sig_hover_extracted.connect(self._on_hover_extracted)
        self._sig_ocr_region_done.connect(self._on_ocr_region_done)
        self._sig_selection_done.connect(self._on_selection_done)
        self._sig_auto_select_done.connect(self._on_auto_select_done)
        self._sig_service_chunk.connect(self._on_service_chunk)
        self._sig_service_done.connect(self._on_service_done)
        self._sig_service_error.connect(self._on_service_error)
        self._sig_api_test_done.connect(self._on_api_test_done)
        self._sig_fetch_models_done.connect(self._on_fetch_models_done)

    # ── Hotkeys ───────────────────────────────────────────────────────────

    def _register_configured_hotkeys(self) -> List[str]:
        hk = self._config.hotkeys
        _, errs = self._hotkeys.apply_hotkeys(
            {
                "hover_toggle": hk.hover_toggle,
                "selection_translate": hk.selection_translate,
                "screenshot_translate": hk.screenshot_translate,
                "input_translate": hk.input_translate,
            }
        )
        return errs

    def _on_hotkey_recording(self, recording: bool) -> None:
        self._sel_recording_hotkey = recording
        if recording:
            self._hotkeys.pause_all()
        else:
            self._hotkeys.resume_all()

    def _on_hotkey_action(self, action: str) -> None:
        if action == "hover_toggle":
            self.toggle_hover_mode()
        elif action == "selection_translate":
            self.trigger_selection_translate()
        elif action == "screenshot_translate":
            self.trigger_screenshot_translate()
        elif action == "input_translate":
            self.trigger_input_translate()

    def save_hotkeys(self, new_hk: HotkeyConfig) -> None:
        self._config.hotkeys = new_hk
        errs = self._register_configured_hotkeys()
        try:
            self._config.save()
        except Exception as exc:
            self._settings.show_feedback(f"保存热键失败：{exc}", False, "hotkeys")
            return
        self._settings.sync_from_config(self._config)
        self._update_tray_labels()
        if errs:
            self._settings.show_feedback("部分热键冲突或无效：" + "；".join(errs), False, "hotkeys")
        else:
            self._settings.show_feedback("全部全局快捷键已保存并立即生效", True, "hotkeys")

    # ── Modes: Hover / Selection / Screenshot OCR / Input / Clipboard ─────

    def set_translation_mode(self, mode: str) -> None:
        if mode not in ("hover", "pot", "both"):
            return
        self._config.translation_mode = mode
        try:
            self._config.save()
        except Exception:
            pass

        hk = self._config.hotkeys.hover_toggle
        if mode == "pot" and self._hover_enabled:
            # Pure Pot mode disables hover auto-popup
            self._hover_enabled = False
            self._poll_timer.stop()
            self._cancel_active_requests()
            if self._popup.is_compact_hover:
                self._popup.hide()
            self._tray.setIcon(create_tray_icon(False))
        elif mode == "hover" and not self._hover_enabled:
            # Switching explicitly to Hover mode activates hover immediately for instant use
            self._hover_enabled = True
            px, py = get_physical_cursor_pos()
            self._dwell_px, self._dwell_py = px, py
            self._dwell_ts = time.monotonic()
            self._dwell_triggered = False
            self._last_hover_source = ""
            self._poll_timer.start()
            self._tray.setIcon(create_tray_icon(True))

        self._settings.sync_from_config(self._config)
        self._settings.set_hover_state(self._hover_enabled, hk)
        self._sync_selection_monitor()
        self._rebuild_tray_mode_menu()
        self._update_tray_labels()

        labels = {"hover": "悬停翻译模式", "pot": "选中翻译模式", "both": "双模式（悬停 + 选中）"}
        self._toast.show_message(f"已切换为：{labels[mode]}", active=True, duration_ms=1400)

    def toggle_hover_mode(self) -> None:
        if self._config.translation_mode == "pot" and not self._hover_enabled:
            # Pressing Alt+Q while in Pot mode upgrades cleanly into Dual mode and enables hover
            self._config.translation_mode = "both"
            try:
                self._config.save()
            except Exception:
                pass
            self._settings.sync_from_config(self._config)
            self._rebuild_tray_mode_menu()

        self._hover_enabled = not self._hover_enabled
        hk = self._config.hotkeys.hover_toggle
        if self._hover_enabled:
            px, py = get_physical_cursor_pos()
            self._dwell_px, self._dwell_py = px, py
            self._dwell_ts = time.monotonic()
            self._dwell_triggered = False
            self._last_hover_source = ""
            self._poll_timer.start()
            self._tray.setIcon(create_tray_icon(True))
            self._settings.set_hover_state(True, hk)
            self._update_tray_labels()
            svc = self._config.get_enabled_service()
            if svc is not None:
                self._toast.show_message(f"悬停翻译已开启（{hk} · {svc.name}）", active=True)
            else:
                self._toast.show_message("悬停翻译已开启（请先在「02 接口服务」配置并启用一个服务）", active=True)
        else:
            self._poll_timer.stop()
            self._cancel_active_requests()
            if self._popup.is_compact_hover:
                self._popup.hide()
            self._tray.setIcon(create_tray_icon(False))
            self._settings.set_hover_state(False, hk)
            self._update_tray_labels()
            self._toast.show_message("悬停翻译已暂停", active=False)

    def trigger_selection_translate(self) -> None:
        """Pot-style Selection Translate: safely copy selected text and open translate window."""
        self._suppress_clipboard_until = time.monotonic() + 1.0
        qt_pos = QCursor.pos()
        ax, ay = qt_pos.x(), qt_pos.y()
        max_chars = self._config.max_source_chars

        def _worker() -> None:
            txt = capture_selected_text(max_chars=max_chars)
            self._sig_selection_done.emit(txt, ax, ay)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_selection_done(self, text: str, ax: int, ay: int) -> None:
        if not text:
            self._toast.show_message("未检测到选中文本，请先划选文字再按热键", active=False, duration_ms=1400)
            return
        self._start_full_translation(text, "划词翻译", QPoint(ax, ay))

    def trigger_screenshot_translate(self) -> None:
        """Pot-style Screenshot OCR Translate."""
        self._cancel_active_requests()
        if self._popup.is_compact_hover:
            self._popup.hide()
        self._overlay.begin_capture()

    def _on_screenshot_region_captured(self, img_obj: object, anchor_pos: QPoint) -> None:
        if not isinstance(img_obj, QImage) or img_obj.isNull():
            return
        self._toast.show_message("正在离线 OCR 识别选区文字…", active=True, duration_ms=1200)
        ax, ay = anchor_pos.x(), anchor_pos.y()

        def _worker() -> None:
            txt = self._extractor.extract_image_ocr(img_obj, max_chars=self._config.max_source_chars)
            self._sig_ocr_region_done.emit(txt, ax, ay)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_ocr_region_done(self, text: str, ax: int, ay: int) -> None:
        if not text:
            self._toast.show_message("未在截图区域识别到文字", active=False, duration_ms=1400)
            return
        self._start_full_translation(text, "截图 OCR", QPoint(ax, ay))

    def trigger_input_translate(self) -> None:
        """Pot-style Standalone Input Translate window."""
        services = self._config.get_translation_services()
        self._popup.sync_controls(self._config)
        self._popup.show_full_mode(
            anchor_pos=QCursor.pos(),
            source_text="",
            mode_label="输入翻译",
            services=services,
            focus_input=True,
        )

    def set_auto_select_translate(self, enabled: bool) -> None:
        self._config.auto_select_translate = bool(enabled)
        try:
            self._config.save()
        except Exception:
            pass
        self._sync_selection_monitor()
        self._settings.sync_from_config(self._config)
        self._update_tray_labels()
        self._toast.show_message(
            "鼠标划选自动翻译已开启" if enabled else "鼠标划选自动翻译已关闭",
            active=enabled,
            duration_ms=1300,
        )

    def _sync_selection_monitor(self) -> None:
        active = (
            self._config.translation_mode in ("pot", "both")
            and self._config.auto_select_translate
        )
        if active or (self._popup.isVisible() and self._popup.is_auto_select):
            if not self._sel_timer.isActive():
                self._sel_prev_left_down = is_left_mouse_down()
                self._sel_timer.start()
        else:
            if self._sel_timer.isActive():
                self._sel_timer.stop()

    def _own_window_at_hwnd(self, top_hwnd: int):
        if not top_hwnd:
            return None
        for w in QApplication.topLevelWidgets():
            if w.isVisible() and int(w.winId()) == top_hwnd:
                return w
        return None

    def _is_window_part_of_popup(self, win) -> bool:
        if win is None:
            return False
        if win is self._popup:
            return True
        owner = getattr(win, "_owner", None)
        if owner is not None and owner.window() is self._popup:
            return True
        return False

    def _on_sel_tick(self) -> None:
        if self._overlay.isVisible() or self._sel_recording_hotkey:
            self._sel_prev_left_down = is_left_mouse_down()
            return

        if self._popup.isVisible() and self._popup.is_auto_select and is_escape_down():
            self._cancel_active_requests()
            self._popup.hide()
            self._sync_selection_monitor()
            return

        left_down = is_left_mouse_down()
        now = time.monotonic()

        # Left mouse button pressed down
        if left_down and not self._sel_prev_left_down:
            px, py = get_physical_cursor_pos()
            qt_pos = QCursor.pos()
            top_hwnd = get_window_at_point(px, py)
            own_win = self._own_window_at_hwnd(top_hwnd)

            in_popup = self._is_window_part_of_popup(own_win)
            if self._popup.isVisible() and self._popup.is_auto_select and not in_popup:
                self._cancel_active_requests()
                self._popup.hide()
                self._sync_selection_monitor()

            if own_win is None:
                # Clicked in an external app (even if SettingsWindow sits behind it)
                self._sel_down_in_own_ui = False
            elif own_win is self._settings:
                # Allow drag-selection testing right inside the Test Zone
                self._sel_down_in_own_ui = not self._settings.is_point_in_test_zone(qt_pos)
            else:
                self._sel_down_in_own_ui = True

            self._sel_down_px = px
            self._sel_down_py = py
            self._sel_down_ts = now
            self._sel_down_hwnd = top_hwnd
            self._sel_down_rect = get_window_rect(top_hwnd)

        # Left mouse button released
        elif not left_down and self._sel_prev_left_down:
            can_auto = (
                self._config.translation_mode in ("pot", "both")
                and self._config.auto_select_translate
                and not self._sel_down_in_own_ui
                and not are_command_modifiers_down()
            )
            if can_auto:
                px, py = get_physical_cursor_pos()
                qt_pos = QCursor.pos()
                dist = math.hypot(px - self._sel_down_px, py - self._sel_down_py)
                hold_sec = now - self._sel_down_ts

                # Ignore window move / resize drags
                cur_rect = get_window_rect(self._sel_down_hwnd)
                window_moved = (
                    self._sel_down_rect is not None
                    and cur_rect is not None
                    and cur_rect != self._sel_down_rect
                )

                is_drag_select = (not window_moved) and dist >= 12.0 and 0.03 <= hold_sec <= 8.0
                is_double_click = (
                    (not window_moved)
                    and dist < 12.0
                    and hold_sec <= 0.35
                    and (now - self._sel_last_click_up_ts) <= 0.42
                    and math.hypot(px - self._sel_last_click_x, py - self._sel_last_click_y) <= 12.0
                )

                if dist < 12.0 and hold_sec <= 0.35:
                    self._sel_last_click_up_ts = now
                    self._sel_last_click_x = px
                    self._sel_last_click_y = py
                else:
                    self._sel_last_click_up_ts = 0.0

                if is_drag_select or is_double_click:
                    self._sel_seq_id += 1
                    seq = self._sel_seq_id
                    ax, ay = qt_pos.x(), qt_pos.y()
                    QTimer.singleShot(
                        65, lambda s=seq, x=ax, y=ay: self._dispatch_auto_select(s, x, y)
                    )

        self._sel_prev_left_down = left_down

    def _dispatch_auto_select(self, seq_id: int, ax: int, ay: int) -> None:
        if seq_id != self._sel_seq_id:
            return
        if self._overlay.isVisible() or is_left_mouse_down():
            return
        if self._config.translation_mode not in ("pot", "both") or not self._config.auto_select_translate:
            return

        self._suppress_clipboard_until = time.monotonic() + 1.0
        max_chars = self._config.max_source_chars

        def _worker() -> None:
            txt = capture_selected_text(max_chars=max_chars, try_uia_first=True)
            self._sig_auto_select_done.emit(seq_id, txt, ax, ay)

        threading.Thread(target=_worker, daemon=True).start()

    def _require_translation_services(self, open_settings_if_empty: bool = False) -> List[ServiceProfile]:
        services = self._config.get_translation_services()
        if services:
            return services
        if not self._config.services:
            self._toast.show_message(
                "尚未配置接口服务，请先在「02 接口服务」创建您的第一个翻译服务",
                active=False,
                duration_ms=2200,
            )
            if open_settings_if_empty:
                self.show_settings()
                self._settings._switch_page(1, animate=False)
        else:
            self._toast.show_message(
                "当前未启用任何服务，请在「02 接口服务」右侧开启一个服务",
                active=False,
                duration_ms=2000,
            )
        return []

    def _on_auto_select_done(self, seq_id: int, text: str, ax: int, ay: int) -> None:
        if seq_id != self._sel_seq_id or not text:
            return
        if self._overlay.isVisible():
            return
        services = self._require_translation_services(open_settings_if_empty=False)
        if not services:
            return
        self._cancel_active_requests()
        req_id = self._active_req_id
        cancel_ev = threading.Event()
        self._active_cancel = cancel_ev

        self._popup.sync_controls(self._config)
        self._popup.show_selection_popup(
            anchor_pos=QPoint(ax, ay),
            source_text=text,
            services=services,
            show_source=self._config.hover_show_source,
        )
        self._sync_selection_monitor()
        self._launch_parallel_translation(req_id, text, services, cancel_ev)

    def set_clipboard_listen(self, enabled: bool) -> None:
        self._config.clipboard_listen = bool(enabled)
        try:
            self._config.save()
        except Exception:
            pass
        self._settings.sync_from_config(self._config)
        self._popup.sync_controls(self._config)
        self._update_tray_labels()
        self._toast.show_message(
            "剪贴板监听已开启（Ctrl+C 自动翻译）" if enabled else "剪贴板监听已关闭",
            active=enabled,
            duration_ms=1300,
        )

    def _on_clipboard_changed(self) -> None:
        if not self._config.clipboard_listen or self._config.translation_mode == "hover":
            return
        if time.monotonic() < self._suppress_clipboard_until:
            return
        txt = clean_extracted_text(
            self._app.clipboard().text(), max_chars=self._config.max_source_chars
        )
        if not txt or txt == self._last_clip_text:
            return
        self._last_clip_text = txt
        self._start_full_translation(txt, "剪贴板", QCursor.pos())

    # ── Hover Dwell Polling ───────────────────────────────────────────────

    def _is_cursor_over_ignored_own_ui(self, px: int, py: int, qt_pos: QPoint) -> bool:
        top_hwnd = get_window_at_point(px, py)
        if not top_hwnd:
            return False
        for win in (self._popup, self._toast, self._overlay):
            if win.isVisible() and int(win.winId()) == top_hwnd:
                return True
        if self._settings.isVisible() and int(self._settings.winId()) == top_hwnd:
            return not self._settings.is_point_in_test_zone(qt_pos)
        return False

    def _on_poll_tick(self) -> None:
        if not self._hover_enabled or self._overlay.isVisible():
            return
        if self._popup.isVisible() and self._popup.is_auto_select:
            return

        if self._popup.isVisible() and self._popup.is_compact_hover and is_escape_down():
            self._cancel_active_requests()
            self._popup.hide()
            self._dwell_triggered = True
            return

        px, py = get_physical_cursor_pos()
        qt_pos = QCursor.pos()

        # Keep compact hover popup alive when cursor enters popup or downward corridor
        if self._popup.isVisible() and self._popup.is_compact_hover:
            if self._popup.is_cursor_in_safe_zone(qt_pos):
                self._dwell_px, self._dwell_py = px, py
                self._dwell_ts = time.monotonic()
                self._dwell_triggered = True
                return
            if math.hypot(px - self._trigger_px, py - self._trigger_py) > self.DISMISS_DISTANCE_PX:
                self._cancel_active_requests()
                self._popup.hide()
                self._last_hover_source = ""

        if is_mouse_button_down():
            self._dwell_px, self._dwell_py = px, py
            self._dwell_ts = time.monotonic()
            self._dwell_triggered = False
            return

        now = time.monotonic()
        if math.hypot(px - self._dwell_px, py - self._dwell_py) > self.DWELL_RADIUS_PX:
            self._dwell_px, self._dwell_py = px, py
            self._dwell_ts = now
            self._dwell_triggered = False
            return

        if self._dwell_triggered:
            return

        if (now - self._dwell_ts) * 1000.0 < self._config.hover_delay_ms:
            return

        self._dwell_triggered = True
        if self._is_cursor_over_ignored_own_ui(px, py, qt_pos):
            return

        self._dispatch_hover_extract(px, py, qt_pos)

    def _dispatch_hover_extract(self, px: int, py: int, qt_pos: QPoint) -> None:
        self._cancel_active_requests()
        req_id = self._active_req_id
        cancel_ev = threading.Event()
        self._active_cancel = cancel_ev

        self._trigger_px, self._trigger_py = px, py
        mode = self._config.capture_mode
        max_chars = self._config.max_source_chars
        ax, ay = qt_pos.x(), qt_pos.y()

        def _worker() -> None:
            res = self._extractor.extract_hover(px, py, mode=mode, max_chars=max_chars)
            if cancel_ev.is_set() or not res.text:
                return
            self._sig_hover_extracted.emit(req_id, res.text, res.engine, ax, ay)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_hover_extracted(
        self, req_id: int, source_text: str, engine: str, ax: int, ay: int
    ) -> None:
        if req_id != self._active_req_id or not self._hover_enabled:
            return
        if self._popup.isVisible() and source_text == self._last_hover_source:
            return
        self._last_hover_source = source_text
        services = self._require_translation_services(open_settings_if_empty=False)
        if not services:
            return
        self._popup.sync_controls(self._config)
        self._popup.show_hover_translation(
            anchor_pos=QPoint(ax, ay),
            source_text=source_text,
            engine=engine,
            services=services,
            show_source=self._config.hover_show_source,
        )
        self._launch_parallel_translation(req_id, source_text, services, self._active_cancel)

    # ── Parallel Translation Workers (Pot-style!) ─────────────────────────

    def _cancel_active_requests(self) -> None:
        self._active_req_id += 1
        if self._active_cancel is not None:
            self._active_cancel.set()
            self._active_cancel = None

    def _start_full_translation(
        self, source_text: str, mode_label: str, anchor_pos: QPoint
    ) -> None:
        services = self._require_translation_services(open_settings_if_empty=True)
        if not services:
            return
        self._cancel_active_requests()
        req_id = self._active_req_id
        cancel_ev = threading.Event()
        self._active_cancel = cancel_ev

        self._popup.sync_controls(self._config)
        self._popup.show_full_mode(
            anchor_pos=anchor_pos,
            source_text=source_text,
            mode_label=mode_label,
            services=services,
            focus_input=False,
        )
        self._launch_parallel_translation(req_id, source_text, services, cancel_ev)

    def _launch_parallel_translation(
        self,
        req_id: int,
        source_text: str,
        services: List[ServiceProfile],
        cancel_ev: Optional[threading.Event],
        use_cache: bool = True,
    ) -> None:
        lang = self._config.target_language
        prompt = self._config.custom_prompt
        timeout = self._config.timeout_sec

        for svc in services:
            svc_copy = svc.normalized()

            def _run(s: ServiceProfile = svc_copy) -> None:
                t0 = time.perf_counter()
                try:
                    full, from_cache = self._engine.translate_stream(
                        text=source_text,
                        service=s,
                        target_language=lang,
                        custom_prompt=prompt,
                        timeout_sec=timeout,
                        on_chunk=lambda partial, sid=s.id: self._sig_service_chunk.emit(
                            req_id, sid, partial
                        ),
                        cancel_event=cancel_ev,
                        use_cache=use_cache,
                    )
                    if cancel_ev is not None and cancel_ev.is_set():
                        return
                    ms = int((time.perf_counter() - t0) * 1000)
                    self._sig_service_done.emit(req_id, s.id, full, from_cache, ms)
                except Exception as exc:
                    if cancel_ev is not None and cancel_ev.is_set():
                        return
                    self._sig_service_error.emit(req_id, s.id, str(exc))

            threading.Thread(target=_run, daemon=True).start()

    def _on_service_chunk(self, req_id: int, service_id: str, partial: str) -> None:
        if req_id != self._active_req_id:
            return
        self._popup.update_service_chunk(service_id, partial)

    def _on_service_done(
        self, req_id: int, service_id: str, text: str, from_cache: bool, elapsed_ms: int
    ) -> None:
        if req_id != self._active_req_id:
            return
        self._popup.complete_service(service_id, text, from_cache, elapsed_ms)

    def _on_service_error(self, req_id: int, service_id: str, err: str) -> None:
        if req_id != self._active_req_id:
            return
        self._popup.fail_service(service_id, err)

    def _on_popup_manual_translate(self, text: str) -> None:
        services = self._require_translation_services(open_settings_if_empty=True)
        if not services:
            return
        self._cancel_active_requests()
        req_id = self._active_req_id
        cancel_ev = threading.Event()
        self._active_cancel = cancel_ev
        self._popup._rebuild_cards(services)
        for card in self._popup._cards.values():
            card.set_loading()
        self._popup._reflow_and_position(reposition=False)
        self._launch_parallel_translation(req_id, text, services, cancel_ev, use_cache=False)

    def _on_popup_retry_service(self, service_id: str, source_text: str) -> None:
        if not source_text.strip():
            return
        svc = next((s for s in self._config.services if s.id == service_id), None)
        if svc is None:
            return
        card = self._popup._cards.get(service_id)
        if card is not None:
            card.set_loading()
        self._launch_parallel_translation(
            self._active_req_id, source_text, [svc], self._active_cancel, use_cache=False
        )

    def _on_popup_lang_changed(self, lang_code: str) -> None:
        self._config.target_language = lang_code
        try:
            self._config.save()
        except Exception:
            pass
        self._settings.sync_from_config(self._config)
        if self._popup.isVisible() and self._popup._source_text.strip():
            self._on_popup_manual_translate(self._popup._source_text)

    # ── Service & Config CRUD ─────────────────────────────────────────────

    def switch_service(self, service_id: str) -> None:
        selected = self._config.select_service(service_id)
        if selected is None:
            return
        try:
            self._config.save()
        except Exception as exc:
            self._settings.show_feedback(f"切换服务保存失败：{exc}", False, "services")
            return
        self._last_hover_source = ""
        self._settings.sync_from_config(self._config)
        self._popup.sync_controls(self._config)
        self._rebuild_tray_services_menu()
        self._update_tray_labels()
        self._settings.show_feedback(
            f"已切换当前翻译服务：{selected.display_label()}", True, "services"
        )
        self._toast.show_message(f"已切换服务：{selected.name}", active=self._hover_enabled, duration_ms=1300)
        # If popup is open in full mode with source text, re-translate with newly chosen API
        if self._popup.isVisible() and not self._popup.is_compact_hover and self._popup._source_text.strip():
            self._on_popup_manual_translate(self._popup._source_text)

    def toggle_service_enabled(self, service_id: str, enabled: bool) -> None:
        target = self._config.set_service_enabled(service_id, bool(enabled))
        if target is None:
            return
        try:
            self._config.save()
        except Exception as exc:
            self._settings.show_feedback(f"保存启用状态失败：{exc}", False, "services")
            return
        self._last_hover_source = ""
        self._settings.sync_from_config(self._config)
        self._popup.sync_controls(self._config)
        self._rebuild_tray_services_menu()
        self._update_tray_labels()
        if enabled:
            self._settings.show_feedback(
                f"已启用 API「{target.name}」（其他已自动关闭）", True, "services"
            )
            self._toast.show_message(f"已启用 API：{target.name}", active=self._hover_enabled, duration_ms=1300)
        else:
            self._settings.show_feedback(f"已停用 API「{target.name}」", True, "services")
            self._toast.show_message(f"已停用 API：{target.name}", active=False, duration_ms=1200)

    def switch_active_model(self, model_id: str) -> None:
        clean = (model_id or "").strip()
        if not clean:
            return
        active = self._config.get_active_service()
        if active is None or not is_llm_protocol(active.api_protocol):
            return
        active.model = clean
        if clean not in active.available_models:
            active.available_models.insert(0, clean)
        self._config.upsert_service(active, set_active=True)
        try:
            self._config.save()
        except Exception as exc:
            self._settings.show_feedback(f"切换模型保存失败：{exc}", False, "overview")
            return
        self._last_hover_source = ""
        self._settings.sync_from_config(self._config)
        self._popup.sync_controls(self._config)
        self._rebuild_tray_services_menu()
        self._update_tray_labels()
        self._settings.show_feedback(f"已切换当前模型：{clean}", True, "services")
        self._toast.show_message(f"已切换模型：{clean}", active=self._hover_enabled, duration_ms=1200)

    def save_service(self, service: ServiceProfile, is_new: bool) -> None:
        saved = self._config.upsert_service(service, set_active=True)
        try:
            self._config.save()
        except Exception as exc:
            self._settings.show_feedback(f"保存失败：{exc}", False, "services")
            return
        self._last_hover_source = ""
        self._settings.sync_from_config(self._config)
        self._popup.sync_controls(self._config)
        self._rebuild_tray_services_menu()
        self._update_tray_labels()
        msg = (
            f"已新建并锁定名称「{saved.name}」，配置已立即生效"
            if is_new
            else f"服务「{saved.name}」参数已更新并生效（名称已锁定）"
        )
        self._settings.show_feedback(msg, True, "services")

    def delete_service(self, service_id: str) -> None:
        old_name = next((s.name for s in self._config.services if s.id == service_id), "")
        if not self._config.delete_service(service_id):
            return
        try:
            self._config.save()
        except Exception as exc:
            self._settings.show_feedback(f"删除失败：{exc}", False, "services")
            return
        self._last_hover_source = ""
        self._settings.sync_from_config(self._config)
        self._popup.sync_controls(self._config)
        self._rebuild_tray_services_menu()
        self._update_tray_labels()
        remaining = self._config.get_active_service()
        if remaining is not None:
            msg = f"已删除「{old_name}」，当前使用「{remaining.name}」"
        else:
            msg = f"已删除「{old_name}」，当前暂无已保存服务，请在下方配置新服务"
        self._settings.show_feedback(msg, True, "services")

    def fetch_models(self, service: ServiceProfile) -> None:
        self._settings.set_fetching_models(True)
        self._settings.show_feedback("正在从 API 拉取可用模型列表…", True, "services")

        def _worker() -> None:
            ok, models, msg = self._engine.fetch_models(service, self._config.timeout_sec)
            self._sig_fetch_models_done.emit(ok, models, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_fetch_models_done(self, ok: bool, models: object, message: str) -> None:
        self._settings.set_fetching_models(False)
        if not ok or not isinstance(models, list):
            self._settings.show_feedback(message, False, "services")
            return
        self._settings.apply_fetched_models(models)
        if not self._settings._creating_new_draft:
            active = self._config.get_active_service()
            if active is not None:
                active.available_models = list(models)
                if not active.model and models:
                    active.model = models[0]
                self._config.upsert_service(active, set_active=True)
                try:
                    self._config.save()
                    self._settings.sync_from_config(self._config)
                except Exception:
                    pass
        self._settings.show_feedback(message, True, "services")

    def test_service(self, service: ServiceProfile) -> None:
        self._settings.set_testing_api(True)
        self._settings.show_feedback("正在测试 API 连接…", True, "services")

        def _worker() -> None:
            ok, msg = self._engine.test_service(service, self._config.target_language)
            self._sig_api_test_done.emit(ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_api_test_done(self, ok: bool, message: str) -> None:
        self._settings.set_testing_api(False)
        self._settings.show_feedback(message, ok, "services")

    def save_preferences(self, new_cfg: AppConfig) -> None:
        theme_changed = new_cfg.theme != self._config.theme
        self._config.target_language = new_cfg.target_language
        self._config.capture_mode = new_cfg.capture_mode
        self._config.hover_delay_ms = new_cfg.hover_delay_ms
        self._config.custom_prompt = new_cfg.custom_prompt
        self._config.parallel_translate = new_cfg.parallel_translate
        self._config.hover_show_source = new_cfg.hover_show_source
        self._config.theme = new_cfg.theme
        self._config.font_size = new_cfg.font_size
        self._config.minimize_to_tray = new_cfg.minimize_to_tray
        self._config.ensure_valid()
        try:
            self._config.save()
        except Exception as exc:
            self._settings.show_feedback(f"保存设置失败：{exc}", False, "translate")
            return

        if theme_changed:
            self._apply_live_theme(self._config.theme)
        else:
            self._popup.apply_theme(self._theme, self._config.font_size)

        self._settings.sync_from_config(self._config)
        self._popup.sync_controls(self._config)
        self._settings.show_feedback("翻译与取词设置已保存生效", True, "translate")
        self._settings.show_feedback("外观与常规设置已保存生效", True, "appearance")

    def change_theme(self, theme_name: str) -> None:
        self._config.theme = theme_name
        self._apply_live_theme(theme_name)
        try:
            self._config.save()
        except Exception:
            pass

    def _apply_live_theme(self, theme_name: str) -> None:
        self._theme = apply_app_palette(self._app, theme_name)
        self._settings.apply_theme(self._theme)
        self._popup.apply_theme(self._theme, self._config.font_size)
        self._tray_menu.setStyleSheet(menu_qss(self._theme))
        self._tray_mode_menu.setStyleSheet(menu_qss(self._theme))
        self._tray_services_menu.setStyleSheet(menu_qss(self._theme))

    def clear_cache(self) -> None:
        self._engine.cache.clear()
        self._last_hover_source = ""
        self._settings.show_feedback("翻译缓存已清空", True, "appearance")
        self._toast.show_message("翻译缓存已清空", active=self._hover_enabled, duration_ms=1100)

    def quit_app(self) -> None:
        self._poll_timer.stop()
        self._sel_timer.stop()
        self._cancel_active_requests()
        self._engine.close()
        self._hotkeys.unregister_all()
        self._overlay.hide()
        self._popup.hide()
        self._toast.hide()
        self._tray.hide()
        self._settings.prepare_for_quit()
        self._app.quit()


# Backward-compatible alias
HoverPotController = GlanceController
