"""Swiss International Typographic Style Control Center for Glance v1.0.0.

Design principles:
- Strict 1px hairline architectural grid, 0px corners, flush-left typographic hierarchy.
- Monochrome paper/ink surface pierced by a single Swiss Vermilion Red signal accent.
- Radically concise 4-section layout (01 工作台 / 02 接口服务 / 03 快捷键 / 04 偏好设置).
- Zero native QComboBox: every dropdown uses bespoke spring-animated SwissDropdown.
- LeiBox-inspired 60fps spring physics across navigation rail, segmented bars, effort selector,
  toggles, and collapsible API configuration accordion.
"""

from __future__ import annotations

import os
from typing import List, Optional, Tuple

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent
from shiboken6 import isValid as qt_is_valid
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.config import (
    API_PRESETS,
    APP_DISPLAY_NAME,
    APP_VERSION,
    CAPTURE_MODES,
    PROXY_MODES,
    SERVICE_GROUP_DESCRIPTIONS,
    SERVICE_GROUPS,
    TARGET_LANGUAGES,
    TRANSLATION_MODE_DESCRIPTIONS,
    TRANSLATION_MODES,
    AppConfig,
    HotkeyConfig,
    ServiceProfile,
    get_presets_for_group,
    get_protocol_spec,
    get_protocols_for_group,
    is_llm_protocol,
)
from .brand import BrandLogoWidget, apply_win32_window_icon, create_app_icon
from .icons import render_icon
from .theme import ThemeTokens, get_theme, settings_window_qss
from .widgets import (
    DotMatrixPulse,
    HotkeyRecorderEdit,
    ServiceResultCard,
    SwissAccordion,
    SwissDropdown,
    SwissEffortSelector,
    SwissNavRail,
    SwissSegmentedControl,
    SwissToggle,
)


def _hairline(parent: QWidget) -> QFrame:
    line = QFrame(parent)
    line.setObjectName("Hairline")
    return line


def _eyebrow(text: str, parent: QWidget) -> QLabel:
    lbl = QLabel(text, parent)
    lbl.setObjectName("SectionEyebrow")
    return lbl


def _page_header(
    parent: QWidget,
    index_text: str,
    title_text: str,
    right_widget: Optional[QWidget] = None,
) -> QWidget:
    wrap = QWidget(parent)
    wrap.setObjectName("TransparentBox")
    v = QVBoxLayout(wrap)
    v.setContentsMargins(0, 0, 0, 4)
    v.setSpacing(4)

    idx_lbl = QLabel(index_text, wrap)
    idx_lbl.setObjectName("PageIndex")
    v.addWidget(idx_lbl)

    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 2)
    row.setSpacing(10)
    title = QLabel(title_text, wrap)
    title.setObjectName("PageTitle")
    row.addWidget(title)
    row.addStretch(1)
    if right_widget is not None:
        row.addWidget(right_widget, 0, Qt.AlignmentFlag.AlignBottom)
    v.addLayout(row)

    rule = QFrame(wrap)
    rule.setObjectName("TitleRule")
    v.addWidget(rule)
    return wrap


def _setting_row(
    parent: QWidget,
    title: str,
    caption: str,
    right_widget: QWidget,
) -> QWidget:
    row = QWidget(parent)
    row.setObjectName("TransparentBox")
    h = QHBoxLayout(row)
    h.setContentsMargins(16, 11, 16, 11)
    h.setSpacing(14)

    left = QVBoxLayout()
    left.setContentsMargins(0, 0, 0, 0)
    left.setSpacing(2)
    t_lbl = QLabel(title, row)
    t_lbl.setObjectName("RowTitle")
    left.addWidget(t_lbl)
    if caption:
        c_lbl = QLabel(caption, row)
        c_lbl.setObjectName("RowCaption")
        c_lbl.setWordWrap(True)
        left.addWidget(c_lbl)

    h.addLayout(left, 1)
    h.addWidget(right_widget, 0, Qt.AlignmentFlag.AlignVCenter)
    return row


def _field_box(parent: QWidget, label: str, widget: QWidget) -> QWidget:
    """Flush-left vertical Swiss form cell (crisp label above sharp control)."""
    box, _ = _dynamic_field_box(parent, label, widget)
    return box


def _dynamic_field_box(
    parent: QWidget, label: str, widget: QWidget
) -> Tuple[QWidget, QLabel]:
    """Flush-left vertical Swiss form cell returning (container, label) for dynamic visibility/text."""
    box = QWidget(parent)
    box.setObjectName("TransparentBox")
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(5)
    lbl = QLabel(label, box)
    lbl.setObjectName("FormLabel")
    v.addWidget(lbl)
    v.addWidget(widget)
    return box, lbl


