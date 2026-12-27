# -*- coding: utf-8 -*-
"""程序化资源：托盘/应用图标、卡片底纹图案（全部由 QPainter 生成，无外部图片依赖）。"""
import math
import random

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QBrush, QColor, QIcon, QLinearGradient, QPainter,
                         QPainterPath, QPen, QPixmap)

from .ui.shapes import rounded_path
from .ui.theme import mix

_pattern_cache = {}


def _paint_logo(painter, size, accent):
    accent = QColor(accent)
    rect = QRectF(0, 0, size, size)
    pad = size * 0.06
    tile = rect.adjusted(pad, pad, -pad, -pad)
    path = rounded_path(tile, size * 0.27)
    grad = QLinearGradient(0, pad, 0, size - pad)
    grad.setColorAt(0.0, mix(accent, QColor("#FFFFFF"), 0.16))
    grad.setColorAt(1.0, mix(accent, QColor("#000000"), 0.10))
    painter.fillPath(path, QBrush(grad))

    # 白色取景框四角
    stroke = max(1.0, size * 0.072)
    pen = QPen(QColor(255, 255, 255, 245), stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    m = size * 0.30
    arm = size * 0.16
    for sx, sy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        cx = m if sx == 0 else size - m
        cy = m if sy == 0 else size - m
        dx = arm if sx == 0 else -arm
        dy = arm if sy == 0 else -arm
        p = QPainterPath()
        p.moveTo(cx + dx, cy)
        p.lineTo(cx, cy)
        p.lineTo(cx, cy + dy)
        painter.drawPath(p)

    # 中心小圆点
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(255, 255, 255, 235))
    r = size * 0.062
    painter.drawEllipse(QPointF(size / 2.0, size / 2.0), r, r)


def _pixmap_logo(size, accent):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    _paint_logo(p, size, accent)
    p.end()
    return pm


def tray_icon(accent):
    icon = QIcon()
    for s in (16, 20, 24, 32, 48, 64):
        icon.addPixmap(_pixmap_logo(s, accent))
    return icon


def app_icon(accent):
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_pixmap_logo(s, accent))
    return icon


def pattern_tile(kind):
    """卡片底纹平铺图，返回 None 表示纯色。"""
    if not kind or kind == "plain":
        return None
    if kind in _pattern_cache:
        return _pattern_cache[kind]
    size = 72
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    if kind == "dots":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(40, 52, 74, 26))
        step = 12
        for y in range(step // 2, size, step):
            for x in range(step // 2, size, step):
                p.drawEllipse(QPointF(x, y), 1.15, 1.15)
    elif kind == "grid":
        p.setPen(QPen(QColor(40, 52, 74, 20), 1))
        step = 18
        for v in range(0, size + 1, step):
            p.drawLine(v, 0, v, size)
            p.drawLine(0, v, size, v)
    elif kind == "paper":
        rnd = random.Random(11)
        p.setPen(Qt.NoPen)
        for _ in range(130):
            x, y = rnd.uniform(0, size), rnd.uniform(0, size)
            r = rnd.uniform(0.4, 1.05)
            p.setBrush(QColor(40, 52, 74, rnd.randint(6, 16)))
            p.drawEllipse(QPointF(x, y), r, r)
        for _ in range(22):
            x, y = rnd.uniform(0, size), rnd.uniform(0, size)
            ang = rnd.uniform(0, 3.14159)
            ln = rnd.uniform(3.0, 7.0)
            p.setPen(QPen(QColor(40, 52, 74, rnd.randint(7, 13)), 1, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, y), QPointF(x + ln * math.cos(ang), y + ln * math.sin(ang)))
    p.end()
    _pattern_cache[kind] = pm
    return pm
