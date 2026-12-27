# -*- coding: utf-8 -*-
"""翻译结果浮窗：加载动效、原文/译文卡片、复制/保存/钉图操作与友好错误提示。"""
from PyQt5.QtCore import QEvent, QPoint, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .capture import force_foreground
from .ui.theme import SHADOW_MARGIN, hexa, theme
from .ui.widgets import Card, FramelessPanel, IconButton, SoftButton, Spinner, label

MAX_DISPLAY_CHARS = 600
DIRECTION_TEXT = {"en-zh": "英 → 中", "zh-en": "中 → 英"}


def _clip_text(text):
    text = text or ""
    if len(text) <= MAX_DISPLAY_CHARS:
        return text
    return text[:MAX_DISPLAY_CHARS].rstrip() + "…"


class ResultWindow(FramelessPanel):
    translate_requested = pyqtSignal()
    save_requested = pyqtSignal()
    pin_requested = pyqtSignal()
    closed = pyqtSignal()

    WINDOW_WIDTH = 464

    def __init__(self):
        super().__init__(None, always_on_top=True)
        self.RADIUS = 18
        self._state = None
        self._anchor = None
        self._pixmap = None
        self._item_id = None
        self._original = ""
        self._translated = ""
        self._direction = ""
        self._body = None
        self._stage_label = None
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._clear_notice)
        self.setFixedWidth(self.WINDOW_WIDTH)

        root = QVBoxLayout(self)
        m = SHADOW_MARGIN
        root.setContentsMargins(m + 20, m + 14, m + 20, m + 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        self._title = label("翻译结果", 13, theme.text, bold=True)
        header.addWidget(self._title)
        self._chip = QLabel("")
        self._chip.setFont(theme.font(11, QFont.Medium))
        self._chip.setAlignment(Qt.AlignCenter)
        self._chip.setVisible(False)
        header.addWidget(self._chip)
        header.addStretch(1)
        close_btn = IconButton("close", size=26)
        close_btn.clicked.connect(self.close)
        header.addWidget(close_btn)
        root.addLayout(header)

        self._notice = label("", 12, theme.success, wrap=True)
        self._notice.setVisible(False)
        root.addWidget(self._notice)

        QApplication.instance().installEventFilter(self)

    # ---------- 对外接口 ----------
    def show_loading(self, pixmap, anchor, item_id):
        self._pixmap = pixmap
        self._anchor = anchor
        self._item_id = item_id
        self._original = self._translated = self._direction = ""
        self._clear_notice()
        self._chip.setVisible(False)
        self._enter_loading()
        self._present()

    def show_idle(self, pixmap, anchor, item_id):
        self._pixmap = pixmap
        self._anchor = anchor
        self._item_id = item_id
        self._original = self._translated = self._direction = ""
        self._clear_notice()
        self._title.setText("截图完成")
        self._set_chip("%d × %d" % (pixmap.width() / max(1.0, pixmap.devicePixelRatio()),
                                    pixmap.height() / max(1.0, pixmap.devicePixelRatio())))
        self._set_body(self._build_idle())
        self._state = "idle"
        self._present()

    def begin_loading(self):
        self._clear_notice()
        self._chip.setVisible(False)
        self._enter_loading()
        self._reposition()

    def set_stage(self, stage):
        if self._state != "loading":
            return
        text = "正在识别文字…" if stage == "ocr" else "正在翻译…"
        if self._stage_label is not None:
            try:
                self._stage_label.setText(text)
            except RuntimeError:
                pass

    def show_result(self, original, translated, direction, pixmap=None, anchor=None, item_id=None):
        if pixmap is not None:
            self._pixmap = pixmap
        if anchor is not None:
            self._anchor = anchor
        if item_id is not None:
            self._item_id = item_id
        self._original, self._translated, self._direction = original, translated, direction
        self._clear_notice()
        self._title.setText("翻译结果")
        self._set_chip(DIRECTION_TEXT.get(direction, ""))
        self._set_body(self._build_result())
        self._state = "result"
        self._present()

    def show_error(self, title, message, original="", pixmap=None, anchor=None, item_id=None):
        if pixmap is not None:
            self._pixmap = pixmap
        if anchor is not None:
            self._anchor = anchor
        if item_id is not None:
            self._item_id = item_id
        self._original = original or ""
        self._translated = ""
        self._direction = ""
        self._clear_notice()
        self._title.setText("翻译结果")
        self._chip.setVisible(False)
        self._set_body(self._build_error(title, message))
        self._state = "error"
        self._present()

    def set_notice(self, text, error=False, auto_clear=True):
        self._notice.setText(text)
        self._notice.setStyleSheet("color: %s; background: transparent;" % (theme.danger if error else theme.success).name())
        self._notice.setVisible(True)
        if auto_clear:
            self._notice_timer.start(4000)
        self._reposition()

    def refresh_theme(self):
        if self._chip.isVisible():
            self._style_chip()
        self.update()

    def item_id(self):
        return self._item_id

    # ---------- 内部构建 ----------
    def _enter_loading(self):
        self._title.setText("翻译结果")
        self._set_body(self._build_loading())
        self._state = "loading"

    def _set_chip(self, text):
        if not text:
            self._chip.setVisible(False)
            return
        self._chip.setText("  %s  " % text)
        self._style_chip()
        self._chip.setVisible(True)

    def _style_chip(self):
        self._chip.setStyleSheet(
            "QLabel { background: %s; color: %s; border-radius: 8px; padding: 2px 6px; }"
            % (hexa(theme.accent, 0.12), theme.accent_dark(0.25).name())
        )

    def _set_body(self, widget):
        self._stage_label = None
        if self._body is not None:
            try:
                self.layout().removeWidget(self._body)
                self._body.deleteLater()
            except RuntimeError:
                pass
        self._body = widget
        self.layout().insertWidget(1, widget)

    def _text_card(self, title, text, px, color, accent=False):
        fill = theme.accent_tint(0.93) if accent else theme.surface_alt
        border = theme.accent_soft(0.32) if accent else None
        card = Card(radius=14, fill=fill, border=border)
        v = QVBoxLayout(card)
        v.setContentsMargins(14, 10, 14, 12)
        v.setSpacing(4)
        v.addWidget(label(title, 11, theme.text_tertiary))
        body = label(text, px, color, wrap=True, selectable=True)
        body.setTextFormat(Qt.PlainText)
        v.addWidget(body)
        return card

    def _build_loading(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(2, 10, 2, 10)
        h.setSpacing(12)
        sp = Spinner(size=22)
        sp.start()
        lb = label("正在识别文字…", 13, theme.text_secondary)
        self._stage_label = lb
        h.addWidget(sp)
        h.addWidget(lb, 1)
        return w

    def _build_result(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addWidget(self._text_card("原文", _clip_text(self._original), 13, theme.text_secondary))
        v.addWidget(self._text_card("译文", _clip_text(self._translated), 15, theme.text, accent=True))
        row = QHBoxLayout()
        row.setSpacing(8)
        b_trans = SoftButton("复制译文", "primary")
        b_trans.clicked.connect(lambda: self._copy(self._translated, b_trans))
        b_orig = SoftButton("复制原文", "secondary")
        b_orig.clicked.connect(lambda: self._copy(self._original, b_orig))
        b_save = SoftButton("保存图片", "secondary")
        b_save.clicked.connect(self.save_requested.emit)
        b_pin = SoftButton("钉图", "secondary")
        b_pin.clicked.connect(self.pin_requested.emit)
        row.addWidget(b_trans)
        row.addWidget(b_orig)
        row.addStretch(1)
        row.addWidget(b_save)
        row.addWidget(b_pin)
        v.addLayout(row)
        return w

    def _build_error(self, title, message):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        if self._original:
            v.addWidget(self._text_card("原文", _clip_text(self._original), 13, theme.text_secondary))
        danger_bg = QColor(theme.danger)
        danger_bg.setAlphaF(0.08)
        danger_border = QColor(theme.danger)
        danger_border.setAlphaF(0.26)
        card = Card(radius=14, fill=danger_bg, border=danger_border)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(14, 12, 14, 12)
        cv.setSpacing(4)
        cv.addWidget(label(title, 13, theme.danger, bold=True))
        msg = label(message, 13, theme.text_secondary, wrap=True)
        msg.setTextFormat(Qt.PlainText)
        cv.addWidget(msg)
        v.addWidget(card)
        row = QHBoxLayout()
        row.addStretch(1)
        b_retry = SoftButton("重试", "primary", small=True)
        b_retry.clicked.connect(self.translate_requested.emit)
        row.addWidget(b_retry)
        v.addLayout(row)
        return w

    def _build_idle(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addWidget(label("已截取选区。点击「识别并翻译」开始本地识别与翻译。", 13, theme.text_secondary, wrap=True))
        row = QHBoxLayout()
        row.setSpacing(8)
        b_trans = SoftButton("识别并翻译", "primary")
        b_trans.clicked.connect(self.translate_requested.emit)
        b_copy = SoftButton("复制图片", "secondary")
        b_copy.clicked.connect(lambda: self._copy_image(b_copy))
        b_save = SoftButton("保存图片", "secondary")
        b_save.clicked.connect(self.save_requested.emit)
        b_pin = SoftButton("钉图", "secondary")
        b_pin.clicked.connect(self.pin_requested.emit)
        row.addWidget(b_trans)
        row.addStretch(1)
        row.addWidget(b_copy)
        row.addWidget(b_save)
        row.addWidget(b_pin)
        v.addLayout(row)
        return w

    # ---------- 行为 ----------
    def _flash(self, button, text):
        try:
            original = button.property("_orig_text") or button.text()
            button.setProperty("_orig_text", original)
            button.setText(text)
        except RuntimeError:
            return
        QTimer.singleShot(1200, lambda: self._restore_button(button))

    @staticmethod
    def _restore_button(button):
        try:
            orig = button.property("_orig_text")
            if orig:
                button.setText(orig)
        except RuntimeError:
            pass

    def _copy(self, text, button):
        QApplication.clipboard().setText(text or "")
        self._flash(button, "已复制")

    def _copy_image(self, button):
        if self._pixmap is not None:
            QApplication.clipboard().setPixmap(self._pixmap)
        self._flash(button, "已复制")

    def _clear_notice(self):
        self._notice_timer.stop()
        self._notice.setVisible(False)

    def _present(self):
        self.show()
        self._reposition()
        self.raise_()
        self.activateWindow()
        force_foreground(self)

    def _reposition(self):
        self.layout().activate()
        self.adjustSize()
        w, h = self.width(), self.height()
        m = SHADOW_MARGIN
        card_w, card_h = w - 2 * m, h - 2 * m
        if self._anchor is not None:
            screen = QApplication.screenAt(self._anchor.center()) or QApplication.primaryScreen()
        else:
            screen = QApplication.primaryScreen()
        avail = screen.availableGeometry()
        if self._anchor is not None:
            a = self._anchor
            x_card = a.left()
            y_card = a.bottom() + 10
            if y_card + card_h > avail.bottom() - 8:
                y_card = a.top() - 10 - card_h
            if y_card < avail.top() + 8:
                y_card = avail.top() + 8
        else:
            x_card = avail.center().x() - card_w // 2
            y_card = avail.center().y() - card_h // 2 - 30
        x_card = max(avail.left() + 8, min(x_card, avail.right() - card_w - 8))
        y_card = max(avail.top() + 8, min(y_card, avail.bottom() - card_h - 8))
        self.move(int(x_card - m), int(y_card - m))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()

    def eventFilter(self, _obj, event):
        if self.isVisible() and event.type() == QEvent.MouseButtonPress:
            gp = event.globalPos()
            if not self.frameGeometry().contains(gp):
                self.close()
        return False

    def closeEvent(self, event):
        self._clear_notice()
        self.closed.emit()
        super().closeEvent(event)
