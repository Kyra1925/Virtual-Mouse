"""Centralized Fluent / Linear-inspired design system, themes, and app icon."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF

from virtual_mouse.paths import get_resource_path

FONT_FAMILY = '"Segoe UI Variable", "Segoe UI", "Inter", system-ui, sans-serif'


@dataclass(frozen=True)
class ThemeTokens:
    """Color and surface tokens for a complete UI theme."""

    name: str
    is_dark: bool
    bg_canvas: str
    bg_sidebar: str
    bg_card: str
    bg_card_hover: str
    bg_input: str
    bg_subtle: str
    bg_video: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    success: str
    success_soft: str
    warning: str
    warning_soft: str
    danger: str
    danger_soft: str


DARK_THEME = ThemeTokens(
    name="dark",
    is_dark=True,
    bg_canvas="#0D0F14",
    bg_sidebar="#090B0F",
    bg_card="#141720",
    bg_card_hover="#191D28",
    bg_input="#0F1219",
    bg_subtle="#1C202C",
    bg_video="#07090D",
    border="#222634",
    border_strong="#2E3446",
    text_primary="#F3F4F6",
    text_secondary="#9CA3AF",
    text_muted="#6B7280",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_soft="rgba(59, 130, 246, 0.14)",
    accent_text="#60A5FA",
    success="#22C55E",
    success_soft="rgba(34, 197, 94, 0.14)",
    warning="#F59E0B",
    warning_soft="rgba(245, 158, 11, 0.14)",
    danger="#EF4444",
    danger_soft="rgba(239, 68, 68, 0.14)",
)

LIGHT_THEME = ThemeTokens(
    name="light",
    is_dark=False,
    bg_canvas="#F6F7F9",
    bg_sidebar="#EEF0F4",
    bg_card="#FFFFFF",
    bg_card_hover="#F9FAFB",
    bg_input="#F9FAFB",
    bg_subtle="#E5E7EB",
    bg_video="#111827",
    border="#E5E7EB",
    border_strong="#D1D5DB",
    text_primary="#111827",
    text_secondary="#4B5563",
    text_muted="#6B7280",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_soft="rgba(37, 99, 235, 0.10)",
    accent_text="#2563EB",
    success="#16A34A",
    success_soft="rgba(22, 163, 74, 0.12)",
    warning="#D97706",
    warning_soft="rgba(217, 119, 6, 0.12)",
    danger="#DC2626",
    danger_soft="rgba(220, 38, 38, 0.12)",
)

THEMES: dict[str, ThemeTokens] = {
    "dark": DARK_THEME,
    "light": LIGHT_THEME,
}


def get_theme_tokens(theme_name: str) -> ThemeTokens:
    """Return ThemeTokens for 'dark' or 'light', defaulting to dark."""
    return THEMES.get(theme_name.lower(), DARK_THEME)


def load_saved_theme() -> str:
    """Load persisted UI theme preference from QSettings."""
    settings = QSettings("VirtualMouse", "VirtualMouse")
    val = str(settings.value("ui/theme", "dark")).lower()
    return val if val in THEMES else "dark"


def save_theme(theme_name: str) -> None:
    """Persist UI theme preference to QSettings."""
    settings = QSettings("VirtualMouse", "VirtualMouse")
    settings.setValue("ui/theme", theme_name.lower() if theme_name.lower() in THEMES else "dark")


def load_ui_pref(key: str, default: object) -> object:
    """Load a persisted UI preference from QSettings."""
    settings = QSettings("VirtualMouse", "VirtualMouse")
    return settings.value(f"ui/{key}", default)


def save_ui_pref(key: str, value: object) -> None:
    """Persist a UI preference to QSettings."""
    settings = QSettings("VirtualMouse", "VirtualMouse")
    settings.setValue(f"ui/{key}", value)


def build_stylesheet(theme_name: str = "dark") -> str:
    """Generate the complete QSS stylesheet from theme tokens."""
    t = get_theme_tokens(theme_name)
    return f"""
QMainWindow, QWidget {{
    background-color: {t.bg_canvas};
    color: {t.text_primary};
    font-family: {FONT_FAMILY};
    font-size: 13px;
}}

QFrame#Sidebar {{
    background-color: {t.bg_sidebar};
    border-right: 1px solid {t.border};
}}

