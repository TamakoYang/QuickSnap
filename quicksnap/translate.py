# -*- coding: utf-8 -*-
"""本地翻译：CTranslate2 + SentencePiece，纯 CPU 离线推理。

模型目录结构（与 exe 同级）：
    models/en-zh/{model.bin, config.json, shared_vocabulary.json, source.spm, target.spm}  英→中（OPUS-MT）
    models/zh-en/{...}                                                                     中→英（OPUS-MT，备用）
    models/nllb/{model.bin, config.json, shared_vocabulary.txt, sentencepiece.bpe.model}   NLLB-600M int8（中→英优先）
"""
import gc
import json
import os
import re
import threading
import time
from pathlib import Path

EN_ZH = "en-zh"
ZH_EN = "zh-en"
DIRECTIONS = (EN_ZH, ZH_EN)

# OPUS-MT en->zh 是多目标语言模型，需要在源句前加简体中文标记
EN_ZH_TAG = ">>cmn_Hans<<"
# Marian 模型的源句末尾需要追加 EOS 标记，否则输出会退化重复
EOS_TOKEN = "</s>"
MODEL_FILES = ("model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm")
NLLB_FILES = ("model.bin", "config.json", "shared_vocabulary.txt", "sentencepiece.bpe.model")
NLLB_SRC = {EN_ZH: "eng_Latn", ZH_EN: "zho_Hans"}
NLLB_TGT = {EN_ZH: "zho_Hans", ZH_EN: "eng_Latn"}
MAX_CHUNK_CHARS = 240
IDLE_UNLOAD_SECONDS = 180


class TranslationError(Exception):
    """带友好提示的翻译异常。"""


class ModelMissingError(TranslationError):
    pass


def detect_direction(text):
    """根据文字内容判断翻译方向：中文占比高判为 zh-en，否则 en-zh。"""
    cjk = 0
    latin = 0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff":
            cjk += 1
        elif ch.isascii() and ch.isalpha():
            latin += 1
    if cjk == 0:
        return EN_ZH
    if latin == 0:
        return ZH_EN
    return ZH_EN if cjk >= (cjk + latin) * 0.3 else EN_ZH


