# -*- coding: utf-8 -*-
"""QuickSnap 主程序：装配托盘、全局快捷键、截图流程、后台识别翻译管线、钉图与晾衣绳。"""
import ctypes
import os
import sys
import time

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

from PyQt5.QtCore import QObject, QThread, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QApplication, QSystemTrayIcon

from . import resources
from .capture import CaptureOverlay, grab_desktop
from .config import Config, data_dir, models_dir
from .history import HistoryStore
from .history_window import HistoryWindow
from .hotkey import HotkeyManager, TrayIcon, acquire_single_instance
from .ocr import OcrError, recognize_words
from .pin import PinWindow
from .result_window import ResultWindow
from .rope import RopeDock
from .settings_window import SettingsWindow
from .translate import TranslationError, TranslationService
from .ui.theme import theme


class PipelineWorker(QObject):
    """在后台线程中执行 OCR 与翻译，不阻塞界面。"""
    progress = pyqtSignal(str, str)            # (job_id, stage)
    finished = pyqtSignal(str, str, str, str)  # (job_id, 原文, 译文, 方向)
    failed = pyqtSignal(str, str, str, str)    # (job_id, 标题, 提示, 已识别原文)
    words_ready = pyqtSignal(str, object)      # (job_id, 词框)
    ocr_done = pyqtSignal(str, str, object)    # (job_id, 文本, 词框)
    ocr_failed = pyqtSignal(str, str, str)     # (job_id, 标题, 提示)
    text_translated = pyqtSignal(str, str, str)
    text_failed = pyqtSignal(str, str)

    def __init__(self, service):
        super().__init__()
        self._service = service

    @pyqtSlot(str, object, str)
    def run(self, job_id, image, direction_mode):
        try:
            self.progress.emit(job_id, "ocr")
            text, words = recognize_words(image)
        except OcrError as exc:
            self.failed.emit(job_id, "识别失败", str(exc), "")
            return
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(job_id, "识别失败", "文字识别出现异常：%s" % exc, "")
            return
        self.words_ready.emit(job_id, words)
        if not text:
            self.failed.emit(job_id, "没有识别到文字", "试试框选更清晰、文字更完整的区域。", "")
            return
        self.progress.emit(job_id, "translate")
        try:
            translated, direction = self._service.translate(text, direction_mode)
        except TranslationError as exc:
            self.failed.emit(job_id, "翻译失败", str(exc), text)
            return
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(job_id, "翻译失败", "翻译过程出现异常：%s" % exc, text)
            return
        self.finished.emit(job_id, text, translated, direction)

    @pyqtSlot(str, object)
    def run_ocr(self, job_id, image):
        try:
            text, words = recognize_words(image)
        except OcrError as exc:
            self.ocr_failed.emit(job_id, "识别失败", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            self.ocr_failed.emit(job_id, "识别失败", "文字识别出现异常：%s" % exc)
            return
        self.ocr_done.emit(job_id, text, words)

    @pyqtSlot(str, str, str)
    def run_text(self, job_id, text, direction_mode):
        try:
            translated, direction = self._service.translate(text, direction_mode)
        except TranslationError as exc:
            self.text_failed.emit(job_id, str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            self.text_failed.emit(job_id, "翻译过程出现异常：%s" % exc)
            return
        self.text_translated.emit(job_id, translated, direction)


class QuickSnapApp(QObject):
    request_pipeline = pyqtSignal(str, object, str)
    request_ocr = pyqtSignal(str, object)
    request_text = pyqtSignal(str, str, str)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = Config()
        theme.set_accent(self.cfg.get("accent"))
        theme.set_pattern(self.cfg.get("pattern"))
        app.setFont(theme.font(13))
        app.setStyleSheet(theme.qss())

        self.store = HistoryStore(data_dir() / "history", self.cfg.get("history_limit", 200))
        self.service = TranslationService(models_dir(), glossary_path=data_dir() / "glossary.json")

        # 后台识别翻译线程
        self._thread = QThread(self)
        self._worker = PipelineWorker(self.service)
        self._worker.moveToThread(self._thread)
        self.request_pipeline.connect(self._worker.run)
        self.request_ocr.connect(self._worker.run_ocr)
        self.request_text.connect(self._worker.run_text)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_pipeline_finished)
        self._worker.failed.connect(self._on_pipeline_failed)
        self._worker.words_ready.connect(self._on_words_ready)
        self._worker.ocr_done.connect(self._on_ocr_done)
        self._worker.ocr_failed.connect(self._on_ocr_failed)
        self._worker.text_translated.connect(self._on_text_translated)
        self._worker.text_failed.connect(self._on_text_failed)
        self._thread.start()

        # 托盘
        self.tray = TrayIcon(self)
        self.tray.set_hotkey(self.cfg.get("hotkey"))
        self.tray.refresh_icon()
        self.tray.capture_requested.connect(self.start_capture)
        self.tray.paste_requested.connect(self.paste_clipboard_pin)
        self.tray.history_requested.connect(self.open_history)
        self.tray.unclick_requested.connect(self.release_click_through)
        self.tray.settings_requested.connect(self.open_settings)
        self.tray.quit_requested.connect(self.quit)
        self.tray.show()

        # 全局快捷键
        self.hotkey = HotkeyManager(self)
        self.hotkey.activated.connect(self.start_capture)
        self.hotkey.paste_activated.connect(self.paste_clipboard_pin)
        paste_key = self.cfg.get("paste_hotkey", "Alt+Shift+V")
        okp, _errp = self.hotkey.register_paste(paste_key)
        self.tray.set_paste_hotkey(paste_key if okp else "")
        ok, err = self.hotkey.register(self.cfg.get("hotkey"))
        if not ok:
            QTimer.singleShot(
                900,
                lambda: self.tray.showMessage(
                    "快捷键未生效", "%s\n可在托盘菜单「设置」中更换快捷键。" % err,
                    QSystemTrayIcon.Warning, 6000,
                ),
            )

        self._overlay = None
        self._result_win = None
        self._history_win = None
        self._settings_win = None
        self._pins = []
        self._job = None
        self._jobs = {}
        self._words_cache = {}

        # 顶部晾衣绳
        self.rope = RopeDock(self)
        self.rope.copy_requested.connect(self._on_rope_copy)
        self.rope.translate_requested.connect(self._on_rope_translate)
        self.rope.remove_requested.connect(self._on_rope_remove)
        self.rope.unhang_requested.connect(self._on_rope_unhang)
        self.rope.restore(self.store)

        # 空闲时自动卸载翻译模型，释放内存
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(60000)
        self._idle_timer.timeout.connect(self.service.maybe_unload)
        self._idle_timer.start()

    # ---------- 启动 ----------
    def start(self):
        self.app.setWindowIcon(resources.app_icon(theme.accent))
        if not self.cfg.get("welcomed", False):
            self.cfg.data["welcomed"] = True
            self.cfg.save()
            QTimer.singleShot(
                700,
                lambda: self.tray.showMessage(
                    "QuickSnap 已启动",
                    "按 %s 开始截图：松手后图片会自动钉在屏幕上。把钉图拖到屏幕顶部可挂到晾衣绳。" % self.cfg.get("hotkey"),
                    QSystemTrayIcon.Information, 5000,
                ),
            )

    # ---------- 截图流程 ----------
    def start_capture(self):
        if self._overlay is not None:
            return
        self._close_result()
        virtual, shots = grab_desktop()
        overlay = CaptureOverlay(virtual, shots)
        overlay.finished.connect(self._on_selection)
        overlay.cancelled.connect(self._drop_overlay)
        self._overlay = overlay
        overlay.show_overlay()

    def _drop_overlay(self):
        if self._overlay is not None:
            try:
                self._overlay.deleteLater()
            except RuntimeError:
                pass
            self._overlay = None

    def _on_selection(self, pixmap, rect):
        self._drop_overlay()
        image = pixmap.toImage()
        item = self.store.add_image(image)
        self._close_result()
        self._job = None
        pos = rect.topLeft() if rect is not None else None
        self._open_pin(pixmap, pos, item.id, auto_translate=bool(self.cfg.get("auto_translate", False)))

    def paste_clipboard_pin(self):
        img = QApplication.clipboard().image()
        if img is None or img.isNull():
            self.tray.showMessage("剪贴板里没有图片", "先复制一张图片或截图，再使用「粘贴剪贴板图片钉图」。",
                                  QSystemTrayIcon.Information, 3000)
            return
        item = self.store.add_image(img)
        pm = QPixmap.fromImage(img)
        self._open_pin(pm, None, item.id, auto_translate=bool(self.cfg.get("auto_translate", False)))

    # ---------- 后台任务分发 ----------
    def _dispatch(self):
        job = self._job
        if job is None or job.get("image") is None:
            return
        self._jobs[job["id"]] = {"kind": "result", "item_id": job["item_id"]}
        self.request_pipeline.emit(job["id"], job["image"], self.cfg.get("direction", "auto"))

    def _on_translate_requested(self):
        job = self._job
        if job is None or self._result_win is None:
            return
        self._result_win.begin_loading()
        self._dispatch()

    def _on_progress(self, job_id, stage):
        job = self._jobs.get(job_id)
        if job is None:
            return
        if job["kind"] == "result":
            if self._job is not None and job_id == self._job["id"] and self._result_win is not None:
                try:
                    self._result_win.set_stage(stage)
                except RuntimeError:
                    self._result_win = None
        elif job["kind"] == "pintr":
            pin = self._pin_by_id(job.get("item_id"))
            if pin is not None:
                try:
                    pin.set_translate_stage(stage)
                except RuntimeError:
                    pass

    def _on_words_ready(self, job_id, words):
        job = self._jobs.get(job_id)
        if job is None:
            return
        item_id = job.get("item_id")
        if not item_id:
            return
        self._words_cache[item_id] = words
        pin = self._pin_by_id(item_id)
        if pin is not None:
            try:
                pin.set_words(words)
            except RuntimeError:
                pass

    def _on_ocr_done(self, job_id, text, words):
        job = self._jobs.pop(job_id, None)
        if job is None:
            return
        item_id = job.get("item_id")
        if not item_id:
            return
        self._words_cache[item_id] = words
        if text:
            item = self.store.get(item_id)
            if item is not None and not item.ocr_text:
                self.store.update(item_id, ocr_text=text)
        pin = self._pin_by_id(item_id)
        if pin is not None:
            try:
                pin.set_words(words, text)
            except RuntimeError:
                pass

    def _on_ocr_failed(self, job_id, _title, _message):
        self._jobs.pop(job_id, None)

    def _on_pipeline_finished(self, job_id, original, translated, direction):
        job = self._jobs.pop(job_id, None)
        if job is None:
            return
        kind = job["kind"]
        if kind == "result":
            if self._job is None or job_id != self._job["id"]:
                return
            self.store.update(job_id, ocr_text=original, translated_text=translated, direction=direction)
            if self._result_win is not None:
                try:
                    self._result_win.show_result(original, translated, direction)
                except RuntimeError:
                    self._result_win = None
        elif kind == "pintr":
            item_id = job.get("item_id")
            self.store.update(item_id, ocr_text=original, translated_text=translated, direction=direction)
            pin = self._pin_by_id(item_id)
            if pin is not None:
                try:
                    pin.set_text(original)
                    pin.show_translation(original, translated, direction)
                except RuntimeError:
                    pass

    def _on_pipeline_failed(self, job_id, title, message, original):
        job = self._jobs.pop(job_id, None)
        if job is None:
            return
        kind = job["kind"]
        if kind == "result":
            if self._job is None or job_id != self._job["id"]:
                return
            if original:
                self.store.update(job_id, ocr_text=original)
            if self._result_win is not None:
                try:
                    self._result_win.show_error(title, message, original)
                except RuntimeError:
                    self._result_win = None
        elif kind == "pintr":
            item_id = job.get("item_id")
            if original:
                self.store.update(item_id, ocr_text=original)
            pin = self._pin_by_id(item_id)
            if pin is not None:
                try:
                    if original:
                        pin.set_text(original)
                    pin.show_translation_error(title, message)
                except RuntimeError:
                    pass

    def _on_text_translated(self, job_id, translated, direction):
        job = self._jobs.pop(job_id, None)
        if job is None or job["kind"] != "sel":
            return
        pin = job.get("pin")
        if pin is not None:
            try:
                pin.show_selection_translation(job.get("source", ""), translated, direction)
            except RuntimeError:
                pass

    def _on_text_failed(self, job_id, message):
        job = self._jobs.pop(job_id, None)
        pin = job.get("pin") if job else None
        if pin is not None:
            try:
                pin.toast("翻译失败：%s" % message)
            except RuntimeError:
                pass

    # ---------- 历史查看浮窗 ----------
    def _on_result_closed(self):
        self._result_win = None

    def _close_result(self):
        if self._result_win is not None:
            win = self._result_win
            self._result_win = None
            try:
                win.close()
                win.deleteLater()
            except RuntimeError:
                pass

    def _on_save_requested(self):
        job = self._job
        win = self._result_win
        if job is None or win is None:
            return
        item = self.store.get(job["item_id"])
        try:
            dest = self.store.export_image(item, self.cfg.effective_save_dir())
        except Exception as exc:  # noqa: BLE001
            try:
                win.set_notice("保存失败：%s" % exc, error=True)
            except RuntimeError:
                pass
            return
        try:
            win.set_notice("已保存到 %s" % dest)
        except RuntimeError:
            pass

    def _on_pin_requested(self):
        job = self._job
        if job is None:
            return
        self._open_pin(job["pixmap"], None, job["item_id"], auto_translate=False)

    # ---------- 钉图 ----------
    def _pin_by_id(self, item_id):
        if not item_id:
            return None
        for pin in list(self._pins):
            try:
                if pin.item_id == item_id:
                    return pin
            except RuntimeError:
                continue
        return None

    def _open_pin(self, pixmap, pos=None, item_id=None, auto_translate=False, play_appear=True):
        pin = PinWindow(pixmap, pos, item_id)
        pin.copy_requested.connect(self._on_pin_copy)
        pin.save_requested.connect(self._on_pin_save)
        pin.translate_requested.connect(self._on_pin_translate)
        pin.selection_translate_requested.connect(self._on_pin_selection_translate)
        pin.hang_requested.connect(self._on_pin_hang)
        pin.rope_preview.connect(self._on_pin_rope_preview)
        pin.state_changed.connect(self._on_pin_state)
        pin.closed.connect(self._on_pin_closed)
        pin.translation_edited.connect(self._on_pin_translation_edited)
        self._pins.append(pin)
        pin.show()
        pin.raise_()
        if play_appear:
            pin.play_appear()
        else:
            pin._on_appear_done()
        pin.activateWindow()

        item = self.store.get(item_id) if item_id else None
        if item is not None:
            words = self._words_cache.get(item_id)
            if words:
                pin.set_words(words, item.ocr_text or "")
            if auto_translate and item.translated_text:
                pin.show_translation(item.ocr_text, item.translated_text, item.direction)
                self._ensure_words(pin, item, pixmap)
            elif auto_translate:
                self._start_pin_translate(pin, pixmap, item_id)
            else:
                self._ensure_words(pin, item, pixmap)
        return pin

    def _ensure_words(self, pin, item, pixmap):
        if item is None or not item.id:
            return
        cached = self._words_cache.get(item.id)
        if cached is not None:
            pin.set_words(cached, item.ocr_text or "")
            return
        job_id = "%s#ocr" % item.id
        self._jobs[job_id] = {"kind": "ocr", "item_id": item.id}
        self.request_ocr.emit(job_id, pixmap.toImage())

    def _start_pin_translate(self, pin, pixmap, item_id):
        item = self.store.get(item_id) if item_id else None
        if item is not None and item.translated_text:
            pin.set_text(item.ocr_text or "")
            pin.show_translation(item.ocr_text, item.translated_text, item.direction)
            return
        job_id = "%s#tr" % (item_id or "pin")
        self._jobs[job_id] = {"kind": "pintr", "item_id": item_id}
        pin.begin_translate("ocr")
        self.request_pipeline.emit(job_id, pixmap.toImage(), self.cfg.get("direction", "auto"))

    def _on_pin_translate(self, pin):
        try:
            self._start_pin_translate(pin, pin._base, pin.item_id)
        except RuntimeError:
            pass

    def _on_pin_selection_translate(self, pin, text):
        text = (text or "").strip()
        if not text:
            return
        job_id = "%s#sel%d" % (pin.item_id or "pin", int(time.time() * 1000) % 1000000)
        self._jobs[job_id] = {"kind": "sel", "pin": pin, "source": text}
        pin.toast("正在翻译选中文字…")
        self.request_text.emit(job_id, text, self.cfg.get("direction", "auto"))

    def _on_pin_translation_edited(self, pin, text):
        try:
            item = self.store.get(pin.item_id) if pin.item_id else None
            if item is not None:
                self.store.update(item.id, translated_text=text)
        except Exception:  # noqa: BLE001
            pass

    def _on_pin_copy(self, pin):
        try:
            QApplication.clipboard().setPixmap(pin.export_pixmap())
            pin.toast("已复制图片")
        except RuntimeError:
            pass

    def _on_pin_save(self, pin):
        folder = self.cfg.effective_save_dir()
        try:
            item = self.store.get(pin.item_id) if pin.item_id else None
            marked = bool(pin._annotations or pin._overlay_text)
            if item is not None and not marked:
                dest = self.store.export_image(item, folder)
            else:
                folder.mkdir(parents=True, exist_ok=True)
                dest = folder / ("QuickSnap_%s.png" % time.strftime("%Y%m%d_%H%M%S"))
                pin.export_pixmap().save(str(dest), "PNG")
        except Exception as exc:  # noqa: BLE001
            self.tray.showMessage("保存失败", str(exc), QSystemTrayIcon.Warning, 4000)
            return
        try:
            pin.toast("已保存到 %s" % dest.name)
        except RuntimeError:
            pass
        self.tray.showMessage("已保存", "图片已保存到 %s" % dest, QSystemTrayIcon.Information, 3000)

    def _on_pin_state(self, pin):
        self._sync_click_through()

    def _sync_click_through(self):
        n = 0
        for pin in list(self._pins):
            try:
                if pin._state == "click":
                    n += 1
            except RuntimeError:
                continue
        self.tray.set_click_through(n)

    def release_click_through(self):
        changed = False
        for pin in list(self._pins):
            try:
                if pin._state == "click":
                    pin.set_state("drag")
                    pin.show()
                    pin.raise_()
                    changed = True
            except RuntimeError:
                continue
        self._sync_click_through()
        if changed:
            self.tray.showMessage("已解除鼠标穿透", "钉图恢复可交互状态。", QSystemTrayIcon.Information, 2200)

    def _on_pin_rope_preview(self, _pin, active):
        if active:
            self.rope.preview_open()
        else:
            self.rope.preview_close()

    def _on_pin_hang(self, pin, _global_pos):
        try:
            pixmap = pin.export_pixmap()
            item_id = pin.item_id
        except RuntimeError:
            return
        if not item_id:
            item = self.store.add_image(pixmap.toImage())
            item_id = item.id
        pin.close()
        self.rope.hang(item_id, pixmap)

    def _on_pin_closed(self, pin):
        if pin in self._pins:
            self._pins.remove(pin)
        self._sync_click_through()

    # ---------- 晾衣绳回调 ----------
    def _on_rope_copy(self, _item_id):
        self.tray.showMessage("已复制图片", "绳上这张图已复制到剪贴板。", QSystemTrayIcon.Information, 1800)

    def _on_rope_translate(self, item_id):
        res = self.rope.take(item_id)
        if res is None:
            return
        pm, pos = res
        self._open_pin(pm, pos, item_id, auto_translate=True)

    def _on_rope_remove(self, item_id):
        self.rope.remove(item_id)
        self.store.soft_delete(item_id)
        self.tray.showMessage("已取下", "图片已移入回收站，可在「截图历史 → 回收站」找回。",
                              QSystemTrayIcon.Information, 2800)

    def _on_rope_unhang(self, item_id, _pixmap, global_pos):
        res = self.rope.take(item_id, anchor=global_pos)
        if res is None:
            return
        pm, pos = res
        self._open_pin(pm, pos, item_id, auto_translate=False)

    # ---------- 历史面板 ----------
    def open_history(self):
        if self._history_win is None:
            self._history_win = HistoryWindow(self.store)
            self._history_win.pin_requested.connect(self._on_history_pin)
            self._history_win.open_requested.connect(self._on_history_open)
        self._history_win.show_window()

    def _on_history_pin(self, item, pixmap):
        self._open_pin(pixmap, None, item.id, auto_translate=False)

    def _on_history_open(self, item):
        pixmap = QPixmap(str(self.store.image_path(item)))
        if pixmap.isNull():
            self.tray.showMessage("图片不存在", "这条历史记录的图片文件已被移除。", QSystemTrayIcon.Warning, 4000)
            return
        self._close_result()
        win = ResultWindow()
        win.translate_requested.connect(self._on_translate_requested)
        win.save_requested.connect(self._on_save_requested)
        win.pin_requested.connect(self._on_pin_requested)
        win.closed.connect(self._on_result_closed)
        self._result_win = win
        self._job = {"id": item.id, "image": pixmap.toImage(), "pixmap": pixmap, "rect": None, "item_id": item.id}
        win.show_result(item.ocr_text, item.translated_text, item.direction, pixmap=pixmap, item_id=item.id)

    # ---------- 设置面板 ----------
    def open_settings(self):
        if self._settings_win is None:
            self._settings_win = SettingsWindow(self.cfg, self.store, self.service)
            self._settings_win.changed.connect(self._on_setting_changed)
            self._settings_win.hotkey_requested.connect(self._on_hotkey_requested)
        self._settings_win.show_window()

    def _on_setting_changed(self, key):
        if key in ("accent", "pattern"):
            self.app.setStyleSheet(theme.qss())
            self.app.setWindowIcon(resources.app_icon(theme.accent))
            self.tray.refresh_icon()
            for w in (self._result_win, self._history_win, self._settings_win):
                if w is not None:
                    try:
                        w.refresh_theme()
                    except RuntimeError:
                        pass
            for pin in list(self._pins):
                try:
                    pin.refresh_theme()
                except RuntimeError:
                    pass
            self.rope.refresh_theme()
        elif key == "history_limit":
            self.store.set_limit(int(self.cfg.get("history_limit", 200)))

    def _on_hotkey_requested(self, text):
        old = self.cfg.get("hotkey")
        ok, err = self.hotkey.register(text)
        if ok:
            self.cfg.set("hotkey", text)
            self.tray.set_hotkey(text)
            if self._settings_win is not None:
                self._settings_win.on_hotkey_result(True, "已生效：%s" % text)
        else:
            self.hotkey.register(old)  # 恢复原快捷键
            if self._settings_win is not None:
                self._settings_win.on_hotkey_result(False, err)

    # ---------- 退出 ----------
    def quit(self):
        try:
            self.hotkey.stop()
        except Exception:  # noqa: BLE001
            pass
        for pin in list(self._pins):
            try:
                pin.close()
            except Exception:  # noqa: BLE001
                pass
        self._pins = []
        try:
            self.rope.shutdown()
        except Exception:  # noqa: BLE001
            pass
        self.tray.hide()
        self._idle_timer.stop()
        self.service.unload()
        self._thread.quit()
        self._thread.wait(3000)
        self.app.quit()


def main():
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("QuickSnap")

    mutex = acquire_single_instance()
    if mutex is None:
        ctypes.windll.user32.MessageBoxW(0, "QuickSnap 已经在运行了，请在系统托盘中查看。", "QuickSnap", 0x40)
        return 0

    controller = QuickSnapApp(app)
    controller.start()
    return app.exec_()
