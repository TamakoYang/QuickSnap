# -*- mode: python ; coding: utf-8 -*-
"""QuickSnap 单文件打包配置（PyInstaller 6.x）

构建命令（在项目根目录执行）:
    pyinstaller QuickSnap.spec --noconfirm

产物:
    dist/QuickSnap.exe   单文件程序
    dist/models/         翻译模型（不塞进 exe，与 exe 同级分发）

分发时的目录结构:
    QuickSnap/
    ├─ QuickSnap.exe
    ├─ models/
    │  ├─ en-zh/   model.bin  config.json  shared_vocabulary.json  source.spm  target.spm
    │  └─ zh-en/   model.bin  config.json  shared_vocabulary.json  source.spm  target.spm
    └─ data/       （首次运行自动生成：config.json、history/，便携模式数据目录）

双击 QuickSnap.exe 即可运行；程序不联网、无遥测、不自动更新。
"""
import os

from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = SPECPATH  # noqa: F821  PyInstaller 注入：spec 文件所在目录

hiddenimports = [
    # 延迟导入的翻译组件
    "ctranslate2",
    "ctranslate2._ext",
    "ctranslate2.converters",
    "ctranslate2.extensions",
    "ctranslate2.logging",
    "ctranslate2.models",
    "ctranslate2.specs",
    "sentencepiece",
    "pkg_resources",
    # 延迟导入的系统 OCR（winsdk WinRT 绑定）
    "winsdk",
    "winsdk._winrt",
    "winsdk.system",
    "winsdk.windows.media.ocr",
    "winsdk.windows.globalization",
    "winsdk.windows.graphics.imaging",
    "winsdk.windows.storage.streams",
    "winsdk.windows.foundation",
    "winsdk.windows.foundation.collections",
]

# ctranslate2 自带 ctranslate2.dll / libiomp5md.dll，运行时按包目录加载
binaries = collect_dynamic_libs("ctranslate2")

a = Analysis(
    [os.path.join(ROOT, "run.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 避免误打包的重型库
        "torch", "torchvision", "torchaudio", "transformers", "huggingface_hub",
        "scipy", "pandas", "matplotlib", "cv2", "IPython", "jupyter", "notebook",
        "tkinter", "PIL",
        # 未用到的 Qt 模块
        "PyQt5.QtWebEngine", "PyQt5.QtWebEngineCore", "PyQt5.QtWebEngineWidgets",
        "PyQt5.QtQml", "PyQt5.QtQuick", "PyQt5.QtQuick3D", "PyQt5.QtQuickWidgets",
        "PyQt5.QtMultimedia", "PyQt5.QtMultimediaWidgets", "PyQt5.QtBluetooth",
        "PyQt5.QtNetwork", "PyQt5.QtSql", "PyQt5.QtXml", "PyQt5.QtSvg",
        "PyQt5.QtTest", "PyQt5.QtDesigner", "PyQt5.QtHelp", "PyQt5.QtOpenGL",
        "PyQt5.QtPrintSupport", "PyQt5.QtDBus", "PyQt5.QtNfc", "PyQt5.QtPositioning",
        "PyQt5.QtSensors", "PyQt5.QtSerialPort", "PyQt5.QtWebChannel", "PyQt5.QtWebSockets",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="QuickSnap",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # 窗口程序，不显示控制台
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ROOT, "assets", "quicksnap.ico"),
)
