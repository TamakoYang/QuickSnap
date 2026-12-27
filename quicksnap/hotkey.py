# -*- coding: utf-8 -*-
"""全局快捷键（Win32 RegisterHotKey）、托盘图标与菜单、单实例互斥。"""
import ctypes
import ctypes.wintypes as wintypes
import re

from PyQt5.QtCore import QObject, Qt, pyqtSignal
from PyQt5.QtWidgets import QAction, QMenu, QSystemTrayIcon, QWidget

from . import resources
from .ui.theme import theme
from .ui.widgets import style_menu

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x0008, 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 1
HOTKEY_PASTE = 2

_SPECIAL_VK = {
    "Space": 0x20, "Tab": 0x09, "Enter": 0x0D, "Backspace": 0x08, "Delete": 0x2E, "Insert": 0x2D,
    "Home": 0x24, "End": 0x23, "PageUp": 0x21, "PageDown": 0x22, "Up": 0x26, "Down": 0x28,
    "Left": 0x25, "Right": 0x27, "PrintScreen": 0x2C, "Pause": 0x13, "`": 0xC0, "-": 0xBD,
    "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
}
_VK_NAMES = {v: k for k, v in _SPECIAL_VK.items()}
_SPECIAL_ALIASES = {"prtsc": "PrintScreen", "print": "PrintScreen", "spacebar": "Space", "return": "Enter",
                    "del": "Delete", "ins": "Insert", "esc": None}

_QT_SPECIAL = {
    Qt.Key_Space: 0x20, Qt.Key_Tab: 0x09, Qt.Key_Return: 0x0D, Qt.Key_Enter: 0x0D, Qt.Key_Backspace: 0x08,
    Qt.Key_Delete: 0x2E, Qt.Key_Insert: 0x2D, Qt.Key_Home: 0x24, Qt.Key_End: 0x23, Qt.Key_PageUp: 0x21,
    Qt.Key_PageDown: 0x22, Qt.Key_Up: 0x26, Qt.Key_Down: 0x28, Qt.Key_Left: 0x25, Qt.Key_Right: 0x27,
    Qt.Key_Print: 0x2C, Qt.Key_Pause: 0x13, Qt.Key_QuoteLeft: 0xC0, Qt.Key_Minus: 0xBD, Qt.Key_Equal: 0xBB,
    Qt.Key_BracketLeft: 0xDB, Qt.Key_BracketRight: 0xDD, Qt.Key_Backslash: 0xDC, Qt.Key_Semicolon: 0xBA,
    Qt.Key_Apostrophe: 0xDE, Qt.Key_Comma: 0xBC, Qt.Key_Period: 0xBE, Qt.Key_Slash: 0xBF,
}


def _vk_name(vk):
    if 0x70 <= vk <= 0x87:
        return "F%d" % (vk - 0x70 + 1)
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    return _VK_NAMES.get(vk, "?")


def format_hotkey(mods, vk):
    parts = []
    if mods & MOD_CONTROL:
        parts.append("Ctrl")
    if mods & MOD_ALT:
        parts.append("Alt")
    if mods & MOD_SHIFT:
        parts.append("Shift")
    if mods & MOD_WIN:
        parts.append("Win")
    parts.append(_vk_name(vk))
    return "+".join(parts)


def _parse_key(token):
    t = token.strip()
    low = t.lower()
    if low in _SPECIAL_ALIASES:
        name = _SPECIAL_ALIASES[low]
        return _SPECIAL_VK.get(name) if name else None
    if len(t) == 1:
        ch = t.upper()
        if "A" <= ch <= "Z" or "0" <= ch <= "9":
            return ord(ch)
    m = re.fullmatch(r"[fF](\d{1,2})", t)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 24:
            return 0x70 + n - 1
    for name, vk in _SPECIAL_VK.items():
        if name.lower() == low:
            return vk
    return None


def parse_hotkey(text):
    """解析 "Alt+Q" 之类的快捷键文本，返回 (modifiers, vk)；非法时抛 ValueError。"""
    tokens = [t.strip() for t in (text or "").replace(" ", "").split("+") if t.strip()]
    if len(tokens) < 2:
        raise ValueError("快捷键至少需要一个修饰键加一个按键，例如 Alt+Q")
    key_token, mod_tokens = tokens[-1], tokens[:-1]
    mods = 0
    for t in mod_tokens:
        low = t.lower()
        if low in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        elif low in ("win", "meta"):
            mods |= MOD_WIN
        else:
            raise ValueError("无法识别的修饰键：%s" % t)
    vk = _parse_key(key_token)
    if vk is None:
        raise ValueError("无法识别的按键：%s" % key_token)
    if mods == 0 and not (0x70 <= vk <= 0x87):
        raise ValueError("快捷键需要包含 Ctrl / Alt / Shift 等修饰键，或使用 F1–F12")
    return mods, vk


def combo_from_key_event(event):
    """把 Qt 键盘事件转换为快捷键文本；仅按修饰键返回 None，Esc 返回 "cancel"。"""
    key = event.key()
    m = event.modifiers()
    mods = 0
    if m & Qt.ControlModifier:
        mods |= MOD_CONTROL
    if m & Qt.AltModifier:
        mods |= MOD_ALT
    if m & Qt.ShiftModifier:
        mods |= MOD_SHIFT
    if m & Qt.MetaModifier:
        mods |= MOD_WIN
    if key in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr, Qt.Key_unknown,
               Qt.Key_NumLock, Qt.Key_CapsLock, Qt.Key_ScrollLock):
        return None
    if key == Qt.Key_Escape and mods == 0:
        return "cancel"
    if Qt.Key_A <= key <= Qt.Key_Z or Qt.Key_0 <= key <= Qt.Key_9:
        vk = key
    elif Qt.Key_F1 <= key <= Qt.Key_F24:
        vk = 0x70 + (key - Qt.Key_F1)
    elif key in _QT_SPECIAL:
        vk = _QT_SPECIAL[key]
    else:
        return None
    return format_hotkey(mods, vk)


