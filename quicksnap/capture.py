# -*- coding: utf-8 -*-
"""框选截图：先冻结整个虚拟桌面，再在遮罩上框选，输出选区位图。"""
import ctypes
import math

from PyQt5.QtCore import (QEasingCurve, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer,
                          pyqtProperty, pyqtSignal)
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QApplication, QWidget

from .ui.shapes import rounded_path
from .ui.theme import theme


def force_foreground(widget):
    """把窗口提到最前并取得键盘焦点（全局快捷键触发时尤其需要）。"""
    try:
        hwnd = int(widget.winId())
        user32 = ctypes.windll.user32
        user32.ShowWindow(hwnd, 5)
        user32.SetForegroundWindow(hwnd)
    except Exception:  # noqa: BLE001
        pass


def grab_desktop():
    """抓取所有显示器的当前画面，返回 (虚拟桌面矩形, [(屏幕几何, 位图), ...])。"""
    app = QApplication.instance()
    shots = []
    virtual = QRect()
    for screen in app.screens():
        g = screen.geometry()
        pm = screen.grabWindow(0)
        shots.append((g, pm))
        virtual = virtual.united(g)
    return virtual, shots


class CaptureOverlay(QWidget):
    finished = pyqtSignal(object, QRect)  # (选区位图, 选区全局坐标)
    cancelled = pyqtSignal()

    def __init__(self, virtual, shots):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self._virtual = QRect(virtual)
        self._shots = shots
        self._start = None
        self._cur = None
        self._dragging = False
        self._hint_font = theme.font(13, QFont.Medium)
        self._pill_font = theme.font(11, QFont.Medium)
        self._hint_t = 1.0
        self._hint_anim = QPropertyAnimation(self, b"hint_t", self)
        self._hint_anim.setDuration(260)
        self._hint_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._pulse_t = 0.0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(40)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self.setGeometry(self._virtual)

    def _tick_pulse(self):
        self._pulse_t = (self._pulse_t + 0.12) % 6.2832
        self.update()

    def _get_hint_t(self):
        return self._hint_t

    def _set_hint_t(self, v):
        self._hint_t = float(v)
        self.update()

    hint_t = pyqtProperty(float, _get_hint_t, _set_hint_t)

    # ---------- 显示 ----------
    def show_overlay(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.OtherFocusReason)
        force_foreground(self)
        self._hint_t = 0.0
        self._hint_anim.stop()
        self._hint_anim.setStartValue(0.0)
        self._hint_anim.setEndValue(1.0)
        self._hint_anim.start()

    # ---------- 绘制 ----------
    def _selection(self):
        if self._start is None or self._cur is None:
            return None
        r = QRect(self._start, self._cur).normalized()
        if r.width() < 1 or r.height() < 1:
            return None
        return r

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        origin = self._virtual.topLeft()
        for g, pm in self._shots:
            p.drawPixmap(QRect(g.topLeft() - origin, g.size()), pm)
        p.fillRect(self.rect(), QColor(12, 16, 26, 118))
        sel = self._selection()
        if sel is None:
            self._draw_hint(p)
            return
        # 选区恢复亮度
        p.save()
        p.setClipRect(sel)
        for g, pm in self._shots:
            p.drawPixmap(QRect(g.topLeft() - origin, g.size()), pm)
        p.restore()
        # 十字辅助线
        if self._dragging and self._cur is not None:
            p.setPen(QPen(QColor(255, 255, 255, 72), 1))
            p.drawLine(sel.left(), self._cur.y(), sel.right(), self._cur.y())
            p.drawLine(self._cur.x(), sel.top(), self._cur.x(), sel.bottom())
        # 选区边框：外层呼吸光晕 + 主题色主描边 + 内侧白色细线
        pulse = 0.5 + 0.5 * math.sin(self._pulse_t)
        r = QRectF(sel).adjusted(0.5, 0.5, -0.5, -0.5)
        path = rounded_path(r, 6)
        p.setBrush(Qt.NoBrush)
        for width, alpha in ((9.0, int(16 + 14 * pulse)), (5.0, int(40 + 22 * pulse)), (2.2, 110)):
            c = QColor(theme.accent)
            c.setAlpha(alpha)
            p.setPen(QPen(c, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        p.setPen(QPen(theme.accent, 2.0))
        p.drawPath(path)
        inner = QColor(255, 255, 255, 150)
        p.setPen(QPen(inner, 1.0))
        p.drawPath(rounded_path(QRectF(sel).adjusted(2.5, 2.5, -2.5, -2.5), 4.5))
        # 四角 L 形取景角标
        arm = 16
        p.setPen(QPen(theme.accent, 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        L, T, R, B = sel.left() - 2, sel.top() - 2, sel.right() + 2, sel.bottom() + 2
        for (cx, cy, sx, sy) in ((L, T, 1, 1), (R, T, -1, 1), (L, B, 1, -1), (R, B, -1, -1)):
            p.drawLine(QPointF(cx, cy), QPointF(cx + sx * arm, cy))
            p.drawLine(QPointF(cx, cy), QPointF(cx, cy + sy * arm))
        self._draw_size_pill(p, sel)

    def _draw_pill(self, p, text, font, center_x=None, left=None, top=None):
        fm = QFontMetrics(font)
        w = fm.horizontalAdvance(text) + 20
        h = fm.height() + 10
        if left is not None:
            x = left
        else:
            x = int(center_x - w / 2.0)
        y = int(top)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(16, 21, 32, 218))
        p.drawPath(rounded_path(QRectF(x, y, w, h), 8))
        p.setPen(QColor(255, 255, 255, 245))
        p.setFont(font)
        p.drawText(QRectF(x, y, w, h), Qt.AlignCenter, text)
        return w, h

    def _draw_hint(self, p):
        text = "拖动鼠标框选区域，松手后图片自动钉在屏幕上  ·  Esc / 右键取消"
        w = QFontMetrics(self._hint_font).horizontalAdvance(text) + 36
        x = int(self.width() / 2.0 - w / 2.0)
        y = 34 if self.height() > 120 else 12
        p.save()
        p.setOpacity(max(0.0, min(1.0, self._hint_t)))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(16, 21, 32, 205))
        p.drawPath(rounded_path(QRectF(x, y, w, 38), 12))
        p.setPen(QColor(255, 255, 255, 240))
        p.setFont(self._hint_font)
        p.drawText(QRectF(x, y, w, 38), Qt.AlignCenter, text)
        p.restore()

    def _draw_size_pill(self, p, sel):
        text = "%d × %d" % (sel.width(), sel.height())
        fm = QFontMetrics(self._pill_font)
        w = fm.horizontalAdvance(text) + 20
        h = fm.height() + 10
        x = sel.left()
        y = sel.top() - h - 6
        if y < 6:
            y = sel.top() + 8
        if x + w > self.width() - 6:
            x = self.width() - w - 6
        self._draw_pill(p, text, self._pill_font, left=x, top=y)

    # ---------- 交互 ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.cancel()
        elif e.button() == Qt.LeftButton:
            self._start = e.pos()
            self._cur = e.pos()
            self._dragging = True
            self._pulse_t = 0.0
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()
            self.update()

    def mouseMoveEvent(self, e):
        if self._dragging:
            self._cur = e.pos()
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self._dragging:
            return
        self._dragging = False
        self._pulse_timer.stop()
        sel = QRect(self._start, e.pos()).normalized()
        if sel.width() >= 8 and sel.height() >= 8:
            self._finish(sel)
        else:
            self._start = None
            self._cur = None
            self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.cancel()

    def cancel(self):
        self._pulse_timer.stop()
        self.hide()
        self.close()
        self.cancelled.emit()

    # ---------- 裁剪 ----------
    def _finish(self, sel_local):
        pixmap = self._crop(sel_local)
        sel_global = sel_local.translated(self._virtual.topLeft())
        self.hide()
        self.close()
        QTimer.singleShot(0, lambda: self.finished.emit(pixmap, sel_global))

    def _crop(self, sel_local):
        sel_global = sel_local.translated(self._virtual.topLeft())
        dpr = 1.0
        parts = []
        for g, pm in self._shots:
            inter = sel_global.intersected(g)
            if inter.isEmpty():
                continue
            pd = float(pm.devicePixelRatio() or 1.0)
            if not parts:
                dpr = pd
            sx = int(round((inter.x() - g.x()) * pd))
            sy = int(round((inter.y() - g.y()) * pd))
            sw = max(1, int(round(inter.width() * pd)))
            sh = max(1, int(round(inter.height() * pd)))
            sub = pm.copy(sx, sy, sw, sh)
            sub.setDevicePixelRatio(1.0)
            parts.append((inter, sub))
        out = QPixmap(max(1, int(round(sel_global.width() * dpr))), max(1, int(round(sel_global.height() * dpr))))
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        for inter, sub in parts:
            target = QRectF((inter.x() - sel_global.x()) * dpr, (inter.y() - sel_global.y()) * dpr,
                            inter.width() * dpr, inter.height() * dpr)
            p.drawPixmap(target, sub, QRectF(sub.rect()))
        p.end()
        out.setDevicePixelRatio(dpr)
        return out
