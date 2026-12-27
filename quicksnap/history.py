# -*- coding: utf-8 -*-
"""截图历史：JSON 索引 + 图片目录，删除为软删除（可在回收站找回）。"""
import json
import os
import shutil
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

TRASH_EXPIRE_DAYS = 30


@dataclass
class HistoryItem:
    id: str
    created_at: float
    image: str
    ocr_text: str = ""
    translated_text: str = ""
    direction: str = ""
    deleted: bool = False


class HistoryStore:
    def __init__(self, base_dir, limit=200):
        self.base = Path(base_dir)
        self.images_dir = self.base / "images"
        self.index_path = self.base / "history.json"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.limit = max(20, int(limit or 200))
        self._items = []
        self._load()
        self._purge_expired_trash()
        self._enforce_limit()

    # ---------- 持久化 ----------
    def _load(self):
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            items = []
            for d in raw if isinstance(raw, list) else []:
                try:
                    items.append(HistoryItem(**d))
                except Exception:  # noqa: BLE001
                    continue
            self._items = sorted(items, key=lambda it: it.created_at, reverse=True)
        except FileNotFoundError:
            self._items = []
        except Exception:  # noqa: BLE001 索引损坏时从空列表开始，不阻塞启动
            self._items = []

    def _save(self):
        try:
            self.base.mkdir(parents=True, exist_ok=True)
            tmp = self.index_path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump([asdict(it) for it in self._items], f, ensure_ascii=False, indent=1)
            os.replace(str(tmp), str(self.index_path))
        except Exception:  # noqa: BLE001
            pass

    # ---------- 增删改查 ----------
    def add_image(self, image, ocr_text="", translated_text="", direction=""):
        """保存一张 QImage 并建立历史记录。"""
        now = time.time()
        iid = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + "-" + uuid.uuid4().hex[:4]
        fname = iid + ".png"
        try:
            self.images_dir.mkdir(parents=True, exist_ok=True)
            image.save(str(self.images_dir / fname), "PNG")
        except Exception:  # noqa: BLE001
            fname = ""
        item = HistoryItem(id=iid, created_at=now, image=fname, ocr_text=ocr_text or "",
                           translated_text=translated_text or "", direction=direction or "")
        self._items.insert(0, item)
        self._save()
        self._enforce_limit()
        return item

    def update(self, item_id, **fields):
        for it in self._items:
            if it.id == item_id:
                for k, v in fields.items():
                    if hasattr(it, k):
                        setattr(it, k, v)
                self._save()
                return it
        return None

    def get(self, item_id):
        for it in self._items:
            if it.id == item_id:
                return it
        return None

    def list(self, deleted=False, query=""):
        q = (query or "").strip().lower()
        out = []
        for it in self._items:
            if it.deleted != deleted:
                continue
            if q and q not in it.ocr_text.lower() and q not in it.translated_text.lower():
                continue
            out.append(it)
        return out

    def counts(self):
        active = sum(1 for it in self._items if not it.deleted)
        return active, len(self._items) - active

    def image_path(self, item):
        return self.images_dir / item.image

    # ---------- 回收站 ----------
    def soft_delete(self, item_id):
        return self.update(item_id, deleted=True)

    def restore(self, item_id):
        return self.update(item_id, deleted=False)

    def soft_delete_all(self):
        changed = False
        for it in self._items:
            if not it.deleted:
                it.deleted = True
                changed = True
        if changed:
            self._save()

    def restore_all(self):
        changed = False
        for it in self._items:
            if it.deleted:
                it.deleted = False
                changed = True
        if changed:
            self._save()
            self._enforce_limit()

    def purge(self, item_id):
        """彻底删除一条记录及其图片。"""
        it = self.get(item_id)
        if it is None:
            return
        self._remove_file(it)
        self._items = [x for x in self._items if x.id != item_id]
        self._save()

    def empty_trash(self):
        for it in [x for x in self._items if x.deleted]:
            self._remove_file(it)
        self._items = [x for x in self._items if not x.deleted]
        self._save()

    def _remove_file(self, item):
        if not item.image:
            return
        try:
            p = self.images_dir / item.image
            if p.exists():
                p.unlink()
        except Exception:  # noqa: BLE001
            pass

    # ---------- 容量与过期 ----------
    def _purge_expired_trash(self, days=TRASH_EXPIRE_DAYS):
        cutoff = time.time() - days * 86400
        expired = [it for it in self._items if it.deleted and it.created_at < cutoff]
        if not expired:
            return
        for it in expired:
            self._remove_file(it)
        self._items = [it for it in self._items if it not in expired]
        self._save()

    def _enforce_limit(self):
        """超出保留条数的旧记录移入回收站（仍可找回），不直接删除。"""
        active = sorted((it for it in self._items if not it.deleted), key=lambda it: it.created_at, reverse=True)
        if len(active) <= self.limit:
            return
        for it in active[self.limit:]:
            it.deleted = True
        self._save()

    def set_limit(self, limit):
        self.limit = max(20, int(limit or 200))
        self._enforce_limit()

    # ---------- 导出 ----------
    def export_image(self, item, folder):
        """把历史图片另存到用户指定文件夹，返回保存路径。"""
        if not item.image:
            raise FileNotFoundError("该记录没有图片文件")
        src = self.images_dir / item.image
        if not src.exists():
            raise FileNotFoundError("图片文件已不存在")
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(item.created_at))
        dest = folder / ("QuickSnap_%s.png" % stamp)
        n = 1
        while dest.exists():
            dest = folder / ("QuickSnap_%s_%d.png" % (stamp, n))
            n += 1
        shutil.copyfile(str(src), str(dest))
        return dest
