# -*- coding: utf-8 -*-
"""构建期脚本：从 HuggingFace 镜像下载本地翻译模型到 models/ 目录。

用法:
    python scripts/fetch_models.py            # 下载全部模型
    python scripts/fetch_models.py --only en-zh
    python scripts/fetch_models.py --out dist/models
"""
import argparse
import json
import os
import sys
import time
import urllib.request

MIRRORS = ["https://hf-mirror.com", "https://huggingface.co"]

# 方向 -> (仓库, 需要的文件)
MODELS = {
    "en-zh": (
        "Zoowr/opus-mt-en-zh-ct2-int8",
        ["model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm"],
    ),
    "zh-en": (
        "jiangzhuo9357/opus-mt-zh-en-ct2",
        ["model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm"],
    ),
    # 高精度 NLLB-200 distilled 600M（int8），中→英优先使用
    "nllb": (
        "JustFrederik/nllb-200-distilled-600M-ct2-int8",
        ["model.bin", "config.json", "shared_vocabulary.txt", "sentencepiece.bpe.model"],
    ),
}


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%.1f%s" % (n, unit)
        n /= 1024.0


def download(url, dest, retries=3):
    tmp = dest + ".part"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "QuickSnap-fetch/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                last = time.time()
                with open(tmp, "wb") as f:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if time.time() - last > 1.0:
                            last = time.time()
                            if total:
                                sys.stdout.write("\r    %s / %s (%.0f%%)" % (human(done), human(total), done * 100.0 / total))
                            else:
                                sys.stdout.write("\r    %s" % human(done))
                            sys.stdout.flush()
            os.replace(tmp, dest)
            sys.stdout.write("\r    %s 完成%s\n" % (human(os.path.getsize(dest)), " " * 24))
            return
        except Exception as e:  # noqa: BLE001
            if os.path.exists(tmp):
                os.remove(tmp)
            if attempt == retries - 1:
                raise
            print("\n    重试 (%d/%d): %s" % (attempt + 1, retries, e))
            time.sleep(1.5)


def patch_model_dir(target_dir):
    """修正 CTranslate2 转换时丢失的 Marian 特殊标记。

    Marian 模型词表末尾有 <pad>（id 65000），且解码起始符应为 <pad>；
    转换出的 shared_vocabulary.json 漏掉了它，会导致译文退化重复。
    """
    vocab_path = os.path.join(target_dir, "shared_vocabulary.json")
    if not os.path.exists(vocab_path):
        return  # NLLB 等模型的词表由转换工具直接生成，无需修补
    with open(vocab_path, "r", encoding="utf-8") as f:
        vocab = json.load(f)
    if "<pad>" not in vocab:
        vocab.append("<pad>")
        with open(vocab_path, "w", encoding="utf-8") as f:
            json.dump(vocab, f, ensure_ascii=False)
    config_path = os.path.join(target_dir, "config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    if cfg.get("decoder_start_token") != "<pad>":
        cfg["decoder_start_token"] = "<pad>"
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)


def fetch_model(name, out_dir):
    repo, files = MODELS[name]
    target_dir = os.path.join(out_dir, name)
    os.makedirs(target_dir, exist_ok=True)
    print("[%s] %s" % (name, repo))
    for fname in files:
        dest = os.path.join(target_dir, fname)
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            print("  %-24s 已存在，跳过" % fname)
            continue
        print("  %s" % fname)
        last_err = None
        for mirror in MIRRORS:
            url = "%s/%s/resolve/main/%s" % (mirror, repo, fname)
            try:
                download(url, dest)
                last_err = None
                break
            except Exception as e:  # noqa: BLE001
                last_err = e
                print("    镜像 %s 失败: %s" % (mirror, e))
        if last_err is not None:
            raise SystemExit("下载失败: %s" % last_err)
    patch_model_dir(target_dir)
    print("[%s] 就绪 -> %s\n" % (name, target_dir))


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=list(MODELS.keys()), help="只下载指定方向")
    parser.add_argument("--out", default=os.path.join(root, "models"), help="输出目录，默认项目下 models/")
    args = parser.parse_args()
    names = [args.only] if args.only else list(MODELS.keys())
    for name in names:
        fetch_model(name, args.out)
    print("全部完成。打包时把整个 models 文件夹放到 QuickSnap.exe 同级目录即可。")


if __name__ == "__main__":
    main()
