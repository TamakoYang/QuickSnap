<p align="center">
  <img src="assets/quicksnap_256.png" width="120" alt="QuickSnap logo" />
</p>

<h1 align="center">QuickSnap 截图翻译</h1>

<p align="center">
  <b>轻量、便携、完全离线的 Windows 截图 + OCR + 本地神经翻译工具</b><br/>
  <b>A lightweight, portable, fully offline screenshot + OCR + local neural translation tool for Windows</b>
</p>

<p align="center">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?style=flat-square" />
  <img alt="Python" src="https://img.shields.io/badge/Python-3.8-3776AB?style=flat-square&logo=python&logoColor=white" />
  <img alt="PyQt5" src="https://img.shields.io/badge/UI-PyQt5%205.15-41CD52?style=flat-square&logo=qt&logoColor=white" />
  <img alt="Offline" src="https://img.shields.io/badge/network-offline%20only-16A34A?style=flat-square" />
  <img alt="Version" src="https://img.shields.io/badge/version-1.0.0-3B82F6?style=flat-square" />
</p>

<p align="center">
  <a href="#中文">简体中文</a> · <a href="#english">English</a>
</p>

![QuickSnap hero](docs/screenshots/hero.png)

---

<a id="中文"></a>

# 简体中文

## 目录

- [项目简介](#项目简介)
- [功能特性](#功能特性)
- [快速开始](#快速开始)
- [使用指南](#使用指南)
- [模型与致谢](#模型与致谢)
- [数据与隐私](#数据与隐私)
- [项目结构](#项目结构)
- [技术架构](#技术架构)
- [常见问题](#常见问题)
- [English](#english)

## 项目简介

QuickSnap 是一个面向 Windows 10/11 的轻量桌面小工具：按下快捷键框选屏幕区域，图片会**自动钉在桌面最上层**；随后可以按需调用 **Windows 系统 OCR** 与 **本地离线神经翻译模型**（CTranslate2 + OPUS-MT / NLLB-200）阅读英文或中文内容。所有识别与翻译都在本机完成，**运行时不联网、无账号、无遥测、不自动更新**。

设计目标：

- **极简工作流**：截图 → 自动钉图 → 需要时点一下「翻译」，不打断当前工作。
- **完全离线**：OCR 使用系统自带的 `Windows.Media.Ocr`，翻译使用随程序分发的 CTranslate2 int8 模型。
- **轻量驻留**：托盘常驻，空闲时自动卸载翻译模型释放内存，占用低。
- **精致的桌面交互**：圆角浅色界面、主题色与底纹可调、弹簧阻尼动效、可挂到「晾衣绳」上的图卡。
- **隐私优先**：截图、文字、译文、术语表全部保存在本地 `data/` 目录，随时可整体删除。

## 功能特性

### 1. 框选截图与自动钉图

![框选截图](docs/screenshots/capture.png)

- 按 `Alt+Q`（可在设置中修改）冻结整个虚拟桌面并进入框选，支持多显示器。
- 选区带呼吸光晕、主题色描边、白色内线与四角 L 形角标，实时显示选区尺寸。
- 松手后图片**立即自动钉在屏幕上**（缩放 + 淡入动效），无需再选择「钉图 / 复制 / 保存」。
- 超大图片（如整屏截图）会自动缩小到屏幕的 72% 并居中显示。
- 框选时按 `Esc` 或右键取消。

### 2. 钉图：拖动、缩放、锁定与鼠标穿透

- 钉图默认**可拖动**：按住图片即可移动；把鼠标移到边缘会出现 8 个缩放手柄，滚轮可围绕光标缩放（15%–500%）。
- 工具条包含 6 个按钮：**翻译 / 复制图片 / 保存图片 / 标注 / 锁定 / 关闭**。
- 右键菜单可切换三种状态：可拖动、**锁定位置**、**鼠标穿透**（点击会穿透到下层窗口）。
- 处于鼠标穿透的钉图可通过托盘菜单「解除鼠标穿透 (n)」一键恢复。

### 3. 在钉图上直接选字复制

- 截图完成后后台自动做一次 OCR，把文字位置缓存到钉图上（即使不翻译也能选字）。
- 鼠标悬停在文字上会变成 `I` 形光标：**拖选**即可高亮并自动复制到剪贴板；**双击**选中整行。
- 右键菜单支持：复制全部文字、复制选中文字、翻译选中文字、翻译全文。

### 4. 离线 OCR 与本地翻译

![钉图翻译](docs/screenshots/pin-translate.png)

- **OCR**：调用 Windows 自带的 `Windows.Media.Ocr`（winsdk），支持中英文识别，无需额外安装 Tesseract 等引擎。
- **英 → 中**：OPUS-MT 英中模型（CTranslate2 int8），针对重复与标点做了后处理润色。
- **中 → 英**：优先使用 NLLB-200 distilled 600M int8 模型，译文更自然；若模型缺失则自动回退到 OPUS-MT 中英模型。
- **自动判断方向**：按文本中的中英文占比自动选择翻译方向，也可在设置中固定为英→中或中→英。
- **译文气泡**：默认只钉图，点击工具条的「译」按钮后才翻译；气泡会智能选择图下方 → 上方 → 右侧 → 左侧的位置，始终保持在屏幕内。
- 气泡支持「双语 / 仅译文」切换、复制译文、复制原文；模型空闲 180 秒后自动卸载以节省内存。

### 5. 译文编辑与「覆盖原文」

![编辑译文](docs/screenshots/bubble-edit.png)

- 在译文气泡中点击「编辑」，可直接修改译文；完成后写回历史记录，后续复制/覆盖都使用修改后的译文。
- 点击「覆盖原文」，QuickSnap 会按 OCR 行位置把译文以白底圆角文本块贴回图片上，看起来像原图被翻译了一样。
- 覆盖后可以随时点「取消覆盖」还原；再次编辑译文时覆盖内容会同步更新。

![覆盖原文](docs/screenshots/pin-overlay.png)

### 6. 钉图标注工具

![钉图标注](docs/screenshots/pin-annotate.png)

- 点击工具条的「标注」按钮展开标注条，支持：**矩形框选、箭头、自由画笔、马赛克、撤销、完成**。
- 标注坐标绑定在图片本身，缩放或拖拽钉图后不会错位；按 `Esc` 可退出标注。
- 复制图片、保存图片、挂到晾衣绳时都会自动合成标注与译文覆盖（没有标注时仍使用原图）。
- 历史记录中保存的始终是未修改的原图，不会破坏原始素材。

### 7. 晾衣绳：把图卡「挂」在屏幕顶部

![晾衣绳](docs/screenshots/rope.png)

- 当绳上有图卡时，屏幕顶部中央会出现一个小夹子按钮；鼠标移入会展开晾衣绳。
- 把钉图拖到屏幕顶部附近（约 90px 内）会预览晾衣绳，松手即把图卡夹到绳上。
- 图卡采用弹簧钟摆物理：挂上、鼠标掠过、点击按钮、拖动时都会产生柔和且快速收敛的摆动。
- 鼠标悬停图卡会出现 **复制 / 翻译 / 取下** 按钮；左右拖动可调整顺序；向下拖出 ≥ 90px 可重新变成可拖动的钉图。
- 鼠标离开后晾衣绳自动收回；挂图记录持久化在 `data/hung.json`，重启后仍在；从绳上「取下」的图会移入历史回收站。
- 多显示器下，晾衣绳会跟随鼠标所在屏幕展开。

### 8. 截图历史与回收站

![截图历史](docs/screenshots/history.png)

- 每条历史记录保存原图、OCR 原文、译文与翻译方向，支持搜索原文/译文。
- 双击记录可重新打开结果浮窗；也可以一键钉图或复制译文/原文。
- 删除的记录先进入**回收站**，30 天内可恢复或彻底删除；历史保留条数可在设置中调整（默认 200，范围 20–1000）。

### 9. 术语表与译后替换

![术语表](docs/screenshots/glossary.png)

- 内置常见译法修正，例如英→中「重启申请 / 此申请 → 应用程序」，中→英「遥测 → telemetry、截图工具 → screenshot tool、钉在屏幕上 → pinned」等。
- 在「设置 → 翻译 → 编辑术语表…」中可以添加自定义词条（通用 / 英→中 / 中→英），保存到 `data/glossary.json` 后**立即生效**，无需重启。

### 10. 设置与个性化

![设置](docs/screenshots/settings.png)

- 截图快捷键录制（点击后按下新组合键，`Esc` 取消）。
- 「截图后自动翻译」默认**关闭**：截图只自动钉图，点「译」按钮再翻译；可手动开启。
- 显示粘贴图片钉图的快捷键（默认 `Alt+Shift+V`）。
- 翻译方向、两个方向的模型状态检测、截图保存文件夹、历史保留条数。
- 外观：多组主题色预设 + 自定义取色；面板底纹支持纯色、点阵、纸纹、网格。

### 11. 托盘与全局快捷键

| 快捷键 | 作用 |
| --- | --- |
| `Alt+Q`（可自定义） | 框选截图并自动钉图 |
| `Alt+Shift+V` | 把剪贴板里的图片直接钉在屏幕上 |

- 托盘图标左键单击 = 开始截图，双击 = 打开截图历史。
- 托盘菜单：截图翻译、粘贴剪贴板图片钉图、截图历史、解除鼠标穿透 (n)、设置、退出。
- 单实例运行：重复启动不会出现多个托盘图标。

## 快速开始

### 系统要求

- Windows 10 / 11（x64）。OCR 依赖系统自带的 Windows OCR 引擎；若识别不到中文，请在「Windows 设置 → 时间和语言 → 语言」中安装对应语言包。
- 从源码运行需要 **Python 3.8（64 位）**；其余版本需自行确认 `winsdk` 与 `ctranslate2` 是否有可用轮子。

### 方式一：直接使用打包版

发布包（或自行打包后）的目录结构如下，保持 `models/` 与 `QuickSnap.exe` 同级即可：

```text
QuickSnap/
├─ QuickSnap.exe      单文件主程序
├─ models/            离线翻译模型（不内嵌进 exe）
│  ├─ en-zh/          英 → 中（OPUS-MT）
│  ├─ nllb/           中 → 英（NLLB-200 distilled 600M int8，优先）
│  └─ zh-en/          中 → 英（OPUS-MT，回退）
└─ data/              首次运行自动生成：配置、历史截图、晾衣绳、术语表
```

> 本仓库不包含 `models/` 与 `dist/`（体积较大，且模型遵循各自上游许可），请按下方步骤自行下载模型并打包，或下载仓库 Releases 中提供的构建产物（如果有）。

### 方式二：从源码运行

```bash
git clone https://github.com/TamakoYang/QuickSnap.git
cd QuickSnap

# 建议使用 Python 3.8 x64 虚拟环境
python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt

# 下载本地翻译模型到 models/（约 758 MB，支持 hf-mirror.com 镜像）
python scripts/fetch_models.py

# 启动
python run.py
```

### 方式三：自行打包单文件 exe

```bash
pip install pyinstaller
python -m PyInstaller QuickSnap.spec --noconfirm

# 把模型复制到 exe 同级目录（不要嵌套成 dist/models/models）
rmdir /s /q dist\models
xcopy /e /i /y models dist\models
```

打包完成后把 `dist/QuickSnap.exe` 与 `dist/models/` 放在同一目录即可分发；运行后会自动在同级目录生成 `data/`。

## 使用指南

### 场景一：截图翻译一段英文

1. 按 `Alt+Q`，拖动鼠标框选要阅读的文字，松手后图片自动钉在屏幕上。
2. 点击钉图工具条上的 **译** 按钮，等待 OCR 与翻译完成，气泡会出现在图片下方（空间不足时自动换到上方/左右）。
3. 在气泡中切换「双语 / 仅译文」、复制译文或原文；点击「编辑」可修改译文；点击「覆盖原文」可把译文贴回图片。
4. 点击工具条上的 **复制 / 保存** 即可带走带标注与覆盖效果的图片。

### 场景二：只选几个词复制或翻译

- 把鼠标移到钉图文字上，光标变为 `I` 形后拖动选中，松手自动复制并提示字数。
- 双击选中整行；右键选择「翻译选中文字」只翻译选中的内容。

### 场景三：整理桌面上的多张截图

1. 把钉图拖到屏幕顶部（约 90px 内），松手挂到晾衣绳上。
2. 悬停图卡可 **复制 / 翻译 / 取下**；左右拖动调整顺序。
3. 需要再次使用时，把图卡向下拖出 ≥ 90px，即可恢复成可拖动的钉图。
4. 不需要的图卡点「取下」会进入「截图历史 → 回收站」，30 天内可找回。

### 场景四：给截图加标注

1. 点击钉图工具条上的标注按钮（笔形图标）。
2. 在标注条选择矩形、箭头、画笔或马赛克，在图片上拖动绘制；点「撤销」回退上一笔。
3. 点「完成」退出标注；此后复制/保存/挂绳都会带上标注。

### 场景五：粘贴剪贴板图片钉图

- 复制任意图片后按 `Alt+Shift+V`（或托盘菜单「粘贴剪贴板图片钉图」），图片会直接钉在屏幕上。

### 场景六：修正翻译用词

1. 打开「设置 → 翻译 → 编辑术语表…」。
2. 输入「译文中的词」与「替换为」，选择适用方向，点击「添加词条」。
3. 词条保存到 `data/glossary.json`，之后所有翻译会按词条做译后替换，立即生效。

## 模型与致谢

翻译模型文件不随仓库分发，由 `scripts/fetch_models.py` 从 HuggingFace（优先 `hf-mirror.com` 镜像）下载：

| 目录 | 来源仓库 | 说明 |
| --- | --- | --- |
| `models/en-zh` | `Zoowr/opus-mt-en-zh-ct2-int8` | OPUS-MT 英→中，CTranslate2 int8 |
| `models/zh-en` | `jiangzhuo9357/opus-mt-zh-en-ct2` | OPUS-MT 中→英，回退模型 |
| `models/nllb` | `JustFrederik/nllb-200-distilled-600M-ct2-int8` | NLLB-200 distilled 600M int8，中→英优先模型（约 622 MB） |

- 感谢 Helsinki-NLP（OPUS-MT）、Meta AI（NLLB-200）、OpenNMT（CTranslate2）与 SentencePiece 等开源项目。
- 模型权重的许可与使用条款遵循各自上游仓库；如需商用请自行确认对应模型的许可要求。
- OCR 使用 Windows 10/11 自带的 `Windows.Media.Ocr`，不依赖第三方 OCR 库。

## 数据与隐私

- **运行时零联网**：程序不发起任何网络请求，无账号、无统计、无遥测、不自动更新。
- **本地数据目录**：优先使用程序同级的 `data/`（便携模式）；若该目录不可写（例如放在 `Program Files` 下），自动回落到 `%APPDATA%\QuickSnap`。
- `data/` 中包含：`config.json`（设置）、`history/`（截图原图与历史索引）、`hung.json`（晾衣绳图卡）、`glossary.json`（自定义术语表）。
- 删除整个程序目录（或上述数据目录）即可彻底清除所有本地数据。
- 本 README 中的界面截图均由脚本使用**合成演示内容**渲染，不包含任何真实桌面、账号或本机路径信息。

## 项目结构

```text
QuickSnap/
├─ run.py                    启动入口（开发运行 / PyInstaller 入口）
├─ requirements.txt          Python 依赖
├─ QuickSnap.spec            PyInstaller 单文件打包配置
├─ assets/                   应用图标（ico / png）
├─ docs/screenshots/         README 展示截图
├─ scripts/
│  ├─ fetch_models.py        下载并修补本地翻译模型
│  └─ make_icon.py           生成应用图标
└─ quicksnap/
   ├─ app.py                 主程序：托盘、快捷键、任务调度、钉图/晾衣绳/历史协调
   ├─ capture.py             全屏冻结遮罩与框选交互
   ├─ config.py              配置默认值、读写与数据目录解析
   ├─ ocr.py                 Windows.Media.Ocr 封装（返回文字与词框）
   ├─ translate.py           CTranslate2 翻译服务、方向判断、术语表与译后处理
   ├─ history.py             历史记录存储、回收站与过期清理
   ├─ history_window.py      截图历史面板
   ├─ pin.py                 钉图窗口、工具条、标注、译文气泡、覆盖原文、轻提示
   ├─ rope.py                晾衣绳窗口、图卡弹簧物理与小夹子按钮
   ├─ result_window.py       从历史打开的结果浮窗
   ├─ settings_window.py     设置面板
   ├─ glossary_window.py     术语表编辑窗口
   ├─ hotkey.py              全局快捷键、托盘图标与单实例互斥
   ├─ resources.py           运行时绘制的托盘图标与底纹纹理
   └─ ui/
      ├─ anim.py             弹簧、缓动与数学辅助
      ├─ shapes.py           圆角路径、阴影与卡片绘制
      ├─ theme.py            主题色、字体、底纹与样式表
      └─ widgets.py          自绘控件：开关、分段选择器、按钮、面板等
```

## 技术架构

```text
全局快捷键 Alt+Q
      │
      ▼
CaptureOverlay（冻结虚拟桌面 + 框选）
      │  选区位图
      ▼
  PinWindow（自动钉图、工具条、标注、选字、译文气泡）
      │  ├─ 后台 OCR 任务 ──► ocr.py（Windows.Media.Ocr）──► 词框缓存
      │  ├─ 翻译任务 ──────► translate.py（CTranslate2 int8）──► 译文气泡
      │  ├─ 复制/保存 ─────► export_pixmap()（合成标注 + 覆盖原文）
      │  └─ 拖到顶部 ──────► RopeWindow（晾衣绳，持久化 hung.json）
      ▼
 HistoryStore（data/history：原图 + OCR 文本 + 译文）
      │
      ├─ HistoryWindow（搜索、钉图、复制、删除、回收站）
      └─ ResultWindow（双击历史记录重新查看）
```

- UI：PyQt5 5.15 自绘控件，无边框圆角窗口与半透明阴影。
- 并发：OCR 与翻译在后台线程执行，通过 Qt 信号回传结果，界面不卡顿。
- 翻译：CTranslate2 4.5 + SentencePiece 0.2；中→英使用 NLLB 源语言标记与 `target_prefix`，英→中与回退模型使用 OPUS-MT；翻译前按段落分块，翻译后做标点与术语替换。
- 打包：PyInstaller 6 单文件模式；`ctranslate2` 动态库自动收集，模型目录与 exe 同级分发。

## 常见问题

**Q：按下快捷键没有反应？**
A：可能是快捷键被其他程序占用。打开「设置 → 通用 → 截图快捷键」重新录制一个组合；若仍失败会提示具体原因。

**Q：识别不到文字或中文识别为空？**
A：OCR 使用 Windows 系统引擎，请在「Windows 设置 → 时间和语言 → 语言」确认已安装对应语言的 OCR 组件，并保证截图区域文字清晰。

**Q：点击翻译提示模型缺失？**
A：确认 `models/en-zh` 与 `models/zh-en`（或 `models/nllb`）位于程序同级目录；从源码运行时在项目根目录执行 `python scripts/fetch_models.py`。

**Q：第一次翻译比较慢？**
A：首次翻译需要把模型加载进内存，之后会复用；模型空闲 180 秒后会自动卸载以释放内存。

**Q：钉图点不动了？**
A：钉图可能处于「鼠标穿透」状态。右键托盘图标，选择「解除鼠标穿透 (n)」即可恢复。

**Q：运行 exe 时 Windows SmartScreen 提示未知发布者？**
A：单文件 exe 未做代码签名，属于正常提示；可点击「更多信息 → 仍要运行」，或直接从源码运行 `python run.py`。

**Q：数据保存在哪里？**
A：优先在程序同级的 `data/` 目录；若该目录不可写，则保存在 `%APPDATA%\QuickSnap`。

---

<a id="english"></a>

# English

## Table of Contents

- [Introduction](#introduction)
- [Features](#features)
- [Getting Started](#getting-started)
- [Usage Guide](#usage-guide)
- [Models & Credits](#models--credits)
- [Data & Privacy](#data--privacy)
- [Project Structure](#project-structure)
- [Architecture](#architecture)
- [FAQ](#faq)

## Introduction

QuickSnap is a lightweight desktop utility for Windows 10/11. Press a global hotkey, drag to select any region of your screen, and the capture is **automatically pinned on top of your desktop**. When you need to read it, QuickSnap runs **Windows built-in OCR** and **fully offline neural machine translation** (CTranslate2 + OPUS-MT / NLLB-200) on your machine. There is **no network access at runtime, no account, no telemetry, and no auto-update**.

Design goals:

- **Frictionless workflow**: capture → auto-pin → click "Translate" only when needed, without interrupting your work.
- **Fully offline**: OCR uses `Windows.Media.Ocr`; translation uses bundled CTranslate2 int8 models.
- **Lightweight residency**: lives in the system tray, unloads translation models after 180 seconds of inactivity.
- **Polished desktop interaction**: rounded light UI, customizable accent colors and patterns, damped spring animations, and a physics-based "clothesline" for hanging pinned cards.
- **Privacy first**: screenshots, OCR text, translations and glossary entries all stay in the local `data/` folder and can be removed by deleting it.

## Features

### 1. Region capture with auto-pin

![Capture overlay](docs/screenshots/capture.png)

- Press `Alt+Q` (configurable) to freeze the virtual desktop and select a region; multi-monitor setups are supported.
- The selection shows a breathing glow, accent outline, inner white line, L-shaped corner marks and a live size badge.
- On mouse release the image is **pinned immediately** with a scale + fade-in animation — no extra "pin / copy / save" choice required.
- Very large captures (e.g. full-screen) are automatically scaled down to 72% of the screen and centered.
- Press `Esc` or right-click to cancel the selection.

### 2. Pinned images: drag, resize, lock & click-through

- Pinned images are draggable by default; 8 resize handles appear near the edges, and the mouse wheel zooms around the cursor (15%–500%).
- The floating toolbar has 6 buttons: **Translate / Copy image / Save image / Annotate / Lock / Close**.
- The context menu switches between three states: draggable, **position locked**, and **mouse click-through** (clicks pass through to windows below).
- Pins in click-through mode can be released with the tray menu item **"解除鼠标穿透 (n)"**.

### 3. Select and copy text directly on a pin

- OCR runs in the background right after capture and caches word boxes on the pin, even if you never translate it.
- Hovering over text shows an I-beam cursor: **drag** to highlight and auto-copy; **double-click** to select a whole line.
- The context menu offers copy all / copy selection / translate selection / translate full text.

### 4. Offline OCR & local translation

![Pin translation](docs/screenshots/pin-translate.png)

- **OCR**: Windows built-in `Windows.Media.Ocr` via `winsdk`; no Tesseract or extra engine needed.
- **English → Chinese**: OPUS-MT model (CTranslate2 int8) with repetition and punctuation post-processing.
- **Chinese → English**: prefers the NLLB-200 distilled 600M int8 model for more natural output, and falls back to the OPUS-MT zh→en model if unavailable.
- **Automatic direction detection** based on CJK character ratio, or pin it to en→zh / zh→en in Settings.
- **Translation bubble**: auto-translate is **off by default** — click the "译" button to translate. The bubble picks the best position (below → above → right → left) and always stays on screen.
- Supports bilingual / translation-only views, copy translation, copy original; the model is unloaded after 180 s idle to save memory.

### 5. Edit translation & overlay on the original image

![Edit translation](docs/screenshots/bubble-edit.png)

- Click **Edit** in the translation bubble to revise the translation. The edited text is written back to history and used for copying and overlays.
- Click **Overlay** to draw the translation over the original text lines (using OCR line boxes) as rounded white text blocks — like the screenshot was translated in place.
- Toggle **Cancel overlay** to restore the original image; further edits update the overlay automatically.

![Overlay translation](docs/screenshots/pin-overlay.png)

### 6. Annotation tools on pins

![Annotations](docs/screenshots/pin-annotate.png)

- Click **Annotate** on the toolbar to reveal the annotation bar: **rectangle, arrow, freehand pen, mosaic, undo, done**.
- Annotations are stored in image coordinates, so they stay aligned while zooming or moving the pin; press `Esc` to leave annotation mode.
- Copy, save and hang all export a composite image with annotations and translation overlays included (the original image is used when there are no marks).
- History always keeps the untouched original image.

### 7. Clothesline: hang cards at the top of the screen

![Clothesline](docs/screenshots/rope.png)

- When at least one card is hung, a small clip button appears at the top center of the screen; hovering over it drops the clothesline.
- Drag a pinned image near the top edge (within ~90 px) to preview the rope; release to clip the card onto it.
- Cards use damped spring pendulum physics: hanging, cursor sweeps, button clicks and drags produce a subtle sway that settles quickly.
- Hovering a card reveals **Copy / Translate / Unhang** buttons; drag horizontally to reorder; drag down ≥ 90 px to turn it back into a draggable pin.
- The rope retracts automatically when the cursor leaves; hung cards persist in `data/hung.json`; removing a card moves it to the history recycle bin.
- On multi-monitor setups the clothesline opens on the screen where the cursor currently is.

### 8. History & recycle bin

![History](docs/screenshots/history.png)

- Each record stores the original image, OCR text, translation and direction; search matches both original and translated text.
- Double-click a record to reopen it in the result window; pin it or copy the translation/original in one click.
- Deleted records go to the **recycle bin** first and can be restored or purged within 30 days; the history limit is configurable (default 200, range 20–1000).

### 9. Glossary & post-translation replacement

![Glossary](docs/screenshots/glossary.png)

- Built-in fixes for common mistranslations, e.g. en→zh "重启申请 / 此申请 → 应用程序", zh→en "遥测 → telemetry, 截图工具 → screenshot tool, 钉在屏幕上 → pinned".
- Add custom entries in **Settings → Translation → Edit glossary…** (general / en→zh / zh→en). They are stored in `data/glossary.json` and take effect immediately.

### 10. Settings & personalization

![Settings](docs/screenshots/settings.png)

- Record a new capture hotkey (press the combination, `Esc` to cancel).
- **Auto-translate after capture** is **off by default**: captures are only pinned until you click "译"; you can turn it on manually.
- Shows the paste-and-pin hotkey (default `Alt+Shift+V`).
- Translation direction, model readiness indicators, save folder, history limit.
- Appearance: accent color presets + custom color picker; panel patterns: plain, dots, paper, grid.

### 11. Tray & global hotkeys

| Hotkey | Action |
| --- | --- |
| `Alt+Q` (configurable) | Capture a region and pin it |
| `Alt+Shift+V` | Pin the image currently in the clipboard |

- Tray left-click starts a capture; double-click opens history.
- Tray menu: Capture, Paste clipboard image, History, Release click-through (n), Settings, Quit.
- Single-instance: launching again will not create a second tray icon.

## Getting Started

### Requirements

- Windows 10 / 11 (x64). OCR relies on the built-in Windows OCR engine; if Chinese text is not recognized, install the language pack in **Windows Settings → Time & Language → Language**.
- Running from source requires **Python 3.8 (64-bit)**; other versions depend on whether `winsdk` and `ctranslate2` wheels are available.

### Option A: Prebuilt package

Keep `models/` next to `QuickSnap.exe`:

```text
QuickSnap/
├─ QuickSnap.exe      single-file application
├─ models/            offline translation models (not embedded in the exe)
│  ├─ en-zh/          English → Chinese (OPUS-MT)
│  ├─ nllb/           Chinese → English (NLLB-200 distilled 600M int8, preferred)
│  └─ zh-en/          Chinese → English (OPUS-MT, fallback)
└─ data/              generated on first run: config, history, hung cards, glossary
```

> This repository does not ship `models/` or `dist/` (large binaries; models follow their upstream licenses). Download the models and build the exe as shown below, or use the artifacts in Releases if provided.

### Option B: Run from source

```bash
git clone https://github.com/TamakoYang/QuickSnap.git
cd QuickSnap

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt

# Download local translation models into models/ (~758 MB, tries hf-mirror.com first)
python scripts/fetch_models.py

python run.py
```

### Option C: Build a single-file exe

```bash
pip install pyinstaller
python -m PyInstaller QuickSnap.spec --noconfirm

# Copy models next to the exe (avoid nested dist/models/models)
rmdir /s /q dist\models
xcopy /e /i /y models dist\models
```

Distribute `dist/QuickSnap.exe` together with `dist/models/`; a `data/` folder is created beside the exe on first launch.

## Usage Guide

### Translate an English paragraph

1. Press `Alt+Q`, drag over the text and release — the capture is pinned on screen automatically.
2. Click **译** on the pin toolbar and wait for OCR + translation; the bubble appears below the image (or above / beside it when space is tight).
3. Switch between bilingual / translation-only, copy the translation or original, click **Edit** to revise the translation, or **Overlay** to place it over the original text.
4. Use **Copy / Save** on the toolbar to export the image with annotations and overlays included.

### Copy or translate just a few words

- Hover over text on a pin until the cursor becomes an I-beam, then drag to select; releasing copies the selection automatically with a character-count toast.
- Double-click to select a whole line; right-click → "翻译选中文字" translates only the selection.

### Organize multiple screenshots

1. Drag a pin near the top edge (within ~90 px) and release to hang it on the clothesline.
2. Hover a card for **Copy / Translate / Unhang**; drag horizontally to reorder.
3. Drag a card down by ≥ 90 px to turn it back into a draggable pin.
4. Removing a card moves it to **History → Recycle bin**, where it can be restored for 30 days.

### Annotate a screenshot

1. Click the pen icon on the pin toolbar.
2. Pick rectangle, arrow, pen or mosaic in the annotation bar and drag on the image; use **Undo** to remove the last stroke.
3. Click **Done** to exit annotation mode; subsequent copy/save/hang operations include the marks.

### Pin an image from the clipboard

- Copy any image, then press `Alt+Shift+V` (or use the tray menu item) to pin it directly.

### Customize translation wording

1. Open **Settings → Translation → Edit glossary…**.
2. Enter the term in the translation and its replacement, choose a direction, and click **Add entry**.
3. Entries are saved to `data/glossary.json` and applied to all following translations immediately.

## Models & Credits

Model files are not included in this repository and are downloaded by `scripts/fetch_models.py` from HuggingFace (trying `hf-mirror.com` first):

| Folder | Source repository | Notes |
| --- | --- | --- |
| `models/en-zh` | `Zoowr/opus-mt-en-zh-ct2-int8` | OPUS-MT English→Chinese, CTranslate2 int8 |
| `models/zh-en` | `jiangzhuo9357/opus-mt-zh-en-ct2` | OPUS-MT Chinese→English fallback |
| `models/nllb` | `JustFrederik/nllb-200-distilled-600M-ct2-int8` | NLLB-200 distilled 600M int8, preferred for zh→en (~622 MB) |

- Thanks to Helsinki-NLP (OPUS-MT), Meta AI (NLLB-200), OpenNMT (CTranslate2) and SentencePiece.
- Model weights remain under the licenses of their respective upstream repositories; check those licenses before commercial use.
- OCR uses the built-in Windows 10/11 `Windows.Media.Ocr` engine — no third-party OCR library is required.

## Data & Privacy

- **No network at runtime**: the app makes no network requests, has no accounts, no analytics, no telemetry and no auto-update.
- **Local data folder**: `data/` next to the executable (portable mode); if that folder is not writable (e.g. under `Program Files`), `%APPDATA%\QuickSnap` is used instead.
- `data/` contains `config.json` (settings), `history/` (captured images and index), `hung.json` (clothesline cards) and `glossary.json` (custom terms).
- Deleting the app folder (or the data folder above) removes all local data.
- All UI screenshots in this README were rendered by a script using **synthetic demo content**; no real desktop, account or local path information is included.

## Project Structure

```text
QuickSnap/
├─ run.py                    entry point (dev run / PyInstaller entry)
├─ requirements.txt          Python dependencies
├─ QuickSnap.spec            PyInstaller single-file build config
├─ assets/                   app icons (ico / png)
├─ docs/screenshots/         README screenshots
├─ scripts/
│  ├─ fetch_models.py        download & patch local translation models
│  └─ make_icon.py           generate app icons
└─ quicksnap/
   ├─ app.py                 main app: tray, hotkeys, jobs, pins/rope/history coordination
   ├─ capture.py             frozen desktop overlay & region selection
   ├─ config.py              defaults, config IO, data directory resolution
   ├─ ocr.py                 Windows.Media.Ocr wrapper (text + word boxes)
   ├─ translate.py           CTranslate2 service, direction detection, glossary & polish
   ├─ history.py             history store, recycle bin and expiry
   ├─ history_window.py      history panel
   ├─ pin.py                 pin window, toolbar, annotations, translation bubble, overlay, toast
   ├─ rope.py                clothesline window, card spring physics, clip button
   ├─ result_window.py       result window opened from history
   ├─ settings_window.py     settings panel
   ├─ glossary_window.py     glossary editor
   ├─ hotkey.py              global hotkeys, tray icon, single-instance guard
   ├─ resources.py           runtime-painted tray icon and pattern tiles
   └─ ui/
      ├─ anim.py             springs, easing and math helpers
      ├─ shapes.py           rounded paths, shadows and card painting
      ├─ theme.py            accent colors, fonts, patterns and stylesheet
      └─ widgets.py          custom widgets: switches, segmented controls, buttons, panels
```

## Architecture

```text
Global hotkey Alt+Q
      │
      ▼
CaptureOverlay (frozen virtual desktop + region selection)
      │  selected pixmap
      ▼
  PinWindow (auto-pin, toolbar, annotations, text selection, translation bubble)
      │  ├─ background OCR ──► ocr.py (Windows.Media.Ocr) ──► cached word boxes
      │  ├─ translation ─────► translate.py (CTranslate2 int8) ──► bubble
      │  ├─ copy / save ─────► export_pixmap() (composite annotations + overlay)
      │  └─ drag to top ─────► RopeWindow (clothesline, persisted in hung.json)
      ▼
 HistoryStore (data/history: original image + OCR text + translation)
      │
      ├─ HistoryWindow (search, pin, copy, delete, recycle bin)
      └─ ResultWindow (reopen a record on double-click)
```

- UI: PyQt5 5.15 with custom-painted widgets, frameless rounded windows and translucent shadows.
- Concurrency: OCR and translation run on background threads and report back through Qt signals, keeping the UI responsive.
- Translation: CTranslate2 4.5 + SentencePiece 0.2; zh→en uses NLLB source language tokens and `target_prefix`, while en→zh and the fallback use OPUS-MT; text is chunked by paragraph and polished afterward.
- Packaging: PyInstaller 6 one-file mode; `ctranslate2` dynamic libraries are collected automatically and models are distributed next to the exe.

## FAQ

**Hotkey does nothing?**
It may be occupied by another app. Re-record a combination in **Settings → General → Capture hotkey**; a failure reason is shown if registration fails.

**No text recognized / Chinese OCR is empty?**
OCR uses the Windows engine. Make sure the OCR component for the language is installed in **Windows Settings → Time & Language → Language** and the selected region is legible.

**Translation says models are missing?**
Make sure `models/en-zh` and `models/zh-en` (or `models/nllb`) sit next to the executable; when running from source, run `python scripts/fetch_models.py` in the project root.

**The first translation is slow?**
The model is loaded into memory on first use and reused afterward; it is unloaded after 180 seconds of inactivity.

**A pin no longer responds to clicks?**
It may be in click-through mode. Right-click the tray icon and choose **"解除鼠标穿透 (n)"**.

**Windows SmartScreen warns about an unknown publisher?**
The single-file exe is unsigned, which is expected. Click "More info → Run anyway", or run `python run.py` from source.

**Where is my data stored?**
`data/` next to the executable when writable; otherwise `%APPDATA%\QuickSnap`.

---

<p align="center">
  <sub>Built with PyQt5 · Runs fully offline · Your screenshots never leave your device.</sub>
</p>