QFrame#Card, QFrame#HoverCard {{
    background-color: {t.bg_card};
    border: 1px solid {t.border};
    border-radius: 10px;
}}

QFrame#HoverCard:hover {{
    background-color: {t.bg_card_hover};
    border: 1px solid {t.border_strong};
}}

QFrame#SubtleCard {{
    background-color: {t.bg_subtle};
    border: 1px solid {t.border};
    border-radius: 8px;
}}

QFrame#VideoFrame {{
    background-color: {t.bg_video};
    border: 1px solid {t.border};
    border-radius: 12px;
}}

QFrame#Divider {{
    background-color: {t.border};
    max-height: 1px;
    min-height: 1px;
}}

QLabel {{
    background-color: transparent;
}}

QLabel#AppTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {t.text_primary};
    letter-spacing: -0.2px;
}}

QLabel#AppSubtitle {{
    font-size: 12px;
    color: {t.text_secondary};
}}

QLabel#VersionMeta {{
    font-size: 11px;
    color: {t.text_muted};
}}

QLabel#PageTitle {{
    font-size: 20px;
    font-weight: 700;
    color: {t.text_primary};
    letter-spacing: -0.3px;
}}

QLabel#PageSubtitle {{
    font-size: 13px;
    color: {t.text_secondary};
}}

QLabel#CardTitle {{
    font-size: 11px;
    font-weight: 600;
    color: {t.text_muted};
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

QLabel#CardValue {{
    font-size: 16px;
    font-weight: 600;
    color: {t.text_primary};
}}

QLabel#CardMeta {{
    font-size: 11px;
    color: {t.text_secondary};
}}

QLabel#SectionHeader {{
    font-size: 13px;
    font-weight: 600;
    color: {t.text_primary};
    letter-spacing: -0.1px;
}}

QLabel#BadgeInfo {{
    background-color: {t.accent_soft};
    color: {t.accent_text};
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}}

QLabel#BadgeNeutral {{
    background-color: {t.bg_subtle};
    color: {t.text_secondary};
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 500;
}}

QPushButton {{
    background-color: {t.bg_card};
    color: {t.text_primary};
    border: 1px solid {t.border_strong};
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 600;
    font-size: 12.5px;
}}

QPushButton:hover {{
    background-color: {t.bg_subtle};
    border-color: {t.border_strong};
}}

QPushButton:pressed {{
    background-color: {t.bg_input};
}}

QPushButton:disabled {{
    background-color: {t.bg_card};
    color: {t.text_muted};
    border-color: {t.border};
}}

QPushButton#NavButton {{
    text-align: left;
    padding: 9px 12px 9px 14px;
    border: none;
    border-radius: 8px;
    background-color: transparent;
    color: {t.text_secondary};
    font-weight: 500;
    font-size: 13px;
}}

QPushButton#NavButton:hover {{
    background-color: {t.bg_subtle};
    color: {t.text_primary};
}}

QPushButton#NavButton[active="true"] {{
    background-color: {t.accent_soft};
    color: {t.accent_text};
    font-weight: 600;
}}

QPushButton#GhostButton {{
    background-color: transparent;
    border: 1px solid transparent;
    color: {t.text_secondary};
    padding: 6px 10px;
}}

QPushButton#GhostButton:hover {{
    background-color: {t.bg_subtle};
    color: {t.text_primary};
}}

QPushButton#PrimaryButton {{
    background-color: {t.accent};
    border: 1px solid {t.accent};
    color: #FFFFFF;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {t.accent_hover};
    border-color: {t.accent_hover};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {t.bg_subtle};
    border-color: {t.border};
    color: {t.text_muted};
}}

QPushButton#StartButton {{
    background-color: {t.accent};
    border: 1px solid {t.accent};
    color: #FFFFFF;
}}

QPushButton#StartButton:hover {{
    background-color: {t.accent_hover};
    border-color: {t.accent_hover};
}}

QPushButton#StartButton:disabled {{
    background-color: {t.bg_subtle};
    border-color: {t.border};
    color: {t.text_muted};
}}

QPushButton#PauseButton {{
    background-color: {t.bg_card};
    border: 1px solid {t.warning};
    color: {t.warning};
}}

QPushButton#PauseButton:hover {{
    background-color: {t.warning_soft};
}}

QPushButton#PauseButton:disabled {{
    background-color: {t.bg_card};
    border-color: {t.border};
    color: {t.text_muted};
}}