class _HotkeyWindow(QWidget):
    """隐藏窗口，仅用于接收 WM_HOTKEY 消息。"""

    def __init__(self, manager):
        super().__init__()
        self._manager = manager
        self.setWindowFlags(Qt.Tool)
        self.resize(0, 0)

    def nativeEvent(self, _event_type, message):
        try:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                if int(msg.wParam) == HOTKEY_ID:
                    self._manager.activated.emit()
                    return True, 0
                if int(msg.wParam) == HOTKEY_PASTE:
                    self._manager.paste_activated.emit()
                    return True, 0
        except Exception:  # noqa: BLE001
            pass
        return False, 0


class HotkeyManager(QObject):
    activated = pyqtSignal()
    paste_activated = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._widget = _HotkeyWindow(self)
        self._registered = False
        self._current = None
        self._registered_paste = False
        self._current_paste = None
        self._user32 = ctypes.windll.user32
        self._user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        self._user32.RegisterHotKey.restype = wintypes.BOOL
        self._user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        self._user32.UnregisterHotKey.restype = wintypes.BOOL

    def register(self, text):
        """注册全局快捷键，返回 (是否成功, 错误提示)。"""
        self.unregister()
        try:
            mods, vk = parse_hotkey(text)
        except ValueError as exc:
            return False, str(exc)
        hwnd = int(self._widget.winId())
        ok = self._user32.RegisterHotKey(hwnd, HOTKEY_ID, mods | MOD_NOREPEAT, vk)
        if not ok:
            return False, "快捷键 %s 已被其他程序占用，请换一个组合。" % text
        self._registered = True
        self._current = text
        return True, ""

    def unregister(self):
        if self._registered:
            try:
                self._user32.UnregisterHotKey(int(self._widget.winId()), HOTKEY_ID)
            except Exception:  # noqa: BLE001
                pass
            self._registered = False
            self._current = None

    def current(self):
        return self._current

    def register_paste(self, text):
        """注册“粘贴剪贴板图片钉图”全局快捷键，返回 (是否成功, 错误提示)。"""
        self.unregister_paste()
        try:
            mods, vk = parse_hotkey(text)
        except ValueError as exc:
            return False, str(exc)
        hwnd = int(self._widget.winId())
        ok = self._user32.RegisterHotKey(hwnd, HOTKEY_PASTE, mods | MOD_NOREPEAT, vk)
        if not ok:
            return False, "快捷键 %s 已被其他程序占用，请换一个组合。" % text
        self._registered_paste = True
        self._current_paste = text
        return True, ""

    def unregister_paste(self):
        if self._registered_paste:
            try:
                self._user32.UnregisterHotKey(int(self._widget.winId()), HOTKEY_PASTE)
            except Exception:  # noqa: BLE001
                pass
            self._registered_paste = False
            self._current_paste = None

    def stop(self):
        self.unregister()
        self.unregister_paste()
        try:
            self._widget.deleteLater()
        except Exception:  # noqa: BLE001
            pass


class TrayIcon(QSystemTrayIcon):
    capture_requested = pyqtSignal()
    paste_requested = pyqtSignal()
    history_requested = pyqtSignal()
    unclick_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._menu = style_menu(QMenu())
        self.act_capture = QAction("截图翻译", self._menu)
        self.act_paste = QAction("粘贴剪贴板图片钉图", self._menu)
        self.act_history = QAction("截图历史", self._menu)
        self.act_unclick = QAction("解除鼠标穿透", self._menu)
        self.act_settings = QAction("设置", self._menu)
        self.act_quit = QAction("退出 QuickSnap", self._menu)
        self.act_capture.triggered.connect(self.capture_requested.emit)
        self.act_paste.triggered.connect(self.paste_requested.emit)
        self.act_history.triggered.connect(self.history_requested.emit)
        self.act_unclick.triggered.connect(self.unclick_requested.emit)
        self.act_settings.triggered.connect(self.settings_requested.emit)
        self.act_quit.triggered.connect(self.quit_requested.emit)
        self.act_unclick.setVisible(False)
        self._menu.addAction(self.act_capture)
        self._menu.addAction(self.act_paste)
        self._menu.addAction(self.act_history)
        self._menu.addSeparator()
        self._menu.addAction(self.act_unclick)
        self._menu.addAction(self.act_settings)
        self._menu.addSeparator()
        self._menu.addAction(self.act_quit)
        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

    def set_paste_hotkey(self, text):
        self.act_paste.setText("粘贴剪贴板图片钉图 (%s)" % text if text else "粘贴剪贴板图片钉图")

    def set_click_through(self, count):
        """有钉图处于鼠标穿透状态时，在托盘菜单显示解除入口。"""
        self.act_unclick.setText("解除鼠标穿透 (%d)" % count)
        self.act_unclick.setVisible(count > 0)

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.capture_requested.emit()
        elif reason == QSystemTrayIcon.DoubleClick:
            self.history_requested.emit()

    def set_hotkey(self, text):
        self.act_capture.setText("截图翻译\t%s" % text)
        self.setToolTip("QuickSnap 截图翻译 · %s" % text)

    def refresh_icon(self):
        self.setIcon(resources.tray_icon(theme.accent))


def acquire_single_instance():
    """单实例互斥：返回句柄表示首次启动；返回 None 表示已有实例在运行。"""
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    handle = kernel32.CreateMutexW(None, True, "Local\\QuickSnap_SingleInstance_v1")
    if not handle:
        return "unavailable"
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle
