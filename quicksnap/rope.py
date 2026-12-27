# -*- coding: utf-8 -*-
"""顶部晾衣绳：有挂图时显示小夹子悬浮钮，鼠标靠近时绳子以弹簧物理滑落，
图卡用夹子夹在绳上，可复制/翻译/取下、拖拽排序、往下拖变回钉图，并跨重启持久化。"""
import json
import math
import os
import time

from PyQt5.QtCore import (QObject, QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal)
from PyQt5.QtGui import (QColor, QCursor, QLinearGradient, QPainter, QPainterPath, QPen,
                         QPixmap, QPolygonF)
from PyQt5.QtWidgets import QApplication, QWidget

from .config import data_dir
from .pin import paint_glyph
from .ui.anim import Spring, clamp
from .ui.shapes import paint_shadow, rounded_path
from .ui.theme import theme


class RopeButton(QWidget):
    """顶部中间的小夹子悬浮钮：只有存在挂图时才显示。"""
    entered = pyqtSignal()
    clicked = pyqtSignal()

    SIZE = 42

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self._count = 0
        self._hover = False
        self._press = 0.0

    def set_count(self, n):
        self._count = int(n)
        self.setToolTip("晾衣绳上有 %d 张图 · 鼠标移入展开" % self._count if self._count > 0 else "")
        self.update()

    def place(self, screen=None):
        scr = screen or QApplication.primaryScreen()
        if scr is None:
            return
        avail = scr.availableGeometry()
        self.move(avail.center().x() - self.SIZE // 2, avail.top() + 6)

    def enterEvent(self, e):
        self._hover = True
        self.update()
        self.entered.emit()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = 1.0
            self.update()

    def mouseReleaseEvent(self, e):
        self._press = 0.0
        self.update()
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.clicked.emit()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        shrink = 1.0 + 0.08 * self._press
        rect = QRectF(self.rect()).adjusted(5, 5, -5, -5)
        c = rect.center()
        rect = QRectF(c.x() - rect.width() * shrink / 2, c.y() - rect.height() * shrink / 2,
                      rect.width() * shrink, rect.height() * shrink)
        paint_shadow(p, rect, rect.width() / 2.0, spread=7, offset=2, alpha=34, layers=6)
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g.setColorAt(0.0, QColor("#FFFFFF"))
        g.setColorAt(1.0, QColor("#F1F4F9"))
        p.setPen(QPen(theme.accent if self._hover else theme.border, 1.3))
        p.setBrush(g)
        p.drawEllipse(rect)
        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.accent_soft(0.10))
            p.drawEllipse(rect.adjusted(1.5, 1.5, -1.5, -1.5))
        paint_glyph(p, "clip", rect.center().x(), rect.center().y() + 1,
                    theme.accent if self._hover else theme.accent_dark(0.12))
        if self._count > 1:
            badge = QRectF(rect.right() - 15, rect.top() - 3, 17, 17)
            p.setPen(QPen(QColor("#FFFFFF"), 1.4))
            p.setBrush(theme.accent)
            p.drawEllipse(badge)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(theme.font_bold(9))
            p.drawText(badge, Qt.AlignCenter, str(self._count))


