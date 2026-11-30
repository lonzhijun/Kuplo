#!/usr/bin/env python3
"""生成 DMG 背景图（660×420 与 2 倍图 1320×840）。

用法：python3 Agentcore/scripts/dmg/make-background.py
产物：同目录 background.png、background@2x.png
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ICON = REPO / "Agentcore/console/static/art/kuplo-icon.png"

SIZE = (660, 420)
PAPER = (251, 250, 248)
INK = (27, 27, 25)
GRID = (239, 235, 228)
MUTED = (138, 134, 126)
FAINT = (169, 165, 157)
ARROW = (184, 180, 171)

SF = "/System/Library/Fonts/SFNS.ttf"
HAN = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def font(path: str, size: int, index: int = 0) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size, index=index)


def draw_text_tracked(draw, xy, text, fnt, fill, tracking=0.0, anchor="mm"):
    """居中绘制带字间距的文本。"""
    total = sum(draw.textlength(ch, font=fnt) for ch in text) + tracking * (len(text) - 1)
    x = xy[0] - total / 2
    for ch in text:
        draw.text((x, xy[1]), ch, font=fnt, fill=fill, anchor="lm")
        x += draw.textlength(ch, font=fnt) + tracking
    return total


def dashed_arrow(draw, x0, x1, y, scale):
    dash, gap, width = 7 * scale, 7 * scale, max(1, int(round(2 * scale)))
    x = x0
    while x < x1 - 14 * scale:
        draw.line([(x, y), (min(x + dash, x1 - 14 * scale), y)], fill=ARROW, width=width)
        x += dash + gap
    # 圆角箭头
    tip = (x1, y)
    back = x1 - 13 * scale
    draw.polygon(
        [(tip[0], tip[1]), (back, y - 7 * scale), (back, y + 7 * scale)],
        fill=ARROW,
    )


def build(scale: int) -> Image.Image:
    w, h = SIZE[0] * scale, SIZE[1] * scale
    img = Image.new("RGB", (w, h), PAPER)
    draw = ImageDraw.Draw(img)

    # 极淡的点阵纸纹
    step = 22 * scale
    for gx in range(step // 2, w, step):
        for gy in range(step // 2, h, step):
            draw.point((gx, gy), fill=GRID)

    # 左上角一层几乎看不见的暖光，避免大平白
    glow = Image.new("L", (w, h), 0)
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        [int(-w * 0.25), int(-h * 0.45), int(w * 0.55), int(h * 0.75)],
        fill=42,
    )
    glow = glow.filter(ImageFilter.GaussianBlur(60 * scale))
    img.paste(Image.new("RGB", (w, h), (255, 252, 244)), (0, 0), glow)

    # 右上角吉祥物水印：裁掉贴纸白边，径向淡出，只留线稿压进纸面
    if ICON.exists():
        src = Image.open(ICON).convert("L").crop((72, 72, 952, 952)).resize(
            (330 * scale, 330 * scale), Image.LANCZOS
        )
        ink = src.point(lambda v: 0 if v > 208 else min(255, int((208 - v) * 3.2)))
        ink = ink.point(lambda v: int(v * 0.13))
        fade = Image.new("L", ink.size, 0)
        ImageDraw.Draw(fade).ellipse([0, 0, ink.size[0], ink.size[1]], fill=255)
        fade = fade.filter(ImageFilter.GaussianBlur(ink.size[0] * 0.12))
        ink = Image.composite(ink, Image.new("L", ink.size, 0), fade)
        box = (int(w - 232 * scale), int(-92 * scale))
        img.paste(Image.new("RGB", ink.size, (116, 112, 104)), box, ink)

    # 顶部字标
    draw_text_tracked(
        draw,
        (w / 2, 40 * scale),
        "Kuplo",
        font(SF, 25 * scale),
        INK,
        tracking=3.5 * scale,
    )
    draw.line(
        [(int(w / 2 - 26 * scale), 62 * scale), (int(w / 2 + 26 * scale), 62 * scale)],
        fill=(226, 222, 213),
        width=max(1, scale),
    )

    # 两个图标之间的虚线箭头
    dashed_arrow(draw, 250 * scale, 410 * scale, 190 * scale, scale)

    # 底部两行说明
    draw.text(
        (w / 2, 348 * scale),
        "拖动 Kuplo 到 Applications 文件夹",
        font=font(HAN, 13 * scale),
        fill=MUTED,
        anchor="mm",
    )
    draw.text(
        (w / 2, 372 * scale),
        "首次打开：系统设置 → 隐私与安全性 → 仍要打开",
        font=font(HAN, 11 * scale),
        fill=FAINT,
        anchor="mm",
    )
    return img


def main() -> None:
    build(1).save(HERE / "background.png", optimize=True)
    build(2).save(HERE / "background@2x.png", optimize=True)
    print("wrote", HERE / "background.png", "and background@2x.png")


if __name__ == "__main__":
    main()
