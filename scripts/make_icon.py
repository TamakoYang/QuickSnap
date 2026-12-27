# -*- coding: utf-8 -*-
"""构建期脚本：用 Pillow 生成 assets/quicksnap.ico（造型与程序内托盘图标一致）。

用法: python scripts/make_icon.py
"""
import os

from PIL import Image, ImageDraw

ACCENT = (0x3B, 0x82, 0xF6)


def mix(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def render(size=1024):
    """在 size×size 画布上绘制：渐变圆角底 + 白色取景框四角 + 中心圆点。"""
    ss = 2  # 超采样倍数
    s = size * ss
    canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    # 渐变底
    top = mix(ACCENT, (255, 255, 255), 0.16)
    bottom = mix(ACCENT, (0, 0, 0), 0.10)
    grad = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(s):
        t = y / float(s - 1)
        gd.line([(0, y), (s, y)], fill=mix(top, bottom, t) + (255,))

    pad = int(s * 0.06)
    radius = int(s * 0.27)
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill=255)
    canvas.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(canvas)
    # 白色取景框四角
    stroke = max(2, int(s * 0.072))
    m = s * 0.30
    arm = s * 0.16
    for sx, sy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        cx = m if sx == 0 else s - m
        cy = m if sy == 0 else s - m
        dx = arm if sx == 0 else -arm
        dy = arm if sy == 0 else -arm
        pts = [(cx + dx, cy), (cx, cy), (cx, cy + dy)]
        d.line(pts, fill=(255, 255, 255, 245), width=stroke, joint="curve")
        r = stroke / 2.0
        for px, py in (pts[0], pts[-1]):
            d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 245))
    # 中心圆点
    r = s * 0.062
    c = s / 2.0
    d.ellipse([c - r, c - r, c + r, c + r], fill=(255, 255, 255, 235))

    return canvas.resize((size, size), Image.LANCZOS)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "assets")
    os.makedirs(out_dir, exist_ok=True)
    ico_path = os.path.join(out_dir, "quicksnap.ico")
    big = render(1024).resize((256, 256), Image.LANCZOS)
    big.save(ico_path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)])
    big.save(os.path.join(out_dir, "quicksnap_256.png"))
    print("icon written:", ico_path)


if __name__ == "__main__":
    main()