class RopeWindow(QWidget):
    copy_requested = pyqtSignal(str)
    translate_requested = pyqtSignal(str)
    remove_requested = pyqtSignal(str)
    unhang_requested = pyqtSignal(str, object, object)   # (item_id, pixmap, global QPoint)
    order_changed = pyqtSignal()
    left = pyqtSignal()

    H = 252
    ROPE_Y = 44
    MAX_W = 176
    MAX_H = 132
    SPACING = 22

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self._cards = []
        self._reasons = set()
        self._spring = Spring(0.0, stiffness=170.0, damping=19.0)
        self._wave = Spring(0.0, stiffness=110.0, damping=9.5)  # 绳子整体波动（较高阻尼）
        self._last_t = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._hover = -1
        self._hover_btn = None
        self._drag = None
        self._card_rects = []
        self._btn_rects = []
        self._v = 0.0
        self._outside_since = None
        self._last_mouse = None
        self._last_mouse_t = 0.0
        self._btn_press = None
        self.button = None
        self._screen = None
        self.hide()

    # ---------- 卡片管理 ----------
    def count(self):
        return len(self._cards)

    def _card_by_id(self, item_id):
        for c in self._cards:
            if c["id"] == item_id:
                return c
        return None

    def _index_of(self, item_id):
        for i, c in enumerate(self._cards):
            if c["id"] == item_id:
                return i
        return -1

    def add_card(self, item_id, pixmap, animate=True):
        dpr = float(pixmap.devicePixelRatio() or 1.0)
        lw, lh = pixmap.width() / dpr, pixmap.height() / dpr
        s = min(1.0, self.MAX_W / max(lw, 1.0), self.MAX_H / max(lh, 1.0))
        card = self._card_by_id(item_id)
        if card is not None:
            card["pm"] = pixmap
            card["w"], card["h"] = lw * s, lh * s
        else:
            side = 1.0 if len(self._cards) % 2 == 0 else -1.0
            card = {
                "id": item_id, "pm": pixmap, "w": lw * s, "h": lh * s, "x": 0.0,
                "ang": Spring(0.0, stiffness=62.0, damping=10.5),      # 钟摆角（弧度），高阻尼快速收敛
                "lift": Spring(0.0, stiffness=280.0, damping=22.0),    # 悬停抬升
                "scale": Spring(1.0, stiffness=210.0, damping=15.0),   # 挂上时的缩放回弹
                "hover_t": Spring(0.0, stiffness=320.0, damping=26.0), # 按钮渐显
            }
            if animate:
                # snap 会同时重置目标值，这里必须把目标设回静止状态（角度 0、缩放 1）
                card["ang"].snap(side * 0.055)
                card["ang"].set_target(0.0)
                card["ang"].velocity = side * 0.25
                card["scale"].snap(0.85)
                card["scale"].set_target(1.0)
            self._cards.append(card)
        self._ensure_geometry()
        self._layout()
        self._update_hit()
        if self.isVisible():
            self._ensure_timer()
            self.update()

    def remove_card(self, item_id):
        c = self._card_by_id(item_id)
        if c is None:
            return None
        self._cards.remove(c)
        if self._drag is not None and self._drag["id"] == item_id:
            self._drag = None
            self._reasons.discard("drag")
        self._hover = -1
        self._hover_btn = None
        self._layout()
        self._update_hit()
        self.update()
        return c

    def take_card(self, item_id):
        c = self._card_by_id(item_id)
        if c is None:
            return None
        self.remove_card(item_id)
        return c

    def card_size(self, item_id):
        c = self._card_by_id(item_id)
        return (c["w"], c["h"]) if c is not None else (120.0, 80.0)

    # ---------- 开合控制 ----------
    def _sync_mouse_transparent(self):
        """仅作为钉图拖动预览出现时，绳子不拦截鼠标，让钉图能继续收到拖动与松手事件。"""
        transparent = ("preview" in self._reasons) and ("hover" not in self._reasons) and self._drag is None
        if self.testAttribute(Qt.WA_TransparentForMouseEvents) != transparent:
            self.setAttribute(Qt.WA_TransparentForMouseEvents, transparent)

    def set_screen(self, screen):
        """把晾衣绳切换到指定屏幕（多屏时跟随鼠标所在屏幕）。"""
        if screen is None:
            return
        if screen is not self._screen:
            self._screen = screen
            if self.button is not None:
                self.button.place(screen)
            if self.isVisible():
                avail = screen.availableGeometry()
                self.move(avail.left(), avail.top() - (self.H + 18))

    def screen_avail(self):
        scr = self._screen or QApplication.primaryScreen()
        return scr.availableGeometry() if scr is not None else None

    def open(self, reason):
        if reason in ("hover", "preview"):
            scr = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            self.set_screen(scr)
        self._reasons.add(reason)
        self._outside_since = None
        self._sync_mouse_transparent()
        self._ensure_geometry()
        if not self.isVisible():
            self._last_t = time.monotonic()
            self.show()
            self.raise_()
        self._ensure_timer()

    def close(self, reason):
        self._reasons.discard(reason)
        self._sync_mouse_transparent()
        if not self._reasons and self._drag is None:
            self._ensure_timer()

    def bump(self):
        self._outside_since = None
        self._ensure_timer()

    def _ensure_timer(self):
        if not self._timer.isActive():
            self._last_t = time.monotonic()
            self._timer.start()

    def _ensure_geometry(self):
        avail = self.screen_avail()
        if avail is None:
            return
        if self.width() != avail.width() or self.height() != self.H:
            self.setFixedSize(avail.width(), self.H)
            self._layout()
            self._update_hit()
        if not self.isVisible():
            self.move(avail.left(), avail.top() - (self.H + 18))
        else:
            self.move(avail.left(), self.y())

    # ---------- 自动收回判断 ----------
    def _content_rect(self):
        f = self.frameGeometry()
        max_h = 0.0
        for c in self._cards:
            max_h = max(max_h, c["h"])
        bottom = f.y() + self.ROPE_Y + 14 + (max_h if self._cards else 36) + 66
        return QRectF(f.x() + 10, f.y() + 10, max(1, f.width() - 20), bottom - f.y() - 10)

    def _cursor_inside(self):
        pos = QCursor.pos()
        if self.button is not None and self.button.isVisible() and self.button.frameGeometry().contains(pos):
            return True
        return self._content_rect().contains(QPointF(pos))

    def _card_springs_settled(self):
        for c in self._cards:
            for key in ("ang", "lift", "scale", "hover_t"):
                if not c[key].settled(0.0025, 0.02):
                    return False
        return True

    def _tick(self):
        now = time.monotonic()
        dt = now - self._last_t
        self._last_t = now
        dt = clamp(dt, 0.0, 0.05)
        self._wave.step(dt)
        for c in self._cards:
            c["ang"].step(dt)
            c["lift"].step(dt)
            c["scale"].step(dt)
            c["hover_t"].step(dt)
        # 没有拖动、没有钉图预览时，鼠标离开内容区一段时间自动收回
        if "preview" not in self._reasons and self._drag is None:
            if self._cursor_inside():
                self._outside_since = None
            elif "hover" in self._reasons:
                if self._outside_since is None:
                    self._outside_since = now
                elif now - self._outside_since > 0.32:
                    self._reasons.discard("hover")
        target = 1.0 if (self._reasons or self._drag is not None) else 0.0
        self._spring.set_target(target)
        self._v = self._spring.step(dt)
        avail = self.screen_avail()
        if avail is not None:
            y = avail.top() - int(round((1.0 - self._v) * (self.H + 18)))
            self.move(avail.left(), y)
        self.update()
        if self._spring.settled() and abs(target - self._v) < 0.01 and self._card_springs_settled():
            if target == 0.0:
                self._timer.stop()
                if self.isVisible():
                    self.hide()
                self._reasons.clear()
                self._outside_since = None
            else:
                # 绳子已展开且图卡静止：降低刷新频率，仅保持离开检测
                if self._timer.interval() != 40:
                    self._timer.setInterval(40)
                return
        elif self._timer.interval() != 16:
            self._timer.setInterval(16)

    # ---------- 布局与命中 ----------
    def _sag_mid(self):
        return 7.5 + clamp(self._wave.value, -2.5, 2.5) * 4.5

    def _sag(self, cx):
        w = max(1.0, self.width() - 60.0)
        t = clamp((cx - 30.0) / w, 0.0, 1.0)
        return self._sag_mid() * 0.75 * math.sin(math.pi * t)

    def _card_top(self, cx):
        return self.ROPE_Y + self._sag(cx) + 14.0

    def _layout(self):
        n = len(self._cards)
        if n == 0:
            self._card_rects = []
            return
        total = sum(c["w"] for c in self._cards) + self.SPACING * (n - 1)
        x = (self.width() - total) / 2.0
        for c in self._cards:
            c["x"] = x
            x += c["w"] + self.SPACING

    def _update_hit(self):
        self._card_rects = []
        self._btn_rects = []
        for i, c in enumerate(self._cards):
            cx = c["x"] + c["w"] / 2.0
            top = self._card_top(cx)
            self._card_rects.append(QRectF(c["x"], top, c["w"], c["h"]))
        if self._drag is not None:
            self._hover = self._index_of(self._drag["id"])
            return
        if 0 <= self._hover < len(self._cards):
            c = self._cards[self._hover]
            cx = c["x"] + c["w"] / 2.0
            top = self._card_top(cx) - 4.0
            by = top + c["h"] - 10.0
            bw, gap = 27.0, 7.0
            total = 3 * bw + 2 * gap
            bx = cx - total / 2.0
            for action in ("copy", "translate", "close"):
                self._btn_rects.append((QRectF(bx, by, bw, bw), action))
                bx += bw + gap

    def _hit_card(self, pos):
        for i in range(len(self._card_rects) - 1, -1, -1):
            r = self._card_rects[i]
            if QRectF(r.left(), self.ROPE_Y - 6, r.width(), r.bottom() - self.ROPE_Y + 6).contains(pos):
                return i
        return -1

    def _hit_btn(self, pos):
        if self._cards and 0 <= self._hover < len(self._cards):
            c = self._cards[self._hover]
            if c["hover_t"].value < 0.35:
                return None
        for rect, action in self._btn_rects:
            if rect.contains(pos):
                return action
        return None

    # ---------- 物理扰动 ----------
    def _impulse(self, i, vx, pos):
        """根据鼠标移动方向与掠过位置，给图卡一个钟摆冲量。"""
        if not (0 <= i < len(self._cards)):
            return
        c = self._cards[i]
        cx = c["x"] + c["w"] / 2.0
        rel = (pos.x() - cx) / max(1.0, c["w"] / 2.0)
        rel = clamp(rel, -1.0, 1.0)
        push = clamp(vx / 1400.0, -1.5, 1.5) * (1.5 - 0.55 * abs(rel))
        if abs(push) > 0.01:
            c["ang"].velocity += push * 0.5
            for j in (i - 1, i + 1):
                if 0 <= j < len(self._cards):
                    self._cards[j]["ang"].velocity += push * 0.18

    def _set_hover(self, i):
        if i == self._hover:
            return
        self._hover = i
        self._hover_btn = None
        for j, c in enumerate(self._cards):
            c["lift"].set_target(-4.0 if j == i else 0.0)
            c["hover_t"].set_target(1.0 if j == i else 0.0)
            c["ang"].set_target(0.0)
        self._update_hit()
        self._ensure_timer()
        self.update()

    # ---------- 鼠标交互 ----------
    def leaveEvent(self, e):
        if self._drag is None:
            self._set_hover(-1)
        self.left.emit()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = QPointF(e.pos())
        action = self._hit_btn(pos) if self._hover >= 0 else None
        if action:
            c = self._cards[self._hover]
            cx = c["x"] + c["w"] / 2.0
            c["ang"].velocity += (0.22 if pos.x() >= cx else -0.22)
            self._btn_press = {"action": action, "t": time.monotonic()}
            self._ensure_timer()
            if action == "copy":
                self.copy_requested.emit(c["id"])
            elif action == "translate":
                self.translate_requested.emit(c["id"])
            elif action == "close":
                gx = self.frameGeometry().x() + c["x"] + c["w"] / 2.0
                gy = self.frameGeometry().y() + self._card_top(c["x"] + c["w"] / 2.0) + c["h"] / 2.0
                self.unhang_requested.emit(c["id"], c["pm"], QPoint(int(gx), int(gy)))
            self.update()
            return
        i = self._hit_card(pos)
        if i >= 0:
            c = self._cards[i]
            cx = c["x"] + c["w"] / 2.0
            c["ang"].velocity += (0.12 if pos.x() >= cx else -0.12)
            self._drag = {
                "id": c["id"], "off_x": pos.x() - c["x"],
                "off_y": pos.y() - self._card_top(cx),
                "x": c["x"], "y": 0.0, "vx": 0.0, "tilt": 0.0,
                "press": QPoint(e.globalPos()), "last_gp": QPoint(e.globalPos()), "moved": False,
            }
            self._hover = i
            self._hover_btn = None
            self.open("drag")
            self._sync_mouse_transparent()
            self._update_hit()
            self.update()

    def mouseMoveEvent(self, e):
        pos = QPointF(e.pos())
        now = time.monotonic()
        gp = e.globalPos()
        if self._drag is not None and (e.buttons() & Qt.LeftButton):
            d = self._drag
            d["x"] = pos.x() - d["off_x"]
            d["y"] = max(0.0, pos.y() - d["off_y"] - self._card_top(d["x"] + 60.0))
            dx = gp.x() - d["last_gp"].x()
            d["last_gp"] = QPoint(gp)
            d["vx"] = dx / max(0.008, now - self._last_mouse_t) if self._last_mouse_t else 0.0
            d["tilt"] = clamp(dx * 0.008, -0.12, 0.12)
            if abs(gp.x() - d["press"].x()) > 3 or abs(gp.y() - d["press"].y()) > 3:
                d["moved"] = True
            cur = self._index_of(d["id"])
            if cur >= 0 and d["y"] < 90:
                others = [c for j, c in enumerate(self._cards) if j != cur]
                new_i = sum(1 for c in others if c["x"] + c["w"] / 2.0 < d["x"] + 60.0)
                if new_i != cur:
                    card = self._cards.pop(cur)
                    self._cards.insert(new_i, card)
                    self._layout()
                    self._hover = new_i
                    self._update_hit()
            self._last_mouse_t = now
            self._last_mouse = QPointF(pos)
            self.setCursor(Qt.ClosedHandCursor)
            self._ensure_timer()
            self.update()
            return
        # 悬停与掠过扰动
        vx = 0.0
        if self._last_mouse is not None and now - self._last_mouse_t < 0.12:
            vx = (pos.x() - self._last_mouse.x()) / max(0.008, now - self._last_mouse_t)
        self._last_mouse = QPointF(pos)
        self._last_mouse_t = now
        i = self._hit_card(pos)
        if i != self._hover:
            self._set_hover(i)
        elif i >= 0:
            c = self._cards[i]
            cx = c["x"] + c["w"] / 2.0
            rel = clamp((pos.x() - cx) / max(1.0, c["w"] / 2.0), -1.0, 1.0)
            c["ang"].set_target(rel * 0.022)
        if i >= 0 and abs(vx) > 60:
            self._impulse(i, vx, pos)
            self._ensure_timer()
        if 26 <= pos.x() <= self.width() - 26 and pos.y() <= self.ROPE_Y + 16 and abs(vx) > 120:
            self._wave.velocity += clamp(vx / 3000.0, -1.0, 1.0) * 1.3
            self._ensure_timer()
        btn = self._hit_btn(pos) if i == self._hover else None
        if btn != self._hover_btn:
            self._hover_btn = btn
            self._ensure_timer()
            self.update()
        if btn:
            self.setCursor(Qt.PointingHandCursor)
        elif i >= 0:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self._drag is None:
            return
        d = self._drag
        self._drag = None
        self._reasons.discard("drag")
        self._sync_mouse_transparent()
        if d["y"] >= 90:
            c = self._card_by_id(d["id"])
            if c is not None:
                self.unhang_requested.emit(d["id"], c["pm"], e.globalPos())
        else:
            c = self._card_by_id(d["id"])
            if c is not None:
                c["ang"].velocity += clamp(d["vx"] * 0.001, -0.45, 0.45) + d["tilt"] * 1.0
            if d["moved"]:
                self.order_changed.emit()
            self._hover = self._index_of(d["id"])
            self._update_hit()
            self._ensure_timer()
        self.update()

    # ---------- 绘制 ----------
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        self._draw_rope(p)
        now = time.monotonic()
        drag = self._drag
        for i, c in enumerate(self._cards):
            if drag is not None and drag["id"] == c["id"]:
                continue
            self._draw_card(p, c, i)
        if drag is not None:
            c = self._card_by_id(drag["id"])
            if c is not None:
                self._draw_card(p, c, self._hover, drag_x=drag["x"], drag_y=drag["y"],
                                tilt=drag["tilt"], dragging=True)
                if drag["y"] >= 90:
                    self._draw_detach_hint(p, drag["x"] + c["w"] / 2.0,
                                           self._card_top(drag["x"] + c["w"] / 2.0) + drag["y"] + c["h"] + 14)
        if drag is None and 0 <= self._hover < len(self._cards):
            self._draw_buttons(p, now)

    def _rope_polyline(self, sag_mid):
        W = self.width()
        y = self.ROPE_Y
        p0 = QPointF(26, y)
        p1 = QPointF(W * 0.30, y + sag_mid)
        p2 = QPointF(W * 0.70, y + sag_mid)
        p3 = QPointF(W - 26, y)
        pts = []
        for i in range(121):
            t = i / 120.0
            mt = 1.0 - t
            x = mt ** 3 * p0.x() + 3 * mt * mt * t * p1.x() + 3 * mt * t * t * p2.x() + t ** 3 * p3.x()
            yy = mt ** 3 * p0.y() + 3 * mt * mt * t * p1.y() + 3 * mt * t * t * p2.y() + t ** 3 * p3.y()
            pts.append(QPointF(x, yy))
        return pts

    def _draw_rope(self, p):
        pts = self._rope_polyline(self._sag_mid())
        poly = QPolygonF(pts)
        # 投影
        p.setPen(QPen(QColor(20, 28, 45, 30), 7.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(poly.translated(0, 3.2))
        # 麻绳底色
        p.setPen(QPen(QColor("#C4A374"), 5.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(poly)
        # 编织纹理：沿绳身绘制斜向股线
        n = len(pts)
        step = 2
        p.setPen(QPen(QColor(122, 92, 54, 120), 1.25, Qt.SolidLine, Qt.RoundCap))
        for i in range(1, n - 1, step):
            a = pts[i - 1]
            b = pts[i + 1]
            tx, ty = b.x() - a.x(), b.y() - a.y()
            ln = math.hypot(tx, ty) or 1.0
            tx, ty = tx / ln, ty / ln
            nx, ny = -ty, tx
            pt = pts[i]
            p.drawLine(QPointF(pt.x() + nx * 2.5 - tx * 2.6, pt.y() + ny * 2.5 - ty * 2.6),
                       QPointF(pt.x() - nx * 2.5 + tx * 2.6, pt.y() - ny * 2.5 + ty * 2.6))
        # 顶部高光
        p.setPen(QPen(QColor(255, 244, 224, 150), 1.35, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(poly.translated(0, -1.35))

    def _draw_card(self, p, c, idx, drag_x=None, drag_y=0.0, tilt=None, dragging=False):
        w, h = c["w"], c["h"]
        x = c["x"] if drag_x is None else drag_x
        cx = x + w / 2.0
        sag = self._sag(cx)
        pivot_y = self.ROPE_Y + sag + 4.0
        ang = tilt if tilt is not None else c["ang"].value
        scale = c["scale"].value if not dragging else 1.0
        lift = c["lift"].value if not dragging else 0.0
        hover_t = clamp(c["hover_t"].value, 0.0, 1.0) if not dragging else 0.0
        top = self.ROPE_Y + sag + 14.0 + lift + drag_y
        p.save()
        p.translate(cx, pivot_y)
        p.rotate(math.degrees(ang))
        p.translate(-cx, -pivot_y)
        card = QRectF(x, top, w, h)
        if abs(scale - 1.0) > 0.002:
            ctr = card.center()
            card = QRectF(ctr.x() - w * scale / 2.0, ctr.y() - h * scale / 2.0, w * scale, h * scale)
        # 投影：悬停/拖动时更柔和更大
        paint_shadow(p, card, 9, spread=11 + 3 * hover_t + (4 if dragging else 0),
                     offset=4 + hover_t, alpha=int(20 + 8 * hover_t + (10 if dragging else 0)), layers=7)
        p.save()
        p.setClipPath(rounded_path(card, 9))
        p.drawPixmap(card, c["pm"], QRectF(c["pm"].rect()))
        # 玻璃质感高光
        g = QLinearGradient(card.topLeft(), card.bottomLeft())
        g.setColorAt(0.0, QColor(255, 255, 255, 46))
        g.setColorAt(0.35, QColor(255, 255, 255, 0))
        p.fillRect(card, g)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 180), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPath(rounded_path(card.adjusted(0.5, 0.5, -0.5, -0.5), 9))
        self._draw_clip(p, cx, card.top())
        p.restore()

    def _draw_clip(self, p, cx, top):
        # 金属挂环
        p.setPen(QPen(QColor(128, 138, 156), 2.0, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(cx - 5.5, top - 19.5, 11, 13), 0, 180 * 16)
        p.setPen(QPen(QColor(255, 255, 255, 130), 0.9, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 4.6, top - 18.6, 9.2, 11.2), 20 * 16, 120 * 16)
        # 夹子主体：竖向渐变 + 高光条
        body = QRectF(cx - 8, top - 10, 16, 27)
        g = QLinearGradient(body.topLeft(), body.topRight())
        g.setColorAt(0.0, theme.accent_dark(0.10))
        g.setColorAt(0.28, QColor(theme.accent.red(), theme.accent.green(), theme.accent.blue()).lighter(122))
        g.setColorAt(0.62, theme.accent)
        g.setColorAt(1.0, theme.accent_dark(0.18))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(rounded_path(body, 4.5))
        p.setBrush(QColor(255, 255, 255, 105))
        p.drawPath(rounded_path(QRectF(cx - 5.2, top - 6.5, 2.6, 19), 1.3))
        p.setBrush(QColor(0, 0, 0, 34))
        p.drawPath(rounded_path(QRectF(cx + 2.6, top - 6.5, 2.8, 19), 1.3))
        # 铆钉
        p.setBrush(QColor(255, 255, 255, 170))
        p.drawEllipse(QPointF(cx, top + 13.2), 1.4, 1.4)

    def _draw_buttons(self, p, now):
        c = self._cards[self._hover]
        hov = clamp(c["hover_t"].value, 0.0, 1.0)
        if hov < 0.02:
            return
        press = 0.0
        if self._btn_press is not None:
            age = now - self._btn_press["t"]
            if age < 0.25:
                press = math.exp(-age * 16.0)
        for rect, action in self._btn_rects:
            active = action == self._hover_btn
            scale = (0.86 + 0.14 * hov) * (1.08 if active else 1.0)
            if active and self._btn_press is not None and self._btn_press["action"] == action:
                scale *= (1.0 - 0.12 * press)
            p.save()
            p.setOpacity(hov)
            ctr = rect.center()
            r = QRectF(ctr.x() - rect.width() * scale / 2.0, ctr.y() - rect.height() * scale / 2.0,
                       rect.width() * scale, rect.height() * scale)
            paint_shadow(p, r, r.width() / 2.0, spread=5, offset=2, alpha=32, layers=5)
            if active:
                g = QLinearGradient(r.topLeft(), r.bottomLeft())
                g.setColorAt(0.0, QColor(theme.accent).lighter(118))
                g.setColorAt(1.0, theme.accent_dark(0.12))
                p.setPen(QPen(theme.accent_dark(0.16), 1.0))
                p.setBrush(g)
            else:
                g = QLinearGradient(r.topLeft(), r.bottomLeft())
                g.setColorAt(0.0, QColor("#FFFFFF"))
                g.setColorAt(1.0, QColor("#EDF1F7"))
                p.setPen(QPen(theme.border, 1.05))
                p.setBrush(g)
            p.drawEllipse(r)
            glyph = {"copy": "copy", "translate": "translate", "close": "close"}[action]
            paint_glyph(p, glyph, r.center().x(), r.center().y(),
                        QColor("#FFFFFF") if active else theme.text_secondary)
            p.restore()

    def _draw_detach_hint(self, p, cx, y):
        text = "松手取下为钉图"
        p.setFont(theme.font_bold(11))
        w = p.fontMetrics().horizontalAdvance(text) + 34
        r = QRectF(cx - w / 2.0, y, w, 28)
        paint_shadow(p, r, 14, spread=6, offset=2, alpha=30, layers=4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(24, 29, 40, 230))
        p.drawPath(rounded_path(r, 14))
        p.setBrush(theme.accent)
        p.drawEllipse(QPointF(r.x() + 13, r.center().y()), 3.0, 3.0)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(r.adjusted(14, 0, 0, 0), Qt.AlignCenter, text)


class RopeDock(QObject):
    """晾衣绳控制器：管理小夹子按钮、绳子窗口与持久化。"""
    copy_requested = pyqtSignal(str)
    translate_requested = pyqtSignal(str)
    remove_requested = pyqtSignal(str)
    unhang_requested = pyqtSignal(str, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = data_dir() / "hung.json"
        self.button = RopeButton()
        self.window = RopeWindow()
        self.window.button = self.button
        self.button.entered.connect(self._on_button_enter)
        self.button.clicked.connect(self._on_button_click)
        self.window.left.connect(self._schedule_close)
        self.window.copy_requested.connect(self._on_copy)
        self.window.translate_requested.connect(self._on_translate)
        self.window.remove_requested.connect(self.remove_requested.emit)
        self.window.unhang_requested.connect(self.unhang_requested.emit)
        self.window.order_changed.connect(self.save)

    # ---------- 持久化 ----------
    def restore(self, store):
        ids = []
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, list):
                ids = [str(x) for x in raw]
        except Exception:  # noqa: BLE001
            ids = []
        for iid in ids:
            item = store.get(iid)
            if item is None or item.deleted:
                continue
            path = store.image_path(item)
            if not path.exists():
                continue
            pm = QPixmap(str(path))
            if pm.isNull():
                continue
            self.window.add_card(iid, pm, animate=False)
        self._sync_button()

    def save(self):
        ids = [c["id"] for c in self.window._cards]
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(ids, f, ensure_ascii=False)
            os.replace(str(tmp), str(self._path))
        except Exception:  # noqa: BLE001
            pass

    # ---------- 挂 / 取 ----------
    def hang(self, item_id, pixmap):
        self.window.add_card(item_id, pixmap, animate=True)
        self.save()
        self._sync_button()
        # 挂上后若鼠标仍在上方区域则保持展开，否则很快自动收回
        self.window.open("hover")
        self.window.bump()

    def remove(self, item_id):
        self.window.remove_card(item_id)
        self.save()
        self._sync_button()

    def take(self, item_id, anchor=None):
        """把图卡从绳上取下，返回 (pixmap, 建议的钉图左上角全局坐标)。"""
        c = self.window._card_by_id(item_id)
        if c is None:
            return None
        w, h = c["w"], c["h"]
        if anchor is not None:
            pos = QPoint(int(anchor.x() - w / 2.0), int(anchor.y() - 24))
        else:
            avail = self.window.screen_avail()
            if avail is None:
                pos = QPoint(200, 160)
            else:
                pos = QPoint(int(avail.center().x() - w / 2.0), int(avail.center().y() - h / 2.0))
        card = self.window.take_card(item_id)
        self.save()
        self._sync_button()
        if card is None:
            return None
        return card["pm"], pos

    # ---------- 预览 ----------
    def preview_open(self):
        self.window.open("preview")

    def preview_close(self):
        self.window.close("preview")

    # ---------- 小夹子按钮 ----------
    def _sync_button(self):
        n = self.window.count()
        if n > 0:
            self.button.set_count(n)
            self.button.place(self.window._screen)
            if not self.button.isVisible():
                self.button.show()
            self.button.raise_()
        else:
            self.window._reasons.discard("hover")
            self.window.close("hover")
            self.button.hide()

    def _on_button_enter(self):
        self.window.open("hover")
        self.window.bump()

    def _on_button_click(self):
        self.window.open("hover")
        self.window.bump()

    def _schedule_close(self):
        QTimer.singleShot(280, self._maybe_close)

    def _maybe_close(self):
        if self.window._drag is not None or "preview" in self.window._reasons:
            return
        if self.window.isVisible() and self.window._cursor_inside():
            return
        self.window._reasons.discard("hover")

    # ---------- 绳上操作 ----------
    def _on_copy(self, item_id):
        c = self.window._card_by_id(item_id)
        if c is not None:
            QApplication.clipboard().setPixmap(c["pm"])
        self.copy_requested.emit(item_id)

    def _on_translate(self, item_id):
        self.translate_requested.emit(item_id)

    def refresh_theme(self):
        self.button.update()
        self.window.update()

    def shutdown(self):
        try:
            self.save()
            self.window._timer.stop()
            self.window.hide()
            self.button.hide()
        except Exception:  # noqa: BLE001
            pass
