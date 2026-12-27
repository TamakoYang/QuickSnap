# -*- coding: utf-8 -*-
"""术语表编辑窗口：添加/删除自定义译后替换词条，保存后立即生效。"""
import json
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from .ui.shapes import paint_card
from .ui.theme import SHADOW_MARGIN, theme
from .ui.widgets import (Card, FramelessPanel, IconButton, SegmentedControl, SoftButton,
                         TitleBar, label)

DIR_TEXT = {"auto": "通用", "en-zh": "英 → 中", "zh-en": "中 → 英"}
DIR_KEYS = ("auto", "en-zh", "zh-en")


def load_entries(path):
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    out = []
    if isinstance(raw, list):
        for e in raw:
            if isinstance(e, dict) and str(e.get("src", "")).strip() and str(e.get("dst", "")).strip():
                d = str(e.get("direction", "auto"))
                out.append({"src": str(e["src"]).strip(), "dst": str(e["dst"]).strip(),
                            "direction": d if d in DIR_KEYS else "auto"})
    return out


def save_entries(path, entries):
    p = Path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)
    except Exception:  # noqa: BLE001
        pass


class _TermRow(QWidget):
    def __init__(self, entry, on_remove):
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 7, 8, 7)
        lay.setSpacing(8)
        src = label(entry["src"], 13, theme.text, bold=True)
        src.setMaximumWidth(190)
        arrow = label("→", 12, theme.text_tertiary)
        dst = label(entry["dst"], 13, theme.accent_dark(0.18), bold=True)
        dst.setMaximumWidth(190)
        chip = label(DIR_TEXT.get(entry.get("direction", "auto"), "通用"), 10, theme.text_tertiary)
        chip.setStyleSheet("background: %s; border-radius: 7px; padding: 2px 7px;" % theme.surface_alt.name())
        btn = IconButton("close", size=24)
        btn.setToolTip("删除该词条")
        btn.clicked.connect(on_remove)
        lay.addWidget(src)
        lay.addWidget(arrow)
        lay.addWidget(dst)
        lay.addStretch(1)
        lay.addWidget(chip)
        lay.addWidget(btn)

    def paintEvent(self, _event):
        from PyQt5.QtGui import QPainter
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        paint_card(p, self.rect(), 10, theme.surface_alt, border=theme.border, border_width=1.0)


class GlossaryDialog(FramelessPanel):
    """术语表管理面板。"""

    def __init__(self, path, parent=None):
        super().__init__(parent, always_on_top=False, tool=True)
        self.RADIUS = 18
        self._path = Path(path)
        self._entries = load_entries(self._path)
        self._placed = False
        self.setFixedSize(560, 500)

        root = QVBoxLayout(self)
        m = SHADOW_MARGIN
        root.setContentsMargins(m + 20, m + 14, m + 20, m + 16)
        root.setSpacing(10)
        root.addWidget(TitleBar("术语表", self, subtitle="译文命中词条即替换，保存后立即生效"))

        card = Card(radius=14, fill=theme.surface_alt)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(14, 12, 14, 12)
        cv.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.ed_src = QLineEdit()
        self.ed_src.setPlaceholderText("译文中的词，如：API")
        self.ed_dst = QLineEdit()
        self.ed_dst.setPlaceholderText("替换为，如：接口")
        self.ed_src.returnPressed.connect(self._add)
        self.ed_dst.returnPressed.connect(self._add)
        row.addWidget(self.ed_src, 1)
        row.addWidget(self.ed_dst, 1)
        cv.addLayout(row)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(label("适用方向", 12, theme.text_secondary))
        self.seg = SegmentedControl([(k, DIR_TEXT[k]) for k in DIR_KEYS], "auto")
        self.seg.setFixedSize(196, 32)
        row2.addWidget(self.seg)
        row2.addStretch(1)
        add = SoftButton("添加词条", "primary", small=True)
        add.clicked.connect(self._add)
        row2.addWidget(add)
        cv.addLayout(row2)
        root.addWidget(card)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                                  "QScrollArea > QWidget > QWidget { background: transparent; }")
        self.host = QWidget()
        self.host.setStyleSheet("background: transparent;")
        self.list = QVBoxLayout(self.host)
        self.list.setContentsMargins(2, 2, 2, 2)
        self.list.setSpacing(6)
        self.scroll.setWidget(self.host)
        root.addWidget(self.scroll, 1)
        self._reload()

    def _reload(self):
        while self.list.count():
            item = self.list.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if not self._entries:
            hint = label("暂无自定义词条。内置已修正「应用程序 / 截图工具 / 遥测」等常见译法偏差。", 12,
                         theme.text_tertiary, wrap=True)
            self.list.addWidget(hint)
        else:
            for i, e in enumerate(self._entries):
                self.list.addWidget(_TermRow(e, lambda _=False, idx=i: self._remove(idx)))
        self.list.addStretch(1)

    def _add(self):
        s = self.ed_src.text().strip()
        d = self.ed_dst.text().strip()
        if not s or not d:
            return
        if s == d:
            self.ed_src.clear()
            self.ed_dst.clear()
            return
        self._entries = [e for e in self._entries if not (e["src"] == s and e["direction"] == self.seg.current())]
        self._entries.append({"src": s, "dst": d, "direction": self.seg.current()})
        save_entries(self._path, self._entries)
        self.ed_src.clear()
        self.ed_dst.clear()
        self._reload()

    def _remove(self, idx):
        if 0 <= idx < len(self._entries):
            self._entries.pop(idx)
            save_entries(self._path, self._entries)
            self._reload()

    def show_window(self):
        if not self._placed:
            self._placed = True
            scr = self.screen() or None
            avail = scr.availableGeometry() if scr is not None else None
            if avail is not None:
                self.move(avail.center().x() - self.width() // 2, avail.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()
