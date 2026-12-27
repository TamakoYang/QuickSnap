# -*- coding: utf-8 -*-
"""设置面板：快捷键、框选后行为、翻译方向、保存文件夹、历史保留、主题色与底纹图案。"""
from pathlib import Path

from PyQt5.QtCore import QPoint, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QAbstractButton, QColorDialog, QFileDialog, QHBoxLayout, QLabel,
                             QLayout, QScrollArea, QVBoxLayout, QWidget)

from . import __version__
from .config import data_dir, models_dir
from .hotkey import combo_from_key_event
from .resources import pattern_tile
from .ui.shapes import paint_card
from .ui.theme import ACCENT_PRESETS, PATTERNS, SHADOW_MARGIN, theme
from .ui.widgets import (Card, FramelessPanel, SegmentedControl, SoftButton, TitleBar,
                         ToggleSwitch, label)


def _elide_path(path, max_chars=36):
    s = str(path)
    if len(s) <= max_chars:
        return s
    head = max_chars // 3
    tail = max_chars - head - 1
    return s[:head] + "…" + s[-tail:]


class SwatchButton(QAbstractButton):
    def __init__(self, color, parent=None, size=30):
        super().__init__(parent)
        self._color = QColor(color)
        self._selected = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(color)

    def set_selected(self, value):
        self._selected = bool(value)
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
        outer = QRectF(3, 3, self.width() - 6, self.height() - 6)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(outer)
        if self._selected:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(theme.text, 1.6))
            p.drawEllipse(outer.adjusted(-2, -2, 2, 2))
            p.setPen(QPen(QColor("#FFFFFF"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = self.rect().center()
            p.drawPolyline(QPoint(c.x() - 4, c.y()), QPoint(c.x() - 1, c.y() + 3), QPoint(c.x() + 4, c.y() - 3))
        elif self.underMouse():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(0, 0, 0, 46), 1.2))
            p.drawEllipse(outer.adjusted(-2, -2, 2, 2))


class PatternButton(QAbstractButton):
    def __init__(self, kind, text, parent=None):
        super().__init__(parent)
        self.kind = kind
        self._text = text
        self._selected = False
        self.setFixedSize(78, 64)
        self.setCursor(Qt.PointingHandCursor)

    def set_selected(self, value):
        self._selected = bool(value)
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
        rect = QRectF(4, 2, self.width() - 8, 40)
        border = theme.accent if self._selected else (theme.border_strong if self.underMouse() else theme.border)
        paint_card(p, rect, 10, theme.surface_alt, border=border, border_width=2.0 if self._selected else 1.0,
                   pattern=pattern_tile(self.kind))
        p.setPen(theme.accent_dark(0.22) if self._selected else theme.text_secondary)
        p.setFont(theme.font_bold(11) if self._selected else theme.font(11))
        p.drawText(QRectF(0, 44, self.width(), 18), Qt.AlignCenter, self._text)


class SettingsWindow(FramelessPanel):
    changed = pyqtSignal(str)            # 配置项发生变化
    hotkey_requested = pyqtSignal(str)   # 请求主程序尝试注册新快捷键

    def __init__(self, cfg, store, service, parent=None):
        super().__init__(parent, always_on_top=False, tool=True)
        self.RADIUS = 18
        self.cfg = cfg
        self.store = store
        self.service = service
        self._recording = False
        self._placed = False
        self._swatches = []
        self._patterns = []
        self._model_status = {}
        self.setFixedSize(640, 700)

        root = QVBoxLayout(self)
        m = SHADOW_MARGIN
        root.setContentsMargins(m + 22, m + 16, m + 22, m + 18)
        root.setSpacing(12)
        root.addWidget(TitleBar("设置", self, subtitle="修改后即时生效并自动保存"))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setStyleSheet("background: transparent;")
        host = QWidget()
        host.setStyleSheet("background: transparent;")
        v = QVBoxLayout(host)
        v.setContentsMargins(0, 0, 6, 0)
        v.setSpacing(14)

        # ---------- 通用 ----------
        card, cv = self._card("通用")
        self.hotkey_btn = SoftButton(cfg.get("hotkey"), "secondary", small=True)
        self.hotkey_btn.setFixedWidth(180)
        self.hotkey_btn.setToolTip("点击后按下新的快捷键组合，Esc 取消")
        self.hotkey_btn.clicked.connect(self._start_record)
        self.hotkey_feedback = label("", 11, theme.text_tertiary)
        self.hotkey_feedback.setAlignment(Qt.AlignRight)
        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(self.hotkey_btn, 0, Qt.AlignRight)
        right.addWidget(self.hotkey_feedback, 0, Qt.AlignRight)
        cv.addLayout(self._row("截图快捷键", "全局生效，按下后进入框选截图", right))
        cv.addWidget(self._divider())
        self.sw_auto = ToggleSwitch()
        self.sw_auto.set_checked_silent(bool(cfg.get("auto_translate", False)))
        self.sw_auto.toggled.connect(self._on_auto_toggled)
        cv.addLayout(self._row("截图后自动翻译", "默认关闭：截图只自动钉图，点击钉图旁的「翻译」按钮再翻译", self.sw_auto))
        cv.addWidget(self._divider())
        cv.addLayout(self._row("粘贴图片钉图快捷键", "把剪贴板里的图片直接钉在屏幕上",
                               label(cfg.get("paste_hotkey", "Alt+Shift+V"), 12, theme.text_secondary, bold=True)))
        v.addWidget(card)

        # ---------- 翻译 ----------
        card, cv = self._card("翻译")
        self.seg_dir = SegmentedControl(
            [("auto", "自动判断"), ("en-zh", "英 → 中"), ("zh-en", "中 → 英")], cfg.get("direction", "auto")
        )
        self.seg_dir.setFixedWidth(300)
        self.seg_dir.changed.connect(self._on_direction)
        cv.addLayout(self._row("翻译方向", "自动判断按中英文占比选择", self.seg_dir))
        cv.addWidget(self._divider())
        cv.addLayout(self._model_row("英 → 中 模型", "en-zh"))
        cv.addLayout(self._model_row("中 → 英 模型", "zh-en"))
        cv.addWidget(self._divider())
        self._glossary_win = None
        btn_gloss = SoftButton("编辑术语表…", "secondary", small=True)
        btn_gloss.clicked.connect(self._open_glossary)
        cv.addLayout(self._row("术语表与译后替换", "内置修正常见译法偏差，可添加自定义词条，保存后立即生效", btn_gloss))
        v.addWidget(card)

        # ---------- 保存与历史 ----------
        card, cv = self._card("保存与历史")
        self._save_label = label("", 11, theme.text_secondary)
        self._save_label.setAlignment(Qt.AlignRight)
        self._btn_change_dir = SoftButton("更改…", "secondary", small=True)
        self._btn_change_dir.clicked.connect(self._on_change_dir)
        self._btn_reset_dir = SoftButton("默认", "ghost", small=True)
        self._btn_reset_dir.clicked.connect(self._on_reset_dir)
        dir_box = QVBoxLayout()
        dir_box.setSpacing(6)
        dir_box.addWidget(self._save_label, 0, Qt.AlignRight)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        btn_row.addStretch(1)
        btn_row.addWidget(self._btn_change_dir)
        btn_row.addWidget(self._btn_reset_dir)
        dir_box.addLayout(btn_row)
        cv.addLayout(self._row("截图保存文件夹", "点击结果浮窗或钉图的「保存图片」时存到这里", dir_box))
        cv.addWidget(self._divider())
        self._stepper = self._build_stepper(int(cfg.get("history_limit", 200)), 20, 1000, 20, self._on_limit_changed)
        cv.addLayout(self._row("历史保留条数", "超出的旧记录会移入回收站，回收站保留 30 天", self._stepper))
        v.addWidget(card)

        # ---------- 外观 ----------
        card, cv = self._card("外观")
        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(8)
        for _name, color in ACCENT_PRESETS:
            btn = SwatchButton(color)
            btn.clicked.connect(lambda _=False, c=color: self._apply_accent(c))
            self._swatches.append(btn)
            swatch_row.addWidget(btn)
        btn_custom = SoftButton("自定义…", "ghost", small=True)
        btn_custom.clicked.connect(self._pick_custom_color)
        swatch_row.addWidget(btn_custom)
        swatch_row.addStretch(1)
        cv.addLayout(self._row("主题色", "影响托盘图标、按钮、选中态与浮窗强调色", swatch_row))
        cv.addWidget(self._divider())
        pat_row = QHBoxLayout()
        pat_row.setSpacing(10)
        for kind, name in PATTERNS:
            btn = PatternButton(kind, name)
            btn.clicked.connect(lambda _=False, k=kind: self._apply_pattern(k))
            self._patterns.append(btn)
            pat_row.addWidget(btn)
        pat_row.addStretch(1)
        cv.addLayout(self._row("面板底纹", "给浮窗与面板铺一层很淡的纹理", pat_row))
        v.addWidget(card)

        # ---------- 关于 ----------
        card, cv = self._card("关于")
        cv.addWidget(label("QuickSnap %s" % __version__, 13, theme.text, bold=True))
        cv.addWidget(label("纯本地离线运行：不联网、无遥测、不自动更新。", 12, theme.text_secondary))
        data_lb = label("数据目录：%s" % _elide_path(data_dir(), 46), 11, theme.text_tertiary)
        data_lb.setToolTip(str(data_dir()))
        model_lb = label("模型目录：%s" % _elide_path(models_dir(), 46), 11, theme.text_tertiary)
        model_lb.setToolTip(str(models_dir()))
        cv.addWidget(data_lb)
        cv.addWidget(model_lb)
        v.addWidget(card)
        v.addStretch(1)

        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        btn_done = SoftButton("完成", "primary")
        btn_done.setFixedWidth(96)
        btn_done.clicked.connect(self.hide)
        footer.addWidget(btn_done)
        root.addLayout(footer)

        self._sync()

    # ---------- 基础构建 ----------
    def _card(self, title):
        card = Card(radius=14, fill=theme.surface_alt)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(16, 12, 16, 14)
        cv.setSpacing(10)
        cv.addWidget(label(title, 11, theme.text_tertiary, bold=True))
        return card, cv

    def _divider(self):
        w = QWidget()
        w.setFixedHeight(1)
        w.setStyleSheet("background: %s; border: none;" % theme.border.name())
        return w

    def _row(self, title, desc, right):
        h = QHBoxLayout()
        h.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(2)
        left.addWidget(label(title, 13, theme.text, bold=True))
        if desc:
            left.addWidget(label(desc, 11, theme.text_tertiary, wrap=True))
        h.addLayout(left, 1)
        if isinstance(right, QLayout):
            h.addLayout(right)
        else:
            h.addWidget(right, 0, Qt.AlignVCenter)
        return h

    def _open_glossary(self):
        from .glossary_window import GlossaryDialog
        if self._glossary_win is None:
            self._glossary_win = GlossaryDialog(data_dir() / "glossary.json")
        self._glossary_win.show_window()

    def _model_row(self, title, direction):
        dot = QLabel("●")
        dot.setFont(theme.font(10))
        status = label("", 12, theme.text_tertiary)
        box = QHBoxLayout()
        box.setSpacing(5)
        box.addWidget(dot)
        box.addWidget(status)
        self._model_status[direction] = (dot, status)
        return self._row(title, self.service.model_desc(direction), box)

    def _build_stepper(self, value, lo, hi, step, on_change):
        box = Card(radius=10, fill=theme.surface)
        box.setFixedSize(126, 34)
        h = QHBoxLayout(box)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(0)
        val_label = label(str(value), 13, theme.text, bold=True)
        val_label.setAlignment(Qt.AlignCenter)
        b_minus = SoftButton("−", "ghost", small=True)
        b_minus.setFixedWidth(34)
        b_plus = SoftButton("+", "ghost", small=True)
        b_plus.setFixedWidth(34)
        h.addWidget(b_minus)
        h.addWidget(val_label, 1)
        h.addWidget(b_plus)
        state = {"v": int(value)}

        def apply(delta):
            nv = max(lo, min(hi, state["v"] + delta))
            if nv != state["v"]:
                state["v"] = nv
                val_label.setText(str(nv))
                on_change(nv)

        b_minus.clicked.connect(lambda: apply(-step))
        b_plus.clicked.connect(lambda: apply(step))
        box._state = state
        return box

    # ---------- 同步界面 ----------
    def _sync(self):
        self.hotkey_btn.set_kind("secondary")
        self.hotkey_btn.setText(self.cfg.get("hotkey"))
        self.hotkey_feedback.setText("")
        self.sw_auto.set_checked_silent(bool(self.cfg.get("auto_translate", False)))
        self.seg_dir.set_current(self.cfg.get("direction", "auto"))
        for kind, btn in zip([k for k, _ in PATTERNS], self._patterns):
            btn.set_selected(kind == theme.pattern)
        self._sync_swatches()
        self._sync_save_dir()
        for direction, (dot, status) in self._model_status.items():
            ok = self.service.available(direction)
            color = theme.success if ok else theme.text_tertiary
            dot.setStyleSheet("color: %s; background: transparent;" % color.name())
            status.setText("已就绪" if ok else "未安装")
            status.setStyleSheet("color: %s; background: transparent;" % color.name())

    def _sync_swatches(self):
        current = theme.accent.name().lower()
        for btn in self._swatches:
            btn.set_selected(btn.toolTip().lower() == current)

    def _sync_save_dir(self):
        self._save_label.setText(_elide_path(self.cfg.effective_save_dir(), 34))
        self._save_label.setToolTip(str(self.cfg.effective_save_dir()))
        self._btn_reset_dir.setEnabled(bool(self.cfg.get("save_dir")))

    # ---------- 显示 ----------
    def show_window(self):
        self._recording = False
        self._sync()
        if not self._placed:
            scr = self._screen().availableGeometry()
            self.move(scr.center().x() - self.width() // 2, scr.center().y() - self.height() // 2)
            self._placed = True
        self.show()
        self.raise_()
        self.activateWindow()

    def _screen(self):
        from PyQt5.QtWidgets import QApplication
        return QApplication.primaryScreen()

    def refresh_theme(self):
        self.update()

    # ---------- 快捷键录制 ----------
    def _start_record(self):
        self._recording = True
        self.hotkey_btn.set_kind("tint")
        self.hotkey_btn.setText("请按下新快捷键…")
        self.hotkey_feedback.setText("按 Esc 取消")
        self.hotkey_feedback.setStyleSheet("color: %s; background: transparent;" % theme.text_tertiary.name())
        self.activateWindow()
        self.setFocus()

    def _cancel_record(self):
        self._recording = False
        self.hotkey_btn.set_kind("secondary")
        self.hotkey_btn.setText(self.cfg.get("hotkey"))
        self.hotkey_feedback.setText("")

    def on_hotkey_result(self, ok, message):
        self._recording = False
        self.hotkey_btn.set_kind("secondary")
        self.hotkey_btn.setText(self.cfg.get("hotkey"))
        self.hotkey_feedback.setText(message)
        self.hotkey_feedback.setStyleSheet("color: %s; background: transparent;" % (theme.success if ok else theme.danger).name())

    def keyPressEvent(self, e):
        if self._recording:
            e.accept()
            combo = combo_from_key_event(e)
            if combo is None:
                return
            if combo == "cancel":
                self._cancel_record()
                return
            self._recording = False
            self.hotkey_btn.setText("正在应用…")
            self.hotkey_requested.emit(combo)
            return
        if e.key() == Qt.Key_Escape:
            self.hide()

    # ---------- 各项回调 ----------
    def _on_auto_toggled(self, checked):
        self.cfg.set("auto_translate", bool(checked))
        self.changed.emit("auto_translate")

    def _on_direction(self, key):
        self.cfg.set("direction", key)
        self.changed.emit("direction")

    def _on_limit_changed(self, value):
        self.cfg.set("history_limit", int(value))
        self.store.set_limit(int(value))
        self.changed.emit("history_limit")

    def _on_change_dir(self):
        current = self.cfg.effective_save_dir()
        start = str(current if current.exists() else Path.home())
        path = QFileDialog.getExistingDirectory(self, "选择截图保存文件夹", start)
        if path:
            self.cfg.set("save_dir", path)
            self._sync_save_dir()
            self.changed.emit("save_dir")

    def _on_reset_dir(self):
        if self.cfg.get("save_dir"):
            self.cfg.set("save_dir", "")
            self._sync_save_dir()
            self.changed.emit("save_dir")

    def _apply_accent(self, color_hex):
        self.cfg.set("accent", color_hex)
        theme.set_accent(color_hex)
        self._sync_swatches()
        self.changed.emit("accent")

    def _pick_custom_color(self):
        color = QColorDialog.getColor(theme.accent, self, "选择主题色")
        if color.isValid():
            self._apply_accent(color.name())

    def _apply_pattern(self, kind):
        self.cfg.set("pattern", kind)
        theme.set_pattern(kind)
        for k, btn in zip([k for k, _ in PATTERNS], self._patterns):
            btn.set_selected(k == kind)
        self.changed.emit("pattern")

    def closeEvent(self, event):
        event.ignore()
        self.hide()
