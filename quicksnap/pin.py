# -*- coding: utf-8 -*-
"""钉图窗口：自动钉住、缩放/拖拽/锁定/鼠标穿透、选字复制、译文气泡与挂到晾衣绳。"""
import ctypes
import math

from PyQt5.QtCore import (QEvent, QEasingCurve, QPoint, QPointF, QPropertyAnimation,
                          QRect, QRectF, Qt, QTimer, pyqtProperty, pyqtSignal)
from PyQt5.QtGui import (QColor, QCursor, QFont, QFontMetrics, QImage, QPainter, QPainterPath,
                         QPen, QPixmap)
from PyQt5.QtWidgets import (QAbstractButton, QAction, QApplication, QHBoxLayout, QLabel,
                             QMenu, QTextEdit, QVBoxLayout, QWidget)

from .ocr import join_words
from .ui.anim import clamp, out_back, out_cubic
from .ui.shapes import paint_card, paint_shadow, rounded_path
from .ui.theme import hexa, theme
from .ui.widgets import Card, IconButton, SegmentedControl, SoftButton, Spinner, label, style_menu

DIRECTION_TEXT = {"en-zh": "英 → 中", "zh-en": "中 → 英"}
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000


def paint_glyph(p, glyph, cx, cy, color):
    """用矢量线条绘制小工具图标，避免额外图片资源。"""
    pen = QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if glyph == "translate":
        p.setFont(theme.font_bold(12))
        p.drawText(QRectF(cx - 9, cy - 9, 18, 18), Qt.AlignCenter, "译")
    elif glyph == "copy":
        p.drawRoundedRect(QRectF(cx - 6.5, cy - 6, 9, 11), 2.4, 2.4)
        p.drawRoundedRect(QRectF(cx - 2.5, cy - 2.5, 9, 11), 2.4, 2.4)
    elif glyph == "save":
        p.drawLine(QPointF(cx, cy - 6), QPointF(cx, cy + 2))
        p.drawPolyline(QPointF(cx - 4, cy - 1), QPointF(cx, cy + 3), QPointF(cx + 4, cy - 1))
        p.drawPolyline(QPointF(cx - 6, cy + 5.5), QPointF(cx + 6, cy + 5.5))
    elif glyph == "lock":
        p.drawRoundedRect(QRectF(cx - 5, cy - 1, 10, 8), 2.2, 2.2)
        p.drawArc(QRectF(cx - 3.4, cy - 7, 6.8, 9), 0, 180 * 16)
    elif glyph == "unlock":
        p.drawRoundedRect(QRectF(cx - 5, cy - 1, 10, 8), 2.2, 2.2)
        p.drawArc(QRectF(cx - 3.4, cy - 7, 6.8, 9), 25 * 16, 155 * 16)
    elif glyph == "close":
        p.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
        p.drawLine(QPointF(cx + 4.5, cy - 4.5), QPointF(cx - 4.5, cy + 4.5))
    elif glyph == "clip":
        p.drawRoundedRect(QRectF(cx - 4.5, cy - 5, 9, 12), 3, 3)
        p.drawLine(QPointF(cx - 1.6, cy - 5), QPointF(cx - 1.6, cy - 7.5))
        p.drawLine(QPointF(cx + 1.6, cy - 5), QPointF(cx + 1.6, cy - 7.5))
    elif glyph == "pen":
        p.drawLine(QPointF(cx - 4.5, cy + 4.5), QPointF(cx + 3.5, cy - 3.5))
        p.drawLine(QPointF(cx + 1.0, cy - 5.5), QPointF(cx + 5.0, cy - 1.5))
        p.drawLine(QPointF(cx - 4.5, cy + 4.5), QPointF(cx - 5.5, cy + 5.5))
    elif glyph == "rect":
        p.drawRoundedRect(QRectF(cx - 6, cy - 4.5, 12, 9), 1.6, 1.6)
    elif glyph == "arrow":
        p.drawLine(QPointF(cx - 5.5, cy + 5.0), QPointF(cx + 4.5, cy - 5.0))
        p.drawPolyline(QPointF(cx - 0.8, cy - 5.6), QPointF(cx + 4.8, cy - 5.2), QPointF(cx + 4.4, cy + 0.4))
    elif glyph == "mosaic":
        s = 4.2
        for ix, iy, fill in ((-1, -1, True), (0, -1, False), (-1, 0, False), (0, 0, True)):
            r = QRectF(cx + ix * s, cy + iy * s, s - 0.6, s - 0.6)
            if fill:
                p.fillRect(r, color)
            else:
                p.drawRect(r)
    elif glyph == "undo":
        p.drawArc(QRectF(cx - 5.5, cy - 4.5, 11, 9), 20 * 16, 290 * 16)
        p.drawPolyline(QPointF(cx - 6.2, cy - 1.5), QPointF(cx - 4.6, cy - 5.2), QPointF(cx - 0.8, cy - 4.2))
    elif glyph == "check":
        p.drawPolyline(QPointF(cx - 5.0, cy + 0.5), QPointF(cx - 1.2, cy + 4.2), QPointF(cx + 5.2, cy - 3.8))


class ToolButton(QAbstractButton):
    def __init__(self, glyph, tip, parent=None, size=28):
        super().__init__(parent)
        self.glyph = glyph
        self._active = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(tip)

    def set_active(self, value):
        if self._active != bool(value):
            self._active = bool(value)
            self.update()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        enabled = self.isEnabled()
        hover = self.underMouse() and enabled
        if self._active:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.accent_soft(0.16))
            p.drawPath(rounded_path(r, 8))
        elif hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(30, 36, 48, 12 if not self.isDown() else 22))
            p.drawPath(rounded_path(r, 8))
        if not enabled:
            color = QColor(theme.text_tertiary)
        elif self._active:
            color = theme.accent_dark(0.12)
        elif hover:
            color = theme.text
        else:
            color = theme.text_secondary
        paint_glyph(p, self.glyph, r.center().x(), r.center().y(), color)


