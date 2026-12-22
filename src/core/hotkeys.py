"""Multi-hotkey Windows native RegisterHotKey manager integrated with Qt6 nativeEventFilter."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QAbstractNativeEventFilter


WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

SINGLE_INSTANCE_MUTEX = "Glance_Translator_SingleInstance_Mutex"
ACTIVATE_MESSAGE_NAME = "Glance_Activate_Instance_v1"


def get_activate_window_message() -> int:
    """Return the system-wide Win32 message ID used to bring an existing Glance window to front."""
    try:
        return int(ctypes.windll.user32.RegisterWindowMessageW(ACTIVATE_MESSAGE_NAME))
    except Exception:
        return 0


_SPECIAL_VK: dict[str, int] = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "ESC": 0x1B,
    "BACKSPACE": 0x08,
    "DELETE": 0x2E,
    "INSERT": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "PGUP": 0x21,
    "PGDOWN": 0x22,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
    "`": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    ";": 0xBA,
    "'": 0xDE,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    "\\": 0xDC,
}
for _i in range(1, 13):
    _SPECIAL_VK[f"F{_i}"] = 0x70 + (_i - 1)


def parse_hotkey(hotkey_str: str) -> Tuple[int, int]:
    raw = (hotkey_str or "").strip()
    if not raw:
        raise ValueError("快捷键不能为空")
    parts = [p.strip() for p in raw.split("+") if p.strip()]
    modifiers = 0
    key_token: Optional[str] = None
    for part in parts:
        u = part.upper()
        if u in ("CTRL", "CONTROL"):
            modifiers |= MOD_CONTROL
        elif u == "ALT":
            modifiers |= MOD_ALT
        elif u == "SHIFT":
            modifiers |= MOD_SHIFT
        elif u in ("WIN", "META", "SUPER"):
            modifiers |= MOD_WIN
        else:
            if key_token is not None:
                raise ValueError(f"快捷键包含多个主键：{hotkey_str}")
            key_token = u
    if not key_token:
        raise ValueError(f"快捷键缺少主键：{hotkey_str}")

    if len(key_token) == 1 and ("A" <= key_token <= "Z" or "0" <= key_token <= "9"):
        vk = ord(key_token)
    elif key_token in _SPECIAL_VK:
        vk = _SPECIAL_VK[key_token]
    else:
        raise ValueError(f"不支持的按键：{key_token}")

    if modifiers == 0 and not (0x70 <= vk <= 0x7B):
        raise ValueError("普通字母/数字键必须搭配 Alt / Ctrl / Shift 使用")
    return modifiers, vk


def normalize_hotkey_string(hotkey_str: str) -> str:
    modifiers, vk = parse_hotkey(hotkey_str)
    parts: List[str] = []
    if modifiers & MOD_CONTROL:
        parts.append("Ctrl")
    if modifiers & MOD_ALT:
        parts.append("Alt")
    if modifiers & MOD_SHIFT:
        parts.append("Shift")
    if modifiers & MOD_WIN:
        parts.append("Win")
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        parts.append(chr(vk))
    else:
        name = next((k for k, v in _SPECIAL_VK.items() if v == vk), f"0x{vk:X}")
        parts.append(name)
    return "+".join(parts)


class MultiHotkeyManager(QAbstractNativeEventFilter):
    """Registers multiple named Win32 global hotkeys (hover, selection, screenshot, input)."""

    ACTION_IDS: Dict[str, int] = {
        "hover_toggle": 0x4850,
        "selection_translate": 0x4851,
        "screenshot_translate": 0x4852,
        "input_translate": 0x4853,
    }

    def __init__(
        self,
        on_action: Callable[[str], None],
        on_activate: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__()
        self._on_action = on_action
        self._on_activate = on_activate
        self._user32 = ctypes.windll.user32
        self._activate_msg = get_activate_window_message()
        self._registered: Dict[str, str] = {}
        self._id_to_action = {v: k for k, v in self.ACTION_IDS.items()}
        self._paused_snapshot: Dict[str, str] = {}

    def apply_hotkeys(self, mapping: Dict[str, str]) -> Tuple[bool, List[str]]:
        """Register all requested hotkeys. Returns (all_ok, warnings_or_errors)."""
        self.unregister_all()
        errors: List[str] = []
        used_combos: set[str] = set()

        for action, raw in mapping.items():
            if action not in self.ACTION_IDS:
                continue
            cleaned = (raw or "").strip()
            if not cleaned:
                continue
            try:
                canonical = normalize_hotkey_string(cleaned)
                modifiers, vk = parse_hotkey(canonical)
            except ValueError as exc:
                errors.append(f"{action}: {exc}")
                continue
            if canonical in used_combos:
                errors.append(f"热键冲突：{canonical} 重复分配")
                continue
            used_combos.add(canonical)
            hk_id = self.ACTION_IDS[action]
            ok = bool(self._user32.RegisterHotKey(None, hk_id, modifiers | MOD_NOREPEAT, vk))
            if ok:
                self._registered[action] = canonical
            else:
                errors.append(f"快捷键 {canonical} 已被其他程序占用")

        return len(errors) == 0, errors

    def pause_all(self) -> None:
        if not self._paused_snapshot and self._registered:
            self._paused_snapshot = dict(self._registered)
            self.unregister_all()

    def resume_all(self) -> None:
        if self._paused_snapshot:
            snap = dict(self._paused_snapshot)
            self._paused_snapshot.clear()
            self.apply_hotkeys(snap)

    def unregister_all(self) -> None:
        for action in list(self._registered.keys()):
            hk_id = self.ACTION_IDS.get(action)
            if hk_id is not None:
                try:
                    self._user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass
        self._registered.clear()

    def nativeEventFilter(self, event_type, message):  # type: ignore[override]
        try:
            ev_bytes = bytes(event_type)
        except Exception:
            ev_bytes = event_type
        if ev_bytes in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    action = self._id_to_action.get(int(msg.wParam))
                    if action:
                        self._on_action(action)
                        return True, 0
                if self._activate_msg and msg.message == self._activate_msg and self._on_activate:
                    self._on_activate()
                    return True, 0
            except Exception:
                pass
        return False, 0
