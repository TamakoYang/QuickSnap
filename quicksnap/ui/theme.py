# -*- coding: utf-8 -*-
"""设计令牌：浅色配色、字体、圆角与全局 QSS。"""
from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtGui import QColor, QFont

ACCENT_PRESETS = [
    ("晴空蓝", "#3B82F6"),
    ("湖水青", "#0E9F9A"),
    ("薄荷绿", "#22A06B"),
    ("暖阳橙", "#EF8A3C"),
    ("珊瑚粉", "#E86A78"),
    ("丁香紫", "#8468E8"),
    ("赤茶红", "#D2554B"),
    ("石墨灰", "#5B6472"),
]

PATTERNS = [
    ("plain", "纯色"),
    ("dots", "点阵"),
    ("paper", "纸纹"),
    ("grid", "格线"),
]

FONT_FAMILY = "Microsoft YaHei UI"
SHADOW_MARGIN = 18


def mix(c1, c2, t):
    """颜色线性混合，t=0 取 c1，t=1 取 c2。"""
    a, b = QColor(c1), QColor(c2)
    return QColor(
        int(round(a.red() + (b.red() - a.red()) * t)),
        int(round(a.green() + (b.green() - a.green()) * t)),
        int(round(a.blue() + (b.blue() - a.blue()) * t)),
        int(round(a.alpha() + (b.alpha() - a.alpha()) * t)),
    )


def hexa(color, alpha):
    """QColor -> QSS rgba() 字符串。"""
    c = QColor(color)
    return "rgba(%d, %d, %d, %.3f)" % (c.red(), c.green(), c.blue(), alpha)


class Theme(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.accent = QColor("#3B82F6")
        self.pattern = "plain"
        # 固定浅色日间配色
        self.bg = QColor("#F3F4F7")
        self.surface = QColor("#FFFFFF")
        self.surface_alt = QColor("#F2F4F7")
        self.surface_hover = QColor("#ECEEF2")
        self.text = QColor("#1E232B")
        self.text_secondary = QColor("#5E6675")
        self.text_tertiary = QColor("#98A0AD")
        self.border = QColor("#E4E7EC")
        self.border_strong = QColor("#D3D8E0")
        self.danger = QColor("#E5484D")
        self.success = QColor("#2FA36B")

    # ---------- 派生色 ----------
    def accent_dark(self, t=0.14):
        return mix(self.accent, QColor("#000000"), t)

    def accent_soft(self, alpha=0.11):
        c = QColor(self.accent)
        c.setAlphaF(alpha)
        return c

    def accent_tint(self, t=0.90):
        """主题色向白色混合，得到很浅的底色。"""
        return mix(self.accent, QColor("#FFFFFF"), t)

    def set_accent(self, color_hex):
        c = QColor(color_hex)
        if c.isValid() and c.name().lower() != self.accent.name().lower():
            self.accent = c
            self.changed.emit()

    def set_pattern(self, pattern):
        if pattern != self.pattern:
            self.pattern = pattern
            self.changed.emit()

    # ---------- 字体 ----------
    def font(self, px=13, weight=QFont.Normal):
        f = QFont(FONT_FAMILY)
        f.setPixelSize(px)
        f.setWeight(weight)
        f.setHintingPreference(QFont.PreferNoHinting)
        return f

    def font_bold(self, px=13):
        return self.font(px, QFont.DemiBold)

    # ---------- 全局 QSS（标准控件） ----------
    def qss(self):
        t = self
        return f"""
        QToolTip {{
            background: {t.surface.name()};
            color: {t.text.name()};
            border: 1px solid {t.border.name()};
            padding: 6px 10px;
            border-radius: 8px;
            font-family: "{FONT_FAMILY}";
            font-size: 12px;
        }}
        QLineEdit {{
            background: {t.surface_alt.name()};
            color: {t.text.name()};
            border: 1px solid transparent;
            border-radius: 10px;
            padding: 7px 12px;
            font-family: "{FONT_FAMILY}";
            font-size: 13px;
            selection-background-color: {hexa(t.accent, 0.28)};
            selection-color: {t.text.name()};
        }}
        QLineEdit:focus {{
            background: {t.surface.name()};
            border: 1px solid {t.accent.name()};
        }}
        QLineEdit:disabled {{
            color: {t.text_tertiary.name()};
        }}
        QSpinBox {{
            background: {t.surface_alt.name()};
            color: {t.text.name()};
            border: 1px solid transparent;
            border-radius: 10px;
            padding: 6px 10px;
            font-family: "{FONT_FAMILY}";
            font-size: 13px;
            selection-background-color: {hexa(t.accent, 0.28)};
        }}
        QSpinBox:focus {{
            background: {t.surface.name()};
            border: 1px solid {t.accent.name()};
        }}
        QSpinBox::up-button, QSpinBox::down-button {{
            width: 18px;
            border: none;
            background: transparent;
            subcontrol-origin: border;
        }}
        QSpinBox::up-button {{ subcontrol-position: top right; }}
        QSpinBox::down-button {{ subcontrol-position: bottom right; }}
        QScrollArea {{ background: transparent; border: none; }}
        QScrollBar:vertical {{
            background: transparent;
            width: 10px;
            margin: 2px 2px 2px 0;
        }}
        QScrollBar::handle:vertical {{
            background: {t.border_strong.name()};
            border-radius: 4px;
            min-height: 36px;
        }}
        QScrollBar::handle:vertical:hover {{ background: {t.text_tertiary.name()}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QScrollBar:horizontal {{
            background: transparent;
            height: 10px;
        }}
        QScrollBar::handle:horizontal {{
            background: {t.border_strong.name()};
            border-radius: 4px;
            min-width: 36px;
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
        QMenu {{
            background: {t.surface.name()};
            border: 1px solid {t.border.name()};
            border-radius: 12px;
            padding: 6px;
        }}
        QMenu::item {{
            padding: 7px 26px 7px 14px;
            border-radius: 8px;
            font-family: "{FONT_FAMILY}";
            font-size: 13px;
            color: {t.text.name()};
        }}
        QMenu::item:selected {{
            background: {t.accent_tint(0.86).name()};
            color: {t.accent_dark(0.25).name()};
        }}
        QMenu::item:disabled {{ color: {t.text_tertiary.name()}; }}
        QMenu::separator {{
            height: 1px;
            background: {t.border.name()};
            margin: 6px 8px;
        }}
        QMessageBox {{ background: {t.surface.name()}; }}
        """


theme = Theme()
