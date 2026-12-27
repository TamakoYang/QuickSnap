# -*- coding: utf-8 -*-
"""连续曲率圆角（超椭圆近似）与卡片/阴影绘制。"""
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen

SMOOTH = 0.68  # 0.552 为标准圆弧，越大圆角越饱满、曲率过渡越连续


def rounded_path(rect, radius, smooth=SMOOTH):
    """用三次贝塞尔逼近连续曲率圆角矩形。"""
    rect = QRectF(rect)
    r = max(0.0, min(float(radius), rect.width() / 2.0, rect.height() / 2.0))
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    p = QPainterPath()
    if r <= 0.01:
        p.addRect(rect)
        return p
    k = 1.0 - smooth
    p.moveTo(x + r, y)
    p.lineTo(x + w - r, y)
    p.cubicTo(x + w - r * k, y, x + w, y + r * k, x + w, y + r)
    p.lineTo(x + w, y + h - r)
    p.cubicTo(x + w, y + h - r * k, x + w - r * k, y + h, x + w - r, y + h)
    p.lineTo(x + r, y + h)
    p.cubicTo(x + r * k, y + h, x, y + h - r * k, x, y + h - r)
    p.lineTo(x, y + r)
    p.cubicTo(x, y + r * k, x + r * k, y, x + r, y)
    p.closeSubpath()
    return p


def paint_shadow(painter, rect, radius, spread=12.0, offset=3.0, alpha=15, layers=7):
    """用多层半透明圆角路径模拟柔和投影（比 QGraphicsDropShadowEffect 更省）。"""
    painter.save()
    painter.setPen(Qt.NoPen)
    for i in range(layers, 0, -1):
        grow = spread * i / layers
        a = int(alpha * (1.0 - (i - 1) / float(layers)) ** 1.5)
        if a <= 0:
            continue
        r = QRectF(rect).adjusted(-grow, -grow + offset, grow, grow + offset)
        painter.setBrush(QColor(20, 28, 45, a))
        painter.drawPath(rounded_path(r, radius + grow))
    painter.restore()


def paint_card(painter, rect, radius, fill, border=None, border_width=1.0,
               shadow=False, shadow_spread=12.0, shadow_offset=3.0, shadow_alpha=15,
               pattern=None):
    """绘制圆角卡片：可选柔和阴影、图案底纹与描边。"""
    rect = QRectF(rect)
    if shadow:
        paint_shadow(painter, rect, radius, shadow_spread, shadow_offset, shadow_alpha)
    path = rounded_path(rect, radius)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.fillPath(path, QColor(fill))
    if pattern is not None:
        painter.save()
        painter.setClipPath(path)
        painter.drawTiledPixmap(rect, pattern)
        painter.restore()
    if border is not None and border_width > 0:
        inset = border_width / 2.0
        pen = QPen(QColor(border), border_width)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(rounded_path(rect.adjusted(inset, inset, -inset, -inset), max(0.0, radius - inset)))
    painter.restore()
