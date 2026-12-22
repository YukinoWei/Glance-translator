"""Windows text extraction engines (ultra-slim zero-bloat stack):
1. Hover extraction (Windows UI Automation + Windows 10/11 Native Offline WinRT OCR)
2. Region OCR for Screenshot Translation (pure Qt QImage + Windows Native WinRT OCR)
3. Safe selection capture (UIA GetSelection first, fallback lossless Ctrl+C)
"""

from __future__ import annotations

import asyncio
import ctypes
import re
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_HAS_LETTER_OR_CJK_RE = re.compile(r"[A-Za-z\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_CJK_INTERSPACE_RE = re.compile(
    r"(?<=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])\s+(?=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])"
)

_CONTAINER_CONTROL_TYPES = {
    "WindowControl",
    "PaneControl",
    "GroupControl",
    "CustomControl",
    "ScrollBarControl",
    "ThumbControl",
    "ToolBarControl",
    "StatusBarControl",
    "TitleBarControl",
}


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def get_physical_cursor_pos() -> Tuple[int, int]:
    pt = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def is_mouse_button_down() -> bool:
    u32 = ctypes.windll.user32
    return bool((u32.GetAsyncKeyState(0x01) & 0x8000) or (u32.GetAsyncKeyState(0x02) & 0x8000))


def is_left_mouse_down() -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)


def are_command_modifiers_down() -> bool:
    """Return True if Ctrl, Alt, or Win key is currently held (skip mouse auto-select)."""
    u32 = ctypes.windll.user32
    for vk in (0x11, 0x12, 0x5B, 0x5C):  # VK_CONTROL, VK_MENU(Alt), VK_LWIN, VK_RWIN
        if u32.GetAsyncKeyState(vk) & 0x8000:
            return True
    return False


def is_escape_down() -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)


def get_window_at_point(px: int, py: int) -> int:
    u32 = ctypes.windll.user32
    hwnd = u32.WindowFromPoint(POINT(px, py))
    if not hwnd:
        return 0
    root = u32.GetAncestor(wintypes.HWND(hwnd), 2)  # GA_ROOT
    return int(root or hwnd)


def get_window_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    if not hwnd:
        return None
    rect = wintypes.RECT()
    if ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
        return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
    return None


def clean_extracted_text(text: str, max_chars: int = 800) -> str:
    if not text:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub("", text)
    lines = [_MULTI_SPACE_RE.sub(" ", ln).strip() for ln in cleaned.splitlines()]
    lines = [ln for ln in lines if ln]
    joined = "\n".join(lines).strip()
    if not joined or not _HAS_LETTER_OR_CJK_RE.search(joined):
        return ""
    if len(joined) > max_chars:
        joined = joined[:max_chars].rstrip() + "…"
    return joined


@dataclass
class OCRBox:
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    text: str
    score: float

    @property
    def height(self) -> float:
        return max(1.0, self.y_max - self.y_min)

    @property
    def center_y(self) -> float:
        return (self.y_min + self.y_max) * 0.5


