"""Entry point for Glance v1.0.0 (Swiss Minimalist Windows Hover, Auto-Selection & Screenshot OCR LLM Translator)."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from src.app_controller import GlanceController
from src.core.config import APP_NAME
from src.core.hotkeys import SINGLE_INSTANCE_MUTEX, get_activate_window_message
from src.ui.brand import create_app_icon, set_windows_app_user_model_id

ERROR_ALREADY_EXISTS = 183
HWND_BROADCAST = 0xFFFF


def _acquire_single_instance(notify_existing: bool = True) -> int:
    """Create a named Win32 mutex so double-clicking Glance wakes the existing tray instance.
    Returns the mutex handle (non-zero) if we own the instance, or 0 if another instance is active."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        handle = kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX)
        last_err = ctypes.get_last_error()
        if handle and last_err == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
            if notify_existing:
                msg_id = get_activate_window_message()
                if msg_id:
                    ctypes.windll.user32.PostMessageW(HWND_BROADCAST, msg_id, 0, 0)
            return 0
        return int(handle or 0)
    except Exception:
        return -1


def main() -> int:
    args = set(sys.argv[1:])
    minimized = "--minimized" in args
    allow_multi = "--allow-multi" in args

    mutex_handle = -1
    if not allow_multi:
        mutex_handle = _acquire_single_instance(notify_existing=not minimized)
        if mutex_handle == 0:
            return 0

    # Must be called BEFORE QApplication so Windows 10/11 Taskbar uses Glance's own icon
    set_windows_app_user_model_id()

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(create_app_icon())
    app.setQuitOnLastWindowClosed(False)

    controller = GlanceController(app)
    controller.start(minimized=minimized)
    try:
        return app.exec()
    finally:
        if mutex_handle > 0:
            try:
                ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(mutex_handle))
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