QPushButton#StopButton {{
    background-color: {t.bg_card};
    border: 1px solid {t.danger};
    color: {t.danger};
}}

QPushButton#StopButton:hover {{
    background-color: {t.danger_soft};
}}

QPushButton#StopButton:disabled {{
    background-color: {t.bg_card};
    border-color: {t.border};
    color: {t.text_muted};
}}

QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
    background-color: {t.bg_input};
    color: {t.text_primary};
    border: 1px solid {t.border_strong};
    border-radius: 6px;
    padding: 5px 9px;
    min-height: 22px;
    selection-background-color: {t.accent};
    selection-color: #FFFFFF;
}}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{
    border-color: {t.text_muted};
}}

QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{
    border-color: {t.accent};
}}

QComboBox:disabled, QLineEdit:disabled {{
    color: {t.text_muted};
    background-color: {t.bg_subtle};
    border-color: {t.border};
}}

QComboBox::drop-down {{
    border: none;
    width: 22px;
}}

QComboBox QAbstractItemView {{
    background-color: {t.bg_card};
    color: {t.text_primary};
    border: 1px solid {t.border_strong};
    border-radius: 6px;
    selection-background-color: {t.accent_soft};
    selection-color: {t.accent_text};
    outline: none;
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: {t.border_strong};
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: {t.accent};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {t.text_primary};
    border: 2px solid {t.accent};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
}}

QSlider::handle:horizontal:hover {{
    background: {t.accent};
}}

QCheckBox {{
    spacing: 8px;
    color: {t.text_primary};
    background-color: transparent;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {t.border_strong};
    background-color: {t.bg_input};
}}

QCheckBox::indicator:checked {{
    background-color: {t.accent};
    border-color: {t.accent};
}}

QTableWidget {{
    background-color: {t.bg_card};
    alternate-background-color: {t.bg_card_hover};
    color: {t.text_primary};
    gridline-color: {t.border};
    border: 1px solid {t.border};
    border-radius: 10px;
    outline: none;
}}

QTableWidget::item {{
    padding: 6px 10px;
    border-bottom: 1px solid {t.border};
}}

QHeaderView::section {{
    background-color: {t.bg_subtle};
    color: {t.text_secondary};
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid {t.border};
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QScrollArea > QWidget > QWidget {{
    background-color: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {t.border_strong};
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t.text_muted};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QStatusBar {{
    background-color: {t.bg_sidebar};
    color: {t.text_secondary};
    border-top: 1px solid {t.border};
    font-size: 11.5px;
}}

QMenu {{
    background-color: {t.bg_card};
    color: {t.text_primary};
    border: 1px solid {t.border_strong};
    border-radius: 8px;
    padding: 4px;
}}

QMenu::item {{
    padding: 6px 18px;
    border-radius: 5px;
}}

QMenu::item:selected {{
    background-color: {t.accent_soft};
    color: {t.accent_text};
}}
"""


DARK_STYLESHEET = build_stylesheet("dark")


def create_app_icon(size: int = 64) -> QIcon:
    """Load the bundled application icon if available, else render a clean vector icon."""
    ico_path = get_resource_path("assets/virtual_mouse.ico")
    if size == 64 and ico_path.is_file():
        loaded = QIcon(str(ico_path))
        if not loaded.isNull():
            return loaded

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#2563EB"))
    grad.setColorAt(1.0, QColor("#1D4ED8"))

    margin = size * 0.06
    painter.setBrush(grad)
    painter.setPen(QPen(QColor("#3B82F6"), max(1.0, size * 0.025)))
    painter.drawRoundedRect(
        margin,
        margin,
        size - 2 * margin,
        size - 2 * margin,
        size * 0.24,
        size * 0.24,
    )

    cursor_poly = QPolygonF(
        [
            QPointF(size * 0.31, size * 0.23),
            QPointF(size * 0.31, size * 0.73),
            QPointF(size * 0.45, size * 0.59),
            QPointF(size * 0.56, size * 0.77),
            QPointF(size * 0.65, size * 0.72),
            QPointF(size * 0.54, size * 0.54),
            QPointF(size * 0.72, size * 0.53),
        ]
    )
    painter.setBrush(QColor("#FFFFFF"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPolygon(cursor_poly)
    painter.end()

    return QIcon(pixmap)