def select_ocr_text_at_cursor(
    ocr_results: Sequence[Tuple[Sequence[Sequence[float]], str, float]],
    rx: float,
    ry: float,
    min_score: float = 0.52,
) -> str:
    """Select the exact horizontal line of OCR text under relative cursor coords (rx, ry)."""
    boxes: List[OCRBox] = []
    for item in ocr_results or []:
        try:
            pts, text, score = item[0], str(item[1]), float(item[2])
        except Exception:
            continue
        if score < min_score or not text.strip():
            continue
        xs = [float(p[0]) for p in pts]
        ys = [float(p[1]) for p in pts]
        boxes.append(OCRBox(min(xs), min(ys), max(xs), max(ys), text.strip(), score))

    if not boxes:
        return ""

    hits: List[Tuple[float, OCRBox]] = []
    for b in boxes:
        pad_x = 12.0
        pad_y = max(7.0, b.height * 0.25)
        if (b.x_min - pad_x) <= rx <= (b.x_max + pad_x) and (b.y_min - pad_y) <= ry <= (b.y_max + pad_y):
            hits.append((abs(ry - b.center_y), b))

    target: Optional[OCRBox] = None
    if hits:
        hits.sort(key=lambda pair: pair[0])
        target = hits[0][1]
    else:
        near: List[Tuple[float, OCRBox]] = []
        for b in boxes:
            dx = max(0.0, b.x_min - rx, rx - b.x_max)
            dy = max(0.0, b.y_min - ry, ry - b.y_max)
            if dx <= 22.0 and dy <= 10.0:
                near.append((dx + dy * 2.0, b))
        if near:
            near.sort(key=lambda pair: pair[0])
            target = near[0][1]

    if target is None:
        return ""

    same_line = [target]
    for b in boxes:
        if b is not target and abs(b.center_y - target.center_y) <= max(target.height, b.height) * 0.6:
            same_line.append(b)
    same_line.sort(key=lambda b: b.x_min)

    t_idx = same_line.index(target)
    max_gap = max(65.0, target.height * 3.0)
    l_idx = t_idx
    while l_idx > 0 and (same_line[l_idx].x_min - same_line[l_idx - 1].x_max) <= max_gap:
        l_idx -= 1
    r_idx = t_idx
    while r_idx + 1 < len(same_line) and (same_line[r_idx + 1].x_min - same_line[r_idx].x_max) <= max_gap:
        r_idx += 1

    parts: List[str] = []
    for idx, box in enumerate(same_line[l_idx : r_idx + 1]):
        if idx > 0 and parts[-1] and box.text and parts[-1][-1].isascii() and box.text[0].isascii():
            parts.append(" ")
        parts.append(box.text)
    return "".join(parts).strip()


def merge_ocr_lines_in_region(
    ocr_results: Sequence[Tuple[Sequence[Sequence[float]], str, float]],
    min_score: float = 0.50,
) -> str:
    """Sort and join all recognized text boxes in a screenshot region top-to-bottom, left-to-right."""
    boxes: List[OCRBox] = []
    for item in ocr_results or []:
        try:
            pts, text, score = item[0], str(item[1]), float(item[2])
        except Exception:
            continue
        if score < min_score or not text.strip():
            continue
        xs = [float(p[0]) for p in pts]
        ys = [float(p[1]) for p in pts]
        boxes.append(OCRBox(min(xs), min(ys), max(xs), max(ys), text.strip(), score))

    if not boxes:
        return ""

    boxes.sort(key=lambda b: (b.y_min, b.x_min))
    rows: List[List[OCRBox]] = []
    for b in boxes:
        placed = False
        for row in rows:
            ref = row[0]
            if abs(b.center_y - ref.center_y) <= max(b.height, ref.height) * 0.55:
                row.append(b)
                placed = True
                break
        if not placed:
            rows.append([b])

    lines: List[str] = []
    for row in rows:
        row.sort(key=lambda b: b.x_min)
        parts: List[str] = []
        for idx, b in enumerate(row):
            if idx > 0 and parts[-1] and b.text and parts[-1][-1].isascii() and b.text[0].isascii():
                parts.append(" ")
            parts.append(b.text)
        lines.append("".join(parts).strip())
    return "\n".join(ln for ln in lines if ln)


def _send_ctrl_c() -> None:
    """Release modifier keys cleanly and send Ctrl+C to capture current selection on Windows."""
    u32 = ctypes.windll.user32
    KEYEVENTF_KEYUP = 0x0002
    VK_MENU = 0x12
    VK_SHIFT = 0x10
    VK_CONTROL = 0x11
    VK_C = 0x43

    # Release Alt/Shift in case selection hotkey used Alt+D / Shift+...
    for vk in (VK_MENU, VK_SHIFT):
        if u32.GetAsyncKeyState(vk) & 0x8000:
            u32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.03)

    u32.keybd_event(VK_CONTROL, 0, 0, 0)
    u32.keybd_event(VK_C, 0, 0, 0)
    time.sleep(0.02)
    u32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
    u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def _get_clipboard_text_win32() -> Optional[str]:
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    CF_UNICODETEXT = 13
    if not u32.OpenClipboard(None):
        return None
    try:
        if not u32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        h = u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        ptr = k32.GlobalLock(h)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()


