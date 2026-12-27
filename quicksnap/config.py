# -*- coding: utf-8 -*-
"""配置读写与便携数据目录解析。

数据目录优先使用程序同级的 data/（便携模式）；若目录不可写（例如放在
Program Files 下），自动回落到 %APPDATA%/QuickSnap。
"""
import json
import os
import sys
import tempfile
from pathlib import Path

DEFAULTS = {
    "hotkey": "Alt+Q",
    "paste_hotkey": "Alt+Shift+V",          # 全局快捷键
    "auto_translate": False,    # 框选松手后是否立即识别并翻译（默认关闭，点钉图旁「翻译」再翻译）
    "direction": "auto",        # auto | en-zh | zh-en
    "save_dir": "",             # 空 = 系统图片目录下的 QuickSnap
    "accent": "#3B82F6",        # 主题色
    "pattern": "plain",         # plain | dots | paper | grid
    "history_limit": 200,       # 历史保留条数
    "welcomed": False,          # 是否已展示过首次启动提示
    "config_version": 2,        # 配置版本，用于一次性迁移旧默认值
}

_cache = {}


def app_root():
    """程序所在目录：打包后为 exe 所在目录，开发时为项目根目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _dir_writable(path):
    try:
        path.mkdir(parents=True, exist_ok=True)
        fd, probe = tempfile.mkstemp(prefix=".probe_", dir=str(path))
        os.close(fd)
        os.remove(probe)
        return True
    except Exception:  # noqa: BLE001
        return False


def data_dir():
    if "data_dir" not in _cache:
        portable = app_root() / "data"
        if _dir_writable(portable):
            _cache["data_dir"] = portable
        else:
            fallback = Path(os.environ.get("APPDATA", str(Path.home()))) / "QuickSnap"
            fallback.mkdir(parents=True, exist_ok=True)
            _cache["data_dir"] = fallback
    return _cache["data_dir"]


def models_dir():
    """翻译模型目录：始终与程序（exe）同级，便于用户自行增删模型。"""
    return app_root() / "models"


def default_save_dir():
    return Path.home() / "Pictures" / "QuickSnap"


class Config:
    def __init__(self, path=None):
        self.path = Path(path) if path else data_dir() / "config.json"
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        self.data = dict(DEFAULTS)
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for k in DEFAULTS:
                    if k in loaded:
                        self.data[k] = loaded[k]
                # v2 迁移：自动翻译改为默认关闭，旧配置一次性关闭（之后仍可在设置里手动开启）
                try:
                    version = int(loaded.get("config_version", 1))
                except (TypeError, ValueError):
                    version = 1
                if version < 2:
                    self.data["auto_translate"] = False
                    self.data["config_version"] = 2
                    self.save()
        except FileNotFoundError:
            pass
        except Exception:  # noqa: BLE001 配置损坏时回到默认值，不影响启动
            pass
        return self.data

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            os.replace(str(tmp), str(self.path))
            return True
        except Exception:  # noqa: BLE001
            return False

    def get(self, key, default=None):
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key, value):
        if self.data.get(key) != value:
            self.data[key] = value
            self.save()

    def effective_save_dir(self):
        custom = (self.get("save_dir") or "").strip()
        return Path(custom) if custom else default_save_dir()
