"""Swiss International Style non-activating bottom-right status HUD strip with spring slide-in."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .motion import SpringDriver, clamp
from .theme import FONT_STACK, MONO_STACK


class StatusToast(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        self._target_x = 0
        self._target_y = 0
        self._driver = SpringDriver(self._on_anim_frame, parent=self)
        self._sp_in = self._driver.add(0.0, stiffness=380.0, damping=34.0, precision=0.005)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._bar = QFrame(self)
        self._bar.setObjectName("SwissToast")
        self._bar.setStyleSheet(
            f"""
            QFrame#SwissToast {{
                background-color: #111111;
                border: 1px solid #2E2E2E;
                border-radius: 0px;
            }}
            QLabel#ToastTag {{
                color: #9A9A92;
                font-family: {MONO_STACK};
                font-size: 10px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#ToastText {{
                color: #F6F6F3;
                font-family: {FONT_STACK};
                font-size: 12.5px;
                font-weight: 600;
                background: transparent;
            }}
            """
        )

        row = QHBoxLayout(self._bar)
        row.setContentsMargins(0, 0, 14, 0)
        row.setSpacing(10)

        self._stripe = QFrame(self._bar)
        self._stripe.setFixedWidth(4)
        self._stripe.setStyleSheet("background-color: #E1261C; border: none;")

        self._tag = QLabel("ON", self._bar)
        self._tag.setObjectName("ToastTag")

        self._label = QLabel("", self._bar)
        self._label.setObjectName("ToastText")
        self._label.setContentsMargins(0, 9, 0, 9)

        row.addWidget(self._stripe)
        row.addWidget(self._tag)
        row.addWidget(self._label)
        outer.addWidget(self._bar)

    def _on_anim_frame(self) -> None:
        k = clamp(self._sp_in.value, 0.0, 1.0)
        dy = int(round((1.0 - k) * 10.0))
        self.move(self._target_x, self._target_y + dy)
        self.setWindowOpacity(k)

    def show_message(
        self, text: str, active: bool = True, duration_ms: int = 1600
    ) -> None:
        color = "#E1261C" if active else "#666660"
        self._stripe.setStyleSheet(f"background-color: {color}; border: none;")
        self._tag.setText("ACTIVE" if active else "IDLE")
        self._label.setText(text)
        self._bar.adjustSize()
        self.adjustSize()

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self._target_x = int(avail.right() - self.width() - 20)
            self._target_y = int(avail.bottom() - self.height() - 20)
            self.move(self._target_x, self._target_y + 10)

        self._sp_in.snap(0.05)
        self._sp_in.target = 1.0
        self.setWindowOpacity(0.1)
        self.show()
        self.raise_()
        self._driver.start()
        self._hide_timer.start(duration_ms)