class SettingsWindow(QWidget):
    """Swiss International Style Settings & Control Center (Hover / Pot / Dual modes)."""

    translation_mode_changed = Signal(str)  # "hover" | "pot" | "both"
    toggle_hover_requested = Signal()
    toggle_auto_select_requested = Signal(bool)
    toggle_clipboard_requested = Signal(bool)
    trigger_selection_requested = Signal()
    trigger_screenshot_requested = Signal()
    trigger_input_requested = Signal()

    switch_service_requested = Signal(str)
    toggle_service_enabled_requested = Signal(str, bool)
    quick_model_changed = Signal(str)
    save_service_requested = Signal(object, bool)
    delete_service_requested = Signal(str)
    fetch_models_requested = Signal(object)
    test_service_requested = Signal(object)

    save_hotkeys_requested = Signal(object)
    hotkey_recording_changed = Signal(bool)
    save_preferences_requested = Signal(object)
    theme_changed_requested = Signal(str)
    clear_cache_requested = Signal()
    quit_requested = Signal()

    _NAV_ITEMS: List[Tuple[str, str]] = [
        ("01", "工作台"),
        ("02", "接口服务"),
        ("03", "快捷键"),
        ("04", "偏好设置"),
    ]

    def __init__(self, config: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._config = config.clone()
        self._theme = get_theme(config.theme)
        self._hover_enabled = False
        self._force_quit = False
        self._syncing = False
        active_init = config.get_active_service()
        self._service_group: str = active_init.group() if active_init is not None else "api"
        self._editing_service_id: Optional[str] = active_init.id if active_init is not None else None
        self._last_synced_active_id: str = active_init.id if active_init is not None else ""
        self._creating_new_draft = active_init is None
        self._drawer_expanded = (active_init is None) or (
            is_llm_protocol(active_init.api_protocol) and not bool(active_init.api_key.strip())
        )
        self._current_available_models: List[str] = []

        self._all_dropdowns: List[SwissDropdown] = []
        self._static_toggles: List[SwissToggle] = []
        self._service_row_toggles: List[SwissToggle] = []
        self._all_segments: List[SwissSegmentedControl] = []

        self.setWindowTitle(f"{APP_DISPLAY_NAME} v{APP_VERSION}")
        self.setWindowIcon(create_app_icon())
        self.setMinimumSize(760, 560)
        self.resize(836, 636)

        self._build_ui()
        self.apply_theme(self._theme)
        self.sync_from_config(self._config)
        self._accordion.set_expanded(self._drawer_expanded, animate=False)
        self._switch_page(1 if not self._config.services else 0, animate=False)

    def _new_dropdown(
        self,
        parent: QWidget,
        editable: bool = False,
        placeholder: str = "请选择…",
    ) -> SwissDropdown:
        dd = SwissDropdown(
            self._theme,
            editable=editable,
            compact=False,
            placeholder=placeholder,
            parent=parent,
        )
        self._all_dropdowns.append(dd)
        return dd

    def _new_toggle(
        self, parent: QWidget, checked: bool = False, accent: Optional[str] = None
    ) -> SwissToggle:
        sw = SwissToggle(self._theme, checked=checked, accent_color=accent, parent=parent)
        self._static_toggles.append(sw)
        return sw

    def _new_segmented(
        self, options: List[Tuple[str, str]], parent: QWidget
    ) -> SwissSegmentedControl:
        seg = SwissSegmentedControl(options, self._theme, parent=parent)
        self._all_segments.append(seg)
        return seg

    def _build_ui(self) -> None:
        self.setObjectName("SettingsRoot")
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Left Swiss Architectural Index Rail ──
        sidebar = QFrame(self)
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(168)
        sb_v = QVBoxLayout(sidebar)
        sb_v.setContentsMargins(0, 22, 0, 16)
        sb_v.setSpacing(0)

        # Swiss geometric brand lockup
        brand_wrap = QWidget(sidebar)
        brand_wrap.setObjectName("TransparentBox")
        br = QHBoxLayout(brand_wrap)
        br.setContentsMargins(16, 0, 16, 18)
        br.setSpacing(9)

        self._logo = BrandLogoWidget(self._theme, size=28, parent=brand_wrap)

        name_col = QVBoxLayout()
        name_col.setContentsMargins(0, 0, 0, 0)
        name_col.setSpacing(0)
        brand_title = QLabel("GLANCE", brand_wrap)
        brand_title.setObjectName("BrandTitle")
        brand_ver = QLabel(f"v{APP_VERSION}", brand_wrap)
        brand_ver.setObjectName("BrandVersion")
        name_col.addWidget(brand_title)
        name_col.addWidget(brand_ver)

        br.addWidget(self._logo)
        br.addLayout(name_col, 1)
        sb_v.addWidget(brand_wrap)
        sb_v.addWidget(_hairline(sidebar))
        sb_v.addSpacing(10)

        # Numbered spring-gliding navigation rail
        self._nav_rail = SwissNavRail(self._NAV_ITEMS, self._theme, sidebar)
        self._nav_rail.current_changed.connect(lambda idx: self._switch_page(idx, animate=True))
        sb_v.addWidget(self._nav_rail)

        sb_v.addStretch(1)
        sb_v.addWidget(_hairline(sidebar))

        # Quiet Swiss DotMatrix status block
        status_wrap = QWidget(sidebar)
        status_wrap.setObjectName("TransparentBox")
        st_row = QHBoxLayout(status_wrap)
        st_row.setContentsMargins(16, 12, 14, 0)
        st_row.setSpacing(9)
        self._sb_matrix = DotMatrixPulse(self._theme, status_wrap)
        self._sb_status = QLabel("待机", status_wrap)
        self._sb_status.setObjectName("RowCaption")
        st_row.addWidget(self._sb_matrix)
        st_row.addWidget(self._sb_status, 1)
        sb_v.addWidget(status_wrap)

        root.addWidget(sidebar)

        # ── Right 4-Page Stack ──
        self._pages = QStackedWidget(self)
        self._pages.addWidget(self._wrap_scroll(self._build_overview_page()))
        self._pages.addWidget(self._wrap_scroll(self._build_services_page()))
        self._pages.addWidget(self._wrap_scroll(self._build_hotkeys_page()))
        self._pages.addWidget(self._wrap_scroll(self._build_preferences_page()))
        root.addWidget(self._pages, 1)

    def _wrap_scroll(self, page: QWidget) -> QScrollArea:
        page.setObjectName("PageContent")
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    # ── Page 01: Workspace (Overview & Mode Control) ──────────────────────

    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(30, 22, 30, 24)
        v.setSpacing(14)

        v.addWidget(_page_header(page, "01 / WORKSPACE", "工作台"))

        # ── Block A: Translation Mode (Hover / Pot / Dual) ──
        v.addWidget(_eyebrow("MODE · 翻译方式", page))
        mode_block = QFrame(page)
        mode_block.setObjectName("GridBlock")
        mv = QVBoxLayout(mode_block)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.setSpacing(0)

        seg_box = QWidget(mode_block)
        seg_box.setObjectName("TransparentBox")
        sv = QVBoxLayout(seg_box)
        sv.setContentsMargins(16, 14, 16, 12)
        sv.setSpacing(8)
        self._mode_segment = self._new_segmented(TRANSLATION_MODES, seg_box)
        self._mode_segment.changed.connect(self._on_mode_segment_changed)
        self._mode_desc_lbl = QLabel("", seg_box)
        self._mode_desc_lbl.setObjectName("RowCaption")
        self._mode_desc_lbl.setWordWrap(True)
        sv.addWidget(self._mode_segment)
        sv.addWidget(self._mode_desc_lbl)
        mv.addWidget(seg_box)

        mv.addWidget(_hairline(mode_block))

        # Hover translation switch row
        hover_right = QWidget(mode_block)
        hover_right.setObjectName("TransparentBox")
        hr = QHBoxLayout(hover_right)
        hr.setContentsMargins(0, 0, 0, 0)
        hr.setSpacing(10)
        self._hover_keycap = QLabel("Alt+Q", hover_right)
        self._hover_keycap.setObjectName("Keycap")
        self._hover_switch = self._new_toggle(hover_right, checked=False)
        self._hover_switch.clicked.connect(self._on_hover_switch_clicked)
        hr.addWidget(self._hover_keycap)
        hr.addWidget(self._hover_switch)

        self._hover_row = _setting_row(
            mode_block,
            "悬停实时翻译",
            "鼠标停顿取词，译文直接显示于光标下方",
            hover_right,
        )
        mv.addWidget(self._hover_row)

        self._pot_divider = _hairline(mode_block)
        mv.addWidget(self._pot_divider)

        # Auto-select on mouse highlight row
        self._auto_select_switch = self._new_toggle(mode_block, checked=True)
        self._auto_select_switch.toggled.connect(self._on_auto_select_switch_toggled)
        self._auto_select_row = _setting_row(
            mode_block,
            "鼠标划选自动翻译",
            "鼠标拖拽或双击选中任意句子，松手即在光标下方自动弹出译文",
            self._auto_select_switch,
        )
        mv.addWidget(self._auto_select_row)

        self._pot_actions_divider = _hairline(mode_block)
        mv.addWidget(self._pot_actions_divider)

        # Selection / Quick tools row
        self._pot_actions_row = QWidget(mode_block)
        self._pot_actions_row.setObjectName("TransparentBox")
        pr = QHBoxLayout(self._pot_actions_row)
        pr.setContentsMargins(16, 11, 16, 11)
        pr.setSpacing(8)

        pot_col = QVBoxLayout()
        pot_col.setContentsMargins(0, 0, 0, 0)
        pot_col.setSpacing(2)
        pt = QLabel("选中翻译快捷入口", self._pot_actions_row)
        pt.setObjectName("RowTitle")
        self._pot_caption_lbl = QLabel("划词 Alt+D · 截图 Alt+S · 输入 Alt+I", self._pot_actions_row)
        self._pot_caption_lbl.setObjectName("RowCaption")
        pot_col.addWidget(pt)
        pot_col.addWidget(self._pot_caption_lbl)

        self._btn_pot_input = QPushButton("输入窗", self._pot_actions_row)
        self._btn_pot_input.setObjectName("SecondaryBtn")
        self._btn_pot_input.setIconSize(QSize(13, 13))
        self._btn_pot_input.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pot_input.clicked.connect(self.trigger_input_requested.emit)

        self._btn_pot_screenshot = QPushButton("截图识别", self._pot_actions_row)
        self._btn_pot_screenshot.setObjectName("SecondaryBtn")
        self._btn_pot_screenshot.setIconSize(QSize(13, 13))
        self._btn_pot_screenshot.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pot_screenshot.clicked.connect(self.trigger_screenshot_requested.emit)

        pr.addLayout(pot_col, 1)
        pr.addWidget(self._btn_pot_input)
        pr.addWidget(self._btn_pot_screenshot)
        mv.addWidget(self._pot_actions_row)

        self._clip_divider = _hairline(mode_block)
        mv.addWidget(self._clip_divider)

        self._clip_switch = self._new_toggle(mode_block, checked=False)
        self._clip_switch.toggled.connect(self._on_clip_switch_toggled)
        self._clip_row = _setting_row(
            mode_block,
            "剪贴板监听",
            "复制文本后自动弹出翻译面板",
            self._clip_switch,
        )
        mv.addWidget(self._clip_row)
        v.addWidget(mode_block)

        # ── Block B: Active Service & Model (2-Column Swiss Grid) ──
        v.addWidget(_eyebrow("ENGINE · 当前翻译服务", page))
        api_block = QFrame(page)
        api_block.setObjectName("GridBlock")
        ah = QHBoxLayout(api_block)
        ah.setContentsMargins(16, 13, 16, 14)
        ah.setSpacing(14)

        self._overview_service_combo = self._new_dropdown(api_block, editable=False, placeholder="选择已保存服务…")
        self._overview_service_combo.currentIndexChanged.connect(self._on_overview_service_changed)

        self._overview_model_combo = self._new_dropdown(api_block, editable=True, placeholder="选择或输入模型…")
        self._overview_model_combo.activated.connect(self._on_overview_model_picked)
        if self._overview_model_combo.lineEdit() is not None:
            self._overview_model_combo.lineEdit().editingFinished.connect(
                self._on_overview_model_edited
            )

        ah.addWidget(_field_box(api_block, "已保存服务", self._overview_service_combo), 1)
        ah.addWidget(_field_box(api_block, "当前模型", self._overview_model_combo), 1)
        v.addWidget(api_block)

        self._overview_feedback = QLabel("", page)
        self._overview_feedback.setWordWrap(True)
        self._overview_feedback.setVisible(False)
        v.addWidget(self._overview_feedback)

        # ── Block C: Minimal Hover Test Strip ──
        self._test_zone_frame = QFrame(page)
        self._test_zone_frame.setObjectName("TestZone")
        tz = QVBoxLayout(self._test_zone_frame)
        tz.setContentsMargins(14, 11, 14, 11)
        tz.setSpacing(4)

        self._test_zone_tag = QLabel("TEST · 用鼠标划选或悬停在下方文字，立即验证翻译效果", self._test_zone_frame)
        self._test_zone_tag.setObjectName("SectionEyebrow")
        tz_line = QLabel(
            "Good design is as little design as possible — 鼠标选中或悬停此句立即翻译。",
            self._test_zone_frame,
        )
        tz_line.setWordWrap(True)
        tz_line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tz_line.setStyleSheet("font-size: 13.5px; font-weight: 500; background: transparent;")
        tz.addWidget(self._test_zone_tag)
        tz.addWidget(tz_line)
        v.addWidget(self._test_zone_frame)

        v.addStretch(1)
        return page

    # ── Page 02: Interface Services (Subdivided: API 服务 | 接口翻译) ───────

    def _build_services_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(30, 22, 30, 24)
        v.setSpacing(14)

        self._add_service_btn = QPushButton("新建 API", page)
        self._add_service_btn.setObjectName("PrimaryBtn")
        self._add_service_btn.setIconSize(QSize(12, 12))
        self._add_service_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_service_btn.clicked.connect(self._on_start_new_draft)
        v.addWidget(_page_header(page, "02 / INTERFACE SERVICES", "接口服务", self._add_service_btn))

        # ── Sub-category Switcher: API 服务 (AI 模型) | 接口翻译 (传统/词典) ──
        group_block = QFrame(page)
        group_block.setObjectName("GridBlock")
        gv = QVBoxLayout(group_block)
        gv.setContentsMargins(16, 13, 16, 13)
        gv.setSpacing(8)
        self._service_group_segment = self._new_segmented(SERVICE_GROUPS, group_block)
        self._service_group_segment.changed.connect(self._on_service_group_changed)
        self._service_group_desc_lbl = QLabel(SERVICE_GROUP_DESCRIPTIONS["api"], group_block)
        self._service_group_desc_lbl.setObjectName("RowCaption")
        self._service_group_desc_lbl.setWordWrap(True)
        gv.addWidget(self._service_group_segment)
        gv.addWidget(self._service_group_desc_lbl)
        v.addWidget(group_block)

        # ── Saved Services List (filtered by active sub-category) ──
        self._services_list_eyebrow = _eyebrow(
            "API SERVICES · 点击编辑 · 右侧开关全局互斥启用（同时仅允许启用一个）",
            page,
        )
        v.addWidget(self._services_list_eyebrow)
        list_block = QFrame(page)
        list_block.setObjectName("GridBlock")
        self._services_list_layout = QVBoxLayout(list_block)
        self._services_list_layout.setContentsMargins(0, 0, 0, 0)
        self._services_list_layout.setSpacing(0)
        v.addWidget(list_block)

        # ── Collapsible Spring Accordion: Service Configuration ──
        self._accordion = SwissAccordion(
            "AI 模型 API 配置详情",
            self._theme,
            expanded=self._drawer_expanded,
            parent=page,
        )
        self._accordion.toggled.connect(self._on_accordion_toggled)

        body = self._accordion.body
        dv = QVBoxLayout(body)
        dv.setContentsMargins(16, 14, 16, 16)
        dv.setSpacing(12)

        # Row 1: Saved Service selector + New Blank + Delete
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self._drawer_service_combo = self._new_dropdown(body, editable=False, placeholder="选择已保存配置…")
        self._drawer_service_combo.currentIndexChanged.connect(self._on_drawer_service_changed)

        self._new_blank_btn = QPushButton("新建空白", body)
        self._new_blank_btn.setObjectName("SecondaryBtn")
        self._new_blank_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_blank_btn.clicked.connect(self._on_start_new_draft)

        self._del_service_btn = QPushButton("删除", body)
        self._del_service_btn.setObjectName("DangerBtn")
        self._del_service_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._del_service_btn.clicked.connect(self._on_delete_current_service)

        top_row.addWidget(self._drawer_service_combo, 1)
        top_row.addWidget(self._new_blank_btn)
        top_row.addWidget(self._del_service_btn)
        drawer_box, self._drawer_service_label_lbl = _dynamic_field_box(
            body, "已保存 API", self._wrap_layout(body, top_row)
        )
        dv.addWidget(drawer_box)

        # Row 2: Custom Immutable Name
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self._service_name_edit = QLineEdit(body)
        self._service_name_edit.setPlaceholderText("自定义名称（保存后永久锁定不可更改）")
        self._name_lock_badge = QLabel("已锁定", body)
        self._name_lock_badge.setObjectName("LockBadgeLocked")
        name_row.addWidget(self._service_name_edit, 1)
        name_row.addWidget(self._name_lock_badge)
        dv.addWidget(_field_box(body, "配置名称", self._wrap_layout(body, name_row)))

        # Row 3 (2-column Swiss Grid): Preset Template | API Protocol / Translate Interface
        grid_r3 = QHBoxLayout()
        grid_r3.setSpacing(12)

        self._preset_combo = self._new_dropdown(body, editable=False, placeholder="选择常用模板…")
        self._preset_combo.currentTextChanged.connect(self._on_preset_selected)

        self._protocol_combo = self._new_dropdown(body, editable=False, placeholder="选择接口…")
        self._protocol_combo.currentIndexChanged.connect(self._on_protocol_changed)

        preset_box, self._preset_label_lbl = _dynamic_field_box(body, "快捷模板", self._preset_combo)
        proto_box, self._protocol_label_lbl = _dynamic_field_box(body, "API 协议", self._protocol_combo)
        grid_r3.addWidget(preset_box, 1)
        grid_r3.addWidget(proto_box, 1)
        dv.addLayout(grid_r3)

        # Protocol Hint Banner (shown for free / dictionary / special protocols)
        self._protocol_hint_lbl = QLabel("", body)
        self._protocol_hint_lbl.setWordWrap(True)
        self._protocol_hint_lbl.setVisible(False)
        dv.addWidget(self._protocol_hint_lbl)

        # Dynamic Option Dropdown (e.g., DeepL mode / Baidu Field domain)
        self._option_combo = self._new_dropdown(body, editable=False, placeholder="请选择…")
        self._option_combo.currentIndexChanged.connect(self._on_service_option_changed)
        self._option_box, self._option_label_lbl = _dynamic_field_box(
            body, "接口选项", self._option_combo
        )
        self._option_box.setVisible(False)
        dv.addWidget(self._option_box)

        # Row 4: Base URL (dynamic label & visibility)
        self._base_url_edit = QLineEdit(body)
        self._base_url_box, self._base_url_label_lbl = _dynamic_field_box(
            body, "Base URL", self._base_url_edit
        )
        dv.addWidget(self._base_url_box)

        # Row 4.5: Secondary Credential (App ID / AccessKey ID / SecretId / AppKey / Username)
        self._api_id_edit = QLineEdit(body)
        self._api_id_box, self._api_id_label_lbl = _dynamic_field_box(
            body, "App ID", self._api_id_edit
        )
        self._api_id_box.setVisible(False)
        dv.addWidget(self._api_id_box)

        # Row 5: API Key / Secret / Token (dynamic label & visibility)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self._api_key_edit = QLineEdit(body)
        self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_edit.setPlaceholderText("输入 API Key（本地 Ollama 可留空）")
        self._toggle_key_btn = QPushButton(body)
        self._toggle_key_btn.setObjectName("SecondaryBtn")
        self._toggle_key_btn.setFixedSize(36, 34)
        self._toggle_key_btn.setIconSize(QSize(15, 15))
        self._toggle_key_btn.setToolTip("显示 / 隐藏密钥")
        self._toggle_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self._api_key_edit, 1)
        key_row.addWidget(self._toggle_key_btn)
        self._api_key_box, self._api_key_label_lbl = _dynamic_field_box(
            body, "API Key", self._wrap_layout(body, key_row)
        )
        dv.addWidget(self._api_key_box)

        # Row 6: Model Name (Editable SwissDropdown) + Fetch Models (LLM only)
        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        self._model_combo = self._new_dropdown(body, editable=True, placeholder="选择或输入模型 ID…")
        self._fetch_models_btn = QPushButton("获取模型", body)
        self._fetch_models_btn.setObjectName("SecondaryBtn")
        self._fetch_models_btn.setFixedWidth(88)
        self._fetch_models_btn.setFixedHeight(34)
        self._fetch_models_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._fetch_models_btn.clicked.connect(self._on_fetch_models_clicked)
        model_row.addWidget(self._model_combo, 1)
        model_row.addWidget(self._fetch_models_btn)
        self._model_box, self._model_label_lbl = _dynamic_field_box(
            body, "模型名称", self._wrap_layout(body, model_row)
        )
        dv.addWidget(self._model_box)

        # Row 7: LeiBox-inspired SwissEffortSelector (关 / 低 / 中 / 高)
        self._thinking_selector = SwissEffortSelector(self._theme, body)
        self._thinking_box, self._thinking_label_lbl = _dynamic_field_box(
            body, "思考强度", self._thinking_selector
        )
        dv.addWidget(self._thinking_box)

        # Row 8: Proxy Mode
        self._proxy_combo = self._new_dropdown(body, editable=False, placeholder="选择网络模式…")
        for code, label in PROXY_MODES:
            self._proxy_combo.addItem(label, code)
        dv.addWidget(_field_box(body, "网络模式", self._proxy_combo))

        dv.addWidget(_hairline(body))

        # Action Bar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self._test_api_btn = QPushButton("测试连接", body)
        self._test_api_btn.setObjectName("SecondaryBtn")
        self._test_api_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_api_btn.clicked.connect(self._on_test_service_clicked)

        self._save_as_btn = QPushButton("另存为新 API", body)
        self._save_as_btn.setObjectName("SecondaryBtn")
        self._save_as_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_as_btn.clicked.connect(self._on_save_as_new_clicked)

        self._save_service_btn = QPushButton("保存并应用", body)
        self._save_service_btn.setObjectName("PrimaryBtn")
        self._save_service_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_service_btn.clicked.connect(self._on_save_service_clicked)

        btn_row.addWidget(self._test_api_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self._save_as_btn)
        btn_row.addWidget(self._save_service_btn)
        dv.addLayout(btn_row)

        v.addWidget(self._accordion)

        self._services_feedback = QLabel("", page)
        self._services_feedback.setWordWrap(True)
        self._services_feedback.setVisible(False)
        v.addWidget(self._services_feedback)

        v.addStretch(1)
        return page

    # ── Page 03: Global Shortcuts ─────────────────────────────────────────

    def _build_hotkeys_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(30, 22, 30, 24)
        v.setSpacing(14)

        v.addWidget(_page_header(page, "03 / SHORTCUTS", "快捷键"))
        v.addWidget(_eyebrow("GLOBAL HOTKEYS · 点击右侧按键框后直接按下组合键", page))

        block = QFrame(page)
        block.setObjectName("GridBlock")
        bv = QVBoxLayout(block)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(0)

        self._hk_hover = HotkeyRecorderEdit("Alt+Q", block)
        self._hk_selection = HotkeyRecorderEdit("Alt+D", block)
        self._hk_screenshot = HotkeyRecorderEdit("Alt+S", block)
        self._hk_input = HotkeyRecorderEdit("Alt+I", block)
        for ed in (self._hk_hover, self._hk_selection, self._hk_screenshot, self._hk_input):
            ed.recording_active.connect(self.hotkey_recording_changed.emit)

        bv.addWidget(_setting_row(block, "悬停翻译开关", "开启或暂停鼠标悬停取词翻译", self._hk_hover))
        bv.addWidget(_hairline(block))
        bv.addWidget(_setting_row(block, "划词翻译", "选中任意软件文本后按热键立即弹出完整翻译面板", self._hk_selection))
        bv.addWidget(_hairline(block))
        bv.addWidget(_setting_row(block, "截图识别", "框选屏幕区域进行 OCR 翻译", self._hk_screenshot))
        bv.addWidget(_hairline(block))
        bv.addWidget(_setting_row(block, "输入窗口", "呼出独立翻译输入框", self._hk_input))
        v.addWidget(block)

        btn_row = QHBoxLayout()
        reset_btn = QPushButton("恢复默认", page)
        reset_btn.setObjectName("SecondaryBtn")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self._reset_default_hotkeys)

        save_btn = QPushButton("保存快捷键", page)
        save_btn.setObjectName("PrimaryBtn")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._on_save_hotkeys_clicked)

        btn_row.addWidget(reset_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(save_btn)
        v.addLayout(btn_row)

        self._hotkey_feedback = QLabel("", page)
        self._hotkey_feedback.setWordWrap(True)
        self._hotkey_feedback.setVisible(False)
        v.addWidget(self._hotkey_feedback)
        v.addStretch(1)
        return page

    # ── Page 04: Preferences (Translate + Appearance unified) ─────────────

    def _build_preferences_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(30, 22, 30, 24)
        v.setSpacing(14)

        v.addWidget(_page_header(page, "04 / PREFERENCES", "偏好设置"))

        # ── Block A: Translation & Capture ──
        v.addWidget(_eyebrow("TRANSLATION · 翻译与取词", page))
        t_block = QFrame(page)
        t_block.setObjectName("GridBlock")
        tv = QVBoxLayout(t_block)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(0)

        # 2-column dropdown strip: Target Language | Capture Engine
        dd_wrap = QWidget(t_block)
        dd_wrap.setObjectName("TransparentBox")
        dd_h = QHBoxLayout(dd_wrap)
        dd_h.setContentsMargins(16, 13, 16, 13)
        dd_h.setSpacing(14)

        self._lang_combo = self._new_dropdown(dd_wrap, editable=False)
        for code, label in TARGET_LANGUAGES:
            self._lang_combo.addItem(label, code)

        self._capture_combo = self._new_dropdown(dd_wrap, editable=False)
        for code, label in CAPTURE_MODES:
            self._capture_combo.addItem(label, code)

        dd_h.addWidget(_field_box(dd_wrap, "目标语言", self._lang_combo), 1)
        dd_h.addWidget(_field_box(dd_wrap, "悬停取词引擎", self._capture_combo), 1)
        tv.addWidget(dd_wrap)

        tv.addWidget(_hairline(t_block))

        # Hover delay slider row
        delay_right = QWidget(t_block)
        delay_right.setObjectName("TransparentBox")
        dr = QHBoxLayout(delay_right)
        dr.setContentsMargins(0, 0, 0, 0)
        dr.setSpacing(10)
        self._delay_slider = QSlider(Qt.Orientation.Horizontal, delay_right)
        self._delay_slider.setRange(150, 900)
        self._delay_slider.setSingleStep(50)
        self._delay_slider.setFixedWidth(160)
        self._delay_val_lbl = QLabel("320 ms", delay_right)
        self._delay_val_lbl.setObjectName("MonoVal")
        self._delay_val_lbl.setFixedWidth(54)
        self._delay_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._delay_slider.valueChanged.connect(lambda val: self._delay_val_lbl.setText(f"{val} ms"))
        dr.addWidget(self._delay_slider)
        dr.addWidget(self._delay_val_lbl)
        tv.addWidget(_setting_row(t_block, "悬停停顿延迟", "光标静止超过此时间触发取词", delay_right))

        tv.addWidget(_hairline(t_block))

        self._hover_source_switch = self._new_toggle(t_block, checked=True)
        tv.addWidget(_setting_row(t_block, "悬停弹窗显示原文", "在译文上方保留一行精简原文预览", self._hover_source_switch))

        tv.addWidget(_hairline(t_block))

        prompt_wrap = QWidget(t_block)
        prompt_wrap.setObjectName("TransparentBox")
        pv = QVBoxLayout(prompt_wrap)
        pv.setContentsMargins(16, 11, 16, 13)
        pv.setSpacing(6)
        self._custom_prompt_edit = QPlainTextEdit(prompt_wrap)
        self._custom_prompt_edit.setPlaceholderText("可选：覆盖默认翻译指令（留空则使用极速内置 Prompt）")
        self._custom_prompt_edit.setFixedHeight(58)
        pv.addWidget(_field_box(prompt_wrap, "自定义系统提示词", self._custom_prompt_edit))
        tv.addWidget(prompt_wrap)

        v.addWidget(t_block)

        # ── Block B: Appearance & System ──
        v.addWidget(_eyebrow("INTERFACE · 外观与常规", page))
        a_block = QFrame(page)
        a_block.setObjectName("GridBlock")
        av = QVBoxLayout(a_block)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(0)

        self._theme_segment = self._new_segmented([("light", "浅色 · 纸白"), ("dark", "深色 · 炭黑")], a_block)
        self._theme_segment.setFixedWidth(210)
        self._theme_segment.changed.connect(self._on_theme_segment_changed)
        av.addWidget(_setting_row(a_block, "界面主题", "瑞士纸白 / 炭黑高对比主题即时切换", self._theme_segment))

        av.addWidget(_hairline(a_block))

        font_right = QWidget(a_block)
        font_right.setObjectName("TransparentBox")
        fr = QHBoxLayout(font_right)
        fr.setContentsMargins(0, 0, 0, 0)
        fr.setSpacing(10)
        self._font_slider = QSlider(Qt.Orientation.Horizontal, font_right)
        self._font_slider.setRange(12, 20)
        self._font_slider.setFixedWidth(160)
        self._font_val_lbl = QLabel("14 px", font_right)
        self._font_val_lbl.setObjectName("MonoVal")
        self._font_val_lbl.setFixedWidth(48)
        self._font_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._font_slider.valueChanged.connect(lambda val: self._font_val_lbl.setText(f"{val} px"))
        fr.addWidget(self._font_slider)
        fr.addWidget(self._font_val_lbl)
        av.addWidget(_setting_row(a_block, "译文字号", "浮窗译文阅读尺寸", font_right))

        av.addWidget(_hairline(a_block))

        self._tray_switch = self._new_toggle(a_block, checked=True)
        av.addWidget(_setting_row(a_block, "关闭窗口时最小化到托盘", "保持全局快捷键与悬停取词后台常驻", self._tray_switch))
        v.addWidget(a_block)

        # Footer action bar
        foot = QHBoxLayout()
        foot.setSpacing(8)
        clear_btn = QPushButton("清空缓存", page)
        clear_btn.setObjectName("SecondaryBtn")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self.clear_cache_requested.emit)

        quit_btn = QPushButton("退出程序", page)
        quit_btn.setObjectName("DangerBtn")
        quit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_btn.clicked.connect(self.quit_requested.emit)

        save_pref_btn = QPushButton("保存偏好设置", page)
        save_pref_btn.setObjectName("PrimaryBtn")
        save_pref_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_pref_btn.clicked.connect(self._on_save_preferences_clicked)

        foot.addWidget(clear_btn)
        foot.addWidget(quit_btn)
        foot.addStretch(1)
        foot.addWidget(save_pref_btn)
        v.addLayout(foot)

        self._pref_feedback = QLabel("", page)
        self._pref_feedback.setWordWrap(True)
        self._pref_feedback.setVisible(False)
        v.addWidget(self._pref_feedback)
        v.addStretch(1)
        return page

    @staticmethod
    def _wrap_layout(parent: QWidget, layout: QHBoxLayout) -> QWidget:
        w = QWidget(parent)
        w.setObjectName("TransparentBox")
        layout.setContentsMargins(0, 0, 0, 0)
        w.setLayout(layout)
        return w

    # ── Navigation & Theme Refresh ────────────────────────────────────────

    def _switch_page(self, index: int, animate: bool = True) -> None:
        self._pages.setCurrentIndex(index)
        self._nav_rail.set_current(index, animate=animate)

    def _refresh_static_icons(self) -> None:
        t = self._theme
        self._logo.apply_theme(t)
        self._add_service_btn.setIcon(render_icon("plus", t.ink_invert, 12))
        self._btn_pot_input.setIcon(render_icon("input", t.ink, 13))
        self._btn_pot_screenshot.setIcon(render_icon("screenshot", t.ink, 13))
        is_hidden = self._api_key_edit.echoMode() == QLineEdit.EchoMode.Password
        self._toggle_key_btn.setIcon(render_icon("eye" if is_hidden else "eye_off", t.ink, 14))

    def apply_theme(self, theme: ThemeTokens) -> None:
        self._theme = theme
        self._config.theme = theme.name
        self.setStyleSheet(settings_window_qss(theme))
        self._nav_rail.apply_theme(theme)
        self._sb_matrix.apply_theme(theme)
        self._accordion.apply_theme(theme)
        self._thinking_selector.apply_theme(theme)
        for dd in self._all_dropdowns:
            if qt_is_valid(dd):
                dd.apply_theme(theme)
        for sw in (*self._static_toggles, *self._service_row_toggles):
            if qt_is_valid(sw):
                sw.apply_theme(theme)
        for seg in self._all_segments:
            if qt_is_valid(seg):
                seg.apply_theme(theme)
        self._refresh_static_icons()
        self._apply_protocol_hint_style()
        self._rebuild_services_list_cards()

    def _group_services(self, group: Optional[str] = None) -> List[ServiceProfile]:
        target = group or self._service_group
        return [s for s in self._config.services if s.group() == target]

    def _get_editing_service(self) -> Optional[ServiceProfile]:
        if not self._editing_service_id:
            return None
        for s in self._config.services:
            if s.id == self._editing_service_id and s.group() == self._service_group:
                return s
        return None

    def _apply_service_group_chrome(self) -> None:
        is_api = self._service_group == "api"
        self._service_group_segment.set_value(self._service_group, animate=False)
        self._service_group_desc_lbl.setText(
            SERVICE_GROUP_DESCRIPTIONS.get(self._service_group, "")
        )
        self._add_service_btn.setText("新建 API" if is_api else "新建接口")
        self._accordion.set_title("AI 模型 API 配置详情" if is_api else "接口翻译配置详情")
        self._drawer_service_label_lbl.setText("已保存 API" if is_api else "已保存接口")
        self._protocol_label_lbl.setText("API 协议" if is_api else "翻译接口")
        self._save_as_btn.setText("另存为新 API" if is_api else "另存为新接口")
        self._service_name_edit.setPlaceholderText(
            "自定义 API 名称（保存后永久锁定不可更改）"
            if is_api
            else "自定义接口名称（如 Bing / Google / 百度翻译，保存后永久锁定）"
        )

        # Populate presets & protocols strictly for the active sub-group
        self._preset_combo.blockSignals(True)
        self._preset_combo.clear()
        self._preset_combo.addItem(
            "选择常用 AI 模型模板…" if is_api else "选择常用翻译 / 词典接口…",
            "",
        )
        for name, _ in get_presets_for_group(self._service_group):
            self._preset_combo.addItem(name, name)
        self._preset_combo.setCurrentIndex(0)
        self._preset_combo.blockSignals(False)

        self._protocol_combo.blockSignals(True)
        self._protocol_combo.clear()
        for code, label in get_protocols_for_group(self._service_group):
            self._protocol_combo.addItem(label, code)
        self._protocol_combo.blockSignals(False)

        # Update list eyebrow with global active status clue
        enabled = self._config.get_enabled_service()
        prefix = "API SERVICES · AI 模型服务" if is_api else "TRANSLATE INTERFACES · 接口翻译"
        if enabled is not None and enabled.group() != self._service_group:
            other_grp = "API 服务" if enabled.group() == "api" else "接口翻译"
            self._services_list_eyebrow.setText(
                f"{prefix} · 全局互斥（当前已启用 {other_grp}：{enabled.name}）"
            )
        else:
            self._services_list_eyebrow.setText(
                f"{prefix} · 点击编辑 · 右侧开关全局互斥启用（同时仅允许启用一个）"
            )

    def _populate_group_drawer_combo(self, selected_id: Optional[str]) -> None:
        group_svcs = self._group_services()
        self._drawer_service_combo.blockSignals(True)
        self._drawer_service_combo.clear()
        sel_idx = -1
        for idx, svc in enumerate(group_svcs):
            self._drawer_service_combo.addItem(svc.display_label(), svc.id)
            if selected_id and svc.id == selected_id:
                sel_idx = idx
        if sel_idx >= 0:
            self._drawer_service_combo.setCurrentIndex(sel_idx)
        self._drawer_service_combo.blockSignals(False)
        self._del_service_btn.setEnabled(selected_id is not None and sel_idx >= 0)

    def _load_service_into_form(self, svc: Optional[ServiceProfile]) -> None:
        self._preset_combo.blockSignals(True)
        self._preset_combo.setCurrentIndex(0)
        self._preset_combo.blockSignals(False)

        if svc is not None:
            self._editing_service_id = svc.id
            self._creating_new_draft = False
            self._service_name_edit.setText(svc.name)
            self._set_name_locked(True)
            self._protocol_combo.blockSignals(True)
            pidx = self._protocol_combo.findData(svc.api_protocol)
            if pidx >= 0:
                self._protocol_combo.setCurrentIndex(pidx)
            self._protocol_combo.blockSignals(False)
            self._base_url_edit.setText(svc.api_base_url)
            self._api_id_edit.setText(svc.api_id)
            self._api_key_edit.setText(svc.api_key)
            self._populate_option_dropdown(svc.api_protocol, svc.service_option)
            self._thinking_selector.set_value(svc.thinking_effort, animate=False)
            pridx = self._proxy_combo.findData(svc.proxy_mode)
            if pridx >= 0:
                self._proxy_combo.setCurrentIndex(pridx)
            if is_llm_protocol(svc.api_protocol):
                self._populate_model_dropdowns(svc.available_models, svc.model, update_overview=False)
            else:
                self._populate_model_dropdowns([], "", update_overview=False)
        else:
            self._editing_service_id = None
            self._creating_new_draft = True
            self._service_name_edit.clear()
            self._set_name_locked(False)
            self._protocol_combo.blockSignals(True)
            self._protocol_combo.setCurrentIndex(0)
            self._protocol_combo.blockSignals(False)
            default_proto = str(self._protocol_combo.currentData() or "openai_chat")
            spec = get_protocol_spec(default_proto)
            self._populate_option_dropdown(default_proto, spec.default_option)
            self._base_url_edit.setText(spec.default_url if spec.show_url and not spec.url_required else "")
            self._api_id_edit.clear()
            self._api_key_edit.clear()
            self._populate_model_dropdowns([], "", update_overview=False)
            self._thinking_selector.set_value("low", animate=False)
            pridx = self._proxy_combo.findData(spec.default_proxy)
            self._proxy_combo.setCurrentIndex(pridx if pridx >= 0 else 0)
        self._update_protocol_fields()

    def _on_service_group_changed(self, group: str) -> None:
        if self._syncing or group not in ("api", "interface"):
            return
        self._service_group = group
        self._syncing = True
        try:
            self._apply_service_group_chrome()
            group_svcs = self._group_services(group)
            active = self._config.get_active_service()
            if active is not None and active.group() == group:
                target: Optional[ServiceProfile] = active
            elif group_svcs:
                target = next((s for s in group_svcs if s.enabled), group_svcs[0])
            else:
                target = None
            self._populate_group_drawer_combo(target.id if target is not None else None)
            self._load_service_into_form(target)
        finally:
            self._syncing = False

        if target is None:
            self._accordion.set_expanded(True, animate=True)
        self._rebuild_services_list_cards()
        self._update_accordion_summary()

    def _on_accordion_toggled(self, expanded: bool) -> None:
        self._drawer_expanded = expanded
        self._update_accordion_summary()

    def _update_accordion_summary(self) -> None:
        editing = self._get_editing_service()
        is_api = self._service_group == "api"
        noun = "API" if is_api else "翻译接口"
        if editing is None or self._creating_new_draft:
            self._accordion.set_summary(
                f"正在新建{noun}" if self._drawer_expanded else f"展开新建{noun}"
            )
            return
        if self._drawer_expanded:
            self._accordion.set_summary("收起配置")
        else:
            self._accordion.set_summary(f"当前：{editing.name} · 展开编辑")

    def _set_name_locked(self, locked: bool) -> None:
        self._service_name_edit.setReadOnly(locked)
        self._service_name_edit.setProperty("locked", "true" if locked else "false")
        self._service_name_edit.style().unpolish(self._service_name_edit)
        self._service_name_edit.style().polish(self._service_name_edit)
        if locked:
            self._name_lock_badge.setText("LOCKED")
            self._name_lock_badge.setObjectName("LockBadgeLocked")
            self._service_name_edit.setToolTip("此服务名称保存后已永久锁定，不可更改")
        else:
            self._name_lock_badge.setText("EDITABLE")
            self._name_lock_badge.setObjectName("LockBadgeEditable")
            self._service_name_edit.setToolTip("请输入自定义名称，保存后永久锁定不可更改")
        self._name_lock_badge.style().unpolish(self._name_lock_badge)
        self._name_lock_badge.style().polish(self._name_lock_badge)

    def _rebuild_services_list_cards(self) -> None:
        self._service_row_toggles.clear()
        while self._services_list_layout.count():
            item = self._services_list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        group_svcs = self._group_services()
        if not group_svcs:
            is_api = self._service_group == "api"
            empty_row = QFrame()
            empty_row.setObjectName("ServiceRow")
            eh = QHBoxLayout(empty_row)
            eh.setContentsMargins(14, 14, 14, 14)
            eh.setSpacing(12)
            idx_lbl = QLabel("00", empty_row)
            idx_lbl.setObjectName("MonoVal")
            idx_lbl.setFixedWidth(22)
            idx_lbl.setStyleSheet(f"color: {self._theme.ink_muted};")
            col = QVBoxLayout()
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(2)
            title = QLabel(
                "尚未配置任何 AI 模型 API 服务" if is_api else "尚未配置任何接口翻译服务",
                empty_row,
            )
            title.setObjectName("RowTitle")
            cap = QLabel(
                "请在下方「AI 模型 API 配置详情」选择模板或协议，配置您的 AI 模型 API"
                if is_api
                else "支持 Google / Bing / 词典 / DeepL / 百度 / 阿里 / 腾讯 / 有道等 16 种接口，请在下方选择模板快速添加",
                empty_row,
            )
            cap.setObjectName("RowCaption")
            cap.setWordWrap(True)
            col.addWidget(title)
            col.addWidget(cap)
            eh.addWidget(idx_lbl)
            eh.addLayout(col, 1)
            self._services_list_layout.addWidget(empty_row)
            return

        for idx, svc in enumerate(group_svcs):
            if idx > 0:
                self._services_list_layout.addWidget(_hairline(self))

            row = QFrame()
            is_enabled = bool(svc.enabled)
            row.setObjectName("ServiceRowActive" if is_enabled else "ServiceRow")

            h = QHBoxLayout(row)
            h.setContentsMargins(14, 10, 14, 10)
            h.setSpacing(12)

            idx_lbl = QLabel(f"{idx + 1:02d}", row)
            idx_lbl.setObjectName("MonoVal")
            idx_lbl.setFixedWidth(22)
            idx_lbl.setStyleSheet(
                f"color: {self._theme.accent if is_enabled else self._theme.ink_muted};"
            )

            name_btn = QPushButton(svc.name, row)
            name_btn.setObjectName("ServiceSelectBtn")
            name_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            name_btn.clicked.connect(
                lambda _=False, sid=svc.id: self._select_and_open_service(sid)
            )

            meta = QLabel(svc.short_meta(), row)
            meta.setObjectName("RowCaption")

            col = QVBoxLayout()
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(2)
            col.addWidget(name_btn)
            col.addWidget(meta)

            sw = SwissToggle(self._theme, checked=is_enabled, parent=row)
            sw.setToolTip("启用此翻译服务（开启时自动关闭其他已启用服务）")
            sw.toggled.connect(
                lambda checked, sid=svc.id: self.toggle_service_enabled_requested.emit(sid, checked)
            )
            self._service_row_toggles.append(sw)

            h.addWidget(idx_lbl)
            h.addLayout(col, 1)
            h.addWidget(sw)
            self._services_list_layout.addWidget(row)

    def _select_and_open_service(self, service_id: str) -> None:
        self._accordion.set_expanded(True, animate=True)
        self.switch_service_requested.emit(service_id)

    def _populate_model_dropdowns(
        self, models: List[str], current_model: str, update_overview: bool = True
    ) -> None:
        clean: List[str] = []
        seen: set[str] = set()
        for m in models:
            ms = str(m).strip()
            if ms and ms not in seen:
                seen.add(ms)
                clean.append(ms)
        cur = (current_model or "").strip()
        if cur and cur not in seen:
            clean.insert(0, cur)
        self._current_available_models = clean

        prev_sync = self._syncing
        self._syncing = True
        try:
            targets = (
                (self._model_combo, self._overview_model_combo)
                if update_overview
                else (self._model_combo,)
            )
            for dd in targets:
                dd.blockSignals(True)
                dd.clear()
                for m in clean:
                    dd.addItem(m, m)
                dd.setCurrentText(cur)
                dd.blockSignals(False)
        finally:
            self._syncing = prev_sync

    # ── Sync From Config ──────────────────────────────────────────────────

    def sync_from_config(self, config: AppConfig) -> None:
        self._config = config.clone()
        self._creating_new_draft = False
        active = self._config.get_active_service()

        self._syncing = True
        try:
            # Translation mode segmented bar + dynamic row visibility
            mode = self._config.translation_mode
            self._mode_segment.set_value(mode, animate=False)
            self._mode_desc_lbl.setText(TRANSLATION_MODE_DESCRIPTIONS.get(mode, ""))
            show_hover = mode in ("hover", "both")
            show_pot = mode in ("pot", "both")
            self._hover_row.setVisible(show_hover)
            self._pot_divider.setVisible(show_hover and show_pot)
            self._auto_select_row.setVisible(show_pot)
            self._pot_actions_divider.setVisible(show_pot)
            self._pot_actions_row.setVisible(show_pot)
            self._clip_divider.setVisible(show_pot)
            self._clip_row.setVisible(show_pot)
            self._test_zone_frame.setVisible(True)
            test_hints = {
                "hover": "TEST · 开启悬停翻译后，将光标停留在下方文字验证效果",
                "pot": "TEST · 用鼠标直接拖拽选中下方任意句子，松手即自动弹出译文",
                "both": "TEST · 将光标停留在下方文字，或直接鼠标拖拽选中句子自动翻译",
            }
            self._test_zone_tag.setText(test_hints.get(mode, test_hints["both"]))

            hk = self._config.hotkeys
            self._hover_keycap.setText(hk.hover_toggle or "未设")
            self._pot_caption_lbl.setText(
                f"划词 {hk.selection_translate} · 截图 {hk.screenshot_translate} · 输入 {hk.input_translate}"
            )
            self._auto_select_switch.blockSignals(True)
            self._auto_select_switch.setChecked(self._config.auto_select_translate)
            self._auto_select_switch.blockSignals(False)
            self._clip_switch.blockSignals(True)
            self._clip_switch.setChecked(self._config.clipboard_listen)
            self._clip_switch.blockSignals(False)

            # Overview saved service dropdown (shows ALL saved services across API & Interface)
            self._overview_service_combo.blockSignals(True)
            self._overview_service_combo.clear()
            if active is not None:
                active_idx = 0
                for i, svc in enumerate(self._config.services):
                    grp_tag = "API" if svc.group() == "api" else "接口"
                    self._overview_service_combo.addItem(
                        f"[{grp_tag}] {svc.name}  ·  {svc.short_meta()}", svc.id
                    )
                    if svc.id == active.id:
                        active_idx = i
                self._overview_service_combo.setCurrentIndex(active_idx)
            self._overview_service_combo.blockSignals(False)

            # Resolve sub-group & editing service cleanly
            active_id = active.id if active is not None else ""
            if active is not None and active_id != self._last_synced_active_id:
                self._service_group = active.group()
                self._editing_service_id = active.id
            elif active is None:
                self._editing_service_id = None
            else:
                # Keep user's current sub-group tab if editing item still exists, else fall back
                cur_editing = self._get_editing_service()
                if cur_editing is None:
                    grp_svcs = self._group_services()
                    if grp_svcs:
                        self._editing_service_id = grp_svcs[0].id
                    else:
                        self._editing_service_id = None
            self._last_synced_active_id = active_id

            self._apply_service_group_chrome()
            editing = self._get_editing_service()
            self._populate_group_drawer_combo(editing.id if editing is not None else None)
            self._load_service_into_form(editing)
            if editing is None:
                self._drawer_expanded = True

            # Hotkeys
            self._hk_hover.setText(hk.hover_toggle)
            self._hk_selection.setText(hk.selection_translate)
            self._hk_screenshot.setText(hk.screenshot_translate)
            self._hk_input.setText(hk.input_translate)

            # Preferences
            lidx = self._lang_combo.findData(self._config.target_language)
            if lidx >= 0:
                self._lang_combo.setCurrentIndex(lidx)
            cidx = self._capture_combo.findData(self._config.capture_mode)
            if cidx >= 0:
                self._capture_combo.setCurrentIndex(cidx)
            self._delay_slider.setValue(self._config.hover_delay_ms)
            self._delay_val_lbl.setText(f"{self._config.hover_delay_ms} ms")
            self._custom_prompt_edit.setPlainText(self._config.custom_prompt)
            self._hover_source_switch.blockSignals(True)
            self._hover_source_switch.setChecked(self._config.hover_show_source)
            self._hover_source_switch.blockSignals(False)

            self._theme_segment.set_value(self._config.theme, animate=False)
            self._font_slider.setValue(self._config.font_size)
            self._font_val_lbl.setText(f"{self._config.font_size} px")
            self._tray_switch.blockSignals(True)
            self._tray_switch.setChecked(self._config.minimize_to_tray)
            self._tray_switch.blockSignals(False)
        finally:
            self._syncing = False

        # Sync overview model selector to global active service
        if active is not None:
            is_llm = is_llm_protocol(active.api_protocol)
            self._overview_model_combo.blockSignals(True)
            self._overview_model_combo.clear()
            if is_llm:
                for m in active.available_models:
                    self._overview_model_combo.addItem(m, m)
                self._overview_model_combo.setCurrentText(active.model)
                self._overview_model_combo.setEnabled(True)
            else:
                self._overview_model_combo.setCurrentText(f"{active.short_meta()}（无需模型）")
                self._overview_model_combo.setEnabled(False)
            self._overview_model_combo.blockSignals(False)
        else:
            self._overview_model_combo.blockSignals(True)
            self._overview_model_combo.clear()
            self._overview_model_combo.setEnabled(True)
            self._overview_model_combo.blockSignals(False)

        if self._get_editing_service() is None:
            self._accordion.set_expanded(True, animate=False)
        self._update_protocol_fields()
        self._rebuild_services_list_cards()
        self._update_accordion_summary()
        self.set_hover_state(self._hover_enabled, self._config.hotkeys.hover_toggle)

    def apply_fetched_models(self, models: List[str]) -> None:
        cur = self._model_combo.currentText().strip()
        if not cur and models:
            cur = models[0]
        self._populate_model_dropdowns(models, cur)

    def set_hover_state(self, enabled: bool, _hotkey: str) -> None:
        self._hover_enabled = enabled
        self._syncing = True
        try:
            self._hover_switch.blockSignals(True)
            self._hover_switch.setChecked(enabled)
            self._hover_switch.blockSignals(False)
        finally:
            self._syncing = False

        mode = self._config.translation_mode
        if mode == "pot":
            self._sb_matrix.set_state("active" if self._config.auto_select_translate else "idle")
            self._sb_status.setText("选中自动翻译" if self._config.auto_select_translate else "选中翻译待机")
        elif enabled:
            self._sb_matrix.set_state("done")
            self._sb_status.setText("悬停运行中")
        elif mode == "both" and self._config.auto_select_translate:
            self._sb_matrix.set_state("active")
            self._sb_status.setText("选中翻译就绪")
        else:
            self._sb_matrix.set_state("idle")
            self._sb_status.setText("待机")

    def show_feedback(self, message: str, success: bool = True, area: str = "services") -> None:
        target_map = {
            "overview": self._overview_feedback,
            "services": self._services_feedback,
            "hotkeys": self._hotkey_feedback,
            "translate": self._pref_feedback,
            "appearance": self._pref_feedback,
        }
        lbl = target_map.get(area, self._services_feedback)
        t = self._theme
        if success:
            style = (
                f"color: {t.green}; background-color: {t.green_soft}; "
                f"border: 1px solid {t.green_border}; border-left: 3px solid {t.green}; "
                "border-radius: 0px; padding: 7px 10px; font-size: 12px;"
            )
        else:
            style = (
                f"color: {t.red}; background-color: {t.red_soft}; "
                f"border: 1px solid {t.red_border}; border-left: 3px solid {t.red}; "
                "border-radius: 0px; padding: 7px 10px; font-size: 12px;"
            )
        lbl.setText(message)
        lbl.setStyleSheet(style)
        lbl.setVisible(True)
        if area == "services" and self._pages.currentIndex() == 0:
            self._overview_feedback.setText(message)
            self._overview_feedback.setStyleSheet(style)
            self._overview_feedback.setVisible(True)

    def set_fetching_models(self, busy: bool) -> None:
        self._fetch_models_btn.setEnabled(not busy)
        self._fetch_models_btn.setText("获取中…" if busy else "获取模型")

    def set_testing_api(self, busy: bool) -> None:
        self._test_api_btn.setEnabled(not busy)
        self._test_api_btn.setText("测试中…" if busy else "测试连接")

    def is_point_in_test_zone(self, global_pos: QPoint) -> bool:
        if not self.isVisible() or self._pages.currentIndex() != 0:
            return False
        if not self._test_zone_frame.isVisible():
            return False
        local = self._test_zone_frame.mapFromGlobal(global_pos)
        return self._test_zone_frame.rect().contains(local)

    def prepare_for_quit(self) -> None:
        self._force_quit = True

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        apply_win32_window_icon(self)

    def closeEvent(self, event: QCloseEvent) -> None:  # type: ignore[override]
        if self._force_quit or not self._config.minimize_to_tray:
            event.accept()
            self.quit_requested.emit()
        else:
            event.ignore()
            self.hide()

    # ── UI Slots ──────────────────────────────────────────────────────────

    def _on_mode_segment_changed(self, mode: str) -> None:
        if self._syncing:
            return
        self.translation_mode_changed.emit(mode)

    def _on_hover_switch_clicked(self) -> None:
        if not self._syncing:
            self.toggle_hover_requested.emit()

    def _on_auto_select_switch_toggled(self, checked: bool) -> None:
        if not self._syncing:
            self.toggle_auto_select_requested.emit(checked)

    def _on_clip_switch_toggled(self, checked: bool) -> None:
        if not self._syncing:
            self.toggle_clipboard_requested.emit(checked)

    def _on_overview_service_changed(self, index: int) -> None:
        if self._syncing or index < 0:
            return
        sid = str(self._overview_service_combo.itemData(index) or "")
        if sid and sid != self._config.active_service_id:
            self.switch_service_requested.emit(sid)

    def _on_overview_model_picked(self, index: int) -> None:
        if self._syncing or index < 0:
            return
        active = self._config.get_active_service()
        if active is None:
            return
        model = self._overview_model_combo.itemText(index).strip()
        if model and model != active.model:
            self.quick_model_changed.emit(model)

    def _on_overview_model_edited(self) -> None:
        if self._syncing:
            return
        active = self._config.get_active_service()
        if active is None:
            return
        model = self._overview_model_combo.currentText().strip()
        if model and model != active.model:
            self.quick_model_changed.emit(model)

    def _on_drawer_service_changed(self, index: int) -> None:
        if self._syncing or index < 0:
            return
        sid = str(self._drawer_service_combo.itemData(index) or "")
        if sid and (self._creating_new_draft or sid != self._editing_service_id):
            self._creating_new_draft = False
            self._editing_service_id = sid
            self.switch_service_requested.emit(sid)

    def _apply_protocol_hint_style(self) -> None:
        t = self._theme
        self._protocol_hint_lbl.setStyleSheet(
            f"color: {t.ink_secondary}; background-color: {t.surface_alt}; "
            f"border: 1px solid {t.border}; border-left: 3px solid {t.ink_muted}; "
            "border-radius: 0px; padding: 6px 10px; font-size: 11px;"
        )

    def _populate_option_dropdown(self, protocol: str, current_option: str = "") -> None:
        spec = get_protocol_spec(protocol, current_option)
        self._option_combo.blockSignals(True)
        self._option_combo.clear()
        if spec.options:
            target = current_option or spec.default_option or spec.options[0][0]
            sel_idx = 0
            for idx, (code, label) in enumerate(spec.options):
                self._option_combo.addItem(label, code)
                if code == target:
                    sel_idx = idx
            self._option_combo.setCurrentIndex(sel_idx)
        self._option_combo.blockSignals(False)

    def _on_protocol_changed(self, _index: int) -> None:
        if self._syncing:
            return
        proto = str(self._protocol_combo.currentData() or "openai_chat")
        spec = get_protocol_spec(proto)
        self._populate_option_dropdown(proto, spec.default_option)
        if self._creating_new_draft or (self._get_editing_service() is None):
            if spec.show_url:
                self._base_url_edit.setText(spec.default_url)
            else:
                self._base_url_edit.clear()
            if spec.show_model and spec.default_model and not self._model_combo.currentText().strip():
                self._populate_model_dropdowns([spec.default_model], spec.default_model, update_overview=False)
            pridx = self._proxy_combo.findData(spec.default_proxy)
            if pridx >= 0:
                self._proxy_combo.setCurrentIndex(pridx)
        self._update_protocol_fields()

    def _on_service_option_changed(self, _index: int) -> None:
        if self._syncing:
            return
        proto = str(self._protocol_combo.currentData() or "openai_chat")
        opt = str(self._option_combo.currentData() or "")
        spec = get_protocol_spec(proto, opt)
        if proto == "deepl":
            if opt == "deeplx" and not self._base_url_edit.text().strip():
                self._base_url_edit.setText(spec.default_url)
            pridx = self._proxy_combo.findData(spec.default_proxy)
            if pridx >= 0:
                self._proxy_combo.setCurrentIndex(pridx)
        self._update_protocol_fields()

    def _on_preset_selected(self, preset_name: str) -> None:
        if self._syncing or preset_name not in API_PRESETS:
            return
        protocol, base_url, model = API_PRESETS[preset_name]
        spec = get_protocol_spec(protocol)
        self._protocol_combo.blockSignals(True)
        pidx = self._protocol_combo.findData(protocol)
        if pidx >= 0:
            self._protocol_combo.setCurrentIndex(pidx)
        self._protocol_combo.blockSignals(False)
        self._populate_option_dropdown(protocol, spec.default_option)
        self._base_url_edit.setText(base_url)
        if spec.show_model:
            self._populate_model_dropdowns([model] if model else [], model, update_overview=False)
        else:
            self._populate_model_dropdowns([], "", update_overview=False)
        pridx = self._proxy_combo.findData(spec.default_proxy)
        if pridx >= 0:
            self._proxy_combo.setCurrentIndex(pridx)
        if not self._service_name_edit.isReadOnly():
            self._service_name_edit.setText(preset_name.split("(")[0].strip())
        self._update_protocol_fields()

    def _update_protocol_fields(self) -> None:
        proto = str(self._protocol_combo.currentData() or "openai_chat")
        opt = str(self._option_combo.currentData() or "")
        spec = get_protocol_spec(proto, opt)

        if spec.info_hint:
            self._protocol_hint_lbl.setText(spec.info_hint)
            self._apply_protocol_hint_style()
            self._protocol_hint_lbl.setVisible(True)
        else:
            self._protocol_hint_lbl.setVisible(False)

        self._option_label_lbl.setText(spec.option_label or "接口选项")
        self._option_box.setVisible(bool(spec.options))

        self._base_url_label_lbl.setText(spec.url_label or "Base URL")
        self._base_url_edit.setPlaceholderText(spec.url_placeholder)
        self._base_url_box.setVisible(spec.show_url)

        self._api_id_label_lbl.setText(spec.id_label or "App ID")
        self._api_id_edit.setPlaceholderText(spec.id_placeholder)
        self._api_id_box.setVisible(spec.show_id)

        self._api_key_label_lbl.setText(spec.key_label or "API Key")
        self._api_key_edit.setPlaceholderText(spec.key_placeholder or "输入密钥")
        self._api_key_box.setVisible(spec.show_key)

        self._model_combo.setPlaceholderText(spec.model_placeholder or "选择或输入模型 ID…")
        self._fetch_models_btn.setVisible(spec.supports_fetch_models)
        self._model_box.setVisible(spec.show_model)

        self._thinking_box.setVisible(spec.supports_thinking)
        self._accordion.refresh_layout()

    def _update_protocol_placeholders(self) -> None:
        self._update_protocol_fields()

    def _toggle_key_visibility(self) -> None:
        is_hidden = self._api_key_edit.echoMode() == QLineEdit.EchoMode.Password
        self._api_key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if is_hidden else QLineEdit.EchoMode.Password
        )
        self._refresh_static_icons()

    def _on_start_new_draft(self) -> None:
        self._creating_new_draft = True
        self._editing_service_id = None
        self._accordion.set_expanded(True, animate=True)
        self._switch_page(1, animate=True)
        self._syncing = True
        try:
            self._load_service_into_form(None)
        finally:
            self._syncing = False
        self._update_accordion_summary()
        self._service_name_edit.setFocus()
        noun = "AI 模型 API" if self._service_group == "api" else "翻译接口"
        self.show_feedback(
            f"新建空白{noun}：可从「快捷模板」或右侧下拉框快速选择（保存后名称将永久锁定）。",
            True,
            "services",
        )

    def _build_draft_service(
        self, svc_id: str, name: str, enabled: bool
    ) -> Tuple[Optional[ServiceProfile], str]:
        proto = str(self._protocol_combo.currentData() or "openai_chat")
        opt = str(self._option_combo.currentData() or "")
        spec = get_protocol_spec(proto, opt)

        base_url = self._base_url_edit.text().strip() if spec.show_url else ""
        if spec.show_url and not base_url and spec.default_url and not spec.url_required:
            base_url = spec.default_url
        api_id = self._api_id_edit.text().strip() if spec.show_id else ""
        api_key = self._api_key_edit.text().strip() if spec.show_key else ""
        model = self._model_combo.currentText().strip() if spec.show_model else ""

        if spec.url_required and not base_url:
            return None, f"请填写 {spec.url_label}"
        if spec.id_required and not api_id:
            return None, f"请填写 {spec.id_label}"
        is_local = proto == "ollama" or any(
            h in base_url.lower() for h in ("127.0.0.1", "localhost", "0.0.0.0")
        )
        if spec.key_required and not api_key and not is_local:
            return None, f"请填写 {spec.key_label}"
        if spec.model_required and not model:
            return None, "请填写模型名称，或点击「获取模型」选择"

        models = list(self._current_available_models) if spec.show_model else []
        if model and model not in models:
            models.insert(0, model)

        svc = ServiceProfile(
            id=svc_id,
            name=name,
            api_protocol=proto,
            api_base_url=base_url,
            api_id=api_id,
            api_key=api_key,
            model=model,
            service_option=opt if spec.options else "",
            proxy_mode=str(self._proxy_combo.currentData() or spec.default_proxy),
            thinking_effort=self._thinking_selector.value() or "low",
            enabled=enabled,
            available_models=models,
        ).normalized()
        return svc, ""

    def _collect_service_form(self, as_new: bool) -> Optional[ServiceProfile]:
        editing = self._get_editing_service()
        is_new = as_new or self._creating_new_draft or (editing is None)

        if is_new:
            raw_name = self._service_name_edit.text().strip()
            if not raw_name:
                self.show_feedback("请先填写自定义的配置名称（保存后将永久锁定）", False, "services")
                self._service_name_edit.setFocus()
                return None
            if self._config.has_service_name(raw_name):
                self.show_feedback(f"名称「{raw_name}」已被占用，请更换一个名称", False, "services")
                self._service_name_edit.setFocus()
                return None
            svc_id = ""
            name = raw_name
            enabled = True
        else:
            svc_id = editing.id
            name = editing.name
            enabled = editing.enabled

        svc, err = self._build_draft_service(svc_id, name, enabled)
        if err:
            self.show_feedback(err, False, "services")
            return None
        return svc

    def _on_save_service_clicked(self) -> None:
        is_new = self._creating_new_draft or (self._get_editing_service() is None)
        svc = self._collect_service_form(as_new=False)
        if svc is not None:
            self.save_service_requested.emit(svc, is_new)

    def _on_save_as_new_clicked(self) -> None:
        if not self._creating_new_draft and self._service_name_edit.isReadOnly():
            self._creating_new_draft = True
            self._editing_service_id = None
            self._set_name_locked(False)
            self._service_name_edit.clear()
            self._service_name_edit.setFocus()
            self.show_feedback("请输入新的服务名称，再点击「保存并应用」创建独立配置（保存后名称永久锁定）。", True, "services")
            return
        svc = self._collect_service_form(as_new=True)
        if svc is not None:
            self.save_service_requested.emit(svc, True)

    def _on_delete_current_service(self) -> None:
        target = self._get_editing_service()
        if target is None:
            return
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self.delete_service_requested.emit(target.id)
            return
        reply = QMessageBox.question(
            self,
            "确认删除服务",
            f"确定删除已保存的服务「{target.name}」吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.delete_service_requested.emit(target.id)

    def _on_fetch_models_clicked(self) -> None:
        proto = str(self._protocol_combo.currentData() or "openai_chat")
        opt = str(self._option_combo.currentData() or "")
        spec = get_protocol_spec(proto, opt)
        if not spec.supports_fetch_models:
            self.show_feedback("当前翻译接口无需获取模型列表", False, "services")
            return
        base_url = self._base_url_edit.text().strip() or spec.default_url
        if not base_url:
            self.show_feedback(f"请先填写 {spec.url_label} 再获取模型列表", False, "services")
            return
        svc = ServiceProfile(
            name=self._service_name_edit.text().strip() or "temp",
            api_protocol=proto,
            api_base_url=base_url,
            api_id=self._api_id_edit.text().strip(),
            api_key=self._api_key_edit.text().strip(),
            model=self._model_combo.currentText().strip(),
            service_option=opt,
            proxy_mode=str(self._proxy_combo.currentData() or spec.default_proxy),
            thinking_effort=self._thinking_selector.value() or "low",
        )
        self.fetch_models_requested.emit(svc)

    def _on_test_service_clicked(self) -> None:
        svc, err = self._build_draft_service(
            "", self._service_name_edit.text().strip() or "测试服务", True
        )
        if err or svc is None:
            self.show_feedback(err or "请先完善接口参数再测试连接", False, "services")
            return
        self.test_service_requested.emit(svc)

    def _reset_default_hotkeys(self) -> None:
        self._hk_hover.setText("Alt+Q")
        self._hk_selection.setText("Alt+D")
        self._hk_screenshot.setText("Alt+S")
        self._hk_input.setText("Alt+I")

    def _on_save_hotkeys_clicked(self) -> None:
        self.save_hotkeys_requested.emit(
            HotkeyConfig(
                hover_toggle=self._hk_hover.text().strip(),
                selection_translate=self._hk_selection.text().strip(),
                screenshot_translate=self._hk_screenshot.text().strip(),
                input_translate=self._hk_input.text().strip(),
            )
        )

    def _on_save_preferences_clicked(self) -> None:
        cfg = self._config.clone()
        cfg.target_language = str(self._lang_combo.currentData() or "auto")
        cfg.capture_mode = str(self._capture_combo.currentData() or "auto")
        cfg.hover_delay_ms = int(self._delay_slider.value())
        cfg.custom_prompt = self._custom_prompt_edit.toPlainText().strip()
        cfg.parallel_translate = False
        cfg.hover_show_source = self._hover_source_switch.isChecked()
        cfg.theme = self._theme_segment.value()
        cfg.font_size = int(self._font_slider.value())
        cfg.minimize_to_tray = self._tray_switch.isChecked()
        self.save_preferences_requested.emit(cfg)

    def _on_theme_segment_changed(self, theme_name: str) -> None:
        if not self._syncing and theme_name != self._config.theme:
            self.theme_changed_requested.emit(theme_name)
