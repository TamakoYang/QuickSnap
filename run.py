# -*- coding: utf-8 -*-
"""QuickSnap 启动入口。

开发运行:  python run.py
打包后:    PyInstaller 以本文件为入口生成 dist/QuickSnap.exe
"""
import os
import sys

# conda 环境的 numpy 与 ctranslate2 可能各带一份 OpenMP 运行库，需在导入前放行
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

from quicksnap.app import main

if __name__ == "__main__":
    sys.exit(main())