def _set_clipboard_text_win32(text: str) -> None:
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    if not u32.OpenClipboard(None):
        return
    try:
        u32.EmptyClipboard()
        encoded = (text + "\x00").encode("utf-16-le")
        h = k32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not h:
            return
        ptr = k32.GlobalLock(h)
        if not ptr:
            k32.GlobalFree(h)
            return
        ctypes.memmove(ptr, encoded, len(encoded))
        k32.GlobalUnlock(h)
        u32.SetClipboardData(CF_UNICODETEXT, h)
    finally:
        u32.CloseClipboard()


def get_uia_selected_text(max_chars: int = 800) -> str:
    """Fast, zero-clipboard selection capture via Windows UI Automation TextPattern.GetSelection()."""
    try:
        import uiautomation as auto
    except Exception:
        return ""
    try:
        with auto.UIAutomationInitializerInThread():
            ctrl = auto.GetFocusedControl()
            if ctrl is None:
                return ""
            tp = ctrl.GetTextPattern()
            if tp is None:
                return ""
            sels = tp.GetSelection()
            if not sels:
                return ""
            parts: List[str] = []
            for rng in sels:
                try:
                    t = rng.GetText(max_chars + 40)
                    if t:
                        parts.append(t)
                except Exception:
                    pass
            if parts:
                return clean_extracted_text("\n".join(parts), max_chars=max_chars)
    except Exception:
        return ""
    return ""


def capture_selected_text(max_chars: int = 800, try_uia_first: bool = True) -> str:
    """Capture currently highlighted text in the focused Windows app.
    1. Tries UIA TextPattern.GetSelection() first (zero clipboard disturbance).
    2. Falls back to Ctrl+C guarded by GetClipboardSequenceNumber() so non-text / empty drags
       leave the user's clipboard (including images & files) completely untouched."""
    if try_uia_first:
        uia_txt = get_uia_selected_text(max_chars=max_chars)
        if uia_txt:
            return uia_txt

    u32 = ctypes.windll.user32
    prev_text = _get_clipboard_text_win32()
    seq_before = int(u32.GetClipboardSequenceNumber())

    _send_ctrl_c()

    captured = ""
    seq_changed = False
    for _ in range(11):
        time.sleep(0.022)
        if int(u32.GetClipboardSequenceNumber()) != seq_before:
            seq_changed = True
            cur = _get_clipboard_text_win32()
            if cur is not None:
                captured = cur
            break

    # Only restore if Ctrl+C actually modified the clipboard and previous data was text
    if seq_changed and prev_text is not None:
        _set_clipboard_text_win32(prev_text)

    return clean_extracted_text(captured, max_chars=max_chars)


@dataclass
class ExtractionResult:
    text: str
    engine: str  # "uia", "ocr", "selection", "screenshot", "none"


def clean_winrt_ocr_line(text: str) -> str:
    """Remove artificial inter-character spaces that Windows OCR inserts between CJK glyphs."""
    return _CJK_INTERSPACE_RE.sub("", text or "").strip()


