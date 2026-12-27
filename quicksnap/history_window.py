# -*- coding: utf-8 -*-
"""截图历史面板：搜索、重新查看、钉图、复制、删除与回收站找回。"""
import time

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPixmap
from PyQt5.QtWidgets import (QApplication, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit,
                             QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from .ui.theme import SHADOW_MARGIN, hexa, theme
from .ui.widgets import (Card, ConfirmDialog, FramelessPanel, SegmentedControl, SoftButton,
                         TitleBar, label, rounded_pixmap)

DIRECTION_TEXT = {"en-zh": "英 → 中", "zh-en": "中 → 英"}
THUMB_W, THUMB_H = 104, 70


def _elide(text, n):
    text = (text or "").replace("\n", " ").strip()
    return text if len(text) <= n else text[:n].rstrip() + "…"


class HistoryRow(Card):
    """单条历史记录卡片。"""

    def __init__(self, item, thumb, handlers, parent=None):
        super().__init__(parent, radius=14, fill=theme.surface_alt)
        self.item = item
        self._handlers = handlers
        self.setFixedHeight(94)

        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(12)

        thumb_lb = QLabel()
        thumb_lb.setFixedSize(THUMB_W, THUMB_H)
        thumb_lb.setPixmap(thumb)
        thumb_lb.setAlignment(Qt.AlignCenter)
        thumb_lb.setStyleSheet("background: transparent;")
        h.addWidget(thumb_lb)

        v = QVBoxLayout()
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(6)
        ts = time.strftime("%m-%d %H:%M", time.localtime(item.created_at))
        top.addWidget(label(ts, 11, theme.text_tertiary))
        if item.direction:
            chip = QLabel(" %s " % DIRECTION_TEXT.get(item.direction, ""))
            chip.setFont(theme.font_bold(10))
            chip.setStyleSheet("color: %s; background: %s; border-radius: 6px; padding: 1px 3px;"
                               % (theme.accent_dark(0.25).name(), hexa(theme.accent, 0.12)))
            top.addWidget(chip)
        top.addStretch(1)
        v.addLayout(top)
        orig = item.ocr_text.strip() if item.ocr_text else "（未识别到文字）"
        trans = item.translated_text.strip() if item.translated_text else ""
        # 文本过长时收缩而不是把右侧操作按钮挤出可视区域
        orig_lb = label(_elide(orig, 40), 12, theme.text_secondary)
        orig_lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        v.addWidget(orig_lb)
        if trans:
            trans_lb = label(_elide(trans, 42), 13, theme.text)
        else:
            trans_lb = label("—", 13, theme.text_tertiary)
        trans_lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        v.addWidget(trans_lb)
        h.addLayout(v, 1)

        btns = QVBoxLayout()
        btns.setContentsMargins(0, 0, 0, 0)
        btns.setSpacing(6)
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        row2 = QHBoxLayout()
        row2.setSpacing(6)
        if item.deleted:
            b_restore = SoftButton("恢复", "secondary", small=True)
            b_restore.clicked.connect(lambda: handlers["restore"](item))
            b_pin = SoftButton("钉图", "ghost", small=True)
            b_pin.clicked.connect(lambda: handlers["pin"](item))
            b_purge = SoftButton("彻底删除", "danger", small=True)
            b_purge.clicked.connect(lambda: handlers["purge"](item))
            row1.addWidget(b_restore)
            row1.addWidget(b_pin)
            row2.addWidget(b_purge)
        else:
            b_pin = SoftButton("钉图", "ghost", small=True)
            b_pin.clicked.connect(lambda: handlers["pin"](item))
            self._copy_btn = SoftButton("复制译文" if item.translated_text else "复制原文", "ghost", small=True)
            self._copy_btn.clicked.connect(self._copy)
            b_del = SoftButton("删除", "danger", small=True)
            b_del.clicked.connect(lambda: handlers["delete"](item))
            row1.addWidget(b_pin)
            row1.addWidget(self._copy_btn)
            row2.addWidget(b_del)
        btns.addLayout(row1)
        btns.addLayout(row2)
        btns.addStretch(1)
        h.addLayout(btns)

    def _copy(self):
        text = self.item.translated_text or self.item.ocr_text
        QApplication.clipboard().setText(text or "")
        btn = self._copy_btn
        btn.setText("已复制")
        QTimer.singleShot(1200, lambda: self._restore_copy_btn())

    def _restore_copy_btn(self):
        try:
            self._copy_btn.setText("复制译文" if self.item.translated_text else "复制原文")
        except RuntimeError:
            pass

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._handlers["open"](self.item)


class HistoryWindow(FramelessPanel):
    pin_requested = pyqtSignal(object, object)  # (HistoryItem, QPixmap)
    open_requested = pyqtSignal(object)         # HistoryItem

    def __init__(self, store, parent=None):
        super().__init__(parent, always_on_top=False, tool=True)
        self.RADIUS = 18
        self.store = store
        self._trash = False
        self._query = ""
        self._thumbs = {}
        self._placed = False
        self.setFixedSize(840, 630)

        root = QVBoxLayout(self)
        m = SHADOW_MARGIN
        root.setContentsMargins(m + 22, m + 16, m + 22, m + 18)
        root.setSpacing(12)
        root.addWidget(TitleBar("截图历史", self, subtitle="本地保存 · 删除后可在回收站找回"))

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self._tabs = SegmentedControl([("all", "全部"), ("trash", "回收站")], "all")
        self._tabs.setFixedWidth(210)
        self._tabs.changed.connect(self._on_tab)
        toolbar.addWidget(self._tabs)
        toolbar.addStretch(1)
        self._search = QLineEdit()
        self._search.setPlaceholderText("搜索原文或译文…")
        self._search.setClearButtonEnabled(True)
        self._search.setFixedWidth(250)
        self._search.setFixedHeight(34)
        self._search.setFont(theme.font(13))
        self._search.textChanged.connect(self._on_search)
        toolbar.addWidget(self._search)
        root.addLayout(toolbar)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.viewport().setStyleSheet("background: transparent;")
        self._list_host = QWidget()
        self._list_host.setStyleSheet("background: transparent;")
        self._list = QVBoxLayout(self._list_host)
        self._list.setContentsMargins(0, 0, 4, 0)
        self._list.setSpacing(8)
        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self._hint = label("", 12, theme.text_tertiary)
        footer.addWidget(self._hint)
        footer.addStretch(1)
        self._btn_restore_all = SoftButton("全部恢复", "secondary", small=True)
        self._btn_restore_all.clicked.connect(self._restore_all)
        self._btn_empty = SoftButton("清空回收站", "danger", small=True)
        self._btn_empty.clicked.connect(self._empty_trash)
        self._btn_clear = SoftButton("清空历史", "danger", small=True)
        self._btn_clear.clicked.connect(self._clear_history)
        footer.addWidget(self._btn_restore_all)
        footer.addWidget(self._btn_empty)
        footer.addWidget(self._btn_clear)
        root.addLayout(footer)

        self._handlers = {
            "pin": self._on_pin,
            "open": self._on_open,
            "delete": self._on_delete,
            "restore": self._on_restore,
            "purge": self._on_purge,
        }

    # ---------- 显示 ----------
    def show_window(self):
        self.refresh()
        if not self._placed:
            scr = QApplication.primaryScreen().availableGeometry()
            self.move(scr.center().x() - self.width() // 2, scr.center().y() - self.height() // 2)
            self._placed = True
        self.show()
        self.raise_()
        self.activateWindow()

    def refresh_theme(self):
        self.update()

    # ---------- 列表 ----------
    def _thumb_for(self, item):
        pm = self._thumbs.get(item.id)
        if pm is None:
            src = QPixmap(str(self.store.image_path(item)))
            if src.isNull():
                pm = QPixmap(THUMB_W, THUMB_H)
                pm.fill(QColor(theme.surface_hover))
            else:
                pm = rounded_pixmap(src, THUMB_W, THUMB_H, 9, bg=theme.surface_hover)
            if len(self._thumbs) > 600:
                self._thumbs.clear()
            self._thumbs[item.id] = pm
        return pm

    def refresh(self):
        active, trash = self.store.counts()
        self._tabs.set_label("all", "全部 %d" % active)
        self._tabs.set_label("trash", "回收站 %d" % trash)
        items = self.store.list(deleted=self._trash, query=self._query)

        while self._list.count():
            it = self._list.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

        if not items:
            self._list.addStretch(1)
            if self._query.strip():
                title, sub = "没有找到匹配的记录", "换个关键词试试，搜索会同时匹配原文和译文。"
            elif self._trash:
                title, sub = "回收站是空的", "删除的记录会先放到这里，30 天内都可以找回。"
            else:
                title, sub = "还没有截图记录", "按快捷键或点击托盘图标开始第一次截图翻译。"
            t = label(title, 14, theme.text_secondary, bold=True)
            t.setAlignment(Qt.AlignCenter)
            s = label(sub, 12, theme.text_tertiary)
            s.setAlignment(Qt.AlignCenter)
            self._list.addWidget(t)
            self._list.addSpacing(2)
            self._list.addWidget(s)
            self._list.addStretch(2)
        else:
            for idx, item in enumerate(items):
                row = HistoryRow(item, self._thumb_for(item), self._handlers)
                self._list.addWidget(row)
                if idx < 12:
                    self._fade_in(row, idx)
            self._list.addStretch(1)

        if self._trash:
            self._hint.setText("回收站 %d 条 · 超过 30 天自动清理" % trash)
            self._btn_restore_all.setVisible(trash > 0)
            self._btn_empty.setVisible(True)
            self._btn_empty.setEnabled(trash > 0)
            self._btn_clear.setVisible(False)
        else:
            self._hint.setText("共 %d 条 · 删除的记录会移入回收站，30 天内可找回" % active)
            self._btn_restore_all.setVisible(False)
            self._btn_empty.setVisible(False)
            self._btn_clear.setVisible(True)
            self._btn_clear.setEnabled(active > 0)

    @staticmethod
    def _fade_in(row, index):
        """列表项渐入并轻微上浮，形成错落感。"""
        eff = QGraphicsOpacityEffect(row)
        eff.setOpacity(0.0)
        row.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", row)
        anim.setDuration(240)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        QTimer.singleShot(index * 24, anim.start)

    # ---------- 交互 ----------
    def _on_tab(self, key):
        self._trash = key == "trash"
        self.refresh()

    def _on_search(self, text):
        self._query = text or ""
        self.refresh()

    def _on_pin(self, item):
        pm = QPixmap(str(self.store.image_path(item)))
        if pm.isNull():
            return
        self.pin_requested.emit(item, pm)

    def _on_open(self, item):
        self.open_requested.emit(item)

    def _on_delete(self, item):
        self.store.soft_delete(item.id)
        self.refresh()

    def _on_restore(self, item):
        self.store.restore(item.id)
        self.refresh()

    def _on_purge(self, item):
        if ConfirmDialog.ask(self, "彻底删除", "这张截图和对应的文字记录将被永久删除，无法恢复。", "彻底删除"):
            self.store.purge(item.id)
            self._thumbs.pop(item.id, None)
            self.refresh()

    def _restore_all(self):
        self.store.restore_all()
        self.refresh()

    def _empty_trash(self):
        if ConfirmDialog.ask(self, "清空回收站", "回收站中的截图和文字记录将被永久删除，无法恢复。", "清空回收站"):
            self.store.empty_trash()
            self._thumbs.clear()
            self.refresh()

    def _clear_history(self):
        if ConfirmDialog.ask(self, "清空历史", "所有截图会先移入回收站，30 天内仍可在回收站找回。", "移入回收站", danger=False):
            self.store.soft_delete_all()
            self.refresh()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
