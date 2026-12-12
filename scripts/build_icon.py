#!/usr/bin/env python3
"""把任意应用图标规整成「补全计划」图标包的样子（超椭圆底板 + 统一留白）。

三种模式（先看图判断，拿不准就试 --mode auto）：

  clip   源图自己就是满版方形底板（Qoder / MiniMax 那种，art 占满画布）
         → 按 alpha 包围盒裁边，缩放到画布 92%，用 squircle 掩膜裁形状
  glyph  源图是透明底的图形，没有底板（GaussView / GIMP 那种）
         → 画一块底板（默认纯白），图形按包围盒缩放到「最长边 = 底板 54%」居中
  zoom   源图自带底板，但里面的图形明显偏小（TeleAgent：图只占 64%）
         → 画同色底板，整张源图放大到「图 = 底板 54%」再叠上去，靠底色相同消除接缝

用法：
  python3 build_icon.py <源图>                        # 自动判断模式，输出到当前目录
  python3 build_icon.py gv256.png --mode glyph --glyph 0.54
  python3 build_icon.py icon.png --mode zoom --inner-ratio 0.641
  python3 build_icon.py icon.png --mode clip --plate-color '#ffffff' --out x.png

产物是 1024 画布、底板占 92% 的 PNG；再交给 set-app-icon.sh（记得 --pad 1.0）。
"""
import argparse
import os
import sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), 'assets')
MASK_PNG = os.path.join(ASSETS, 'squircle-alpha.png')
MASK_TXT = os.path.join(ASSETS, 'squircle-alpha.txt')


def _load_mask_image():
    """优先读 PNG；仓库里只带文本版时也能用（zlib + base64，无需二进制文件）。"""
    if os.path.exists(MASK_PNG):
        return Image.open(MASK_PNG).convert('L')
    import base64
    import zlib
    import numpy as np
    lines = []
    with open(MASK_TXT) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            lines.append(line)
    w, h = (int(v) for v in lines[0].split())
    buf = zlib.decompress(base64.b64decode(''.join(lines[1:])))
    arr = np.frombuffer(buf, dtype=np.uint8).reshape((h, w))
    return Image.fromarray(arr, 'L')


def squircle_mask(canvas, size):
    src = _load_mask_image()
    m = Image.new('L', (canvas, canvas), 0)
    m.paste(src.resize((size, size), Image.LANCZOS),
            ((canvas - size) // 2, (canvas - size) // 2))
    return m


def parse_color(text):
    t = text.strip().lstrip('#')
    if len(t) == 6:
        return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
    if len(t) == 8:
        return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4, 6))
    raise SystemExit(f'颜色格式不对: {text}（用 #RRGGBB）')


def detect(src_img):
    """包围盒几乎占满画布 → clip；否则 glyph。"""
    im = src_img.convert('RGBA')
    bb = im.getchannel('A').getbbox()
    if not bb:
        raise SystemExit('源图全透明，没有可用图形')
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    full = min(w / im.width, h / im.height) >= 0.97
    return 'clip' if full else 'glyph', bb


def build(src_path, mode, canvas, plate_ratio, glyph_ratio, plate_color, inner_ratio, out):
    src = Image.open(src_path).convert('RGBA')
    if mode == 'auto':
        mode, _ = detect(src)
        print(f'[auto] 判定为 {mode} 模式')

    size = int(canvas * plate_ratio)
    mask = squircle_mask(canvas, size)

    plate = Image.new('RGBA', (canvas, canvas), (0, 0, 0, 0))
    color = plate_color
    if mode == 'zoom' and color is None:
        px = src.getpixel((int(src.width * 0.04), src.height // 2))
        color = px if px[3] == 255 else (255, 255, 255, 255)
        print(f'[zoom] 从源图取底板色 rgba{color}')
    color = color or (255, 255, 255, 255)
    plate.paste(Image.new('RGBA', (canvas, canvas), color), (0, 0), mask)

    if mode == 'clip':
        bb = src.getchannel('A').getbbox()
        art = src.crop(bb) if bb else src
        s = size / max(art.width, art.height)
        art = art.resize((max(1, round(art.width * s)), max(1, round(art.height * s))), Image.LANCZOS)
        layer = plate.copy()
        layer.alpha_composite(art, ((canvas - art.width) // 2, (canvas - art.height) // 2))
    elif mode == 'glyph':
        bb = src.getchannel('A').getbbox()
        art = src.crop(bb) if bb else src
        s = (size * glyph_ratio) / max(art.width, art.height)
        art = art.resize((max(1, round(art.width * s)), max(1, round(art.height * s))), Image.LANCZOS)
        layer = plate.copy()
        layer.alpha_composite(art, ((canvas - art.width) // 2, (canvas - art.height) // 2))
    elif mode == 'zoom':
        if inner_ratio is None:
            raise SystemExit('zoom 模式必须给 --inner-ratio（图形占源图画布的比例，量一下）')
        s = (size * glyph_ratio) / (inner_ratio * src.width)
        side = max(1, round(src.width * s))
        art = src.resize((side, side), Image.LANCZOS)
        layer = plate.copy()
        layer.alpha_composite(art, ((canvas - side) // 2, (canvas - side) // 2))
    else:
        raise SystemExit(f'未知模式 {mode}')

    layer.putalpha(Image.composite(layer.getchannel('A'),
                                   Image.new('L', (canvas, canvas), 0), mask))
    layer.save(out)
    return mode, layer, size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('--mode', default='auto', choices=['auto', 'clip', 'glyph', 'zoom'])
    ap.add_argument('--canvas', type=int, default=1024)
    ap.add_argument('--plate', type=float, default=0.92, help='底板占画布比例')
    ap.add_argument('--glyph', type=float, default=0.54, help='图形占底板比例（本机固定偏好 0.54，要饱满用 0.62 / 0.70）')
    ap.add_argument('--plate-color', default=None, help='底板颜色 #RRGGBB，默认白')
    ap.add_argument('--inner-ratio', type=float, default=None, help='zoom 模式：图形占源图比例')
    ap.add_argument('--out', default=None)
    ap.add_argument('--preview', default=None, help='另存一张 256 灰底预览')
    a = ap.parse_args()

    color = parse_color(a.plate_color) if a.plate_color else None
    out = a.out or os.path.join(os.getcwd(), 'plate.png')
    mode, im, size = build(a.src, a.mode, a.canvas, a.plate, a.glyph, color, a.inner_ratio, out)
    print(f'{os.path.basename(a.src)} -> {out}  {im.size}  mode={mode}  '
          f'底板 {a.plate:.0%}（{size}px）  图形 {a.glyph:.0%}')

    if a.preview:
        prev = Image.new('RGBA', (256, 256), (238, 238, 240, 255))
        prev.alpha_composite(im.resize((256, 256), Image.LANCZOS))
        prev.convert('RGB').save(a.preview)
        print('预览:', a.preview)


if __name__ == '__main__':
    sys.exit(main())
