"""Clean vector line icons rendered via QPainter for crisp HiDPI display."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF


def render_line_icon(
    name: str,
    color: str = "#9CA3AF",
    size: int = 18,
    stroke: float = 1.6,
) -> QIcon:
    """Render a minimal vector line icon into a QIcon."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    u = s / 24.0  # 24x24 design grid

    if name == "dashboard":
        p.drawRoundedRect(QRectF(3 * u, 3 * u, 8 * u, 8 * u), 2 * u, 2 * u)
        p.drawRoundedRect(QRectF(13 * u, 3 * u, 8 * u, 5 * u), 2 * u, 2 * u)
        p.drawRoundedRect(QRectF(13 * u, 10 * u, 8 * u, 11 * u), 2 * u, 2 * u)
        p.drawRoundedRect(QRectF(3 * u, 13 * u, 8 * u, 8 * u), 2 * u, 2 * u)

    elif name == "gestures":
        # Stylized hand silhouette (minimal)
        p.drawLine(QPointF(12 * u, 3 * u), QPointF(12 * u, 12 * u))
        p.drawLine(QPointF(8.5 * u, 5 * u), QPointF(8.5 * u, 12.5 * u))
        p.drawLine(QPointF(15.5 * u, 5 * u), QPointF(15.5 * u, 12.5 * u))
        p.drawLine(QPointF(18.5 * u, 8.5 * u), QPointF(18.5 * u, 14 * u))
        p.drawLine(QPointF(5 * u, 10.5 * u), QPointF(8 * u, 14 * u))
        p.drawArc(QRectF(6.5 * u, 11 * u, 12 * u, 10 * u), 180 * 16, 180 * 16)

    elif name == "controls":
        # Three horizontal sliders
        for y, kx in ((6 * u, 9 * u), (12 * u, 15 * u), (18 * u, 10 * u)):
            p.drawLine(QPointF(3 * u, y), QPointF(kx - 2.2 * u, y))
            p.drawLine(QPointF(kx + 2.2 * u, y), QPointF(21 * u, y))
            p.drawEllipse(QPointF(kx, y), 2.2 * u, 2.2 * u)

    elif name == "mappings":
        # Two linked nodes / command key feel
        p.drawRoundedRect(QRectF(3 * u, 5 * u, 7 * u, 6 * u), 1.5 * u, 1.5 * u)
        p.drawRoundedRect(QRectF(14 * u, 13 * u, 7 * u, 6 * u), 1.5 * u, 1.5 * u)
        p.drawLine(QPointF(10 * u, 8 * u), QPointF(14 * u, 8 * u))
        p.drawLine(QPointF(14 * u, 8 * u), QPointF(14 * u, 16 * u))

    elif name == "settings":
        # Minimal gear
        p.drawEllipse(QPointF(12 * u, 12 * u), 3.2 * u, 3.2 * u)
        p.drawEllipse(QPointF(12 * u, 12 * u), 7.5 * u, 7.5 * u)
        for angle_deg in range(0, 360, 45):
            import math
            rad = math.radians(angle_deg)
            p.drawLine(
                QPointF(12 * u + 7.5 * u * math.cos(rad), 12 * u + 7.5 * u * math.sin(rad)),
                QPointF(12 * u + 9.5 * u * math.cos(rad), 12 * u + 9.5 * u * math.sin(rad)),
            )

    elif name == "camera":
        p.drawRoundedRect(QRectF(3 * u, 6 * u, 13 * u, 12 * u), 2 * u, 2 * u)
        poly = QPolygonF(
            [
                QPointF(16 * u, 10 * u),
                QPointF(21 * u, 7.5 * u),
                QPointF(21 * u, 16.5 * u),
                QPointF(16 * u, 14 * u),
            ]
        )
        p.drawPolygon(poly)

    elif name == "play":
        poly = QPolygonF(
            [
                QPointF(7 * u, 5 * u),
                QPointF(19 * u, 12 * u),
                QPointF(7 * u, 19 * u),
            ]
        )
        p.drawPolygon(poly)

    elif name == "pause":
        p.drawLine(QPointF(9 * u, 5 * u), QPointF(9 * u, 19 * u))
        p.drawLine(QPointF(15 * u, 5 * u), QPointF(15 * u, 19 * u))

    elif name == "stop":
        p.drawRoundedRect(QRectF(6 * u, 6 * u, 12 * u, 12 * u), 2 * u, 2 * u)

    elif name == "sun":
        p.drawEllipse(QPointF(12 * u, 12 * u), 4 * u, 4 * u)
        import math
        for angle_deg in range(0, 360, 45):
            rad = math.radians(angle_deg)
            p.drawLine(
                QPointF(12 * u + 6.5 * u * math.cos(rad), 12 * u + 6.5 * u * math.sin(rad)),
                QPointF(12 * u + 9 * u * math.cos(rad), 12 * u + 9 * u * math.sin(rad)),
            )

    elif name == "moon":
        p.drawArc(QRectF(5 * u, 4 * u, 14 * u, 16 * u), 55 * 16, 235 * 16)
        p.drawArc(QRectF(9 * u, 5 * u, 11 * u, 12 * u), 90 * 16, 175 * 16)

    elif name == "chevron_down":
        p.drawLine(QPointF(6 * u, 9 * u), QPointF(12 * u, 15 * u))
        p.drawLine(QPointF(12 * u, 15 * u), QPointF(18 * u, 9 * u))

    elif name == "chevron_right":
        p.drawLine(QPointF(9 * u, 6 * u), QPointF(15 * u, 12 * u))
        p.drawLine(QPointF(15 * u, 12 * u), QPointF(9 * u, 18 * u))

    elif name == "tray":
        p.drawRoundedRect(QRectF(4 * u, 5 * u, 16 * u, 14 * u), 2 * u, 2 * u)
        p.drawLine(QPointF(4 * u, 14 * u), QPointF(20 * u, 14 * u))

    elif name == "hotkey":
        # Minimal keyboard / shortcut keycap icon
        p.drawRoundedRect(QRectF(2.5 * u, 5.5 * u, 19 * u, 13 * u), 2.5 * u, 2.5 * u)
        p.drawLine(QPointF(6.5 * u, 10 * u), QPointF(8.5 * u, 10 * u))
        p.drawLine(QPointF(11 * u, 10 * u), QPointF(13 * u, 10 * u))
        p.drawLine(QPointF(15.5 * u, 10 * u), QPointF(17.5 * u, 10 * u))
        p.drawLine(QPointF(7.5 * u, 14.5 * u), QPointF(16.5 * u, 14.5 * u))

    p.end()
    return QIcon(pixmap)
