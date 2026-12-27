# -*- coding: utf-8 -*-
"""自绘基础控件：无边框圆角面板、卡片、按钮、开关、分段选择、加载指示、确认框。"""
import time

from PyQt5.QtCore import (QAbstractAnimation, QEasingCurve, QPoint, QPropertyAnimation,
                          QRectF, QSize, Qt, QTimer, pyqtProperty, pyqtSignal)
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (QAbstractButton, QApplication, QDialog, QHBoxLayout, QLabel,
                             QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from ..resources import pattern_tile
from .anim import Spring, clamp
from .shapes import paint_card, rounded_path
from .theme import SHADOW_MARGIN, mix, theme


def label(text="", px=13, color=None, bold=False, wrap=False, selectable=False, parent=None):
    lb = QLabel(text, parent)
    lb.setFont(theme.font_bold(px) if bold else theme.font(px))
    lb.setStyleSheet("color: %s; background: transparent;" % (color or theme.text).name())
    if wrap:
        lb.setWordWrap(True)
    if selectable:
        lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lb.setCursor(Qt.IBeamCursor)
    lb.setAttribute(Qt.WA_TranslucentBackground, True)
    return lb


class FramelessPanel(QWidget):
    """带柔和阴影与连续曲率圆角的无边框面板。"""
    RADIUS = 18

    def __init__(self, parent=None, always_on_top=False, tool=True):
        super().__init__(parent)
        flags = Qt.FramelessWindowHint
        if tool:
            flags |= Qt.Tool
        if always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def card_rect(self):
        m = SHADOW_MARGIN
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        paint_card(p, self.card_rect(), self.RADIUS, theme.surface, border=theme.border,
                   shadow=True, shadow_spread=13, shadow_offset=4, shadow_alpha=17,
                   pattern=pattern_tile(theme.pattern))


class Card(QWidget):
    """面板内部的浅色圆角卡片。"""

    def __init__(self, parent=None, radius=14, fill=None, border=None):
        super().__init__(parent)
        self.radius = radius
        self.fill = fill
        self.border = border
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        paint_card(p, QRectF(self.rect()), self.radius,
                   self.fill or theme.surface_alt, border=self.border, border_width=1.0)


class IconButton(QAbstractButton):
    """窗口控制用的小图标按钮（关闭 / 最小化）。"""

    def __init__(self, glyph="close", parent=None, size=28):
        super().__init__(parent)
        self.glyph = glyph
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        hover = self.underMouse() or self.isDown()
        if hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.text.red(), theme.text.green(), theme.text.blue(), 18 if self.isDown() else 10))
            p.drawPath(rounded_path(QRectF(self.rect()), 9))
        c = self.rect().center()
        pen = QPen(theme.text_secondary if hover else theme.text_tertiary, 1.6, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        if self.glyph == "close":
            d = 4.6
            p.drawLine(c.x() - d, c.y() - d, c.x() + d, c.y() + d)
            p.drawLine(c.x() + d, c.y() - d, c.x() - d, c.y() + d)
        elif self.glyph == "min":
            p.drawLine(c.x() - 5, c.y(), c.x() + 5, c.y())


class SoftButton(QPushButton):
    """圆角按钮：primary / secondary / ghost / danger / tint。"""

    def __init__(self, text="", kind="primary", parent=None, small=False, radius=10):
        super().__init__(text, parent)
        self.kind = kind
        self.radius = radius
        self.small = small
        self._pad_h = 12 if small else 16
        self._hover_t = 0.0
        self._hanim = QPropertyAnimation(self, b"hover_t", self)
        self._hanim.setDuration(150)
        self._hanim.setEasingCurve(QEasingCurve.OutCubic)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(28 if small else 34)
        self.setFont(theme.font(12 if small else 13, QFont.Medium))

    def _get_hover_t(self):
        return self._hover_t

    def _set_hover_t(self, v):
        self._hover_t = float(v)
        self.update()

    hover_t = pyqtProperty(float, _get_hover_t, _set_hover_t)

    def set_kind(self, kind):
        self.kind = kind
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        w = fm.horizontalAdvance(self.text()) + self._pad_h * 2
        return QSize(max(w, 48 if not self.small else 40), self.height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def _animate_hover(self, target):
        self._hanim.stop()
        self._hanim.setStartValue(self._hover_t)
        self._hanim.setEndValue(float(target))
        self._hanim.start()

    def enterEvent(self, e):
        self._animate_hover(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._animate_hover(0.0)
        super().leaveEvent(e)

    def _colors(self):
        k = self.kind
        enabled = self.isEnabled()
        t = self._hover_t if enabled else 0.0
        down = self.isDown() and enabled
        if not enabled:
            return theme.surface_alt, None, theme.text_tertiary
        if k == "primary":
            fill = theme.accent_dark(0.18) if down else mix(theme.accent, theme.accent_dark(0.08), t)
            return fill, None, QColor("#FFFFFF")
        if k == "secondary":
            fill = theme.surface_hover if down else mix(theme.surface, theme.surface_alt, t)
            return fill, mix(theme.border, theme.border_strong, t), theme.text
        if k == "danger":
            a = 0.22 if down else (0.10 + 0.06 * t)
            c = QColor(theme.danger)
            c.setAlphaF(a)
            return c, None, theme.danger
        if k == "tint":
            a = 0.24 if down else (0.12 + 0.06 * t)
            c = QColor(theme.accent)
            c.setAlphaF(a)
            return c, None, theme.accent_dark(0.22)
        # ghost
        a = 0.10 if down else 0.07 * t
        c = QColor(theme.text)
        c.setAlphaF(a)
        return c, None, mix(theme.text_secondary, theme.text, t)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        fill, border, text_color = self._colors()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        paint_card(p, r, self.radius, fill, border=border, border_width=1.0)
        p.setPen(text_color)
        p.setFont(self.font())
        p.drawText(self.rect(), Qt.AlignCenter, self.text())


class ToggleSwitch(QAbstractButton):
    """带阻尼弹簧动效的开关：轻微回弹与拉伸，运动更自然。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self._spring = Spring(0.0, stiffness=230.0, damping=27.0)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._last = 0.0
        self.toggled.connect(self._animate)

    def _tick(self):
        now = time.monotonic()
        dt = clamp(now - self._last, 0.0, 0.05)
        self._last = now
        self._spring.step(dt)
        if self._spring.settled(0.001, 0.01):
            self._spring.snap(self._spring.target)
            self._timer.stop()
        self.update()

    def set_checked_silent(self, value):
        self.blockSignals(True)
        self.setChecked(bool(value))
        self.blockSignals(False)
        self._timer.stop()
        self._spring.snap(1.0 if value else 0.0)
        self.update()

    def _animate(self, checked):
        self._spring.set_target(1.0 if checked else 0.0)
        if not self._timer.isActive():
            self._last = time.monotonic()
            self._timer.start()
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        track = QRectF(0, 1, self.width(), self.height() - 2)
        off = QColor("#CFD5DE")
        on = QColor(theme.accent)
        val = clamp(self._spring.value, 0.0, 1.0)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(off, on, val))
        p.drawPath(rounded_path(track, track.height() / 2.0))
        d = self.height() - 6
        stretch = clamp(abs(self._spring.velocity) * 0.5, 0.0, 3.0)
        base_x = 3 + val * (self.width() - d - 6)
        if self._spring.velocity >= 0:
            x = min(base_x, self.width() - 3 - (d + stretch))
        else:
            x = max(base_x - stretch, 3.0)
        knob = QRectF(x, 3 + stretch * 0.16, d + stretch, d - stretch * 0.32)
        p.setBrush(QColor(20, 28, 45, 36))
        p.drawEllipse(knob.adjusted(0, 1.2, 0, 1.2))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(knob)


class SegmentedControl(QWidget):
    """分段选择器，选项等宽。"""
    changed = pyqtSignal(str)

    def __init__(self, options, current=None, parent=None):
        super().__init__(parent)
        self._options = list(options)
        self._current = current if current in [k for k, _ in self._options] else self._options[0][0]
        self._hover = -1
        self._pos = float(self._index_of(self._current))
        self._spring = Spring(self._pos, stiffness=200.0, damping=26.0)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._last = 0.0
        self.setFixedHeight(34)
        self.setMinimumWidth(96 * len(self._options))
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(theme.font(12))

    def _index_of(self, key):
        for i, (k, _) in enumerate(self._options):
            if k == key:
                return i
        return 0

    def _get_pos(self):
        return self._pos

    def _set_pos(self, v):
        self._pos = float(v)
        self.update()

    pos = pyqtProperty(float, _get_pos, _set_pos)

    def _tick(self):
        now = time.monotonic()
        dt = clamp(now - self._last, 0.0, 0.05)
        self._last = now
        self._spring.step(dt)
        self._pos = self._spring.value
        if self._spring.settled(0.001, 0.01):
            self._spring.snap(self._spring.target)
            self._pos = self._spring.target
            self._timer.stop()
        self.update()

    def _animate_to(self, i):
        self._spring.set_target(float(i))
        if not self._timer.isActive():
            self._last = time.monotonic()
            self._timer.start()

    def current(self):
        return self._current

    def set_current(self, key):
        if key in [k for k, _ in self._options] and key != self._current:
            self._current = key
            if self.isVisible():
                self._animate_to(self._index_of(key))
            else:
                self._timer.stop()
                self._spring.snap(float(self._index_of(key)))
                self._pos = self._spring.value
            self.update()

    def set_label(self, key, text):
        for i, (k, _) in enumerate(self._options):
            if k == key:
                self._options[i] = (k, text)
                self.update()
                break

    def _seg_rect(self, i):
        n = len(self._options)
        w = self.width() / float(n)
        return QRectF(i * w, 0, w, self.height())

    def _index_at(self, x):
        n = len(self._options)
        i = int(x / max(1.0, self.width() / float(n)))
        return max(0, min(n - 1, i))

    def mouseMoveEvent(self, e):
        i = self._index_at(e.x())
        if i != self._hover:
            self._hover = i
            self.update()

    def leaveEvent(self, _e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            key = self._options[self._index_at(e.x())][0]
            if key != self._current:
                self._current = key
                self._animate_to(self._index_of(key))
                self.changed.emit(key)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        paint_card(p, QRectF(self.rect()), 11, theme.surface_alt)
        n = len(self._options)
        w = self.width() / float(n)
        for i, (key, text) in enumerate(self._options):
            seg = self._seg_rect(i).adjusted(3, 3, -3, -3)
            if i == self._hover and key != self._current:
                paint_card(p, seg, 9, theme.surface_hover)
        # 滑动的选中滑块
        pill = QRectF(self._pos * w + 3, 3, w - 6, self.height() - 6)
        paint_card(p, pill, 9, theme.surface, border=theme.border, border_width=1.0,
                   shadow=True, shadow_spread=3, shadow_offset=1, shadow_alpha=14)
        for i, (key, text) in enumerate(self._options):
            seg = self._seg_rect(i).adjusted(3, 3, -3, -3)
            active = key == self._current
            p.setFont(theme.font_bold(12) if active else self.font())
            p.setPen(theme.accent_dark(0.22) if active else theme.text_secondary)
            p.drawText(seg, Qt.AlignCenter, text)


class Spinner(QWidget):
    """轻量加载指示：旋转弧线，仅在可见时走定时器。"""

    def __init__(self, parent=None, size=22, color=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._angle = 0
        self._color = QColor(color) if color else None
        self._active = False
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def start(self):
        self._active = True
        self.show()
        if not self._timer.isActive():
            self._timer.start()

    def stop(self):
        self._active = False
        self._timer.stop()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        if self._active and not self._timer.isActive():
            self._timer.start()
        super().showEvent(e)

    def _tick(self):
        self._angle = (self._angle + 7) % 360
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        c = self._color or theme.accent
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        pen = QPen(QColor(c.red(), c.green(), c.blue(), 40), 2.4, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 0, 360 * 16)
        pen.setColor(c)
        p.setPen(pen)
        p.drawArc(r, int(-self._angle * 16), int(110 * 16))


class TitleBar(QWidget):
    """面板标题栏：可拖动窗口，右侧关闭按钮。"""

    def __init__(self, title, panel, subtitle=None, on_close=None, parent=None):
        super().__init__(parent)
        self._panel = panel
        self._drag = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.title_label = label(title, 15, theme.text, bold=True)
        lay.addWidget(self.title_label)
        if subtitle:
            sub = label(subtitle, 12, theme.text_tertiary)
            sub.setContentsMargins(2, 3, 0, 0)
            lay.addWidget(sub)
        lay.addStretch(1)
        self.close_btn = IconButton("close")
        self.close_btn.clicked.connect(on_close or panel.close)
        lay.addWidget(self.close_btn)
        self.setFixedHeight(32)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPos() - self._panel.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag is not None and (e.buttons() & Qt.LeftButton):
            self._panel.move(e.globalPos() - self._drag)
            e.accept()

    def mouseReleaseEvent(self, _e):
        self._drag = None


class ConfirmDialog(QDialog):
    """与整体风格一致的确认框。"""

    RADIUS = 16

    def __init__(self, parent, title, message, ok_text="确定", cancel_text="取消", danger=True):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowModality(Qt.ApplicationModal)
        outer = QVBoxLayout(self)
        m = SHADOW_MARGIN + 22
        outer.setContentsMargins(m, SHADOW_MARGIN + 20, m, SHADOW_MARGIN + 20)
        outer.setSpacing(10)
        outer.addWidget(label(title, 15, theme.text, bold=True))
        msg = label(message, 13, theme.text_secondary, wrap=True)
        msg.setMinimumHeight(20)
        outer.addWidget(msg)
        outer.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = SoftButton(cancel_text, "secondary", small=True)
        ok = SoftButton(ok_text, "danger" if danger else "primary", small=True)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        outer.addLayout(row)
        self.setFixedWidth(320 + 2 * m)
        self.adjustSize()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        paint_card(p, self.card_rect(), self.RADIUS, theme.surface, border=theme.border,
                   shadow=True, shadow_spread=13, shadow_offset=4, shadow_alpha=17,
                   pattern=pattern_tile(theme.pattern))

    def card_rect(self):
        m = SHADOW_MARGIN
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    @staticmethod
    def ask(parent, title, message, ok_text="确定", cancel_text="取消", danger=True):
        dlg = ConfirmDialog(parent, title, message, ok_text, cancel_text, danger)
        if parent is not None and parent.isVisible():
            c = parent.frameGeometry().center()
            dlg.move(c.x() - dlg.width() // 2, c.y() - dlg.height() // 2)
        else:
            scr = QApplication.primaryScreen().availableGeometry()
            dlg.move(scr.center().x() - dlg.width() // 2, scr.center().y() - dlg.height() // 2)
        return dlg.exec_() == QDialog.Accepted


def style_menu(menu):
    """让 QMenu 使用圆角半透明外观。"""
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground, True)
    menu.setFont(theme.font(13))
    return menu


def rounded_pixmap(pixmap, width, height, radius=9, bg=None):
    """等比缩放到圆角框内并居中显示（完整保留画面，不裁切）。"""
    dpr = float(pixmap.devicePixelRatio() or 1.0)
    raw_w, raw_h = int(width * dpr), int(height * dpr)
    scaled = pixmap.scaled(raw_w, raw_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    scaled.setDevicePixelRatio(1.0)
    sw, sh = scaled.width(), scaled.height()
    out = QPixmap(raw_w, raw_h)
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.setClipPath(rounded_path(QRectF(0, 0, width, height), radius))
    if bg is not None:
        p.fillRect(QRectF(0, 0, width, height), QColor(bg))
    lw, lh = sw / dpr, sh / dpr
    dx, dy = (width - lw) / 2.0, (height - lh) / 2.0
    p.drawPixmap(QRectF(dx, dy, lw, lh), scaled, QRectF(0, 0, sw, sh))
    p.end()
    return out
