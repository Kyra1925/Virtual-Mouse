"""Reusable dashboard, guide, controls, mapping editor, and settings widgets."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from virtual_mouse.actions import (
    ActionBinding,
    ActionRegistry,
    GestureMappingConfig,
    default_gesture_bindings,
)
from virtual_mouse.config import (
    CameraConfig,
    EngineConfig,
    GestureConfig,
    MouseConfig,
    TrackingConfig,
)
from virtual_mouse.gesture_detector import GestureDebugInfo, GestureType
from virtual_mouse.gui.hotkey import (
    DEFAULT_HOTKEY,
    combo_from_qt_key_event,
    format_hotkey_display,
    parse_hotkey,
)
from virtual_mouse.gui.icons import render_line_icon
from virtual_mouse.gui.motion import (
    CollapsibleSection,
    StatusDot,
    ToggleSwitch,
    anim_duration,
)
from virtual_mouse.gui.theme import DARK_THEME, ThemeTokens, get_theme_tokens

# Preserved 4-tuple list for all supported gestures (excluding NONE)
GESTURE_GUIDE_ITEMS: list[tuple[GestureType, str, str, dict[str, bool]]] = [
    (
        GestureType.MOVE,
        "Index Point / Open Hand",
        "Default mode when Thumb is OPEN: extend Index (or all 4 fingers). Fold Thumb across palm to lock cursor (Thumb-Lock).",
        {"index": True, "middle": False, "ring": False, "pinky": False, "pinch_ti": False, "thumb_folded": False},
    ),
    (
        GestureType.LEFT_CLICK,
        "Index Dip",
        "Keep Middle finger extended and fold Index finger down. Works reliably even while Thumb-Lock is active.",
        {"index": False, "middle": True, "ring": True, "pinky": True, "pinch_ti": False, "thumb_folded": True},
    ),
    (
        GestureType.RIGHT_CLICK,
        "Middle Bend (Original)",
        "Keep Index extended and fold Middle finger down (with Ring/Pinky open or Thumb-Lock active). Matches original main.py right-click.",
        {"index": True, "middle": False, "ring": True, "pinky": True, "pinch_ti": False, "thumb_folded": True},
    ),
    (
        GestureType.DOUBLE_CLICK,
        "Closed Fist",
        "Fold all four fingers (Index, Middle, Ring, Pinky) with no pinch. Debounced (3 frames) with 0.60s cooldown.",
        {"index": False, "middle": False, "ring": False, "pinky": False, "pinch_ti": False, "pinch_tm": False},
    ),
    (
        GestureType.SCREENSHOT,
        "Pinky Out (Shaka)",
        "Fold Index, Middle, and Ring fingers while extending Pinky finger. Debounced (3 frames) with 1.50s cooldown.",
        {"index": False, "middle": False, "ring": False, "pinky": True, "pinch_ti": False, "pinch_tm": False},
    ),
    (
        GestureType.SCROLL,
        "Peace Sign + Move",
        "Extend Index and Middle fingers while folding Ring and Pinky. Move hand up/down/sideways; open hand or fold Middle to exit.",
        {"index": True, "middle": True, "ring": False, "pinky": False, "pinch_ti": False, "pinch_tm": False},
    ),
    (
        GestureType.DRAG_START,
        "Hold Thumb-Index Pinch",
        "Touch Thumb tip to Index tip and hold steady for 0.45s to press & hold left mouse button.",
        {"index": True, "middle": False, "ring": False, "pinky": False, "pinch_ti": True, "pinch_tm": False},
    ),
    (
        GestureType.DRAG_MOVE,
        "Pinch & Drag",
        "Keep Thumb tip and Index tip pinched together after Drag Start to move items while holding left button.",
        {"index": True, "middle": False, "ring": False, "pinky": False, "pinch_ti": True, "pinch_tm": False},
    ),
    (
        GestureType.DRAG_END,
        "Release Pinch",
        "Open Thumb-Index pinch (or move hand out of view) to immediately release the held mouse button.",
        {"index": True, "middle": True, "ring": True, "pinky": True, "pinch_ti": False, "pinch_tm": False},
    ),
]

GESTURE_GUIDE_DETAILS: dict[str, dict[str, str]] = {
    GestureType.MOVE.value: {
        "fingers": "Index Extended · Thumb Open",
        "activate": "Extend Index finger with Thumb open away from palm.",
        "release": "Fold Thumb across palm to lock cursor (Thumb-Lock).",
    },
    GestureType.LEFT_CLICK.value: {
        "fingers": "Index Folded · Middle Extended",
        "activate": "Dip Index finger down while keeping Middle extended.",
        "release": "Extend Index finger back up to return to move.",
    },
    GestureType.RIGHT_CLICK.value: {
        "fingers": "Index Extended · Middle Folded",
        "activate": "Bend Middle finger down while keeping Index extended.",
        "release": "Extend Middle finger back up after click fires.",
    },
    GestureType.DOUBLE_CLICK.value: {
        "fingers": "All 4 Fingers Folded",
        "activate": "Close hand into a fist for 3 consecutive frames.",
        "release": "Open hand to reset before next double-click.",
    },
    GestureType.SCREENSHOT.value: {
        "fingers": "Pinky Extended · Others Folded",
        "activate": "Extend Pinky finger while folding Index, Middle, Ring.",
        "release": "Relax Pinky finger; 1.50s cooldown prevents repeats.",
    },
    GestureType.SCROLL.value: {
        "fingers": "Index + Middle Extended",
        "activate": "Form Peace sign and move hand up/down or sideways.",
        "release": "Open all fingers or fold Middle finger to exit scroll.",
    },
    GestureType.DRAG_START.value: {
        "fingers": "Thumb + Index Pinched",
        "activate": "Pinch Thumb and Index tips together and hold 0.45s.",
        "release": "Transitions automatically into Pinch & Drag.",
    },
    GestureType.DRAG_MOVE.value: {
        "fingers": "Thumb + Index Held Pinched",
        "activate": "Keep Thumb-Index pinch closed while moving hand.",
        "release": "Separate Thumb and Index tips to drop item.",
    },
    GestureType.DRAG_END.value: {
        "fingers": "Thumb + Index Separated",
        "activate": "Open Thumb-Index pinch or move hand out of frame.",
        "release": "Immediately releases held left mouse button.",
    },
}


class FingerDiagramWidget(QWidget):
    """Refined vector-drawn 5-finger hand pose diagram for the Gesture Guide."""

    def __init__(self, pose: dict[str, bool], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pose = pose
        self._tokens: ThemeTokens = DARK_THEME
        self.setFixedSize(88, 76)

    def set_theme(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        t = self._tokens
        palm_fill = QColor(t.bg_subtle)
        palm_border = QColor(t.border_strong)
        active_color = QColor(t.accent)
        folded_color = QColor(t.text_muted)
        if t.is_dark:
            folded_color.setAlphaF(0.45)
        else:
            folded_color.setAlphaF(0.35)

        # Palm base
        painter.setBrush(palm_fill)
        painter.setPen(QPen(palm_border, 1.3))
        painter.drawRoundedRect(QRectF(22, 40, 46, 27), 9, 9)

        # Fingers: (x_center, is_extended)
        fingers = [
            (28, self._pose.get("index", False)),
            (39, self._pose.get("middle", False)),
            (50, self._pose.get("ring", False)),
            (61, self._pose.get("pinky", False)),
        ]
        tip_positions: list[QPointF] = []
        for idx, (x, up) in enumerate(fingers):
            base_top = 9 if idx in (1, 2) else (12 if idx == 0 else 16)
            top_y = base_top if up else 29
            color = active_color if up else folded_color
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(x - 3.5, top_y, 7.0, 41.0 - top_y), 3.5, 3.5)
            tip_positions.append(QPointF(x, top_y + 3.5))

        # Thumb
        pinch_ti = self._pose.get("pinch_ti", False)
        thumb_folded = self._pose.get("thumb_folded", False)
        if pinch_ti:
            thumb_color = QColor(t.success)
            thumb_end = tip_positions[0]
        elif thumb_folded:
            thumb_color = QColor(t.warning)
            thumb_end = QPointF(52, 52)
        else:
            thumb_color = active_color
            thumb_end = QPointF(10, 38)

        painter.setPen(QPen(thumb_color, 5.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(23, 54), thumb_end)

        if pinch_ti:
            painter.setBrush(QColor(t.success))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(thumb_end, 4.5, 4.5)

        painter.end()


class StatusPill(QFrame):
    """Compact top-bar status pill with StatusDot + label + value."""

    def __init__(self, label: str, initial_value: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 12, 5)
        layout.setSpacing(7)

        self.dot = StatusDot("#6B7280", self)
        self.prefix = QLabel(f"{label}:")
        self.prefix.setObjectName("CardMeta")
        self.value_lbl = QLabel(initial_value)
        self.value_lbl.setStyleSheet("font-size: 12px; font-weight: 600;")

        layout.addWidget(self.dot)
        layout.addWidget(self.prefix)
        layout.addWidget(self.value_lbl)

    def set_status(self, text: str, color: str, pulsing: bool = False) -> None:
        self.value_lbl.setText(text)
        self.value_lbl.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        self.dot.set_status(color, pulsing=pulsing)


class StatusCard(QFrame):
    """Minimal elevated metric card for dashboard telemetry."""

    def __init__(
        self,
        title: str,
        initial_value: str = "—",
        subtitle: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("HoverCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("CardTitle")
        self.dot = StatusDot("#6B7280", self)
        self.dot.hide()
        top.addWidget(self.title_label)
        top.addStretch()
        top.addWidget(self.dot)

        self.value_label = QLabel(initial_value)
        self.value_label.setObjectName("CardValue")
        self.value_label.setWordWrap(True)

        self.meta_label = QLabel(subtitle)
        self.meta_label.setObjectName("CardMeta")
        self.meta_label.setVisible(bool(subtitle))

        layout.addLayout(top)
        layout.addWidget(self.value_label)
        layout.addWidget(self.meta_label)

    def set_value(
        self,
        text: str,
        color: str | None = None,
        meta: str | None = None,
        pulsing: bool = False,
    ) -> None:
        self.value_label.setText(text)
        if color:
            self.value_label.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: 600;")
            self.dot.show()
            self.dot.set_status(color, pulsing=pulsing)
        else:
            self.value_label.setStyleSheet("")
            self.dot.hide()
        if meta is not None:
            self.meta_label.setText(meta)
            self.meta_label.setVisible(bool(meta))


class DebugPanelWidget(QFrame):
    """Live diagnostic panel showing state machine, finger states, pinch, and scroll."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("Gesture Diagnostics")
        title.setObjectName("SectionHeader")
        badge = QLabel("Debug")
        badge.setObjectName("BadgeInfo")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(badge)
        layout.addLayout(header)

        grid = QGridLayout()
        grid.setSpacing(6)
        self.state_lbl = QLabel("State: idle")
        self.gesture_lbl = QLabel("Gesture: none")
        self.fingers_lbl = QLabel("Fingers: I:0 M:0 R:0 P:0")
        self.pinch_lbl = QLabel("RC Cand: False (0/3) | Disp: False")
        self.conf_lbl = QLabel("Confidence: 0%")
        self.scroll_lbl = QLabel("Scroll: Det=False Act=False Disp=False Sens=1.00")
        self.scroll_delta_lbl = QLabel("Scroll Delta: raw=(0.000,0.000) filt=(0.000,0.000) out=(0.00,0.00)")

        for lbl in (
            self.state_lbl,
            self.gesture_lbl,
            self.fingers_lbl,
            self.pinch_lbl,
            self.conf_lbl,
            self.scroll_lbl,
            self.scroll_delta_lbl,
        ):
            lbl.setObjectName("CardMeta")
            lbl.setStyleSheet("font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11.5px;")

        grid.addWidget(self.state_lbl, 0, 0)
        grid.addWidget(self.gesture_lbl, 0, 1)
        grid.addWidget(self.fingers_lbl, 1, 0)
        grid.addWidget(self.pinch_lbl, 1, 1)
        grid.addWidget(self.conf_lbl, 2, 0)
        grid.addWidget(self.scroll_lbl, 2, 1)
        grid.addWidget(self.scroll_delta_lbl, 3, 0, 1, 2)
        layout.addLayout(grid)

    def update_debug(self, dbg: GestureDebugInfo | None) -> None:
        if dbg is None:
            return
        fs = dbg.finger_states
        self.state_lbl.setText(f"State: {dbg.state}")
        self.gesture_lbl.setText(f"Gesture: {dbg.detected_gesture}")
        self.fingers_lbl.setText(
            f"Fingers: I:{int(fs.get('index', False))} "
            f"M:{int(fs.get('middle', False))} "
            f"R:{int(fs.get('ring', False))} "
            f"P:{int(fs.get('pinky', False))}"
        )
        self.pinch_lbl.setText(
            f"RC Cand: {dbg.right_click_candidate} ({dbg.right_click_debounce_progress}) | CD: {dbg.right_click_cooldown_remaining:.2f}s | Disp: {dbg.right_click_dispatched}"
        )
        lock_txt = "ACTIVE (Thumb Folded)" if dbg.thumb_locked else "INACTIVE (Thumb Open)"
        self.conf_lbl.setText(
            f"Thumb-Lock: {lock_txt} | Conf: {int(round(dbg.confidence * 100))}%"
        )
        scroll_txt = "Active" if dbg.scroll_active else "Inactive"
        reason_txt = dbg.rejection_reason or "ok"
        self.scroll_lbl.setText(
            f"Scroll: Det={dbg.scroll_gesture_detected} {scroll_txt} Disp={dbg.scroll_dispatched} Sens={dbg.scroll_sensitivity:.2f} | {reason_txt}"
        )
        self.scroll_delta_lbl.setText(
            f"Scroll Delta: raw=({dbg.scroll_raw_delta[0]:.3f},{dbg.scroll_raw_delta[1]:.3f}) "
            f"filt=({dbg.scroll_filtered_delta[0]:.3f},{dbg.scroll_filtered_delta[1]:.3f}) "
            f"out=({dbg.scroll_output[0]:.2f},{dbg.scroll_output[1]:.2f})"
        )


