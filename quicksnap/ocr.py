# -*- coding: utf-8 -*-
"""Windows 系统 OCR（Windows.Media.Ocr）封装。

纯本地离线，依赖系统自带 OCR 引擎；通过 winsdk 调用 WinRT 异步接口，
在后台线程中执行，不阻塞界面。
"""
import asyncio
import io
import threading

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PyQt5.QtGui import QImage

_engine = None
_engine_lock = threading.Lock()

CJK_PUNCT = "，。！？；：、（）【】《》“”‘’…—"
NO_SPACE_BEFORE = ",.!?;:%)]}，。！？；：、）】》”’"
NO_SPACE_AFTER = "([{（【《“‘"


class OcrError(Exception):
    """带友好提示的 OCR 异常。"""


def _is_cjk(ch):
    return ("\u4e00" <= ch <= "\u9fff") or ("\u3400" <= ch <= "\u4dbf") or (ch in CJK_PUNCT)


def _join_words(words):
    out = ""
    for w in words:
        w = (w or "").strip()
        if not w:
            continue
        if not out:
            out = w
            continue
        if _is_cjk(out[-1]) and _is_cjk(w[0]):
            out += w
        elif w[0] in NO_SPACE_BEFORE or out[-1] in NO_SPACE_AFTER:
            out += w
        else:
            out += " " + w
    return out


SENTENCE_END = "。！？.!?;；"


def _join_lines(lines):
    out = ""
    for ln in lines:
        t = (ln or "").strip()
        if not t:
            continue
        if not out:
            out = t
            continue
        last, first = out[-1], t[0]
        if last == "-" and len(out) > 1 and out[-2].isalpha() and first.islower():
            out = out[:-1] + t  # 英文行尾连字符断词
        elif last in SENTENCE_END:
            out += "\n" + t  # 上一行已是完整句子，换行交给翻译分句
        elif _is_cjk(last) and _is_cjk(first):
            out += t  # 中文自动换行直接拼接
        elif first in NO_SPACE_BEFORE or last in NO_SPACE_AFTER:
            out += t
        else:
            out += " " + t
    return out


async def _get_engine():
    global _engine
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is not None:
            return _engine
        from winsdk.windows.globalization import Language
        from winsdk.windows.media.ocr import OcrEngine

        engine = None
        for tag in ("zh-Hans-CN", "zh-Hans", "en-US"):
            try:
                engine = OcrEngine.try_create_from_language(Language(tag))
            except Exception:  # noqa: BLE001
                engine = None
            if engine is not None:
                break
        if engine is None:
            try:
                engine = OcrEngine.try_create_from_user_profile_languages()
            except Exception:  # noqa: BLE001
                engine = None
        if engine is None:
            langs = OcrEngine.available_recognizer_languages
            if langs:
                engine = OcrEngine.try_create_from_language(langs[0])
        _engine = engine
        return _engine


async def _recognize_async(png_bytes):
    from winsdk.windows.graphics.imaging import BitmapDecoder
    from winsdk.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = await _get_engine()
    if engine is None:
        raise OcrError("系统未安装 OCR 识别语言包。请在「设置 → 时间和语言 → 语言」中添加中文或英文语言包后重试。")
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png_bytes)
    await writer.store_async()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return result


def _prepare(image):
    """小图放大以提升识别率，超大图缩小到引擎上限内。"""
    w, h = image.width(), image.height()
    if w <= 0 or h <= 0:
        return image
    m = max(w, h)
    if m > 9000:
        return image.scaled(9000, 9000, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if m < 900:
        factor = 2 if m < 450 else 1.5
        return image.scaled(int(w * factor), int(h * factor), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return image


def _to_png_bytes(image):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    image.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def join_words(words):
    """按中英文习惯拼接同一行内的词（供选字复制复用）。"""
    return _join_words(words)


def recognize_words(image):
    """识别 QImage，返回 (纯文本, 词框列表)。

    词框坐标为原图像素坐标：{"text", "x", "y", "w", "h", "line"}。
    """
    if image is None or image.isNull():
        return "", []
    try:
        prepared = _prepare(image.convertToFormat(QImage.Format_RGB32))
        factor = prepared.width() / float(max(1, image.width()))
        result = asyncio.run(_recognize_async(_to_png_bytes(prepared)))
    except OcrError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise OcrError("文字识别失败：%s" % exc)
    lines = []
    out_words = []
    line_no = 0
    for line in result.lines:
        wt = []
        for w in line.words:
            txt = w.text or ""
            if not txt:
                continue
            r = w.bounding_rect
            out_words.append({
                "text": txt,
                "x": float(r.x) / factor, "y": float(r.y) / factor,
                "w": float(r.width) / factor, "h": float(r.height) / factor,
                "line": line_no,
            })
            wt.append(txt)
        if wt:
            lines.append(_join_words(wt))
            line_no += 1
        else:
            lines.append(line.text)
    return _join_lines(lines).strip(), out_words


def recognize(image):
    """识别 QImage 中的文字，返回拼接好的纯文本；无文字时返回空字符串。"""
    return recognize_words(image)[0]
