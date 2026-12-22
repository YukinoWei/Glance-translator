"""LeiBox-inspired 60fps damped harmonic spring physics & Expo-Out motion primitives for PySide6.

Physics profiles derived from LeiBox motion studies:
- Knoll Architectural Spring (knoll-morph-menu): stiffness=320..340, damping=32..36 (critically-damped, crisp settle)
- Bouncy Sliding Bar (nav-bouncy-bar): stiffness=340, damping=28 (slight tactile settle)
- Blister Expo-Out Curve (blister-dropdown): cubic-bezier(0.22, 1.0, 0.36, 1.0) + staggered item reveal

Zero idle CPU: timers stop automatically as soon as every spring settles within epsilon.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, List, Optional

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QColor


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if value < lo else (hi if value > hi else value)


def expo_out(t: float) -> float:
    """Fast architectural ease-out approximating CSS cubic-bezier(0.22, 1, 0.36, 1)."""
    t = clamp(t, 0.0, 1.0)
    if t >= 1.0:
        return 1.0
    return 1.0 - pow(2.0, -10.0 * t)


def ease_out_cubic(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    inv = 1.0 - t
    return 1.0 - inv * inv * inv


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(c1: QColor | str, c2: QColor | str, t: float) -> QColor:
    """Linearly interpolate two QColors in sRGB space."""
    a = QColor(c1) if isinstance(c1, str) else c1
    b = QColor(c2) if isinstance(c2, str) else c2
    k = clamp(t, 0.0, 1.0)
    return QColor(
        int(round(a.red() + (b.red() - a.red()) * k)),
        int(round(a.green() + (b.green() - a.green()) * k)),
        int(round(a.blue() + (b.blue() - a.blue()) * k)),
        int(round(a.alpha() + (b.alpha() - a.alpha()) * k)),
    )


@dataclass
class SpringChannel:
    """Single damped harmonic spring state (Hooke's law + viscous damping)."""

    value: float = 0.0
    target: float = 0.0
    velocity: float = 0.0
    stiffness: float = 340.0
    damping: float = 34.0
    precision: float = 0.002

    def snap(self, val: float) -> None:
        self.value = val
        self.target = val
        self.velocity = 0.0

    def is_settled(self) -> bool:
        return (
            abs(self.target - self.value) <= self.precision
            and abs(self.velocity) <= self.precision * 4.0
        )

    def step(self, dt: float) -> bool:
        """Advance physics by dt seconds (sub-stepped for numerical stability). Returns True if active."""
        if self.is_settled():
            self.value = self.target
            self.velocity = 0.0
            return False

        # Sub-step to prevent overshoot explosion on frame hiccups
        clamped_dt = min(dt, 0.04)
        sub_steps = 2 if clamped_dt > 0.02 else 1
        h = clamped_dt / sub_steps
        for _ in range(sub_steps):
            force = (self.target - self.value) * self.stiffness
            damping_force = self.velocity * self.damping
            accel = force - damping_force
            self.velocity += accel * h
            self.value += self.velocity * h

        if self.is_settled():
            self.value = self.target
            self.velocity = 0.0
            return False
        return True


class SpringDriver(QObject):
    """Drives one or more SpringChannels at ~60fps and sleeps automatically when settled."""

    def __init__(
        self,
        on_frame: Callable[[], None],
        parent: Optional[QObject] = None,
        on_settled: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._channels: List[SpringChannel] = []
        self._on_frame = on_frame
        self._on_settled = on_settled
        self._last_ts = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def add(
        self,
        initial: float = 0.0,
        stiffness: float = 340.0,
        damping: float = 34.0,
        precision: float = 0.002,
    ) -> SpringChannel:
        ch = SpringChannel(
            value=initial,
            target=initial,
            velocity=0.0,
            stiffness=stiffness,
            damping=damping,
            precision=precision,
        )
        self._channels.append(ch)
        return ch

    def start(self) -> None:
        if not self._timer.isActive():
            self._last_ts = time.perf_counter()
            self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def is_running(self) -> bool:
        return self._timer.isActive()

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = now - self._last_ts if self._last_ts > 0 else 0.016
        self._last_ts = now
        if dt <= 0:
            dt = 0.016

        any_active = False
        for ch in self._channels:
            if ch.step(dt):
                any_active = True

        self._on_frame()

        if not any_active:
            self._timer.stop()
            if self._on_settled is not None:
                self._on_settled()
