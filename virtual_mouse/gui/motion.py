"""Restrained Fluent-inspired motion primitives and animated UI controls."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from virtual_mouse.gui.theme import load_ui_pref

# Global runtime override (None = auto-detect OS setting)
_REDUCED_MOTION_OVERRIDE: bool | None = None


def set_reduced_motion_override(enabled: bool | None) -> None:
    """Allow user settings to force or disable reduced motion."""
    global _REDUCED_MOTION_OVERRIDE
    _REDUCED_MOTION_OVERRIDE = enabled


def prefers_reduced_motion() -> bool:
    """Return True if reduced motion is enabled in settings or Windows accessibility."""
    if _REDUCED_MOTION_OVERRIDE is not None:
        return _REDUCED_MOTION_OVERRIDE

    pref = load_ui_pref("reduced_motion", "auto")
    if str(pref).lower() == "true":
        return True
    if str(pref).lower() == "false":
        return False

    if sys.platform == "win32":
        try:
            SPI_GETCLIENTAREAANIMATION = 0x1042
            enabled = ctypes.c_bool(True)
            ok = ctypes.windll.user32.SystemParametersInfoW(
                SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0
            )
            if ok:
                return not bool(enabled.value)
        except Exception:
            pass
    return False


def anim_duration(ms: int) -> int:
    """Return 0 when reduced motion is preferred, otherwise ms."""
    return 0 if prefers_reduced_motion() else ms


class ToggleSwitch(QAbstractButton):
    """Smooth animated Fluent-style toggle switch."""

    def __init__(
        self,
        text: str = "",
        checked: bool = False,
        accent_color: str = "#3B82F6",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setText(text)
        self._accent = QColor(accent_color)
        self._track_off = QColor("#374151")
        self._thumb_color = QColor("#FFFFFF")
        self._thumb_pos: float = 1.0 if checked else 0.0

        self._anim = QPropertyAnimation(self, b"thumb_pos", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._on_toggled)

        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(26)

    def set_theme_colors(self, accent: str, track_off: str) -> None:
        self._accent = QColor(accent)
        self._track_off = QColor(track_off)
        self.update()

    def _get_thumb_pos(self) -> float:
        return self._thumb_pos

    def _set_thumb_pos(self, value: float) -> None:
        self._thumb_pos = value
        self.update()

    thumb_pos = Property(float, _get_thumb_pos, _set_thumb_pos)

    def _on_toggled(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        dur = anim_duration(160)
        if dur == 0:
            self._anim.stop()
            self._thumb_pos = target
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(self._thumb_pos)
        self._anim.setEndValue(target)
        self._anim.start()

    def sizeHint(self):  # type: ignore[override]
        fm = self.fontMetrics()
        text_w = fm.horizontalAdvance(self.text()) + (12 if self.text() else 0)
        return super().sizeHint().expandedTo(
            self.minimumSize()
        ).__class__(40 + text_w, 26)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        track_w, track_h = 38, 20
        y_off = (self.height() - track_h) / 2.0
        track_rect = QRectF(0, y_off, track_w, track_h)

        # Interpolate track color
        r = self._track_off.redF() + (self._accent.redF() - self._track_off.redF()) * self._thumb_pos
        g = self._track_off.greenF() + (self._accent.greenF() - self._track_off.greenF()) * self._thumb_pos
        b = self._track_off.blueF() + (self._accent.blueF() - self._track_off.blueF()) * self._thumb_pos
        track_color = QColor.fromRgbF(r, g, b)
        if not self.isEnabled():
            track_color.setAlphaF(0.45)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(track_rect, track_h / 2.0, track_h / 2.0)

        # Thumb circle
        thumb_d = 14.0
        margin = 3.0
        x = margin + self._thumb_pos * (track_w - thumb_d - 2 * margin)
        y = y_off + margin
        p.setBrush(self._thumb_color)
        p.drawEllipse(QRectF(x, y, thumb_d, thumb_d))

        if self.text():
            p.setPen(self.palette().text().color())
            text_rect = QRectF(track_w + 10, 0, self.width() - track_w - 10, self.height())
            p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

        p.end()


class SidebarIndicator(QWidget):
    """Animated vertical accent pill that slides along the active sidebar item."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(3)
        self._color = QColor("#3B82F6")
        self._anim = QPropertyAnimation(self, b"geometry", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def move_to_widget(self, target: QWidget, animate: bool = True) -> None:
        top_left = target.mapTo(self.parentWidget(), QPoint(0, 0))
        pad = 7
        dest = QRect(top_left.x() + 2, top_left.y() + pad, 3, max(12, target.height() - 2 * pad))
        dur = anim_duration(180) if animate else 0
        if dur == 0:
            self._anim.stop()
            self.setGeometry(dest)
            return
        self._anim.stop()
        self._anim.setDuration(dur)
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(dest)
        self._anim.start()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        p.drawRoundedRect(self.rect(), 1.5, 1.5)
        p.end()


class AnimatedStackedWidget(QStackedWidget):
    """QStackedWidget with smooth fade + subtle slide page transitions."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._active_group: QParallelAnimationGroup | None = None
        self._target_index: int = 0

    def switch_to(self, index: int) -> None:
        if index < 0 or index >= self.count():
            return
        if index == self.currentIndex() and self._active_group is None:
            return

        if self._active_group is not None:
            self._active_group.stop()
            self._active_group = None

        dur = anim_duration(190)
        if dur == 0 or not self.isVisible():
            self.setCurrentIndex(index)
            return

        self._target_index = index
        next_widget = self.widget(index)
        self.setCurrentIndex(index)

        effect = QGraphicsOpacityEffect(next_widget)
        next_widget.setGraphicsEffect(effect)
        effect.setOpacity(0.0)

        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(dur)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        # Subtle upward settle (8px)
        final_pos = next_widget.pos()
        slide = QPropertyAnimation(next_widget, b"pos", self)
        slide.setDuration(dur)
        slide.setStartValue(QPoint(final_pos.x(), final_pos.y() + 8))
        slide.setEndValue(final_pos)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(fade)
        group.addAnimation(slide)

        def _cleanup() -> None:
            next_widget.setGraphicsEffect(None)
            self._active_group = None

        group.finished.connect(_cleanup)
        self._active_group = group
        group.start()


class CollapsibleSection(QFrame):
    """Card section that smoothly expands and collapses."""

    def __init__(
        self,
        title: str,
        expanded: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._expanded = expanded

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(0)

        self.header_btn = QPushButton(title)
        self.header_btn.setObjectName("GhostButton")
        self.header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header_btn.setStyleSheet("text-align: left; font-weight: 600; font-size: 13px; padding: 4px 2px;")
        self.header_btn.clicked.connect(self.toggle)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        self._chevron = QLabel("▾" if expanded else "▸")
        self._chevron.setFixedWidth(16)
        self._chevron.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_row.addWidget(self._chevron)
        header_row.addWidget(self.header_btn, 1)
        root.addLayout(header_row)

        self._body = QWidget()
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(4, 10, 4, 4)
        self._body_layout.setSpacing(8)
        self._body.setMaximumHeight(16777215 if expanded else 0)
        self._body.setVisible(expanded)
        root.addWidget(self._body)

        self._anim = QPropertyAnimation(self._body, b"maximumHeight", self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._on_anim_finished)

    def body_layout(self) -> QVBoxLayout:
        return self._body_layout

    def is_expanded(self) -> bool:
        return self._expanded

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self._chevron.setText("▾" if expanded else "▸")

        target_h = self._body.sizeHint().height()
        dur = anim_duration(200)
        if dur == 0:
            self._body.setVisible(expanded)
            self._body.setMaximumHeight(16777215 if expanded else 0)
            return

        self._anim.stop()
        if expanded:
            self._body.setVisible(True)
            self._anim.setStartValue(0)
            self._anim.setEndValue(max(target_h, 40))
        else:
            self._anim.setStartValue(self._body.height())
            self._anim.setEndValue(0)
        self._anim.start()

    def _on_anim_finished(self) -> None:
        if self._expanded:
            self._body.setMaximumHeight(16777215)
        else:
            self._body.setVisible(False)


class LoadingSpinner(QWidget):
    """Minimal rotating arc spinner for camera/tracker initialization."""

    def __init__(self, size: int = 18, color: str = "#3B82F6", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._angle = 0.0
        self._color = QColor(color)
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(360.0)
        self._anim.setDuration(850)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._on_tick)
        self.hide()

    def _on_tick(self, value: float) -> None:
        self._angle = float(value)
        self.update()

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def start(self) -> None:
        self.show()
        if not prefers_reduced_motion():
            self._anim.start()

    def stop(self) -> None:
        self._anim.stop()
        self.hide()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self._color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        rect = self.rect().adjusted(2, 2, -2, -2)
        p.drawArc(rect, int(-self._angle * 16), 240 * 16)
        p.end()


class StatusDot(QWidget):
    """Small circular status indicator with optional gentle breathing pulse."""

    def __init__(self, color: str = "#6B7280", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self._color = QColor(color)
        self._pulse = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.45)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(1100)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._on_pulse)

    def _on_pulse(self, val: float) -> None:
        self._pulse = float(val)
        self.update()

    def set_status(self, color: str, pulsing: bool = False) -> None:
        self._color = QColor(color)
        if pulsing and not prefers_reduced_motion():
            if self._anim.state() != QVariantAnimation.State.Running:
                self._anim.start()
        else:
            self._anim.stop()
            self._pulse = 1.0
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self._color)
        c.setAlphaF(self._pulse)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QRectF(1.5, 1.5, 7.0, 7.0))
        p.end()


class ToastNotification(QFrame):
    """Subtle non-blocking toast notification anchored in the parent window."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(8)

        self._dot = StatusDot("#3B82F6", self)
        self._label = QLabel("")
        self._label.setStyleSheet("font-size: 12.5px; font-weight: 500;")
        layout.addWidget(self._dot)
        layout.addWidget(self._label)

        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._effect.setOpacity(0.0)

        self._fade = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade.setDuration(180)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._on_fade_finished)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.dismiss)

        self._hiding = False
        self.hide()

    def show_message(self, message: str, color: str = "#3B82F6", duration_ms: int = 2600) -> None:
        self._label.setText(message)
        self._dot.set_status(color, pulsing=False)
        self.adjustSize()
        self._reposition()

        self._hiding = False
        self._hide_timer.stop()
        self.show()
        self.raise_()

        dur = anim_duration(180)
        if dur == 0:
            self._effect.setOpacity(1.0)
        else:
            self._fade.stop()
            self._fade.setDuration(dur)
            self._fade.setStartValue(self._effect.opacity())
            self._fade.setEndValue(1.0)
            self._fade.start()

        self._hide_timer.start(duration_ms)

    def dismiss(self) -> None:
        self._hiding = True
        dur = anim_duration(180)
        if dur == 0:
            self._effect.setOpacity(0.0)
            self.hide()
            return
        self._fade.stop()
        self._fade.setDuration(dur)
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _on_fade_finished(self) -> None:
        if self._hiding:
            self.hide()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin_x = 22
        margin_y = 36
        self.move(
            max(12, parent.width() - self.width() - margin_x),
            max(12, parent.height() - self.height() - margin_y),
        )