def _prepare_qimage_for_ocr(img: QImage, pad: int = 24) -> Tuple[QImage, float, int]:
    """Normalize a QImage for Windows.Media.Ocr:
    - Auto-invert dark-mode crops so WinRT OCR always sees dark ink on light paper
    - Adaptive smooth upscaling for crisp small UI text (capped for large screenshots)
    - Pure white margin padding so edge glyphs are never clipped
    Returns (prepared_argb32_qimage, scale_factor, pad_px).
    """
    im = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = im.width(), im.height()
    if w <= 0 or h <= 0:
        return im, 1.0, 0

    # Sparse luma sampling to detect dark backgrounds without numpy
    sx, sy = max(1, w // 16), max(1, h // 16)
    luma_sum = 0
    cnt = 0
    for y in range(0, h, sy):
        for x in range(0, w, sx):
            c = im.pixelColor(x, y)
            luma_sum += (c.red() * 299 + c.green() * 587 + c.blue() * 114) // 1000
            cnt += 1
    if cnt > 0 and (luma_sum / cnt) < 115.0:
        im = im.copy()
        im.invertPixels(QImage.InvertMode.InvertRgb)

    # Smooth 2x upscale for small/normal strips; cap longest side at 2200px for huge screenshots
    max_side = max(w, h)
    if max_side <= 1100:
        scale = 2.0
    elif max_side < 2200:
        scale = 2200.0 / float(max_side)
    else:
        scale = 1.0

    sw = max(1, int(round(w * scale)))
    sh = max(1, int(round(h * scale)))
    if scale != 1.0:
        im = im.scaled(
            sw,
            sh,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    canvas = QImage(sw + pad * 2, sh + pad * 2, QImage.Format.Format_ARGB32)
    canvas.fill(QColor(255, 255, 255))
    painter = QPainter(canvas)
    painter.drawImage(pad, pad, im)
    painter.end()
    return canvas, scale, pad


class _WinRTOcrEngine:
    """Zero-model offline OCR powered by built-in Windows 10/11 Windows.Media.Ocr."""

    def __init__(self) -> None:
        from winrt.windows.media.ocr import OcrEngine

        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            langs = list(OcrEngine.available_recognizer_languages)
            for lang in langs:
                engine = OcrEngine.try_create_from_language(lang)
                if engine is not None:
                    break
        if engine is None:
            raise RuntimeError("Windows.Media.Ocr has no installed recognizer language.")
        self._engine = engine
        self._run_lock = threading.Lock()

    def recognize_qimage(self, img: QImage) -> List[Tuple[List[List[float]], str, float]]:
        from winrt.windows.graphics.imaging import (
            BitmapAlphaMode,
            BitmapPixelFormat,
            SoftwareBitmap,
        )
        from winrt.windows.storage.streams import DataWriter

        prepared, scale, pad = _prepare_qimage_for_ocr(img)
        pw, ph = prepared.width(), prepared.height()
        if pw < 4 or ph < 4:
            return []

        raw_bgra = bytes(prepared.constBits())

        async def _recognize() -> Any:
            dw = DataWriter()
            dw.write_bytes(raw_bgra)
            buf = dw.detach_buffer()
            bmp = SoftwareBitmap.create_copy_from_buffer(
                buf,
                BitmapPixelFormat.BGRA8,
                pw,
                ph,
                BitmapAlphaMode.IGNORE,
            )
            return await self._engine.recognize_async(bmp)

        # Windows.Media.Ocr.OcrEngine allows one RecognizeAsync at a time per instance
        with self._run_lock:
            result = asyncio.run(_recognize())

        items: List[Tuple[List[List[float]], str, float]] = []
        inv_scale = 1.0 / scale if scale > 0 else 1.0
        for line in result.lines:
            text = clean_winrt_ocr_line(getattr(line, "text", "") or "")
            if not text:
                continue
            words = list(getattr(line, "words", []) or [])
            if not words:
                continue
            x0 = min(float(w.bounding_rect.x) for w in words)
            y0 = min(float(w.bounding_rect.y) for w in words)
            x1 = max(float(w.bounding_rect.x + w.bounding_rect.width) for w in words)
            y1 = max(float(w.bounding_rect.y + w.bounding_rect.height) for w in words)
            # Project coordinates back to original unscaled crop space
            ox0 = max(0.0, (x0 - pad) * inv_scale)
            oy0 = max(0.0, (y0 - pad) * inv_scale)
            ox1 = max(ox0 + 1.0, (x1 - pad) * inv_scale)
            oy1 = max(oy0 + 1.0, (y1 - pad) * inv_scale)
            box = [[ox0, oy0], [ox1, oy0], [ox1, oy1], [ox0, oy1]]
            items.append((box, text, 0.99))
        return items


class TextExtractor:
    """Unified hover (UIA + Windows Native Offline OCR) and screenshot OCR extractor."""

    def __init__(self) -> None:
        self._ocr_engine: Optional[_WinRTOcrEngine] = None
        self._ocr_lock = threading.Lock()
        self._ocr_failed = False

    def _get_ocr(self) -> Optional[_WinRTOcrEngine]:
        if self._ocr_failed:
            return None
        if self._ocr_engine is not None:
            return self._ocr_engine
        with self._ocr_lock:
            if self._ocr_engine is not None:
                return self._ocr_engine
            try:
                self._ocr_engine = _WinRTOcrEngine()
                return self._ocr_engine
            except Exception:
                self._ocr_failed = True
                return None

    def warmup_ocr_async(self) -> None:
        def _warm() -> None:
            self._get_ocr()

        threading.Thread(target=_warm, daemon=True).start()

    def extract_uia(self, px: int, py: int, max_chars: int = 800) -> str:
        try:
            import uiautomation as auto
        except Exception:
            return ""
        try:
            with auto.UIAutomationInitializerInThread():
                ctrl = auto.ControlFromPoint(px, py)
                if ctrl is None:
                    return ""
                try:
                    tp = ctrl.GetTextPattern()
                    if tp is not None:
                        rng = tp.RangeFromPoint(px, py)
                        if rng is not None:
                            for unit in (auto.TextUnit.Line, auto.TextUnit.Word):
                                try:
                                    rng.ExpandToEnclosingUnit(unit, waitTime=0)
                                    t = clean_extracted_text(rng.GetText(max_chars + 40), max_chars)
                                    if t:
                                        return t
                                except Exception:
                                    pass
                except Exception:
                    pass

                if (getattr(ctrl, "ControlTypeName", "") or "") in _CONTAINER_CONTROL_TYPES:
                    return ""
                try:
                    rect = ctrl.BoundingRectangle
                    if rect is not None and rect.width() > 1200 and rect.height() > 420:
                        return ""
                except Exception:
                    pass

                try:
                    vp = ctrl.GetValuePattern()
                    if vp is not None:
                        v = clean_extracted_text(vp.Value or "", max_chars)
                        if v:
                            return v
                except Exception:
                    pass

                return clean_extracted_text(getattr(ctrl, "Name", "") or "", max_chars)
        except Exception:
            return ""

    def extract_hover_ocr(self, px: int, py: int, max_chars: int = 800) -> str:
        ocr = self._get_ocr()
        if ocr is None:
            return ""
        try:
            import mss
        except Exception:
            return ""

        crop_w, crop_h = 700, 116
        try:
            with mss.mss() as sct:
                mon = next(
                    (
                        m
                        for m in sct.monitors[1:]
                        if m["left"] <= px < m["left"] + m["width"]
                        and m["top"] <= py < m["top"] + m["height"]
                    ),
                    sct.monitors[0],
                )
                left = max(mon["left"], px - crop_w // 2)
                top = max(mon["top"], py - crop_h // 2)
                right = min(mon["left"] + mon["width"], left + crop_w)
                bottom = min(mon["top"] + mon["height"], top + crop_h)
                left = max(mon["left"], right - crop_w)
                top = max(mon["top"], bottom - crop_h)
                w, h = int(right - left), int(bottom - top)
                if w < 20 or h < 20:
                    return ""
                raw = sct.grab({"left": int(left), "top": int(top), "width": w, "height": h})
                qimg = QImage(
                    raw.bgra,
                    w,
                    h,
                    w * 4,
                    QImage.Format.Format_ARGB32,
                ).copy()

            results = ocr.recognize_qimage(qimg)
            if not results:
                return ""
            return clean_extracted_text(
                select_ocr_text_at_cursor(results, float(px - left), float(py - top)),
                max_chars,
            )
        except Exception:
            return ""

    def extract_hover(
        self, px: int, py: int, mode: str = "auto", max_chars: int = 800
    ) -> ExtractionResult:
        if mode == "uia":
            txt = self.extract_uia(px, py, max_chars)
            return ExtractionResult(txt, "uia" if txt else "none")
        if mode == "ocr":
            txt = self.extract_hover_ocr(px, py, max_chars)
            return ExtractionResult(txt, "ocr" if txt else "none")
        txt = self.extract_uia(px, py, max_chars)
        if txt:
            return ExtractionResult(txt, "uia")
        txt = self.extract_hover_ocr(px, py, max_chars)
        return ExtractionResult(txt, "ocr" if txt else "none")

    def extract_image_ocr(self, img: QImage, max_chars: int = 1500) -> str:
        """Recognize all text lines inside a cropped QImage (for Screenshot OCR)."""
        ocr = self._get_ocr()
        if ocr is None or not isinstance(img, QImage) or img.isNull():
            return ""
        try:
            results = ocr.recognize_qimage(img)
            if not results:
                return ""
            return clean_extracted_text(merge_ocr_lines_in_region(results), max_chars)
        except Exception:
            return ""