class PinToolbar(QWidget):
    """钉图旁的悬浮小工具条：翻译 / 复制 / 保存 / 标注 / 锁定 / 关闭。"""
    H = 40

    def __init__(self, pin):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.pin = pin
        self._glyphs = []
        for glyph, tip in (("translate", "翻译图片文字"), ("copy", "复制图片"), ("save", "保存图片"),
                           ("pen", "标注图片"), ("lock", "锁定 / 解锁位置"), ("close", "关闭钉图")):
            btn = ToolButton(glyph, tip, self)
            btn.move(6 + len(self._glyphs) * 30 + 4, (self.H - 28) // 2 - 1)
            btn.show()
            self._glyphs.append((btn, glyph))
        self.setFixedSize(6 + 6 * 30 + 6, self.H)
        self._glyphs[0][0].clicked.connect(lambda: self.pin.translate_requested.emit(self.pin))
        self._glyphs[1][0].clicked.connect(lambda: self.pin.copy_requested.emit(self.pin))
        self._glyphs[2][0].clicked.connect(lambda: self.pin.save_requested.emit(self.pin))
        self._glyphs[3][0].clicked.connect(lambda: self.pin.toggle_annotate())
        self._glyphs[4][0].clicked.connect(self.pin.toggle_lock)
        self._glyphs[5][0].clicked.connect(self.pin.close)
        self._locked = False
        self._busy = False

    def set_annotating(self, value):
        btn, _ = self._glyphs[3]
        btn.set_active(bool(value))
        btn.setToolTip("退出标注" if value else "标注图片")
        btn.update()

    def set_locked(self, value):
        self._locked = bool(value)
        btn, _ = self._glyphs[4]
        btn.glyph = "lock" if self._locked else "unlock"
        btn.set_active(self._locked)
        btn.update()

    def set_busy(self, value):
        self._busy = bool(value)
        btn, _ = self._glyphs[0]
        btn.setEnabled(not self._busy)
        btn.setToolTip("正在翻译…" if self._busy else "翻译图片文字")
        btn.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(3, 4, -3, -4)
        paint_shadow(p, rect, 12, spread=7, offset=2, alpha=26, layers=5)
        paint_card(p, rect, 12, theme.surface, border=theme.border, border_width=1.0)


class AnnotateBar(QWidget):
    """标注工具条：矩形 / 箭头 / 画笔 / 马赛克 / 撤销 / 完成。"""
    H = 40
    TOOLS = (("rect", "矩形框选"), ("arrow", "箭头"), ("pen", "画笔"), ("mosaic", "马赛克"))

    def __init__(self, pin):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.pin = pin
        self._buttons = {}
        order = [t for t, _ in self.TOOLS] + ["undo", "check"]
        tips = dict(self.TOOLS)
        tips["undo"] = "撤销上一笔"
        tips["check"] = "完成标注"
        for i, glyph in enumerate(order):
            btn = ToolButton(glyph, tips[glyph], self)
            btn.move(6 + i * 30 + 4, (self.H - 28) // 2 - 1)
            btn.show()
            self._buttons[glyph] = btn
            if glyph in ("rect", "arrow", "pen", "mosaic"):
                btn.clicked.connect(lambda _=False, g=glyph: self.pin.set_annotate_tool(g))
            elif glyph == "undo":
                btn.clicked.connect(self.pin.undo_annotation)
            else:
                btn.clicked.connect(lambda: self.pin.toggle_annotate(False))
        self.setFixedSize(6 + len(order) * 30 + 6, self.H)
        self._tool = "rect"

    def set_tool(self, tool):
        self._tool = tool
        for g in ("rect", "arrow", "pen", "mosaic"):
            self._buttons[g].set_active(g == tool)

    def set_can_undo(self, value):
        btn = self._buttons["undo"]
        btn.setEnabled(bool(value))
        btn.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(3, 4, -3, -4)
        paint_shadow(p, rect, 12, spread=7, offset=2, alpha=26, layers=5)
        paint_card(p, rect, 12, theme.surface, border=theme.border, border_width=1.0)


class Toast(QWidget):
    """轻提示胶囊：淡入淡出，不抢焦点。"""

    def __init__(self, pin):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.pin = pin
        self._text = ""
        self._font = theme.font_bold(12)
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

    def show_text(self, text, card_rect):
        self._text = text
        fm = QFontMetrics(self._font)
        w = fm.horizontalAdvance(text) + 28
        h = fm.height() + 14
        self.setFixedSize(w, h)
        scr = QApplication.screenAt(card_rect.center().toPoint()) or QApplication.primaryScreen()
        avail = scr.availableGeometry()
        x = int(card_rect.center().x() - w / 2.0)
        y = int(card_rect.bottom()) + 10
        if y + h > avail.bottom() - 6:
            y = int(card_rect.top()) - h - 10
        x = max(avail.left() + 6, min(x, avail.right() - w - 6))
        self.move(x, y)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(1300)

    def _fade_out(self):
        self._anim.stop()
        self._anim.setStartValue(self.windowOpacity())
        self._anim.setEndValue(0.0)
        self._anim.start()
        QTimer.singleShot(200, self.hide)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(24, 29, 40, 232))
        p.drawPath(rounded_path(rect, rect.height() / 2.0))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(self._font)
        p.drawText(rect, Qt.AlignCenter, self._text)


class TransBubble(QWidget):
    """钉图下方的译文气泡：高度展开动画、双语/仅译文切换、复制原文/译文、编辑与覆盖原文。"""
    M = 12
    W = 396
    edited = pyqtSignal(str)

    def __init__(self, pin):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.pin = pin
        self._inner = None
        self._state = "hidden"
        self._mode = "both"
        self._stage = "ocr"
        self._original = ""
        self._translated = ""
        self._direction = ""
        self._source = ""
        self._err = ("", "")
        self._editing = False
        self._editor = None
        self._reveal = 0.0
        self._inner_h = 90
        self._below = True
        self._top = 0
        self._bottom = 0
        self._x = 0
        self._anim = QPropertyAnimation(self, b"reveal", self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    # ---------- reveal 属性 ----------
    def _get_reveal(self):
        return self._reveal

    def _set_reveal(self, v):
        self._reveal = float(v)
        h = max(4, int(round(self._inner_h * self._reveal)) + 2 * self.M)
        self.setFixedHeight(h)
        self._apply_pos()
        self.update()

    reveal = pyqtProperty(float, _get_reveal, _set_reveal)

    # ---------- 对外接口 ----------
    def show_loading(self, stage="ocr"):
        self._state = "loading"
        self._stage = stage
        self._present()

    def set_stage(self, stage):
        if self._state == "loading" and stage != self._stage:
            self._stage = stage
            self._rebuild(False)

    def show_result(self, original, translated, direction):
        self._state = "result"
        self._editing = False
        self._editor = None
        self._original, self._translated, self._direction = original or "", translated or "", direction or ""
        self._present()

    def show_selection(self, source, translated, direction):
        self._state = "selection"
        self._editing = False
        self._editor = None
        self._original, self._translated, self._direction = source or "", translated or "", direction or ""
        self._present()

    def show_error(self, title, message):
        self._state = "error"
        self._err = (title or "出错了", message or "")
        self._present()

    def reposition(self, card_rect, extra_top=0):
        """智能选择气泡位置：优先图下方，其次上方，再左右两侧，始终保持在屏幕内。"""
        self._card_rect = QRectF(card_rect)
        scr = QApplication.screenAt(self._card_rect.center().toPoint()) or QApplication.primaryScreen()
        avail = scr.availableGeometry()
        th = self._inner_h + 2 * self.M
        gap = 10
        x_c = int(self._card_rect.center().x() - self.W / 2.0)
        x_c = max(avail.left() + 6, min(x_c, avail.right() - self.W - 6))
        below_y = int(self._card_rect.bottom()) + gap + extra_top
        above_y = int(self._card_rect.top()) - gap - th
        right_x = int(self._card_rect.right()) + 12
        left_x = int(self._card_rect.left()) - 12 - self.W
        side_y = max(avail.top() + 6, min(int(self._card_rect.top()), avail.bottom() - th - 6))
        cands = []
        if below_y + th <= avail.bottom() - 6:
            cands.append(("below", x_c, below_y))
        if above_y >= avail.top() + 6:
            cands.append(("above", x_c, above_y))
        if right_x + self.W <= avail.right() - 6 and side_y + th <= avail.bottom() - 6:
            cands.append(("side", right_x, side_y))
        if left_x >= avail.left() + 6 and side_y + th <= avail.bottom() - 6:
            cands.append(("side", left_x, side_y))
        if cands:
            mode, x, y = cands[0]
        else:
            # 四面都放不下时，选上下空间更大的一侧并夹在屏幕范围内
            space_below = avail.bottom() - below_y
            space_above = int(self._card_rect.top()) - avail.top()
            if space_below >= space_above:
                mode = "below"
                x = x_c
                y = max(avail.top() + 6, min(below_y, avail.bottom() - th - 6))
            else:
                mode = "above"
                x = x_c
                y = max(avail.top() + 6, above_y)
        self._below = mode != "above"
        self._x = x
        self._top = y
        self._apply_pos()

    def _apply_pos(self):
        if self._below:
            y = self._top
        else:
            th = self._inner_h + 2 * self.M
            y = self._top + th - self.height()
        self.move(int(self._x), int(y))

    # ---------- 内部 ----------
    def _present(self):
        self.show()
        self._rebuild(True)

    def _rebuild(self, expand):
        if self._inner is not None:
            self._inner.hide()
            self._inner.deleteLater()
        inner = QWidget(self)
        inner.setStyleSheet("background: transparent;")
        self._inner = inner
        v = QVBoxLayout(inner)
        v.setContentsMargins(14, 12, 14, 13)
        v.setSpacing(8)
        self._fill(v)
        inner.setFixedWidth(self.W - 2 * self.M)
        v.activate()
        self._inner_h = max(34, int(v.sizeHint().height()))
        self.setFixedWidth(self.W)
        inner.setGeometry(self.M, self.M, self.W - 2 * self.M, self._inner_h)
        inner.show()
        inner.raise_()
        self._anim.stop()
        if expand:
            was = self.isVisible() and self._reveal > 0.05
            self._anim.setStartValue(0.45 if was else 0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
        else:
            self._reveal = 0.0
            self._set_reveal(1.0)

    def _chip(self, text):
        chip = QLabel("  %s  " % text)
        chip.setFont(theme.font(10, QFont.Medium))
        chip.setStyleSheet("background: %s; color: %s; border-radius: 7px; padding: 1px 2px;"
                           % (hexa(theme.accent, 0.12), theme.accent_dark(0.25).name()))
        return chip

    def _text_card(self, title, text, px, color, accent=False):
        fill = theme.accent_tint(0.93) if accent else theme.surface_alt
        border = theme.accent_soft(0.32) if accent else None
        card = Card(radius=12, fill=fill, border=border)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(12, 9, 12, 10)
        cv.setSpacing(3)
        cv.addWidget(label(title, 10, theme.text_tertiary))
        body = label(text, px, color, wrap=True, selectable=True)
        body.setTextFormat(Qt.PlainText)
        cv.addWidget(body)
        return card

    def _header(self, v, title, direction=None, closable=True, seg=False):
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(label(title, 13, theme.text, bold=True))
        if direction:
            head.addWidget(self._chip(DIRECTION_TEXT.get(direction, "")))
        head.addStretch(1)
        if seg:
            s = SegmentedControl([("both", "双语"), ("trans", "仅译文")], self._mode)
            s.setFixedSize(118, 26)
            s.changed.connect(self._on_mode)
            head.addWidget(s)
        if closable:
            btn = IconButton("close", size=24)
            btn.clicked.connect(self.hide)
            head.addWidget(btn)
        v.addLayout(head)

    def _buttons(self, v):
        row = QHBoxLayout()
        row.setSpacing(6)
        b1 = SoftButton("复制译文", "primary", small=True)
        b1.clicked.connect(lambda: self._copy(self._translated, b1))
        b2 = SoftButton("复制原文", "secondary", small=True)
        b2.clicked.connect(lambda: self._copy(self._original, b2))
        row.addWidget(b1)
        row.addWidget(b2)
        if self._state == "result":
            b3 = SoftButton("编辑", "ghost", small=True)
            b3.clicked.connect(self._start_edit)
            row.addWidget(b3)
            overlay_on = self.pin.overlay_active()
            b4 = SoftButton("取消覆盖" if overlay_on else "覆盖原文", "tint", small=True)
            b4.clicked.connect(self._toggle_overlay)
            row.addWidget(b4)
        row.addStretch(1)
        v.addLayout(row)

    # ---------- 编辑译文 / 覆盖原文 ----------
    def _start_edit(self):
        if self._state != "result":
            return
        self._editing = True
        self.setWindowFlag(Qt.WindowDoesNotAcceptFocus, False)
        self.show()
        self.raise_()
        self.activateWindow()
        self._rebuild(False)
        self.pin._follow()
        self.activateWindow()
        QTimer.singleShot(40, self._focus_editor)

    def _focus_editor(self):
        ed = self._editor
        if ed is not None:
            try:
                ed.setFocus()
                cur = ed.textCursor()
                cur.movePosition(cur.End)
                ed.setTextCursor(cur)
            except RuntimeError:
                pass

    def _leave_edit_mode(self):
        self._editing = False
        self._editor = None
        self.setWindowFlag(Qt.WindowDoesNotAcceptFocus, True)
        self.show()

    def _finish_edit(self):
        ed = self._editor
        text = ed.toPlainText().strip() if ed is not None else ""
        self._leave_edit_mode()
        if text:
            self._translated = text
            self.edited.emit(text)
        self._rebuild(False)
        self.pin._follow()

    def _cancel_edit(self):
        self._leave_edit_mode()
        self._rebuild(False)
        self.pin._follow()

    def _toggle_overlay(self):
        self.pin.toggle_overlay_translation(self._translated)
        self._rebuild(False)
        self.pin._follow()

    def _fill(self, v):
        if self._state == "loading":
            row = QHBoxLayout()
            row.setSpacing(10)
            sp = Spinner(size=20)
            sp.start()
            row.addWidget(sp)
            row.addWidget(label("正在识别文字…" if self._stage == "ocr" else "正在翻译…", 13, theme.text_secondary), 1)
            v.addLayout(row)
        elif self._state == "result":
            self._header(v, "译文", self._direction, seg=True)
            if self._editing:
                card = Card(radius=12, fill=theme.accent_tint(0.93), border=theme.accent_soft(0.32))
                cv = QVBoxLayout(card)
                cv.setContentsMargins(10, 8, 10, 8)
                cv.setSpacing(4)
                cv.addWidget(label("译文（可编辑）", 10, theme.text_tertiary))
                ed = QTextEdit()
                ed.setPlainText(self._translated)
                ed.setFont(theme.font(14))
                ed.setFixedHeight(min(150, max(62, 24 * (self._translated.count("\n") + 1) + 26)))
                ed.setStyleSheet("QTextEdit { background: transparent; border: none; color: %s; }" % theme.text.name())
                ed.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
                self._editor = ed
                cv.addWidget(ed)
                v.addWidget(card)
                if self._mode == "both":
                    v.addWidget(self._text_card("原文", self._original, 12, theme.text_secondary))
                row = QHBoxLayout()
                row.setSpacing(8)
                done = SoftButton("完成", "primary", small=True)
                done.clicked.connect(self._finish_edit)
                cancel = SoftButton("取消", "secondary", small=True)
                cancel.clicked.connect(self._cancel_edit)
                row.addWidget(done)
                row.addWidget(cancel)
                row.addStretch(1)
                v.addLayout(row)
            else:
                self._editor = None
                v.addWidget(self._text_card("译文", self._translated, 14, theme.text, accent=True))
                if self._mode == "both":
                    v.addWidget(self._text_card("原文", self._original, 12, theme.text_secondary))
                self._buttons(v)
        elif self._state == "selection":
            self._header(v, "选中文字翻译", self._direction)
            v.addWidget(self._text_card("译文", self._translated, 14, theme.text, accent=True))
            v.addWidget(self._text_card("原文", self._original, 12, theme.text_secondary))
            self._buttons(v)
        elif self._state == "error":
            self._header(v, "翻译未完成")
            card = Card(radius=12, fill=QColor(229, 72, 77, 20), border=QColor(229, 72, 77, 66))
            cv = QVBoxLayout(card)
            cv.setContentsMargins(12, 10, 12, 11)
            cv.setSpacing(4)
            cv.addWidget(label(self._err[0], 13, theme.danger, bold=True))
            msg = label(self._err[1], 12, theme.text_secondary, wrap=True)
            msg.setTextFormat(Qt.PlainText)
            cv.addWidget(msg)
            v.addWidget(card)

    def _on_mode(self, key):
        self._mode = key
        self._rebuild(False)
        self.pin._follow()

    def _copy(self, text, button):
        QApplication.clipboard().setText(text or "")
        button.setText("已复制")
        QTimer.singleShot(1100, lambda: self._restore_btn(button))

    @staticmethod
    def _restore_btn(button):
        try:
            if button.text() == "已复制":
                button.setText("复制译文" if button.kind == "primary" else "复制原文")
        except RuntimeError:
            pass

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        inner_h = max(2.0, self._inner_h * self._reveal)
        card = QRectF(self.M, self.M, self.W - 2 * self.M, inner_h)
        paint_shadow(p, card, 14, spread=9, offset=3, alpha=24, layers=6)
        paint_card(p, card, 14, theme.surface, border=theme.border, border_width=1.0)


class PinWindow(QWidget):
    copy_requested = pyqtSignal(object)
    save_requested = pyqtSignal(object)
    translate_requested = pyqtSignal(object)
    selection_translate_requested = pyqtSignal(object, str)
    hang_requested = pyqtSignal(object, object)     # (pin, global QPoint)
    rope_preview = pyqtSignal(object, bool)
    state_changed = pyqtSignal(object)
    closed = pyqtSignal(object)
    translation_edited = pyqtSignal(object, str)

    PAD = 14
    RADIUS = 12
    HANDLE = 8
    MIN_DISPLAY = 44

    def __init__(self, pixmap, pos=None, item_id=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self._base = pixmap
        self.item_id = item_id
        dpr = float(pixmap.devicePixelRatio() or 1.0)
        self._lw = pixmap.width() / dpr
        self._lh = pixmap.height() / dpr
        self._scale = 1.0
        self._words = []
        self._text = ""
        self._selection = None
        self._state = "drag"          # drag | lock | click
        self._hover_handle = None
        self._drag = None
        self._resize = None
        self._sel_drag = None
        self._rope_prev = False
        self._mouse_inside = False
        self._appear_t = 1.0
        self._appear_anim = None
        self._toast = None
        self._fit_center = False

        self._toolbar = PinToolbar(self)
        self._bubble = TransBubble(self)
        self._bubble.hide()
        self._bubble.edited.connect(self._on_bubble_edited)
        self._ann_bar = AnnotateBar(self)
        self._ann_bar.hide()
        self._annotations = []
        self._ann_draft = None
        self._ann_tool = None
        self._base_img = None
        self._overlay_text = None
        self._original = ""
        self._translated = ""

        self._scale = self._initial_scale(pos)
        self._apply_size()
        self._place_initial(pos)

    # ---------- 尺寸与位置 ----------
    def _initial_scale(self, pos):
        lw, lh = self._lw, self._lh
        scr = QApplication.screenAt(pos) if pos is not None else None
        scr = scr or QApplication.primaryScreen()
        avail = scr.availableGeometry()
        max_w, max_h = avail.width() * 0.72, avail.height() * 0.72
        scale = 1.0
        if lw > max_w or lh > max_h:
            scale = min(max_w / max(lw, 1.0), max_h / max(lh, 1.0))
            self._fit_center = True
        elif pos is None and (lw > avail.width() * 0.86 or lh > avail.height() * 0.86):
            scale = min(max_w / max(lw, 1.0), max_h / max(lh, 1.0))
        return max(0.15, min(scale, 4.0))

    def _apply_size(self):
        w = max(self.MIN_DISPLAY, int(round(self._lw * self._scale)))
        h = max(self.MIN_DISPLAY, int(round(self._lh * self._scale)))
        self.setFixedSize(w + 2 * self.PAD, h + 2 * self.PAD)

    def _place_initial(self, pos):
        card_w, card_h = self._lw * self._scale, self._lh * self._scale
        scr = QApplication.screenAt(pos) if pos is not None else None
        scr = scr or QApplication.primaryScreen()
        avail = scr.availableGeometry()
        if pos is None or self._fit_center:
            cx = avail.center().x() - card_w / 2.0
            cy = avail.center().y() - card_h / 2.0 - 8
        else:
            cx, cy = float(pos.x()), float(pos.y())
        cx = max(avail.left() + 4, min(cx, avail.right() - card_w - 4))
        cy = max(avail.top() + 4, min(cy, avail.bottom() - card_h - 4))
        self.move(int(round(cx)) - self.PAD, int(round(cy)) - self.PAD)

    def _card_rect(self):
        return QRectF(self.PAD, self.PAD, self.width() - 2 * self.PAD, self.height() - 2 * self.PAD)

    def _card_global(self):
        r = self.frameGeometry()
        return QRectF(r.x() + self.PAD, r.y() + self.PAD, r.width() - 2 * self.PAD, r.height() - 2 * self.PAD)

    def _avail(self):
        scr = QApplication.screenAt(self._card_global().center().toPoint()) or QApplication.primaryScreen()
        return scr.availableGeometry()

    def _word_rect(self, i, card):
        w = self._words[i]
        bw = max(1.0, float(self._base.width()))
        bh = max(1.0, float(self._base.height()))
        sx, sy = card.width() / bw, card.height() / bh
        return QRectF(card.x() + w["x"] * sx, card.y() + w["y"] * sy, w["w"] * sx, w["h"] * sy)

    # ---------- 标注 / 覆盖原文：坐标换算与合成 ----------
    def _img_point_to(self, x, y, target):
        return QPointF(target.x() + x / max(1.0, self._lw) * target.width(),
                       target.y() + y / max(1.0, self._lh) * target.height())

    def _img_rect_to(self, x, y, w, h, target):
        p1 = self._img_point_to(x, y, target)
        p2 = self._img_point_to(x + w, y + h, target)
        return QRectF(p1, p2).normalized()

    def _widget_to_img(self, pos, card):
        return ((pos.x() - card.x()) / max(1.0, card.width()) * self._lw,
                (pos.y() - card.y()) / max(1.0, card.height()) * self._lh)

    def _get_base_img(self):
        if self._base_img is None:
            self._base_img = self._base.toImage()
        return self._base_img

    def export_pixmap(self):
        """导出带标注与译文覆盖的合成图；无标记时直接返回原图。"""
        if not self._annotations and not self._overlay_text:
            return self._base
        pm = QPixmap(self._base.size())
        pm.setDevicePixelRatio(self._base.devicePixelRatio())
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawPixmap(0, 0, self._base)
        target = QRectF(0, 0, self._base.width(), self._base.height())
        if self._overlay_text:
            self._paint_overlay(p, target)
        if self._annotations:
            self._paint_annotations(p, target)
        p.end()
        return pm

    def _paint_annotations(self, p, target):
        scale = target.width() / max(1.0, self._lw)
        color = QColor("#E5484D")
        items = list(self._annotations)
        if self._ann_draft is not None:
            items.append(self._ann_draft)
        for a in items:
            t = a.get("type")
            if t in ("rect", "mosaic"):
                x, y, w, h = a["x"], a["y"], a["w"], a["h"]
                if w < 0:
                    x, w = x + w, -w
                if h < 0:
                    y, h = y + h, -h
                r = self._img_rect_to(x, y, w, h, target)
                if r.width() < 1 or r.height() < 1:
                    continue
                if t == "rect":
                    p.setPen(QPen(color, max(1.0, 2.4 * scale), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    fill = QColor(color)
                    fill.setAlpha(26)
                    p.setBrush(fill)
                    p.drawRoundedRect(r, 3 * scale, 3 * scale)
                else:
                    img = self._get_base_img()
                    sx = x / max(1.0, self._lw) * img.width()
                    sy = y / max(1.0, self._lh) * img.height()
                    sw = w / max(1.0, self._lw) * img.width()
                    sh = h / max(1.0, self._lh) * img.height()
                    src = QRect(int(sx), int(sy), max(1, int(sw)), max(1, int(sh))).intersected(img.rect())
                    if src.width() < 1 or src.height() < 1:
                        continue
                    block = max(4, int(round(12.0 * img.width() / max(1.0, self._lw))))
                    small = img.copy(src).scaled(max(1, src.width() // block), max(1, src.height() // block),
                                                 Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                    big = small.scaled(src.width(), src.height(), Qt.IgnoreAspectRatio, Qt.FastTransformation)
                    p.drawImage(r, big)
            elif t == "arrow":
                p1 = self._img_point_to(a["x1"], a["y1"], target)
                p2 = self._img_point_to(a["x2"], a["y2"], target)
                p.setPen(QPen(color, max(1.0, 2.6 * scale), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawLine(p1, p2)
                ang = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
                head = max(6.0, 13.0 * scale)
                if math.hypot(p2.x() - p1.x(), p2.y() - p1.y()) >= head * 0.6:
                    for da in (math.radians(28), -math.radians(28)):
                        p.drawLine(p2, QPointF(p2.x() - head * math.cos(ang + da),
                                               p2.y() - head * math.sin(ang + da)))
            elif t == "pen":
                pts = a.get("pts") or []
                if len(pts) < 2:
                    continue
                path = QPainterPath()
                path.moveTo(self._img_point_to(pts[0][0], pts[0][1], target))
                for x, y in pts[1:]:
                    path.lineTo(self._img_point_to(x, y, target))
                p.setPen(QPen(color, max(1.0, 2.6 * scale), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)

    def _line_rects_img(self):
        """按 OCR 行合并词框，返回图片逻辑坐标下的行矩形列表。"""
        lines = {}
        for w in self._words:
            ln = w.get("line", 0)
            x0, y0 = w["x"], w["y"]
            x1, y1 = x0 + w["w"], y0 + w["h"]
            if ln not in lines:
                lines[ln] = [x0, y0, x1, y1]
            else:
                b = lines[ln]
                b[0], b[1] = min(b[0], x0), min(b[1], y0)
                b[2], b[3] = max(b[2], x1), max(b[3], y1)
        return [(b[0], b[1], b[2] - b[0], b[3] - b[1]) for _, b in sorted(lines.items())]

    def _paint_overlay(self, p, target):
        text = (self._overlay_text or "").strip()
        if not text:
            return
        lines = [ln for ln in text.split("\n") if ln.strip()]
        rects = self._line_rects_img()
        if rects and len(rects) == len(lines):
            for ln, rc in zip(lines, rects):
                self._paint_overlay_line(p, ln, self._img_rect_to(rc[0] - 2, rc[1] - 2, rc[2] + 4, rc[3] + 4, target), target)
        else:
            if rects:
                x0 = min(r[0] for r in rects)
                y0 = min(r[1] for r in rects)
                x1 = max(r[0] + r[2] for r in rects)
                y1 = max(r[1] + r[3] for r in rects)
                box = (x0 - 3, y0 - 3, x1 - x0 + 6, y1 - y0 + 6)
            else:
                box = (self._lw * 0.04, self._lh * 0.08, self._lw * 0.92, self._lh * 0.84)
            self._paint_overlay_line(p, "\n".join(lines), self._img_rect_to(box[0], box[1], box[2], box[3], target),
                                     target, multi=True)

    def _paint_overlay_line(self, p, text, r, target, multi=False):
        scale = target.width() / max(1.0, self._lw)
        p.setPen(QPen(theme.accent_soft(0.5), max(0.8, 1.0 * scale)))
        bg = QColor(theme.surface)
        bg.setAlpha(244)
        p.setBrush(bg)
        p.drawRoundedRect(r, 4 * scale, 4 * scale)
        inner = r.adjusted(4 * scale, 2 * scale, -4 * scale, -2 * scale)
        if inner.width() < 8 or inner.height() < 6:
            return
        px = max(7, int(inner.height() * (0.5 if multi else 0.62)))
        flags = (Qt.TextWordWrap | Qt.AlignHCenter | Qt.AlignVCenter) if multi else (Qt.AlignCenter)
        while px > 7:
            f = theme.font(px) if multi else theme.font_bold(px)
            fm = QFontMetrics(f)
            if multi:
                br = fm.boundingRect(inner.toRect(), Qt.TextWordWrap, text)
                if br.height() <= inner.height() and br.width() <= inner.width() + 1:
                    break
            elif fm.horizontalAdvance(text) <= inner.width():
                break
            px -= 1
        p.setFont(theme.font(px) if multi else theme.font_bold(px))
        p.setPen(theme.text)
        p.drawText(inner, flags, text)

    def overlay_active(self):
        return self._overlay_text is not None

    def toggle_overlay_translation(self, text=None):
        if self._overlay_text is not None:
            self._overlay_text = None
            self.toast("已取消译文覆盖")
        else:
            t = text if text is not None else self._translated
            if not t:
                self.toast("还没有译文")
                return False
            self._overlay_text = t
            self.toast("已用译文覆盖原文")
        self.update()
        return self._overlay_text is not None

    def _on_bubble_edited(self, text):
        self._translated = text or ""
        if self._overlay_text is not None:
            self._overlay_text = self._translated
            self.update()
        self.translation_edited.emit(self, self._translated)

    # ---------- 出现动效 ----------
    def _get_appear(self):
        return self._appear_t

    def _set_appear(self, v):
        self._appear_t = float(v)
        self.setWindowOpacity(clamp(v, 0.0, 1.0))
        self.update()
        if v >= 0.999:
            self._follow()

    appear = pyqtProperty(float, _get_appear, _set_appear)

    def play_appear(self):
        self._appear_t = 0.0
        self.setWindowOpacity(0.0)
        anim = QPropertyAnimation(self, b"appear", self)
        anim.setDuration(320)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(self._on_appear_done)
        self._appear_anim = anim
        anim.start()

    def _on_appear_done(self):
        self._appear_t = 1.0
        self.setWindowOpacity(1.0)
        self.update()
        self._follow()

    # ---------- 绘制 ----------
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        card = self._card_rect()
        if self._appear_t < 0.999:
            t = self._appear_t
            s = 0.86 + 0.14 * out_back(t)
            c = card.center()
            card = QRectF(c.x() - card.width() * s / 2.0, c.y() - card.height() * s / 2.0,
                          card.width() * s, card.height() * s)
        paint_shadow(p, card, self.RADIUS, spread=10, offset=3, alpha=26, layers=7)
        path = rounded_path(card, self.RADIUS)
        p.save()
        p.setClipPath(path)
        p.drawPixmap(card, self._base, QRectF(self._base.rect()))
        if self._overlay_text:
            self._paint_overlay(p, card)
        if self._annotations or self._ann_draft:
            self._paint_annotations(p, card)
        if self._words and self._selection:
            a, b = sorted(self._selection)
            a = max(0, a)
            b = min(len(self._words) - 1, b)
            for i in range(a, b + 1):
                r = self._word_rect(i, card)
                p.fillPath(rounded_path(r.adjusted(-1, -1, 1, 1), 2.5), theme.accent_soft(0.34))
                pen = QPen(theme.accent, 1.0)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawPath(rounded_path(r.adjusted(-1, -1, 1, 1), 2.5))
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 150), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPath(rounded_path(card.adjusted(0.5, 0.5, -0.5, -0.5), self.RADIUS))
        if (self._appear_t >= 0.999 and self._state == "drag" and self._ann_tool is None
                and (self._mouse_inside or self._resize)):
            self._paint_handles(p, card)

    def _paint_handles(self, p, card):
        pts = {
            "tl": card.topLeft(), "tr": card.topRight(), "bl": card.bottomLeft(), "br": card.bottomRight(),
            "t": QPointF(card.center().x(), card.top()), "b": QPointF(card.center().x(), card.bottom()),
            "l": QPointF(card.left(), card.center().y()), "r": QPointF(card.right(), card.center().y()),
        }
        for name, pt in pts.items():
            active = name == self._hover_handle
            if name in ("tl", "tr", "bl", "br"):
                rad = 4.2 if active else 3.4
                p.setPen(QPen(theme.accent, 1.6))
                p.setBrush(theme.accent if active else QColor("#FFFFFF"))
                p.drawEllipse(pt, rad, rad)
            else:
                if name in ("l", "r"):
                    r = QRectF(pt.x() - 2.2, pt.y() - 9, 4.4, 18)
                else:
                    r = QRectF(pt.x() - 9, pt.y() - 2.2, 18, 4.4)
                p.setPen(QPen(theme.accent, 1.2))
                p.setBrush(theme.accent if active else QColor("#FFFFFF"))
                p.drawPath(rounded_path(r, 2.2))

    # ---------- 工具条/气泡跟随 ----------
    def moveEvent(self, e):
        super().moveEvent(e)
        self._follow()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._follow()

    def _follow(self):
        if not self.isVisible():
            return
        card = self._card_global()
        tb = self._toolbar
        bar = self._ann_bar
        below_bottom = card.bottom()
        hidden = self._state == "click" or self._appear_t < 0.999
        if hidden:
            if tb.isVisible():
                tb.hide()
            if bar.isVisible():
                bar.hide()
        else:
            avail = self._avail()
            tw, th = tb.width(), tb.height()
            tx = int(card.right()) - tw + 10
            ty = int(card.top()) - th - 6
            if ty < avail.top() + 4:
                ty = int(card.bottom()) + 6
                below_bottom = max(below_bottom, ty + th)
            tx = max(avail.left() + 4, min(tx, avail.right() - tw - 4))
            ty = max(avail.top() + 4, min(ty, avail.bottom() - th - 4))
            tb.move(tx, ty)
            if not tb.isVisible():
                tb.show()
            if self._ann_tool is not None:
                bw, bh = bar.width(), bar.height()
                bx = int(card.left()) + 10
                by = int(card.top()) - bh - 6
                if by < avail.top() + 4:
                    by = int(card.bottom()) + 6
                    if by == ty and bx + bw + 8 > tx:
                        by = ty + th + 4
                    below_bottom = max(below_bottom, by + bh)
                bx = max(avail.left() + 4, min(bx, avail.right() - bw - 4))
                by = max(avail.top() + 4, min(by, avail.bottom() - bh - 4))
                bar.move(bx, by)
                bar.raise_()
                if not bar.isVisible():
                    bar.show()
            elif bar.isVisible():
                bar.hide()
        if self._bubble.isVisible():
            extra = int(below_bottom - card.bottom()) if below_bottom > card.bottom() + 1 else 0
            self._bubble.reposition(card, extra)
            self._bubble.raise_()

    # ---------- 状态 ----------
    def set_state(self, state):
        if state not in ("drag", "lock", "click") or state == self._state:
            return
        self._state = state
        self._apply_click_through(state == "click")
        self._toolbar.set_locked(state == "lock")
        if state == "click":
            self._toolbar.hide()
            self._bubble.hide()
            self._ann_tool = None
            self._ann_draft = None
            self._ann_bar.hide()
            self._toolbar.set_annotating(False)
        self._selection = None if state == "click" else self._selection
        self._hover_handle = None
        if state == "drag":
            self.setCursor(Qt.CrossCursor if self._ann_tool is not None else Qt.OpenHandCursor)
        elif state == "lock":
            self.setCursor(Qt.ArrowCursor)
        self.update()
        self.state_changed.emit(self)
        self._follow()

    def toggle_lock(self):
        self.set_state("drag" if self._state == "lock" else "lock")

    def _apply_click_through(self, enabled):
        try:
            hwnd = int(self.winId())
            u = ctypes.windll.user32
            ex = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if enabled:
                ex |= WS_EX_TRANSPARENT | WS_EX_LAYERED
            else:
                ex &= ~WS_EX_TRANSPARENT
            u.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
        except Exception:  # noqa: BLE001
            pass

    # ---------- 鼠标命中 ----------
    def _handle_at(self, pos):
        if self._state != "drag":
            return None
        card = self._card_rect()
        pts = {
            "tl": card.topLeft(), "tr": card.topRight(), "bl": card.bottomLeft(), "br": card.bottomRight(),
            "t": QPointF(card.center().x(), card.top()), "b": QPointF(card.center().x(), card.bottom()),
            "l": QPointF(card.left(), card.center().y()), "r": QPointF(card.right(), card.center().y()),
        }
        for name, pt in pts.items():
            if abs(pos.x() - pt.x()) <= self.HANDLE and abs(pos.y() - pt.y()) <= self.HANDLE:
                return name
        return None

    def _word_at(self, pos):
        """命中文字：精确命中词框优先，其次在整行范围内容错（词间空隙、行间距也能选中最近的词）。"""
        if self._ann_tool is not None or not self._words or self._appear_t < 0.999:
            return -1
        card = self._card_rect()
        if not card.contains(pos):
            return -1
        for i in range(len(self._words)):
            if self._word_rect(i, card).adjusted(-2, -2, 2, 2).contains(pos):
                return i
        best = -1
        best_d = 1e9
        for i in range(len(self._words)):
            r = self._word_rect(i, card)
            pad_y = max(4.0, r.height() * 0.22)
            ex = r.adjusted(-5.0, -pad_y, 5.0, pad_y)
            if ex.contains(pos):
                d = abs(pos.x() - r.center().x())
                if d < best_d:
                    best_d = d
                    best = i
        return best

    def _nearest_word(self, pos):
        """拖选时鼠标略微滑出文字行，自动吸附到最近的词，避免选中中断。"""
        if not self._words:
            return -1
        card = self._card_rect()
        best = -1
        best_d = 1e9
        for i in range(len(self._words)):
            r = self._word_rect(i, card)
            dx = max(r.left() - pos.x(), 0.0, pos.x() - r.right())
            dy = max(r.top() - pos.y(), 0.0, pos.y() - r.bottom())
            d = dx * dx + dy * dy
            if d < best_d:
                best_d = d
                best = i
        return best if best_d <= 90.0 * 90.0 else -1

    def _apply_cursor(self, pos, handle=None):
        if self._state == "click":
            return
        if self._ann_tool is not None:
            self.setCursor(Qt.CrossCursor)
            return
        if handle is None and pos is not None:
            handle = self._handle_at(pos)
        if handle:
            cursors = {
                "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
                "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
                "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
                "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
            }
            self.setCursor(cursors.get(handle, Qt.ArrowCursor))
        elif pos is not None and self._word_at(pos) >= 0:
            self.setCursor(Qt.IBeamCursor)
        elif self._state == "drag":
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    # ---------- 鼠标事件 ----------
    def enterEvent(self, e):
        self._mouse_inside = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._mouse_inside = False
        self._hover_handle = None
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self.activateWindow()
        if self._toolbar.isVisible():
            self._toolbar.raise_()
        if self._bubble.isVisible():
            self._bubble.raise_()
        if e.button() == Qt.RightButton:
            self._show_menu(e.globalPos())
            return
        if e.button() != Qt.LeftButton:
            return
        pos = QPointF(e.pos())
        if self._ann_tool is not None:
            card = self._card_rect()
            if card.contains(pos):
                ix, iy = self._widget_to_img(pos, card)
                if self._ann_tool in ("rect", "mosaic"):
                    self._ann_draft = {"type": self._ann_tool, "x": ix, "y": iy, "w": 0.0, "h": 0.0}
                elif self._ann_tool == "arrow":
                    self._ann_draft = {"type": "arrow", "x1": ix, "y1": iy, "x2": ix, "y2": iy}
                elif self._ann_tool == "pen":
                    self._ann_draft = {"type": "pen", "pts": [(ix, iy)]}
                self.update()
            return
        handle = self._handle_at(pos)
        if handle:
            self._begin_resize(handle, e.globalPos())
            return
        idx = self._word_at(pos)
        if idx >= 0:
            self._sel_drag = {"anchor": idx}
            self._selection = (idx, idx)
            self.update()
            return
        if self._state == "drag":
            self._selection = None
            self._drag = {"offset": e.globalPos() - self.frameGeometry().topLeft()}
            self.setCursor(Qt.ClosedHandCursor)
            self.update()

    def mouseMoveEvent(self, e):
        pos = QPointF(e.pos())
        if self._ann_draft is not None and (e.buttons() & Qt.LeftButton):
            card = self._card_rect()
            ix, iy = self._widget_to_img(pos, card)
            d = self._ann_draft
            if d["type"] in ("rect", "mosaic"):
                d["w"], d["h"] = ix - d["x"], iy - d["y"]
            elif d["type"] == "arrow":
                d["x2"], d["y2"] = ix, iy
            elif d["type"] == "pen":
                lx, ly = d["pts"][-1]
                if abs(ix - lx) + abs(iy - ly) > 2.0 / max(0.2, self._scale):
                    d["pts"].append((ix, iy))
            self.update()
            return
        if self._drag is not None and (e.buttons() & Qt.LeftButton):
            gp = e.globalPos()
            self.move(gp - self._drag["offset"])
            near = gp.y() <= self._avail().top() + 90
            if near != self._rope_prev:
                self._rope_prev = near
                self.rope_preview.emit(self, near)
            return
        if self._resize is not None and (e.buttons() & Qt.LeftButton):
            self._do_resize(e.globalPos())
            return
        if self._sel_drag is not None and (e.buttons() & Qt.LeftButton):
            idx = self._word_at(pos)
            if idx < 0:
                idx = self._nearest_word(pos)
            if idx >= 0:
                sel = (self._sel_drag["anchor"], idx)
                if sel != self._selection:
                    self._selection = sel
                    self.update()
            return
        handle = self._handle_at(pos)
        if handle != self._hover_handle:
            self._hover_handle = handle
            self.update()
        self._apply_cursor(pos, handle)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self._ann_draft is not None:
            d = self._ann_draft
            self._ann_draft = None
            ok = False
            if d["type"] in ("rect", "mosaic"):
                x, y, w, h = d["x"], d["y"], d["w"], d["h"]
                if w < 0:
                    x, w = x + w, -w
                if h < 0:
                    y, h = y + h, -h
                if w >= 4 and h >= 4:
                    d = {"type": d["type"], "x": x, "y": y, "w": w, "h": h}
                    ok = True
            elif d["type"] == "arrow":
                if math.hypot(d["x2"] - d["x1"], d["y2"] - d["y1"]) >= 5:
                    ok = True
            elif d["type"] == "pen":
                ok = len(d["pts"]) >= 2
            if ok:
                self._annotations.append(d)
                self._ann_bar.set_can_undo(True)
            self.update()
            return
        if self._sel_drag is not None:
            self._sel_drag = None
            self._copy_selection(announce=True)
            self._apply_cursor(QPointF(e.pos()))
            return
        if self._resize is not None:
            self._resize = None
            self._follow()
            return
        if self._drag is not None:
            self._drag = None
            if self._rope_prev:
                self._rope_prev = False
                self.rope_preview.emit(self, False)
                self.hang_requested.emit(self, e.globalPos())
                return
            self.setCursor(Qt.OpenHandCursor)
            self._follow()

    def mouseDoubleClickEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        idx = self._word_at(QPointF(e.pos()))
        if idx < 0:
            return
        line = self._words[idx].get("line", 0)
        a = idx
        while a > 0 and self._words[a - 1].get("line", 0) == line:
            a -= 1
        b = idx
        while b + 1 < len(self._words) and self._words[b + 1].get("line", 0) == line:
            b += 1
        self._selection = (a, b)
        self.update()
        self._copy_selection(announce=True)

    def wheelEvent(self, e):
        if self._state == "click":
            return
        step = 1.1 if e.angleDelta().y() > 0 else 1 / 1.1
        old = self._scale
        new = clamp(old * step, 0.15, 5.0)
        if abs(new - old) < 1e-4:
            return
        card = self._card_rect()
        gp = e.globalPos()
        fx = (gp.x() - card.x()) / max(1.0, card.width())
        fy = (gp.y() - card.y()) / max(1.0, card.height())
        self._scale = new
        self._apply_size()
        new_card = self._card_rect()
        gx = gp.x() - fx * new_card.width()
        gy = gp.y() - fy * new_card.height()
        self.move(int(round(gx)) - self.PAD, int(round(gy)) - self.PAD)
        self.update()
        self._follow()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            if self._ann_tool is not None:
                self.toggle_annotate(False)
            elif self._selection:
                self._selection = None
                self.update()
            else:
                self.close()

    # ---------- 标注 ----------
    def set_annotate_tool(self, tool):
        if self._ann_tool is None or tool not in ("rect", "arrow", "pen", "mosaic"):
            return
        self._ann_tool = tool
        self._ann_draft = None
        self._ann_bar.set_tool(tool)
        self.setCursor(Qt.CrossCursor)
        self.update()

    def toggle_annotate(self, active=None):
        if self._state == "click":
            return
        if active is None:
            active = self._ann_tool is None
        if active:
            self._ann_tool = "rect"
            self._ann_draft = None
            self._selection = None
            self._toolbar.set_annotating(True)
            self._ann_bar.set_tool("rect")
            self._ann_bar.set_can_undo(bool(self._annotations))
            self._ann_bar.show()
            self._ann_bar.raise_()
            self.setCursor(Qt.CrossCursor)
            self._follow()
            self.update()
        else:
            self._ann_tool = None
            self._ann_draft = None
            self._toolbar.set_annotating(False)
            self._ann_bar.hide()
            self._apply_cursor(QPointF(self.mapFromGlobal(QCursor.pos())))
            self.update()

    def undo_annotation(self):
        if self._annotations:
            self._annotations.pop()
            self._ann_bar.set_can_undo(bool(self._annotations))
            self.update()

    # ---------- 缩放 ----------
    def _begin_resize(self, handle, gp):
        self._resize = {
            "h": handle, "gp": QPoint(gp), "card": QRectF(self._card_global()),
            "scale": self._scale, "lw": self._lw, "lh": self._lh,
        }

    def _do_resize(self, gp):
        r = self._resize
        h = r["h"]
        dx = gp.x() - r["gp"].x()
        dy = gp.y() - r["gp"].y()
        c0 = r["card"]
        lw, lh = r["lw"], r["lh"]
        w, hh = c0.width(), c0.height()
        cands = []
        if "r" in h:
            cands.append((w + dx) / lw)
        if "l" in h:
            cands.append((w - dx) / lw)
        if "b" in h:
            cands.append((hh + dy) / lh)
        if "t" in h:
            cands.append((hh - dy) / lh)
        if not cands:
            return
        if len(cands) == 2:
            s = cands[0] if abs(cands[0] - r["scale"]) >= abs(cands[1] - r["scale"]) else cands[1]
        else:
            s = cands[0]
        s = clamp(s, 0.15, 5.0)
        s = max(s, self.MIN_DISPLAY / max(lw, 1.0), self.MIN_DISPLAY / max(lh, 1.0))
        nw, nh = lw * s, lh * s
        if "l" in h:
            x = c0.right() - nw
        elif "r" in h:
            x = c0.x()
        else:
            x = c0.center().x() - nw / 2.0
        if "t" in h:
            y = c0.bottom() - nh
        elif "b" in h:
            y = c0.y()
        else:
            y = c0.center().y() - nh / 2.0
        self._scale = s
        self._apply_size()
        self.move(int(round(x)) - self.PAD, int(round(y)) - self.PAD)
        self.update()
        self._follow()

    # ---------- 选字 ----------
    def _selection_text(self):
        if not self._selection or not self._words:
            return ""
        a, b = sorted(self._selection)
        a = max(0, a)
        b = min(len(self._words) - 1, b)
        if a > b:
            return ""
        parts = []
        buf = []
        cur_line = None
        for w in self._words[a:b + 1]:
            ln = w.get("line", 0)
            if cur_line is None or ln == cur_line:
                buf.append(w["text"])
                cur_line = ln
            else:
                parts.append(join_words(buf))
                buf = [w["text"]]
                cur_line = ln
        if buf:
            parts.append(join_words(buf))
        return "\n".join(parts)

    def _copy_selection(self, announce=False):
        text = self._selection_text()
        if not text:
            return
        QApplication.clipboard().setText(text)
        if announce:
            n = len(text.replace("\n", "").replace(" ", ""))
            self.toast("已复制 %d 个字" % n)

    def copy_all_text(self):
        text = self._text or self._selection_text()
        if not text and self._words:
            text = join_words([w["text"] for w in self._words])
        if not text:
            self.toast("没有可复制的文字")
            return
        QApplication.clipboard().setText(text)
        self.toast("已复制全部文字")

    def set_words(self, words, text=""):
        self._words = list(words or [])
        if text:
            self._text = text
        self.update()

    def set_text(self, text):
        self._text = text or ""

    def refresh_theme(self):
        self.update()
        self._toolbar.update()
        self._ann_bar.update()
        self._bubble.update()

    def toast(self, text):
        if self._toast is None:
            self._toast = Toast(self)
        self._toast.show_text(text, self._card_global())

    # ---------- 翻译展示 ----------
    def begin_translate(self, stage="ocr"):
        self._toolbar.set_busy(True)
        self._bubble.show_loading(stage)
        self._follow()

    def set_translate_stage(self, stage):
        self._bubble.set_stage(stage)
        self._follow()

    def show_translation(self, original, translated, direction):
        self._toolbar.set_busy(False)
        self._original = original or ""
        self._translated = translated or ""
        if self._overlay_text is not None:
            self._overlay_text = self._translated
            self.update()
        self._bubble.show_result(original, translated, direction)
        self._follow()

    def show_translation_error(self, title, message):
        self._toolbar.set_busy(False)
        self._bubble.show_error(title, message)
        self._follow()

    def show_selection_translation(self, source, translated, direction):
        self._bubble.show_selection(source, translated, direction)
        self._follow()

    # ---------- 右键菜单 ----------
    def _show_menu(self, gp):
        menu = style_menu(QMenu(self))
        act_copy = menu.addAction("复制图片")
        act_copy.triggered.connect(lambda: self.copy_requested.emit(self))
        act_save = menu.addAction("保存图片")
        act_save.triggered.connect(lambda: self.save_requested.emit(self))
        menu.addSeparator()
        has_text = bool(self._text or self._words)
        act_all = menu.addAction("复制全部文字")
        act_all.setEnabled(has_text)
        act_all.triggered.connect(self.copy_all_text)
        sel_text = self._selection_text()
        act_csel = menu.addAction("复制选中文字")
        act_csel.setEnabled(bool(sel_text))
        act_csel.triggered.connect(lambda: self._copy_selection(announce=True))
        act_tsel = menu.addAction("翻译选中文字")
        act_tsel.setEnabled(bool(sel_text))
        act_tsel.triggered.connect(lambda: self.selection_translate_requested.emit(self, sel_text))
        act_tr = menu.addAction("翻译全文")
        act_tr.triggered.connect(lambda: self.translate_requested.emit(self))
        menu.addSeparator()
        act_ann = menu.addAction("退出标注" if self._ann_tool is not None else "标注图片")
        act_ann.setEnabled(self._state != "click")
        act_ann.triggered.connect(lambda: self.toggle_annotate())
        if self._annotations:
            act_undo = menu.addAction("撤销上一笔标注")
            act_undo.triggered.connect(self.undo_annotation)
        act_ov = menu.addAction("取消译文覆盖" if self._overlay_text is not None else "用译文覆盖原文")
        act_ov.setEnabled(self._overlay_text is not None or bool(self._translated))
        act_ov.triggered.connect(lambda: self.toggle_overlay_translation())
        menu.addSeparator()
        act_lock = menu.addAction("解锁位置" if self._state == "lock" else "锁定位置")
        act_lock.triggered.connect(self.toggle_lock)
        act_ct = menu.addAction("鼠标穿透")
        act_ct.setEnabled(self._state != "click")
        act_ct.triggered.connect(lambda: self.set_state("click"))
        act_hang = menu.addAction("挂到晾衣绳")
        act_hang.setEnabled(self._state != "click")
        act_hang.triggered.connect(lambda: self.hang_requested.emit(self, self._card_global().center().toPoint()))
        menu.addSeparator()
        act_close = menu.addAction("关闭")
        act_close.triggered.connect(self.close)
        menu.exec_(gp)

    # ---------- 关闭 ----------
    def closeEvent(self, event):
        self.rope_preview.emit(self, False)
        for w in (self._toolbar, self._ann_bar, self._bubble, self._toast):
            if w is not None:
                try:
                    w.close()
                    w.deleteLater()
                except RuntimeError:
                    pass
        self.closed.emit(self)
        super().closeEvent(event)
