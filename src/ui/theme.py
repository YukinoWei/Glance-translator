"""Swiss International Typographic Style (International Style) Dual Theme Engine.

Principles:
- Strict mathematical hairline grid (1px architectural rules, 0px/2px crisp geometry, zero fluff).
- High-contrast near-monochrome hierarchy pierced by a single Swiss Vermilion Red signal accent.
- Flush-left neo-grotesque typography paired with tabular monospace telemetry indices.
- Explicit Light (Swiss Paper) and Dark (Swiss Carbon Noir) palettes with guaranteed contrast.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemeTokens:
    name: str
    canvas: str          # Main architectural paper/carbon background
    sidebar: str         # Left index rail
    surface: str         # Flat primary panel plane
    surface_alt: str     # Secondary inset / recessed strip
    input_bg: str        # Input field surface
    input_locked: str    # Locked immutable field surface
    segment_track: str   # Segmented track background
    segment_thumb: str   # Active sliding block (inverted high-contrast)
    segment_thumb_ink: str
    hairline: str        # Fine architectural grid rule
    border: str          # Control structural border
    border_strong: str   # Active / focus razor rule (ink black / chalk white)
    ink: str             # Primary deep ink
    ink_secondary: str   # Secondary legible ink
    ink_muted: str       # Index / caption / metadata ink
    ink_invert: str      # Text on solid ink fill
    accent: str          # Swiss Vermilion Red (single signal accent)
    accent_hover: str
    accent_soft: str
    accent_ink: str
    green: str           # Quiet technical emerald for success / latency OK
    green_soft: str
    green_border: str
    amber: str           # Cache hit signal
    red: str             # Error / destructive signal (Swiss Vermilion)
    red_soft: str
    red_border: str
    hover_fill: str      # Crisp tactile hover plane
    switch_off: str      # Mechanical switch off track
    popup_bg: str        # Floating translation surface
    popup_card: str      # Individual result block inside popup
    popup_border: str    # Crisp 1px outer frame of floating popup
    keycap_bg: str       # Monospace shortcut keycap fill


# Swiss Paper (Light — Newsprint Alabaster, Printing Ink, Vermilion Red #E1261C)
LIGHT_THEME = ThemeTokens(
    name="light",
    canvas="#F6F6F3",
    sidebar="#EFEFEB",
    surface="#FFFFFF",
    surface_alt="#F3F3EF",
    input_bg="#FFFFFF",
    input_locked="#F0F0EC",
    segment_track="#EAEAE4",
    segment_thumb="#111111",
    segment_thumb_ink="#FFFFFF",
    hairline="#DFDFD8",
    border="#C9C9C0",
    border_strong="#111111",
    ink="#111111",
    ink_secondary="#40403C",
    ink_muted="#75756E",
    ink_invert="#FFFFFF",
    accent="#E1261C",
    accent_hover="#C21D14",
    accent_soft="#FCECEB",
    accent_ink="#C21D14",
    green="#137333",
    green_soft="#EDF7F0",
    green_border="#B7DFC2",
    amber="#B45309",
    red="#E1261C",
    red_soft="#FCECEB",
    red_border="#F2B8B5",
    hover_fill="#EAEAE4",
    switch_off="#D0D0C8",
    popup_bg="#FFFFFF",
    popup_card="#F8F8F5",
    popup_border="#111111",
    keycap_bg="#EAEAE4",
)


# Swiss Carbon Noir (Dark — Matte Carbon Ink, Paper Chalk, Signal Red #FF3B30)
DARK_THEME = ThemeTokens(
    name="dark",
    canvas="#101010",
    sidebar="#161616",
    surface="#1A1A1A",
    surface_alt="#141414",
    input_bg="#141414",
    input_locked="#1E1E1E",
    segment_track="#141414",
    segment_thumb="#F4F4F0",
    segment_thumb_ink="#101010",
    hairline="#2B2B2B",
    border="#3D3D3D",
    border_strong="#F4F4F0",
    ink="#F4F4F0",
    ink_secondary="#C2C2BC",
    ink_muted="#7D7D77",
    ink_invert="#101010",
    accent="#FF3B30",
    accent_hover="#E02D22",
    accent_soft="#2D1615",
    accent_ink="#FF6961",
    green="#34D399",
    green_soft="#12291F",
    green_border="#1E4B37",
    amber="#F59E0B",
    red="#FF453A",
    red_soft="#2D1615",
    red_border="#632623",
    hover_fill="#252525",
    switch_off="#3A3A3A",
    popup_bg="#171717",
    popup_card="#1F1F1F",
    popup_border="#4A4A4A",
    keycap_bg="#242424",
)


THEMES_MAP: Dict[str, ThemeTokens] = {
    "light": LIGHT_THEME,
    "dark": DARK_THEME,
}

FONT_STACK = '"Helvetica Neue", "Segoe UI Variable Text", "Microsoft YaHei UI", "Segoe UI"'
MONO_STACK = '"Cascadia Mono", "Consolas", "Segoe UI Mono", monospace'


def get_theme(name: str) -> ThemeTokens:
    return THEMES_MAP.get(name, LIGHT_THEME)


def apply_app_palette(app: QApplication, theme_name: str) -> ThemeTokens:
    t = get_theme(theme_name)
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(t.canvas))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t.ink))
    pal.setColor(QPalette.ColorRole.Base, QColor(t.surface))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t.surface_alt))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(t.popup_bg))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(t.ink))
    pal.setColor(QPalette.ColorRole.Text, QColor(t.ink))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(t.ink_muted))
    pal.setColor(QPalette.ColorRole.Button, QColor(t.surface))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t.ink))
    pal.setColor(QPalette.ColorRole.BrightText, QColor(t.ink_invert))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t.accent))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(t.ink_muted))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(t.ink_muted))
    app.setPalette(pal)
    return t


def menu_qss(t: ThemeTokens) -> str:
    """Crisp Swiss architectural context menu stylesheet (used for system tray)."""
    return f"""
        QMenu {{
            background-color: {t.surface};
            color: {t.ink};
            border: 1px solid {t.border_strong};
            border-radius: 0px;
            padding: 4px 0px;
            font-family: {FONT_STACK};
            font-size: 13px;
        }}
        QMenu::item {{
            padding: 7px 22px 7px 14px;
            color: {t.ink};
            background: transparent;
        }}
        QMenu::item:selected {{
            background-color: {t.ink};
            color: {t.ink_invert};
        }}
        QMenu::item:disabled {{
            color: {t.ink_muted};
        }}
        QMenu::separator {{
            height: 1px;
            background: {t.hairline};
            margin: 4px 0px;
        }}
    """


def settings_window_qss(t: ThemeTokens) -> str:
    """Swiss International Style stylesheet: zero rounded bloat, strict 1px grid, inverted CTAs."""
    return f"""
        QWidget#SettingsRoot {{
            background-color: {t.canvas};
            color: {t.ink};
            font-family: {FONT_STACK};
            font-size: 13px;
        }}

        /* ── Left Architectural Index Rail ── */
        QFrame#Sidebar {{
            background-color: {t.sidebar};
            border-right: 1px solid {t.hairline};
        }}
        QLabel#BrandTitle {{
            font-size: 15px;
            font-weight: 800;
            letter-spacing: 0.4px;
            color: {t.ink};
            background: transparent;
        }}
        QLabel#BrandVersion {{
            font-family: {MONO_STACK};
            font-size: 10px;
            font-weight: 600;
            color: {t.ink_muted};
            background: transparent;
        }}

        /* ── Scroll & Page Canvas ── */
        QScrollArea {{
            background-color: {t.canvas};
            border: none;
        }}
        QWidget#PageContent {{
            background-color: {t.canvas};
        }}
        QWidget#TransparentBox, QWidget#DrawerBody {{
            background: transparent;
        }}

        /* ── Swiss Typographic Hierarchy ── */
        QLabel#PageIndex {{
            font-family: {MONO_STACK};
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 1.4px;
            color: {t.accent};
            background: transparent;
        }}
        QLabel#PageTitle {{
            font-size: 24px;
            font-weight: 800;
            color: {t.ink};
            background: transparent;
            padding-bottom: 2px;
        }}
        QFrame#TitleRule {{
            background-color: {t.border_strong};
            border: none;
            min-height: 2px;
            max-height: 2px;
        }}
        QLabel#SectionEyebrow {{
            font-family: {MONO_STACK};
            font-size: 11px;
            font-weight: 700;
            color: {t.ink_muted};
            background: transparent;
            padding: 4px 0px 2px 0px;
        }}
        QLabel#RowTitle {{
            font-size: 13px;
            font-weight: 600;
            color: {t.ink};
            background: transparent;
        }}
        QLabel#RowCaption {{
            font-size: 11.5px;
            color: {t.ink_muted};
            background: transparent;
        }}
        QLabel#FormLabel {{
            font-size: 12px;
            font-weight: 600;
            color: {t.ink_secondary};
            background: transparent;
        }}
        QLabel#MonoVal {{
            font-family: {MONO_STACK};
            font-size: 12px;
            font-weight: 700;
            color: {t.ink};
            background: transparent;
        }}

        /* ── Architectural Flat Grid Blocks (0px Radius, Crisp 1px Rule) ── */
        QFrame#GridBlock {{
            background-color: {t.surface};
            border: 1px solid {t.hairline};
            border-radius: 0px;
        }}
        QFrame#Hairline {{
            background-color: {t.hairline};
            border: none;
            max-height: 1px;
            min-height: 1px;
        }}
        QFrame#TestZone {{
            background-color: {t.surface};
            border: 1px solid {t.hairline};
            border-left: 3px solid {t.accent};
            border-radius: 0px;
        }}

        /* ── Service List Rows ── */
        QFrame#ServiceRow {{
            background-color: transparent;
            border: none;
            border-left: 3px solid transparent;
        }}
        QFrame#ServiceRowActive {{
            background-color: {t.surface_alt};
            border: none;
            border-left: 3px solid {t.accent};
        }}
        QFrame#ServiceRow:hover, QFrame#ServiceRowActive:hover {{
            background-color: {t.hover_fill};
        }}

        /* ── Keycap & Lock Badges (Monospace, Sharp) ── */
        QLabel#Keycap {{
            background-color: {t.keycap_bg};
            color: {t.ink};
            border: 1px solid {t.border};
            border-radius: 0px;
            padding: 2px 7px;
            font-family: {MONO_STACK};
            font-size: 11px;
            font-weight: 700;
        }}
        QLabel#LockBadgeLocked {{
            background-color: {t.surface_alt};
            color: {t.ink_muted};
            border: 1px solid {t.hairline};
            border-radius: 0px;
            padding: 4px 8px;
            font-family: {MONO_STACK};
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel#LockBadgeEditable {{
            background-color: {t.accent_soft};
            color: {t.accent_ink};
            border: 1px solid {t.accent};
            border-radius: 0px;
            padding: 4px 8px;
            font-family: {MONO_STACK};
            font-size: 11px;
            font-weight: 700;
        }}

        /* ── Text Inputs (Sharp 1px Architectural Frame) ── */
        QLineEdit, QPlainTextEdit {{
            background-color: {t.input_bg};
            color: {t.ink};
            border: 1px solid {t.border};
            border-radius: 0px;
            padding: 6px 10px;
            font-family: {FONT_STACK};
            font-size: 13px;
            selection-background-color: {t.accent};
            selection-color: #FFFFFF;
        }}
        QLineEdit:hover, QPlainTextEdit:hover {{
            border-color: {t.ink_secondary};
        }}
        QLineEdit:focus, QPlainTextEdit:focus {{
            border: 1px solid {t.border_strong};
            border-left: 2px solid {t.accent};
        }}
        QLineEdit[locked="true"] {{
            background-color: {t.input_locked};
            color: {t.ink_muted};
            border-color: {t.hairline};
        }}

        /* ── Swiss Inverted & Ghost Buttons ── */
        QPushButton#PrimaryBtn {{
            background-color: {t.ink};
            color: {t.ink_invert};
            border: 1px solid {t.ink};
            border-radius: 0px;
            padding: 7px 16px;
            font-size: 12.5px;
            font-weight: 700;
        }}
        QPushButton#PrimaryBtn:hover {{
            background-color: {t.accent};
            border-color: {t.accent};
            color: #FFFFFF;
        }}
        QPushButton#PrimaryBtn:pressed {{
            background-color: {t.accent_hover};
            border-color: {t.accent_hover};
        }}
        QPushButton#PrimaryBtn:disabled {{
            background-color: {t.hairline};
            border-color: {t.hairline};
            color: {t.ink_muted};
        }}

        QPushButton#SecondaryBtn {{
            background-color: {t.surface};
            color: {t.ink};
            border: 1px solid {t.border};
            border-radius: 0px;
            padding: 6px 12px;
            font-size: 12.5px;
            font-weight: 600;
        }}
        QPushButton#SecondaryBtn:hover {{
            background-color: {t.ink};
            color: {t.ink_invert};
            border-color: {t.ink};
        }}
        QPushButton#SecondaryBtn:disabled {{
            color: {t.ink_muted};
            border-color: {t.hairline};
            background-color: {t.surface_alt};
        }}

        QPushButton#DangerBtn {{
            background-color: transparent;
            color: {t.red};
            border: 1px solid {t.red_border};
            border-radius: 0px;
            padding: 6px 12px;
            font-size: 12.5px;
            font-weight: 600;
        }}
        QPushButton#DangerBtn:hover {{
            background-color: {t.red};
            color: #FFFFFF;
            border-color: {t.red};
        }}
        QPushButton#DangerBtn:disabled {{
            color: {t.ink_muted};
            border-color: {t.hairline};
            background: transparent;
        }}

        QPushButton#ServiceSelectBtn {{
            background: transparent;
            border: none;
            color: {t.ink};
            font-weight: 700;
            font-size: 13px;
            text-align: left;
            padding: 0px;
        }}
        QPushButton#ServiceSelectBtn:hover {{
            color: {t.accent};
        }}

        /* ── Precision Minimal Sliders ── */
        QSlider::groove:horizontal {{
            height: 2px;
            background: {t.border};
            border-radius: 0px;
        }}
        QSlider::sub-page:horizontal {{
            background: {t.ink};
            border-radius: 0px;
        }}
        QSlider::handle:horizontal {{
            background: {t.surface};
            border: 2px solid {t.ink};
            width: 10px;
            height: 14px;
            margin: -7px 0;
            border-radius: 0px;
        }}
        QSlider::handle:horizontal:hover {{
            background: {t.accent};
            border-color: {t.accent};
        }}

        /* ── Razor-Thin Scrollbar ── */
        QScrollBar:vertical {{
            background: transparent;
            width: 5px;
            margin: 0px;
        }}
        QScrollBar::handle:vertical {{
            background: {t.border};
            border-radius: 0px;
            min-height: 28px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {t.ink_muted};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: transparent;
            height: 0px;
        }}
    """