def split_sentences(text):
    parts = re.split(r"(?<=[。！？!?])|(?<=\.)\s+|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def _hard_split(sentence, limit):
    pieces = []
    rest = sentence
    while len(rest) > limit:
        cut = limit
        for sep in ("，", ",", "；", ";", "、", " "):
            idx = rest.rfind(sep, int(limit * 0.5), limit)
            if idx > 0:
                cut = idx + 1
                break
        pieces.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        pieces.append(rest)
    return pieces


def split_chunks(text):
    chunks = []
    buf = ""
    for sent in split_sentences(text):
        pieces = _hard_split(sent, MAX_CHUNK_CHARS) if len(sent) > MAX_CHUNK_CHARS else [sent]
        for piece in pieces:
            if buf and len(buf) + len(piece) > MAX_CHUNK_CHARS:
                chunks.append(buf)
                buf = piece
                continue
            if not buf:
                buf = piece
            elif _is_cjk(buf[-1]) or _is_cjk(piece[0]):
                buf += piece
            else:
                buf += " " + piece
    if buf:
        chunks.append(buf)
    return chunks or ([text.strip()] if text.strip() else [])


def _is_cjk(ch):
    return ("\u4e00" <= ch <= "\u9fff") or ("\u3000" <= ch <= "\u303f") or ("\uff00" <= ch <= "\uffef")


def polish(text, direction, source=""):
    """清理模型输出：多余空格、英文标点转中文标点、句首大小写等。"""
    out = (text or "").strip()
    if direction == EN_ZH:
        # 中文语境下把模型偶尔输出的半角标点统一成全角，并去掉标点前空格
        out = re.sub(r"\s+([，。！？；：、）】》”’])", r"\1", out)
        out = re.sub(r"([（【《“‘])\s+", r"\1", out)
        out = re.sub(r"(?<=[\u4e00-\u9fff])\s*,\s*", "，", out)
        out = re.sub(r"(?<=[\u4e00-\u9fff])\s*\.\s*(?=[\u4e00-\u9fff]|$)", "。", out)
        out = re.sub(r"(?<=[\u4e00-\u9fff])\s*:\s*", "：", out)
        out = re.sub(r"(?<=[\u4e00-\u9fff])\s*;\s*", "；", out)
        out = re.sub(r"(?<=[\u4e00-\u9fff])\s*\?\s*", "？", out)
        out = re.sub(r"(?<=[\u4e00-\u9fff])\s*!\s*", "！", out)
        out = re.sub(r"\s+([。，！？；：])", r"\1", out)
        out = re.sub(r"([。！？])(?:\s*[。！？.])+$", r"\1", out)
        if out.endswith("...") and not source.rstrip().endswith("..."):
            out = out[:-3].rstrip() + "。"
        out = re.sub(r"\s{2,}", " ", out)
    else:
        out = re.sub(r"\s+([,.;:!?])", r"\1", out)
        out = re.sub(r"([,.;:!?])(?=[A-Za-z])", r"\1 ", out)
        out = re.sub(r"\s{2,}", " ", out)
        if out and out[0].islower():
            out = out[0].upper() + out[1:]
    return out.strip()


def apply_glossary(text, direction, source, entries):
    """内置术语修正 + 用户自定义术语的译后替换。"""
    out = text or ""
    if direction == EN_ZH:
        # 修正 NLLB 把 application 译成“申请”的常见偏差
        out = re.sub(r"(重新启动|重启|启动|关闭|打开|退出|安装|卸载|更新)(该|此|本)?申请", r"\1\2应用程序", out)
        out = re.sub(r"(该|此|本)申请", r"\1应用程序", out)
    elif direction == ZH_EN:
        src = source or ""
        if "遥测" in src:
            out = out.replace("remote sensing", "telemetry").replace("Remote sensing", "Telemetry")
        if "截图" in src:
            out = out.replace("screening tool", "screenshot tool").replace("Screening tool", "Screenshot tool")
            out = re.sub(r"After the scan\b", "After taking a screenshot", out)
        out = out.replace("nailed to the screen", "pinned to the screen")
    for e in entries or []:
        d = e.get("direction", "auto")
        if d not in ("auto", direction):
            continue
        s, dst = e.get("src", ""), e.get("dst", "")
        if s and dst and s in out:
            out = out.replace(s, dst)
    return out


class TranslationService:
    def __init__(self, models_dir, idle_seconds=IDLE_UNLOAD_SECONDS, glossary_path=None):
        self.models_dir = Path(models_dir)
        self.idle_seconds = idle_seconds
        self.glossary_path = Path(glossary_path) if glossary_path else None
        self._glossary_cache = []
        self._glossary_mtime = None
        self._lock = threading.Lock()
        self._key = None            # (engine, direction)
        self._translator = None
        self._sp_src = None
        self._sp_tgt = None
        self._last_used = 0.0

    def _user_glossary(self):
        """读取用户术语表（按修改时间缓存，编辑保存后即时生效）。"""
        if not self.glossary_path:
            return []
        try:
            mtime = self.glossary_path.stat().st_mtime
        except OSError:
            return []
        if self._glossary_mtime != mtime:
            try:
                raw = json.loads(self.glossary_path.read_text(encoding="utf-8"))
                items = []
                if isinstance(raw, list):
                    for e in raw:
                        if isinstance(e, dict) and str(e.get("src", "")).strip() and str(e.get("dst", "")).strip():
                            items.append({
                                "src": str(e["src"]).strip(), "dst": str(e["dst"]).strip(),
                                "direction": str(e.get("direction", "auto")),
                            })
                self._glossary_cache = items
                self._glossary_mtime = mtime
            except Exception:  # noqa: BLE001 术语表损坏时忽略
                self._glossary_cache = []
        return self._glossary_cache

    # ---------- 模型探测 ----------
    def model_path(self, direction):
        return self.models_dir / direction

    def nllb_path(self):
        return self.models_dir / "nllb"

    def nllb_available(self):
        d = self.nllb_path()
        return all((d / f).exists() and (d / f).stat().st_size > 0 for f in NLLB_FILES)

    def opus_available(self, direction):
        d = self.model_path(direction)
        return all((d / f).exists() and (d / f).stat().st_size > 0 for f in MODEL_FILES)

    def engine_for(self, direction):
        """选择引擎：中→英优先高精度 NLLB；英→中优先 OPUS-MT（中文表达更自然）。"""
        if direction == ZH_EN and self.nllb_available():
            return "nllb"
        if direction == EN_ZH and self.opus_available(EN_ZH):
            return "opus"
        if direction == ZH_EN and self.opus_available(ZH_EN):
            return "opus"
        if self.nllb_available():
            return "nllb"
        return None

    def available(self, direction):
        return self.engine_for(direction) is not None

    def model_desc(self, direction):
        if self.engine_for(direction) == "nllb":
            return "models/nllb · 高精度离线模型"
        return "models/%s" % direction

    def loaded_direction(self):
        return self._key[1] if self._key else None

    def _unload(self):
        self._translator = None
        self._sp_src = None
        self._sp_tgt = None
        self._key = None
        gc.collect()

    def _load(self, direction):
        engine = self.engine_for(direction)
        if engine is None:
            raise ModelMissingError(
                "翻译模型未就绪：缺少 models/%s 或 models/nllb 文件夹。\n"
                "请确认 models 文件夹与 QuickSnap.exe 位于同一目录。" % direction
            )
        key = (engine, direction)
        if self._key == key and self._translator is not None:
            self._last_used = time.time()
            return engine
        self._unload()
        os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
        try:
            import ctranslate2
            import sentencepiece as spm
        except Exception as exc:  # noqa: BLE001
            raise TranslationError("翻译组件加载失败：%s" % exc)
        d = self.nllb_path() if engine == "nllb" else self.model_path(direction)
        try:
            threads = 2 if engine == "opus" else 4
            self._translator = ctranslate2.Translator(
                str(d), device="cpu", compute_type="int8", intra_threads=threads, inter_threads=1
            )
            if engine == "nllb":
                sp = spm.SentencePieceProcessor(model_file=str(d / "sentencepiece.bpe.model"))
                self._sp_src = sp
                self._sp_tgt = sp
            else:
                self._sp_src = spm.SentencePieceProcessor(model_file=str(d / "source.spm"))
                self._sp_tgt = spm.SentencePieceProcessor(model_file=str(d / "target.spm"))
        except Exception as exc:  # noqa: BLE001
            self._unload()
            raise TranslationError("翻译模型文件损坏或不完整（%s）：%s" % (d.name, exc))
        self._key = key
        self._last_used = time.time()
        return engine

    def maybe_unload(self):
        """空闲超时后释放模型内存，由主线程定时调用。"""
        if not self._lock.acquire(blocking=False):
            return
        try:
            if self._translator is not None and time.time() - self._last_used > self.idle_seconds:
                self._unload()
        finally:
            self._lock.release()

    def unload(self):
        with self._lock:
            self._unload()

    # ---------- 推理 ----------
    def _translate_chunk(self, engine, direction, chunk):
        if engine == "nllb":
            tokens = [NLLB_SRC[direction]] + self._sp_src.encode(chunk, out_type=str) + [EOS_TOKEN]
            tgt = NLLB_TGT[direction]
            result = self._translator.translate_batch(
                [tokens], target_prefix=[[tgt]], beam_size=4, max_decoding_length=320,
                repetition_penalty=1.12, no_repeat_ngram_size=3,
            )
            hyp = list(result[0].hypotheses[0])
            if hyp and hyp[0] == tgt:
                hyp = hyp[1:]
            hyp = [t for t in hyp if t != "<unk>"]
            return self._sp_tgt.decode(hyp)
        tokens = self._sp_src.encode(chunk, out_type=str)
        if direction == EN_ZH:
            tokens = [EN_ZH_TAG] + tokens
        tokens = tokens + [EOS_TOKEN]
        result = self._translator.translate_batch(
            [tokens], beam_size=4, max_decoding_length=320,
            repetition_penalty=1.05, no_repeat_ngram_size=3,
        )
        return self._sp_tgt.decode(result[0].hypotheses[0])

    def translate(self, text, direction="auto"):
        """翻译文本，返回 (译文, 实际方向)。"""
        text = (text or "").strip()
        if not text:
            return "", ""
        if direction not in DIRECTIONS:
            direction = detect_direction(text)
        with self._lock:
            engine = self._load(direction)
            outputs = []
            for chunk in split_chunks(text):
                outputs.append(self._translate_chunk(engine, direction, chunk))
            self._last_used = time.time()
        joiner = "" if direction == EN_ZH else " "
        merged = joiner.join(o.strip() for o in outputs if o.strip())
        result = polish(merged, direction, source=text)
        result = apply_glossary(result, direction, text, self._user_glossary())
        return result, direction