class VideoPreviewWidget(QLabel):
    """Aspect-ratio-preserving live webcam preview surface with smooth transitions."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(460, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._last_pixmap: QPixmap | None = None
        self._has_live_frame = False
        self._fade_anim: QPropertyAnimation | None = None
        self.show_placeholder("Camera Stopped\nClick Start to begin hand tracking")

    def _trigger_fade_in(self) -> None:
        dur = anim_duration(200)
        if dur == 0 or not self.isVisible():
            return
        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        effect.setOpacity(0.25)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(dur)
        anim.setStartValue(0.25)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: self.setGraphicsEffect(None))
        self._fade_anim = anim
        anim.start()

    def show_placeholder(self, message: str) -> None:
        was_live = self._has_live_frame
        self._has_live_frame = False
        self._last_pixmap = None
        self.setPixmap(QPixmap())
        self.setText(message)
        self.setStyleSheet(
            "color: #6B7280; font-size: 13.5px; font-weight: 500; "
            "background: #07090D; border-radius: 8px;"
        )
        if was_live:
            self._trigger_fade_in()

    def update_frame(self, image: QImage) -> None:
        first_frame = not self._has_live_frame
        self._has_live_frame = True
        self.setText("")
        self.setStyleSheet("background: #07090D; border-radius: 8px;")
        self._last_pixmap = QPixmap.fromImage(image)
        self._render_scaled()
        if first_frame:
            self._trigger_fade_in()

    def _render_scaled(self) -> None:
        if self._last_pixmap is None or self._last_pixmap.isNull():
            return
        scaled = self._last_pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(scaled)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._render_scaled()


class SliderControlRow(QWidget):
    """Clean slider + synced numeric spinbox row for tuning EngineConfig parameters."""

    value_changed = Signal(float)

    def __init__(
        self,
        label: str,
        minimum: float,
        maximum: float,
        step: float,
        decimals: int = 2,
        suffix: str = "",
        description: str = "",
        is_int: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._is_int = is_int
        self._scale = 1 if is_int else int(round(10**decimals))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 2)
        root.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(10)

        lbl = QLabel(label)
        lbl.setStyleSheet("font-weight: 500; font-size: 13px;")
        top.addWidget(lbl)
        top.addStretch()

        if is_int:
            self.spin: QSpinBox | QDoubleSpinBox = QSpinBox()
            self.spin.setRange(int(minimum), int(maximum))
            self.spin.setSingleStep(int(step))
            if suffix:
                self.spin.setSuffix(suffix)
        else:
            dspin = QDoubleSpinBox()
            dspin.setRange(minimum, maximum)
            dspin.setSingleStep(step)
            dspin.setDecimals(decimals)
            if suffix:
                dspin.setSuffix(suffix)
            self.spin = dspin

        self.spin.setFixedWidth(92)
        top.addWidget(self.spin)
        root.addLayout(top)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(int(round(minimum * self._scale)), int(round(maximum * self._scale)))
        self.slider.setSingleStep(max(1, int(round(step * self._scale))))
        root.addWidget(self.slider)

        if description:
            desc = QLabel(description)
            desc.setObjectName("CardMeta")
            desc.setWordWrap(True)
            root.addWidget(desc)

        self.slider.valueChanged.connect(self._on_slider)
        self.spin.valueChanged.connect(self._on_spin)

    def _on_slider(self, raw: int) -> None:
        val = raw if self._is_int else raw / self._scale
        self.spin.blockSignals(True)
        self.spin.setValue(val)  # type: ignore[arg-type]
        self.spin.blockSignals(False)
        self.value_changed.emit(float(val))

    def _on_spin(self, val: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(val * self._scale)))
        self.slider.blockSignals(False)
        self.value_changed.emit(float(val))

    def set_value(self, val: float) -> None:
        self.spin.blockSignals(True)
        self.slider.blockSignals(True)
        self.spin.setValue(int(round(val)) if self._is_int else float(val))  # type: ignore[arg-type]
        self.slider.setValue(int(round(val * self._scale)))
        self.spin.blockSignals(False)
        self.slider.blockSignals(False)

    def value(self) -> float:
        return float(self.spin.value())


class GestureGuideWidget(QWidget):
    """Clean, structured reference guide for all supported hand gestures."""

    def __init__(
        self,
        mappings: GestureMappingConfig,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._action_labels: dict[str, QLabel] = {}
        self._diagrams: list[FingerDiagramWidget] = []
        self._tokens: ThemeTokens = DARK_THEME

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        header_box = QVBoxLayout()
        header_box.setSpacing(3)
        header = QLabel("Gesture Guide")
        header.setObjectName("PageTitle")
        sub = QLabel("Visual reference for every supported hand pose, activation trigger, and release rule.")
        sub.setObjectName("PageSubtitle")
        header_box.addWidget(header)
        header_box.addWidget(sub)
        root.addLayout(header_box)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 2, 8, 8)
        grid.setSpacing(12)

        for idx, (gesture, pose_title, description, finger_pose) in enumerate(
            GESTURE_GUIDE_ITEMS
        ):
            details = GESTURE_GUIDE_DETAILS.get(gesture.value, {})
            card = QFrame()
            card.setObjectName("HoverCard")
            outer = QHBoxLayout(card)
            outer.setContentsMargins(16, 14, 16, 14)
            outer.setSpacing(14)

            diagram = FingerDiagramWidget(finger_pose)
            self._diagrams.append(diagram)
            outer.addWidget(diagram, 0, Qt.AlignmentFlag.AlignTop)

            card_layout = QVBoxLayout()
            card_layout.setSpacing(6)

            top_row = QHBoxLayout()
            g_label = QLabel(gesture.value.replace("_", " ").title())
            g_label.setStyleSheet("font-size: 14.5px; font-weight: 700;")
            pose_badge = QLabel(pose_title)
            pose_badge.setObjectName("BadgeInfo")
            top_row.addWidget(g_label)
            top_row.addStretch()
            top_row.addWidget(pose_badge)

            finger_cfg = QLabel(details.get("fingers", ""))
            finger_cfg.setObjectName("BadgeNeutral")
            finger_cfg.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

            desc_label = QLabel(description)
            desc_label.setWordWrap(True)
            desc_label.setObjectName("AppSubtitle")

            inst_box = QVBoxLayout()
            inst_box.setSpacing(2)
            act_lbl = QLabel(f"Activate: {details.get('activate', '')}")
            act_lbl.setWordWrap(True)
            act_lbl.setObjectName("CardMeta")
            rel_lbl = QLabel(f"Release: {details.get('release', '')}")
            rel_lbl.setWordWrap(True)
            rel_lbl.setObjectName("CardMeta")
            inst_box.addWidget(act_lbl)
            inst_box.addWidget(rel_lbl)

            action_label = QLabel()
            action_label.setStyleSheet(f"color: {self._tokens.success}; font-size: 12px; font-weight: 600;")
            self._action_labels[gesture.value] = action_label

            card_layout.addLayout(top_row)
            if details.get("fingers"):
                card_layout.addWidget(finger_cfg)
            card_layout.addWidget(desc_label)
            card_layout.addLayout(inst_box)
            card_layout.addWidget(action_label)
            outer.addLayout(card_layout, 1)
            grid.addWidget(card, idx // 2, idx % 2)

        scroll.setWidget(container)
        root.addWidget(scroll)
        self.refresh_mappings(mappings)

    def apply_theme(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        for d in self._diagrams:
            d.set_theme(tokens)
        for lbl in self._action_labels.values():
            lbl.setStyleSheet(f"color: {tokens.success}; font-size: 12px; font-weight: 600;")

    def refresh_mappings(self, mappings: GestureMappingConfig) -> None:
        for gesture_name, label in self._action_labels.items():
            binding = mappings.get_binding(gesture_name)
            if binding is None:
                label.setText("Mapped Action: (unassigned)")
            elif binding.action == "hotkey" and binding.params.get("keys"):
                keys = "+".join(str(k) for k in binding.params["keys"])
                label.setText(f"Mapped Action: hotkey ({keys})")
            else:
                label.setText(f"Mapped Action: {binding.action}")


class ControlsWidget(QWidget):
    """Dedicated Controls page for Cursor, Scrolling, Thumb-Lock, and Dragging."""

    controls_applied = Signal(object)  # EngineConfig

    def __init__(self, config: EngineConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._base_config = config
        self._switches: list[ToggleSwitch] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        header_row = QHBoxLayout()
        header_box = QVBoxLayout()
        header_box.setSpacing(3)
        title = QLabel("Controls & Tuning")
        title.setObjectName("PageTitle")
        sub = QLabel("Fine-tune cursor responsiveness, scrolling physics, Thumb-Lock, and drag behavior.")
        sub.setObjectName("PageSubtitle")
        header_box.addWidget(title)
        header_box.addWidget(sub)
        header_row.addLayout(header_box)
        header_row.addStretch()

        self.reset_btn = QPushButton("Reset Controls")
        self.apply_btn = QPushButton("Apply Changes")
        self.apply_btn.setObjectName("PrimaryButton")
        header_row.addWidget(self.reset_btn)
        header_row.addWidget(self.apply_btn)
        root.addLayout(header_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 2, 8, 8)
        grid.setSpacing(14)

        # --- Cursor Group ---
        cursor_card = self._make_group_card("Cursor", "Movement speed, One-Euro smoothing, and jitter rejection")
        c_lay = cursor_card.layout()
        self.ctrl_sensitivity = SliderControlRow("Sensitivity", 0.1, 5.0, 0.05, 2, "x")
        self.ctrl_min_cutoff = SliderControlRow("Smoothing (Min Cutoff)", 0.1, 10.0, 0.1, 2)
        self.ctrl_jitter = SliderControlRow("Jitter Threshold", 0.0, 20.0, 0.5, 1, " px")
        self.ctrl_beta = SliderControlRow("Cursor Responsiveness (Beta)", 0.0, 1.0, 0.01, 3)
        self.ctrl_margin = SliderControlRow("Active Frame Margin", 0.0, 0.44, 0.02, 2)
        for w in (self.ctrl_sensitivity, self.ctrl_min_cutoff, self.ctrl_jitter, self.ctrl_beta, self.ctrl_margin):
            c_lay.addWidget(w)  # type: ignore[union-attr]
        c_lay.addStretch()  # type: ignore[union-attr]

        # --- Scrolling Group ---
        scroll_card = self._make_group_card("Scrolling", "Two-finger Peace-Sign scroll speed and filtering")
        s_lay = scroll_card.layout()
        self.ctrl_scroll_speed = SliderControlRow("Scroll Speed", 1.0, 200.0, 2.0, 1)
        self.ctrl_scroll_deadzone = SliderControlRow("Scroll Deadzone", 0.0, 0.05, 0.001, 3)
        self.ctrl_scroll_smooth = SliderControlRow("Scroll Smoothing", 0.05, 1.0, 0.05, 2)
        self.ctrl_scroll_sens = SliderControlRow("Scroll Sensitivity", 0.1, 5.0, 0.1, 2, "x")
        self.ctrl_scroll_horiz = ToggleSwitch("Enable horizontal scrolling")
        self._switches.append(self.ctrl_scroll_horiz)
        for w in (self.ctrl_scroll_speed, self.ctrl_scroll_deadzone, self.ctrl_scroll_smooth, self.ctrl_scroll_sens, self.ctrl_scroll_horiz):
            s_lay.addWidget(w)  # type: ignore[union-attr]
        s_lay.addStretch()  # type: ignore[union-attr]

        # --- Thumb-Lock Group ---
        thumb_card = self._make_group_card("Thumb-Lock", "Fold thumb across palm to freeze cursor for clean clicks")
        t_lay = thumb_card.layout()
        self.ctrl_thumb_enabled = ToggleSwitch("Enable Thumb-Lock mode")
        self._switches.append(self.ctrl_thumb_enabled)
        self.ctrl_thumb_sens = SliderControlRow("Thumb-Lock Sensitivity", 0.5, 1.5, 0.05, 2, "x")
        self.ctrl_thumb_enter = SliderControlRow("Lock Enter Ratio", 0.5, 1.3, 0.02, 2)
        self.ctrl_thumb_exit = SliderControlRow("Lock Exit Ratio", 0.6, 1.5, 0.02, 2)
        for w in (self.ctrl_thumb_enabled, self.ctrl_thumb_sens, self.ctrl_thumb_enter, self.ctrl_thumb_exit):
            t_lay.addWidget(w)  # type: ignore[union-attr]
        t_lay.addStretch()  # type: ignore[union-attr]

        # --- Dragging Group ---
        drag_card = self._make_group_card("Dragging", "Thumb-Index pinch-and-hold drag configuration")
        d_lay = drag_card.layout()
        self.ctrl_drag_enabled = ToggleSwitch("Enable pinch-hold drag")
        self._switches.append(self.ctrl_drag_enabled)
        self.ctrl_drag_hold = SliderControlRow("Drag Hold Duration", 0.1, 3.0, 0.05, 2, " s")
        self.ctrl_pinch_enter = SliderControlRow("Pinch Enter Ratio", 0.1, 1.0, 0.02, 2)
        self.ctrl_pinch_exit = SliderControlRow("Pinch Release Ratio", 0.1, 1.2, 0.02, 2)
        for w in (self.ctrl_drag_enabled, self.ctrl_drag_hold, self.ctrl_pinch_enter, self.ctrl_pinch_exit):
            d_lay.addWidget(w)  # type: ignore[union-attr]
        d_lay.addStretch()  # type: ignore[union-attr]

        grid.addWidget(cursor_card, 0, 0)
        grid.addWidget(scroll_card, 0, 1)
        grid.addWidget(thumb_card, 1, 0)
        grid.addWidget(drag_card, 1, 1)

        scroll.setWidget(content)
        root.addWidget(scroll)

        self.apply_btn.clicked.connect(self._on_apply)
        self.reset_btn.clicked.connect(self._on_reset)
        self.load_from_config(config)

    @staticmethod
    def _make_group_card(title: str, subtitle: str) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        t_lbl = QLabel(title)
        t_lbl.setObjectName("SectionHeader")
        s_lbl = QLabel(subtitle)
        s_lbl.setObjectName("CardMeta")
        layout.addWidget(t_lbl)
        layout.addWidget(s_lbl)
        return card

    def apply_theme(self, tokens: ThemeTokens) -> None:
        for sw in self._switches:
            sw.set_theme_colors(tokens.accent, tokens.border_strong)

    def load_from_config(self, config: EngineConfig) -> None:
        self._base_config = config
        self.ctrl_sensitivity.set_value(config.mouse.sensitivity)
        self.ctrl_min_cutoff.set_value(config.mouse.smoothing_min_cutoff)
        self.ctrl_jitter.set_value(config.mouse.jitter_deadzone_px)
        self.ctrl_beta.set_value(config.mouse.smoothing_beta)
        self.ctrl_margin.set_value(config.mouse.frame_margin)

        self.ctrl_scroll_speed.set_value(config.gesture.scroll_speed)
        self.ctrl_scroll_deadzone.set_value(config.gesture.scroll_deadzone)
        self.ctrl_scroll_smooth.set_value(config.gesture.scroll_smoothing)
        self.ctrl_scroll_sens.set_value(config.gesture.scroll_sensitivity)
        self.ctrl_scroll_horiz.setChecked(config.gesture.scroll_horizontal_enabled)

        self.ctrl_thumb_enabled.setChecked(config.gesture.thumb_lock_enabled)
        self.ctrl_thumb_sens.set_value(config.gesture.thumb_lock_sensitivity)
        self.ctrl_thumb_enter.set_value(config.gesture.thumb_lock_enter_ratio)
        self.ctrl_thumb_exit.set_value(config.gesture.thumb_lock_exit_ratio)

        self.ctrl_drag_enabled.setChecked(config.gesture.drag_enabled)
        self.ctrl_drag_hold.set_value(config.gesture.drag_hold_duration_s)
        self.ctrl_pinch_enter.set_value(config.gesture.thumb_index_pinch_ratio)
        self.ctrl_pinch_exit.set_value(config.gesture.thumb_index_release_ratio)

    def build_config(self) -> EngineConfig:
        new_mouse = replace(
            self._base_config.mouse,
            sensitivity=self.ctrl_sensitivity.value(),
            smoothing_min_cutoff=self.ctrl_min_cutoff.value(),
            jitter_deadzone_px=self.ctrl_jitter.value(),
            smoothing_beta=self.ctrl_beta.value(),
            frame_margin=self.ctrl_margin.value(),
        )
        new_gesture = replace(
            self._base_config.gesture,
            scroll_speed=self.ctrl_scroll_speed.value(),
            scroll_deadzone=self.ctrl_scroll_deadzone.value(),
            scroll_smoothing=self.ctrl_scroll_smooth.value(),
            scroll_sensitivity=self.ctrl_scroll_sens.value(),
            scroll_horizontal_enabled=self.ctrl_scroll_horiz.isChecked(),
            thumb_lock_enabled=self.ctrl_thumb_enabled.isChecked(),
            thumb_lock_sensitivity=self.ctrl_thumb_sens.value(),
            thumb_lock_enter_ratio=self.ctrl_thumb_enter.value(),
            thumb_lock_exit_ratio=self.ctrl_thumb_exit.value(),
            drag_enabled=self.ctrl_drag_enabled.isChecked(),
            drag_hold_duration_s=self.ctrl_drag_hold.value(),
            thumb_index_pinch_ratio=self.ctrl_pinch_enter.value(),
            thumb_index_release_ratio=self.ctrl_pinch_exit.value(),
        )
        return replace(self._base_config, mouse=new_mouse, gesture=new_gesture)

    def _on_apply(self) -> None:
        cfg = self.build_config()
        self._base_config = cfg
        self.controls_applied.emit(cfg)

    def _on_reset(self) -> None:
        defaults = EngineConfig()
        reset_cfg = replace(
            self._base_config,
            mouse=defaults.mouse,
            gesture=replace(
                defaults.gesture,
                debug_mode=self._base_config.gesture.debug_mode,
                show_landmarks=self._base_config.gesture.show_landmarks,
                screenshot_dir=self._base_config.gesture.screenshot_dir,
            ),
        )
        self.load_from_config(reset_cfg)
        self.controls_applied.emit(reset_cfg)


class MappingEditorWidget(QWidget):
    """Interactive editor for GestureMappingConfig backed by ActionRegistry."""

    mappings_applied = Signal(object)  # GestureMappingConfig

    def __init__(
        self,
        mappings: GestureMappingConfig,
        registry: ActionRegistry,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._registry = registry
        self._gesture_names = [g.value for g, _, _, _ in GESTURE_GUIDE_ITEMS]
        self._combos: dict[str, QComboBox] = {}
        self._param_edits: dict[str, QLineEdit] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        header_row = QHBoxLayout()
        header_box = QVBoxLayout()
        header_box.setSpacing(3)
        header = QLabel("Gesture Mappings")
        header.setObjectName("PageTitle")
        sub = QLabel(
            "Bind each gesture to any registered OS action. For 'hotkey', enter '+' separated keys (e.g. ctrl+c)."
        )
        sub.setObjectName("PageSubtitle")
        header_box.addWidget(header)
        header_box.addWidget(sub)
        header_row.addLayout(header_box)
        header_row.addStretch()

        self.load_btn = QPushButton("Import JSON")
        self.save_btn = QPushButton("Export JSON")
        self.reset_btn = QPushButton("Reset Defaults")
        self.apply_btn = QPushButton("Save Mappings")
        self.apply_btn.setObjectName("PrimaryButton")

        header_row.addWidget(self.load_btn)
        header_row.addWidget(self.save_btn)
        header_row.addWidget(self.reset_btn)
        header_row.addWidget(self.apply_btn)
        root.addLayout(header_row)

        table_card = QFrame()
        table_card.setObjectName("Card")
        tc_layout = QVBoxLayout(table_card)
        tc_layout.setContentsMargins(1, 1, 1, 1)

        self.table = QTableWidget(len(self._gesture_names), 3)
        self.table.setHorizontalHeaderLabels(["Gesture", "Assigned Action", "Shortcut / Hotkey Keys"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setShowGrid(False)
        self.table.setStyleSheet("QTableWidget { border: none; }")
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        actions = self._registry.list_actions()
        for row, gesture_name in enumerate(self._gesture_names):
            display_name = gesture_name.replace("_", " ").title()
            name_item = QTableWidgetItem(f"  {display_name}")
            name_item.setData(Qt.ItemDataRole.UserRole, gesture_name)
            name_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(row, 0, name_item)

            combo = QComboBox()
            combo.addItems(actions)
            self.table.setCellWidget(row, 1, combo)
            self._combos[gesture_name] = combo

            param_edit = QLineEdit()
            param_edit.setPlaceholderText("e.g. ctrl+shift+s")
            self.table.setCellWidget(row, 2, param_edit)
            self._param_edits[gesture_name] = param_edit

            combo.currentTextChanged.connect(
                lambda text, edit=param_edit: edit.setEnabled(text == "hotkey")
            )
            self.table.setRowHeight(row, 46)

        tc_layout.addWidget(self.table)
        root.addWidget(table_card, 1)

        self.apply_btn.clicked.connect(self._on_apply)
        self.reset_btn.clicked.connect(self._on_reset)
        self.load_btn.clicked.connect(self._on_load_json)
        self.save_btn.clicked.connect(self._on_save_json)

        self.load_from_config(mappings)

    def load_from_config(self, mappings: GestureMappingConfig) -> None:
        for gesture_name in self._gesture_names:
            binding = mappings.get_binding(gesture_name)
            combo = self._combos[gesture_name]
            edit = self._param_edits[gesture_name]
            if binding is not None:
                idx = combo.findText(binding.action)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
                keys = binding.params.get("keys", [])
                edit.setText("+".join(str(k) for k in keys))
            else:
                edit.setText("")
            edit.setEnabled(combo.currentText() == "hotkey")

    def build_config(self) -> GestureMappingConfig:
        bindings: dict[str, ActionBinding] = {}
        for gesture_name in self._gesture_names:
            action = self._combos[gesture_name].currentText()
            params: dict[str, object] = {}
            if action == "hotkey":
                raw_keys = self._param_edits[gesture_name].text().strip()
                keys = [k.strip() for k in raw_keys.split("+") if k.strip()]
                if keys:
                    params["keys"] = keys
            bindings[gesture_name] = ActionBinding(action=action, params=params)
        return GestureMappingConfig(bindings=bindings)

    def _on_apply(self) -> None:
        self.mappings_applied.emit(self.build_config())

    def _on_reset(self) -> None:
        defaults = GestureMappingConfig(bindings=default_gesture_bindings())
        self.load_from_config(defaults)
        self.mappings_applied.emit(defaults)

    def _on_load_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Gesture Mappings", "", "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            loaded = GestureMappingConfig.from_json(Path(path))
            self.load_from_config(loaded)
            self.mappings_applied.emit(loaded)
        except Exception as exc:
            QMessageBox.warning(self, "Load Failed", f"Could not load mappings:\n{exc}")

    def _on_save_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Gesture Mappings", "gesture_mappings.json", "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            self.build_config().to_json(Path(path))
        except Exception as exc:
            QMessageBox.warning(self, "Save Failed", f"Could not save mappings:\n{exc}")


class SettingsWidget(QWidget):
    """Settings panel bound to EngineConfig, theme, and application preferences."""

    settings_applied = Signal(object)  # EngineConfig
    theme_changed = Signal(str)        # "dark" | "light"
    reduced_motion_changed = Signal(str)  # "auto" | "true" | "false"

    def __init__(
        self,
        config: EngineConfig,
        current_theme: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._current_mappings_file = config.mappings_file
        self._switches: list[ToggleSwitch] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        header_row = QHBoxLayout()
        header_box = QVBoxLayout()
        header_box.setSpacing(3)
        header = QLabel("Settings")
        header.setObjectName("PageTitle")
        sub = QLabel(
            "Camera hardware, MediaPipe tracking, appearance theme, and configuration management."
        )
        sub.setObjectName("PageSubtitle")
        header_box.addWidget(header)
        header_box.addWidget(sub)
        header_row.addLayout(header_box)
        header_row.addStretch()

        self.load_btn = QPushButton("Load JSON")
        self.save_btn = QPushButton("Save JSON")
        self.reset_btn = QPushButton("Reset Defaults")
        self.apply_btn = QPushButton("Apply Settings")
        self.apply_btn.setObjectName("PrimaryButton")
        header_row.addWidget(self.load_btn)
        header_row.addWidget(self.save_btn)
        header_row.addWidget(self.reset_btn)
        header_row.addWidget(self.apply_btn)
        root.addLayout(header_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        main_col = QVBoxLayout(content)
        main_col.setContentsMargins(0, 2, 8, 8)
        main_col.setSpacing(12)

        top_grid = QGridLayout()
        top_grid.setSpacing(12)

        # --- Camera Card ---
        cam_card = self._make_card("Camera")
        cam_form = QFormLayout()
        cam_form.setSpacing(8)
        self.cam_device = self._spin(0, 10)
        self.cam_res_preset = QComboBox()
        self.cam_res_preset.addItems(["640 × 480 (VGA)", "1280 × 720 (HD)", "1920 × 1080 (Full HD)", "Custom"])
        self.cam_width = self._spin(160, 3840, step=16)
        self.cam_height = self._spin(120, 2160, step=16)
        self.cam_fps = self._spin(5, 120)
        self.cam_flip = ToggleSwitch("Mirror horizontally")
        self._switches.append(self.cam_flip)
        cam_form.addRow("Device Index:", self.cam_device)
        cam_form.addRow("Resolution Preset:", self.cam_res_preset)
        cam_form.addRow("Width (px):", self.cam_width)
        cam_form.addRow("Height (px):", self.cam_height)
        cam_form.addRow("Target FPS:", self.cam_fps)
        cam_form.addRow("", self.cam_flip)
        cam_card.layout().addLayout(cam_form)  # type: ignore[union-attr]

        self.cam_res_preset.currentIndexChanged.connect(self._on_res_preset_changed)
        self.cam_width.valueChanged.connect(self._sync_res_preset_from_dims)
        self.cam_height.valueChanged.connect(self._sync_res_preset_from_dims)

        # --- Appearance & App Preferences Card ---
        app_card = self._make_card("Appearance & Preferences")
        app_form = QFormLayout()
        app_form.setSpacing(8)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark (Charcoal)", "dark")
        self.theme_combo.addItem("Light (Off-White)", "light")
        t_idx = self.theme_combo.findData(current_theme)
        if t_idx >= 0:
            self.theme_combo.setCurrentIndex(t_idx)
        self.theme_combo.currentIndexChanged.connect(
            lambda: self.theme_changed.emit(str(self.theme_combo.currentData()))
        )

        self.motion_combo = QComboBox()
        self.motion_combo.addItem("System Default (Windows)", "auto")
        self.motion_combo.addItem("Standard Animations", "false")
        self.motion_combo.addItem("Reduced Motion", "true")
        self.motion_combo.currentIndexChanged.connect(
            lambda: self.reduced_motion_changed.emit(str(self.motion_combo.currentData()))
        )

        self.gst_debug_mode = ToggleSwitch("Enable gesture debug mode")
        self.gst_show_landmarks = ToggleSwitch("Show hand landmark overlay")
        self._switches.extend([self.gst_debug_mode, self.gst_show_landmarks])
        self.gst_screenshot_dir = QLineEdit()

        app_form.addRow("Theme:", self.theme_combo)
        app_form.addRow("Motion:", self.motion_combo)
        app_form.addRow("Screenshot Folder:", self.gst_screenshot_dir)
        app_form.addRow("", self.gst_debug_mode)
        app_form.addRow("", self.gst_show_landmarks)
        app_card.layout().addLayout(app_form)  # type: ignore[union-attr]

        # --- Tracking Card ---
        trk_card = self._make_card("MediaPipe Hand Tracking")
        trk_form = QFormLayout()
        trk_form.setSpacing(8)
        self.trk_complexity = self._spin(0, 1)
        self.trk_det_conf = self._dspin(0.1, 1.0, 0.05, 2)
        self.trk_trk_conf = self._dspin(0.1, 1.0, 0.05, 2)
        self.trk_max_hands = self._spin(1, 2)
        self.trk_static = ToggleSwitch("Static image mode")
        self._switches.append(self.trk_static)
        trk_form.addRow("Model Complexity (0–1):", self.trk_complexity)
        trk_form.addRow("Detection Confidence:", self.trk_det_conf)
        trk_form.addRow("Tracking Confidence:", self.trk_trk_conf)
        trk_form.addRow("Max Hands:", self.trk_max_hands)
        trk_form.addRow("", self.trk_static)
        trk_card.layout().addLayout(trk_form)  # type: ignore[union-attr]

        # --- Quick Mouse & Drag Summary Card ---
        mse_card = self._make_card("Quick Cursor & Drag")
        mse_form = QFormLayout()
        mse_form.setSpacing(8)
        self.mse_sensitivity = self._dspin(0.1, 5.0, 0.1, 2)
        self.mse_deadzone = self._dspin(0.0, 20.0, 0.5, 1)
        self.gst_drag_enabled = ToggleSwitch("Enable pinch-hold drag")
        self.gst_thumb_lock_enabled = ToggleSwitch("Enable Thumb-Lock mode")
        self._switches.extend([self.gst_drag_enabled, self.gst_thumb_lock_enabled])
        mse_form.addRow("Cursor Sensitivity:", self.mse_sensitivity)
        mse_form.addRow("Jitter Deadzone (px):", self.mse_deadzone)
        mse_form.addRow("", self.gst_drag_enabled)
        mse_form.addRow("", self.gst_thumb_lock_enabled)
        mse_card.layout().addLayout(mse_form)  # type: ignore[union-attr]

        top_grid.addWidget(cam_card, 0, 0)
        top_grid.addWidget(app_card, 0, 1)
        top_grid.addWidget(trk_card, 1, 0)
        top_grid.addWidget(mse_card, 1, 1)
        main_col.addLayout(top_grid)

        # --- Collapsible Advanced Calibration ---
        self.advanced_section = CollapsibleSection("Advanced Engine Calibration", expanded=False)
        adv_grid = QGridLayout()
        adv_grid.setSpacing(10)
        adv_left = QFormLayout()
        adv_right = QFormLayout()

        self.mse_margin = self._dspin(0.0, 0.44, 0.02, 2)
        self.mse_edge_pad = self._spin(0, 50)
        self.mse_min_cutoff = self._dspin(0.1, 10.0, 0.1, 2)
        self.mse_beta = self._dspin(0.0, 2.0, 0.01, 3)
        self.mse_d_cutoff = self._dspin(0.1, 10.0, 0.1, 2)
        self.gst_bent = self._dspin(10.0, 120.0, 2.0, 1)
        self.gst_extended = self._dspin(30.0, 170.0, 2.0, 1)
        self.gst_pinch = self._dspin(0.1, 1.0, 0.02, 2)
        self.gst_pinch_release = self._dspin(0.1, 1.2, 0.02, 2)

        self.gst_thumb_lock_sens = self._dspin(0.5, 1.5, 0.05, 2)
        self.gst_thumb_lock_enter = self._dspin(0.5, 1.3, 0.02, 2)
        self.gst_thumb_lock_exit = self._dspin(0.6, 1.5, 0.02, 2)
        self.gst_thumb_lock_debounce = self._spin(1, 15)
        self.gst_debounce = self._spin(1, 15)
        self.gst_scroll_debounce = self._spin(1, 15)
        self.gst_scroll_exit = self._spin(1, 10)
        self.gst_drag_hold = self._dspin(0.1, 3.0, 0.05, 2)
        self.gst_scroll_deadzone = self._dspin(0.0, 0.1, 0.002, 3)
        self.gst_scroll_speed = self._dspin(1.0, 200.0, 2.0, 1)
        self.gst_scroll_sensitivity = self._dspin(0.1, 5.0, 0.1, 2)
        self.gst_scroll_smooth = self._dspin(0.05, 1.0, 0.05, 2)
        self.gst_scroll_horiz = ToggleSwitch("Enable horizontal scroll")
        self._switches.append(self.gst_scroll_horiz)

        adv_left.addRow("Frame Margin:", self.mse_margin)
        adv_left.addRow("Edge Padding (px):", self.mse_edge_pad)
        adv_left.addRow("One-Euro Min Cutoff:", self.mse_min_cutoff)
        adv_left.addRow("One-Euro Beta:", self.mse_beta)
        adv_left.addRow("One-Euro D Cutoff:", self.mse_d_cutoff)
        adv_left.addRow("Bent Angle (°):", self.gst_bent)
        adv_left.addRow("Extended Angle (°):", self.gst_extended)
        adv_left.addRow("Pinch TI Enter Ratio:", self.gst_pinch)
        adv_left.addRow("Pinch TI Exit Ratio:", self.gst_pinch_release)
        adv_left.addRow("Drag Hold Duration (s):", self.gst_drag_hold)

        adv_right.addRow("Thumb Sensitivity:", self.gst_thumb_lock_sens)
        adv_right.addRow("Thumb Lock Enter Ratio:", self.gst_thumb_lock_enter)
        adv_right.addRow("Thumb Lock Exit Ratio:", self.gst_thumb_lock_exit)
        adv_right.addRow("Thumb Lock Debounce:", self.gst_thumb_lock_debounce)
        adv_right.addRow("Debounce Frames:", self.gst_debounce)
        adv_right.addRow("Scroll Debounce Frames:", self.gst_scroll_debounce)
        adv_right.addRow("Scroll Exit Frames:", self.gst_scroll_exit)
        adv_right.addRow("Scroll Deadzone:", self.gst_scroll_deadzone)
        adv_right.addRow("Scroll Speed:", self.gst_scroll_speed)
        adv_right.addRow("Scroll Sensitivity:", self.gst_scroll_sensitivity)
        adv_right.addRow("Scroll Smoothing:", self.gst_scroll_smooth)
        adv_right.addRow("", self.gst_scroll_horiz)

        adv_grid.addLayout(adv_left, 0, 0)
        adv_grid.addLayout(adv_right, 0, 1)
        self.advanced_section.body_layout().addLayout(adv_grid)
        main_col.addWidget(self.advanced_section)

        scroll.setWidget(content)
        root.addWidget(scroll)

        self.apply_btn.clicked.connect(self._on_apply)
        self.reset_btn.clicked.connect(self._on_reset)
        self.load_btn.clicked.connect(self._on_load_json)
        self.save_btn.clicked.connect(self._on_save_json)

        self._last_cooldowns = dict(config.gesture.cooldowns)
        self.load_from_config(config)

    def apply_theme(self, tokens: ThemeTokens) -> None:
        for sw in self._switches:
            sw.set_theme_colors(tokens.accent, tokens.border_strong)

    def _on_res_preset_changed(self, idx: int) -> None:
        presets = {0: (640, 480), 1: (1280, 720), 2: (1920, 1080)}
        if idx in presets:
            w, h = presets[idx]
            self.cam_width.blockSignals(True)
            self.cam_height.blockSignals(True)
            self.cam_width.setValue(w)
            self.cam_height.setValue(h)
            self.cam_width.blockSignals(False)
            self.cam_height.blockSignals(False)

    def _sync_res_preset_from_dims(self) -> None:
        dims = (self.cam_width.value(), self.cam_height.value())
        mapping = {(640, 480): 0, (1280, 720): 1, (1920, 1080): 2}
        self.cam_res_preset.blockSignals(True)
        self.cam_res_preset.setCurrentIndex(mapping.get(dims, 3))
        self.cam_res_preset.blockSignals(False)

    @staticmethod
    def _make_card(title: str) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        lbl = QLabel(title)
        lbl.setObjectName("SectionHeader")
        layout.addWidget(lbl)
        return card

    @staticmethod
    def _spin(minimum: int, maximum: int, step: int = 1) -> QSpinBox:
        box = QSpinBox()
        box.setRange(minimum, maximum)
        box.setSingleStep(step)
        return box

    @staticmethod
    def _dspin(
        minimum: float, maximum: float, step: float, decimals: int
    ) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setRange(minimum, maximum)
        box.setSingleStep(step)
        box.setDecimals(decimals)
        return box

    def load_from_config(self, config: EngineConfig) -> None:
        self._current_mappings_file = config.mappings_file
        self._last_cooldowns = dict(config.gesture.cooldowns)

        self.cam_device.setValue(config.camera.device_index)
        self.cam_width.setValue(config.camera.width)
        self.cam_height.setValue(config.camera.height)
        self._sync_res_preset_from_dims()
        self.cam_fps.setValue(config.camera.fps)
        self.cam_flip.setChecked(config.camera.flip_horizontal)

        self.trk_complexity.setValue(config.tracking.model_complexity)
        self.trk_det_conf.setValue(config.tracking.min_detection_confidence)
        self.trk_trk_conf.setValue(config.tracking.min_tracking_confidence)
        self.trk_max_hands.setValue(config.tracking.max_num_hands)
        self.trk_static.setChecked(config.tracking.static_image_mode)

        self.mse_sensitivity.setValue(config.mouse.sensitivity)
        self.mse_margin.setValue(config.mouse.frame_margin)
        self.mse_edge_pad.setValue(config.mouse.screen_edge_padding_px)
        self.mse_deadzone.setValue(config.mouse.jitter_deadzone_px)
        self.mse_min_cutoff.setValue(config.mouse.smoothing_min_cutoff)
        self.mse_beta.setValue(config.mouse.smoothing_beta)
        self.mse_d_cutoff.setValue(config.mouse.smoothing_d_cutoff)

        self.gst_bent.setValue(config.gesture.angle_bent_threshold)
        self.gst_extended.setValue(config.gesture.angle_extended_threshold)
        self.gst_pinch.setValue(config.gesture.thumb_index_pinch_ratio)
        self.gst_pinch_release.setValue(config.gesture.thumb_index_release_ratio)
        self.gst_thumb_lock_enabled.setChecked(config.gesture.thumb_lock_enabled)
        self.gst_thumb_lock_sens.setValue(config.gesture.thumb_lock_sensitivity)
        self.gst_thumb_lock_enter.setValue(config.gesture.thumb_lock_enter_ratio)
        self.gst_thumb_lock_exit.setValue(config.gesture.thumb_lock_exit_ratio)
        self.gst_thumb_lock_debounce.setValue(config.gesture.thumb_lock_debounce_frames)
        self.gst_debounce.setValue(config.gesture.debounce_frames)
        self.gst_scroll_debounce.setValue(config.gesture.scroll_debounce_frames)
        self.gst_scroll_exit.setValue(config.gesture.scroll_exit_frames)
        self.gst_drag_enabled.setChecked(config.gesture.drag_enabled)
        self.gst_drag_hold.setValue(config.gesture.drag_hold_duration_s)
        self.gst_scroll_deadzone.setValue(config.gesture.scroll_deadzone)
        self.gst_scroll_speed.setValue(config.gesture.scroll_speed)
        self.gst_scroll_sensitivity.setValue(config.gesture.scroll_sensitivity)
        self.gst_scroll_smooth.setValue(config.gesture.scroll_smoothing)
        self.gst_scroll_horiz.setChecked(config.gesture.scroll_horizontal_enabled)
        self.gst_debug_mode.setChecked(config.gesture.debug_mode)
        self.gst_show_landmarks.setChecked(config.gesture.show_landmarks)
        self.gst_screenshot_dir.setText(config.gesture.screenshot_dir)

    def build_config(self) -> EngineConfig:
        return EngineConfig(
            camera=CameraConfig(
                device_index=self.cam_device.value(),
                width=self.cam_width.value(),
                height=self.cam_height.value(),
                fps=self.cam_fps.value(),
                flip_horizontal=self.cam_flip.isChecked(),
            ),
            tracking=TrackingConfig(
                static_image_mode=self.trk_static.isChecked(),
                model_complexity=self.trk_complexity.value(),
                min_detection_confidence=self.trk_det_conf.value(),
                min_tracking_confidence=self.trk_trk_conf.value(),
                max_num_hands=self.trk_max_hands.value(),
            ),
            mouse=MouseConfig(
                sensitivity=self.mse_sensitivity.value(),
                frame_margin=self.mse_margin.value(),
                screen_edge_padding_px=self.mse_edge_pad.value(),
                jitter_deadzone_px=self.mse_deadzone.value(),
                smoothing_min_cutoff=self.mse_min_cutoff.value(),
                smoothing_beta=self.mse_beta.value(),
                smoothing_d_cutoff=self.mse_d_cutoff.value(),
            ),
            gesture=GestureConfig(
                angle_bent_threshold=self.gst_bent.value(),
                angle_extended_threshold=self.gst_extended.value(),
                thumb_index_pinch_ratio=self.gst_pinch.value(),
                thumb_index_release_ratio=self.gst_pinch_release.value(),
                thumb_lock_enabled=self.gst_thumb_lock_enabled.isChecked(),
                thumb_lock_sensitivity=self.gst_thumb_lock_sens.value(),
                thumb_lock_enter_ratio=self.gst_thumb_lock_enter.value(),
                thumb_lock_exit_ratio=self.gst_thumb_lock_exit.value(),
                thumb_lock_debounce_frames=self.gst_thumb_lock_debounce.value(),
                debounce_frames=self.gst_debounce.value(),
                scroll_debounce_frames=self.gst_scroll_debounce.value(),
                scroll_exit_frames=self.gst_scroll_exit.value(),
                drag_enabled=self.gst_drag_enabled.isChecked(),
                drag_hold_duration_s=self.gst_drag_hold.value(),
                scroll_deadzone=self.gst_scroll_deadzone.value(),
                scroll_speed=self.gst_scroll_speed.value(),
                scroll_sensitivity=self.gst_scroll_sensitivity.value(),
                scroll_smoothing=self.gst_scroll_smooth.value(),
                scroll_horizontal_enabled=self.gst_scroll_horiz.isChecked(),
                debug_mode=self.gst_debug_mode.isChecked(),
                show_landmarks=self.gst_show_landmarks.isChecked(),
                cooldowns=dict(self._last_cooldowns),
                screenshot_dir=self.gst_screenshot_dir.text().strip() or "screenshots",
            ),
            mappings_file=self._current_mappings_file,
        )

    def _on_apply(self) -> None:
        self.settings_applied.emit(replace(self.build_config()))

    def _on_reset(self) -> None:
        defaults = EngineConfig()
        self.load_from_config(defaults)
        self.settings_applied.emit(defaults)

    def _on_load_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Engine Config", "", "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            loaded = EngineConfig.from_json(Path(path))
            self.load_from_config(loaded)
            self.settings_applied.emit(loaded)
        except Exception as exc:
            QMessageBox.warning(self, "Load Failed", f"Could not load settings:\n{exc}")

    def _on_save_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Engine Config", "engine_config.json", "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            self.build_config().to_json(Path(path))
        except Exception as exc:
            QMessageBox.warning(self, "Save Failed", f"Could not save settings:\n{exc}")


class HotkeyDashboardCard(QFrame):
    """Prominent dashboard card displaying the global toggle hotkey and live status."""

    def __init__(self, hotkey: str = DEFAULT_HOTKEY, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HoverCard")
        self._tokens: ThemeTokens = DARK_THEME

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel("GLOBAL HOTKEY")
        title.setObjectName("CardTitle")
        self.dot = StatusDot("#6B7280", self)
        self.state_badge = QLabel("Stopped · Press to Start")
        self.state_badge.setStyleSheet("font-size: 11px; font-weight: 600;")
        top.addWidget(title)
        top.addStretch()
        top.addWidget(self.dot)
        top.addWidget(self.state_badge)
        layout.addLayout(top)

        mid = QHBoxLayout()
        mid.setSpacing(8)
        self.hotkey_lbl = QLabel(format_hotkey_display(hotkey))
        self.hotkey_lbl.setStyleSheet(
            "font-size: 15px; font-weight: 700; letter-spacing: 0.3px;"
        )
        mid.addWidget(self.hotkey_lbl)
        mid.addStretch()
        layout.addLayout(mid)

        self.hint_lbl = QLabel(
            "Press this shortcut anywhere—even when minimized—to toggle Virtual Mouse."
        )
        self.hint_lbl.setObjectName("CardMeta")
        self.hint_lbl.setWordWrap(True)
        layout.addWidget(self.hint_lbl)

    def set_hotkey(self, hotkey: str) -> None:
        self.hotkey_lbl.setText(format_hotkey_display(hotkey))

    def set_running_status(self, is_running: bool, is_paused: bool = False) -> None:
        if is_running:
            color = self._tokens.success
            text = "Running · Press to Stop"
            pulsing = True
        elif is_paused:
            color = self._tokens.warning
            text = "Paused · Press to Stop"
            pulsing = False
        else:
            color = self._tokens.text_muted
            text = "Stopped · Press to Start"
            pulsing = False
        self.dot.set_status(color, pulsing=pulsing)
        self.state_badge.setText(text)
        self.state_badge.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 600;")

    def apply_theme(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens


class HotkeyRecorderWidget(QFrame):
    """Focus-capturing key combination recorder widget."""

    combination_captured = Signal(str)
    validation_error = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SubtleCard")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._recording = False
        self._captured_combo: str | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        self.prompt_lbl = QLabel("Click 'Change Hotkey' to record a new shortcut.")
        self.prompt_lbl.setStyleSheet("font-size: 13px; font-weight: 600;")
        layout.addWidget(self.prompt_lbl, 1)

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def captured_combo(self) -> str | None:
        return self._captured_combo

    def start_recording(self) -> None:
        self._recording = True
        self._captured_combo = None
        self.prompt_lbl.setText("Listening… Press your desired key combination (e.g. Ctrl + Alt + M)")
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def stop_recording(self) -> None:
        self._recording = False
        self._captured_combo = None
        self.prompt_lbl.setText("Click 'Change Hotkey' to record a new shortcut.")

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if not self._recording:
            super().keyPressEvent(event)
            return

        event.accept()
        combo, err = combo_from_qt_key_event(event.key(), event.modifiers())
        if err is not None:
            self._captured_combo = None
            self.prompt_lbl.setText("Invalid combination — try again…")
            self.validation_error.emit(err)
            return
        if combo is not None:
            self._captured_combo = combo
            self.prompt_lbl.setText(f"Recorded: {format_hotkey_display(combo)}")
            self.combination_captured.emit(combo)


class HotkeyControlWidget(QWidget):
    """Dedicated page for configuring the global Start/Stop hotkey."""

    hotkey_changed = Signal(str)

    def __init__(self, current_hotkey: str = DEFAULT_HOTKEY, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current_hotkey = current_hotkey
        self._pending_hotkey: str | None = None
        self._tokens: ThemeTokens = DARK_THEME

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        header_box = QVBoxLayout()
        header_box.setSpacing(3)
        title = QLabel("Hotkey Control")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Configure a global keyboard shortcut to start or stop Virtual Mouse from any window."
        )
        sub.setObjectName("PageSubtitle")
        header_box.addWidget(title)
        header_box.addWidget(sub)
        root.addLayout(header_box)

        # --- Main Hotkey Card ---
        card = QFrame()
        card.setObjectName("Card")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(20, 18, 20, 18)
        c_lay.setSpacing(14)

        current_row = QHBoxLayout()
        current_col = QVBoxLayout()
        current_col.setSpacing(3)
        cur_title = QLabel("CURRENT GLOBAL HOTKEY")
        cur_title.setObjectName("CardTitle")
        self.current_hotkey_lbl = QLabel(format_hotkey_display(self._current_hotkey))
        self.current_hotkey_lbl.setStyleSheet("font-size: 22px; font-weight: 700;")
        cur_desc = QLabel(
            "Pressing this shortcut toggles Virtual Mouse between Running and Stopped."
        )
        cur_desc.setObjectName("CardMeta")
        current_col.addWidget(cur_title)
        current_col.addWidget(self.current_hotkey_lbl)
        current_col.addWidget(cur_desc)
        current_row.addLayout(current_col)
        current_row.addStretch()

        self.change_btn = QPushButton("Change Hotkey")
        self.change_btn.setObjectName("PrimaryButton")
        self.change_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn = QPushButton("Reset to Default")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        current_row.addWidget(self.reset_btn)
        current_row.addWidget(self.change_btn)
        c_lay.addLayout(current_row)

        # --- Key Recording Area ---
        self.recorder = HotkeyRecorderWidget()
        self.recorder.setVisible(False)
        c_lay.addWidget(self.recorder)

        self.validation_lbl = QLabel("")
        self.validation_lbl.setWordWrap(True)
        self.validation_lbl.setVisible(False)
        c_lay.addWidget(self.validation_lbl)

        self.edit_actions_row = QHBoxLayout()
        self.edit_actions_row.addStretch()
        self.cancel_btn = QPushButton("Cancel")
        self.save_btn = QPushButton("Save Hotkey")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setEnabled(False)
        self.edit_actions_row.addWidget(self.cancel_btn)
        self.edit_actions_row.addWidget(self.save_btn)

        self.edit_actions_container = QWidget()
        self.edit_actions_container.setLayout(self.edit_actions_row)
        self.edit_actions_container.setVisible(False)
        c_lay.addWidget(self.edit_actions_container)

        root.addWidget(card)

        # --- Behavior Info Card ---
        info_card = QFrame()
        info_card.setObjectName("Card")
        i_lay = QVBoxLayout(info_card)
        i_lay.setContentsMargins(20, 16, 20, 16)
        i_lay.setSpacing(6)
        i_title = QLabel("How Global Hotkey Works")
        i_title.setObjectName("SectionHeader")
        i_lay.addWidget(i_title)
        for line in (
            "• Works globally across Windows even when Virtual Mouse is minimized or in the system tray.",
            "• Starts camera and hand tracking when stopped; safely stops and releases mouse buttons when running.",
            "• Holding the keys down triggers only once per press to prevent accidental rapid toggling.",
            f"• Default shortcut: {format_hotkey_display(DEFAULT_HOTKEY)}.",
        ):
            lbl = QLabel(line)
            lbl.setObjectName("AppSubtitle")
            lbl.setWordWrap(True)
            i_lay.addWidget(lbl)

        root.addWidget(info_card)
        root.addStretch()

        self.change_btn.clicked.connect(self._on_change_clicked)
        self.save_btn.clicked.connect(self._on_save_clicked)
        self.cancel_btn.clicked.connect(self._on_cancel_clicked)
        self.reset_btn.clicked.connect(self._on_reset_clicked)
        self.recorder.combination_captured.connect(self._on_combo_captured)
        self.recorder.validation_error.connect(self._on_validation_error)

    def apply_theme(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens

    def set_hotkey(self, combo: str) -> None:
        self._current_hotkey = combo
        self.current_hotkey_lbl.setText(format_hotkey_display(combo))

    def show_listener_error(self, message: str) -> None:
        self.validation_lbl.setText(message)
        self.validation_lbl.setStyleSheet(f"color: {self._tokens.danger}; font-size: 12px; font-weight: 500;")
        self.validation_lbl.setVisible(True)

    def _on_change_clicked(self) -> None:
        self._pending_hotkey = None
        self.validation_lbl.setVisible(False)
        self.save_btn.setEnabled(False)
        self.recorder.setVisible(True)
        self.edit_actions_container.setVisible(True)
        self.change_btn.setEnabled(False)
        self.recorder.start_recording()

    def _on_combo_captured(self, combo: str) -> None:
        try:
            parse_hotkey(combo)
        except ValueError as exc:
            self._on_validation_error(str(exc))
            return
        self._pending_hotkey = combo
        self.validation_lbl.setText(f"Ready to save: {format_hotkey_display(combo)}")
        self.validation_lbl.setStyleSheet(f"color: {self._tokens.success}; font-size: 12px; font-weight: 500;")
        self.validation_lbl.setVisible(True)
        self.save_btn.setEnabled(True)

    def _on_validation_error(self, message: str) -> None:
        self._pending_hotkey = None
        self.save_btn.setEnabled(False)
        self.validation_lbl.setText(message)
        self.validation_lbl.setStyleSheet(f"color: {self._tokens.danger}; font-size: 12px; font-weight: 500;")
        self.validation_lbl.setVisible(True)

    def _on_save_clicked(self) -> None:
        if not self._pending_hotkey:
            return
        self.set_hotkey(self._pending_hotkey)
        self._close_recorder()
        self.hotkey_changed.emit(self._current_hotkey)

    def _on_cancel_clicked(self) -> None:
        self._close_recorder()
        self.validation_lbl.setVisible(False)

    def _on_reset_clicked(self) -> None:
        self._close_recorder()
        self.validation_lbl.setVisible(False)
        self.set_hotkey(DEFAULT_HOTKEY)
        self.hotkey_changed.emit(DEFAULT_HOTKEY)

    def _close_recorder(self) -> None:
        self.recorder.stop_recording()
        self.recorder.setVisible(False)
        self.edit_actions_container.setVisible(False)
        self.change_btn.setEnabled(True)
        self._pending_hotkey = None

