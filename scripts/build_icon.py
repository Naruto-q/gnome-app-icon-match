#!/usr/bin/env python3
"""把任意应用图标规整成「补全计划」图标包的样子（超椭圆底板 + 统一留白）。

三种模式（先看图判断，拿不准就试 --mode auto）：

  clip   源图自己就是满版方形底板（Qoder / MiniMax 那种，art 占满画布）
         → 按 alpha 包围盒裁边，缩放到画布 100%，用 squircle 掩膜裁形状
  glyph  源图是透明底的图形，没有底板（GaussView / GIMP 那种）
         → 画一块底板（默认纯白），图形按包围盒缩放到「最长边 = 底板 54%」居中
  zoom   源图自带底板，但里面的图形明显偏小（TeleAgent：图只占 64%）
         → 画同色底板，整张源图放大到「图 = 底板 54%」再叠上去，靠底色相同消除接缝

用法：
  python3 build_icon.py <源图>                        # 自动判断模式，输出到当前目录
  python3 build_icon.py gv256.png --mode glyph --glyph 0.54
  python3 build_icon.py icon.png --mode zoom --inner-ratio 0.641
  python3 build_icon.py icon.png --mode clip --plate-color '#ffffff' --out x.png

产物是 1024 画布、底板占画布 90.6% 的 PNG；再交给 set-app-icon.sh（默认 --pad auto，
成品已留白，不会再缩）。
底板轮廓对齐补全计划图标包 res/ 里的实际图形：n≈2.73。

**尺寸取 0.906 而不是满版 1.0**（2026-12 实测）：图标包 res/ 的图确实是满版，
但本机 Fluent-light 主题给所有系统应用画的是「底板占画布 90.6%、四周留 12/256 透明边」，
满版的图标混在 Dock / 应用列表里会明显大一圈。要严格对齐图标包本身才用 --plate 1.0。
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


def squircle_mask(canvas, size, mode='analytic', exponent=2.73, ss=4):
    """生成 squircle 形状的 alpha 掩膜（空白画布 canvas，底板边长 size）。

    analytic（默认）：解析式超椭圆 |x|^n+|y|^n=1，按 ss 倍超采样统计边缘覆盖率
    作为 alpha。位图掩膜只有 226px，放大到 900+ 会有明显阶梯/振铃，必须用解析式。
    exponent=2.73 是对补全计划图标包 res/ 里 400 张 226×226 满版图标平均轮廓
    逐角度拟合出来的（中位数 2.737，p25 2.66 / p75 2.77；n=3.0 会明显偏方）。
    bitmap：旧行为，读 assets 里的位图掩膜（仅当解析式不可用时兜底）。
    """
    m = Image.new('L', (canvas, canvas), 0)
    off = ((canvas - size) // 2,) * 2
    if mode == 'bitmap':
        m.paste(_load_mask_image().resize((size, size), Image.LANCZOS), off)
        return m

    import numpy as np

    step = max(1, min(int(ss), max(1, 6000 // max(1, size))))  # 控住内存
    inner = size * step
    coord = ((np.arange(inner, dtype=np.float32) + 0.5) / inner) * 2.0 - 1.0
    p = np.abs(coord) ** float(exponent)
    d = p[:, None] + p[None, :]
    cov = (d <= 1.0).reshape(size, step, size, step).mean(axis=(1, 3)) * 255.0
    m.paste(Image.fromarray(cov.astype(np.uint8), 'L'), off)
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


def build(src_path, mode, canvas, plate_ratio, glyph_ratio, plate_color, inner_ratio, out,
          mask_mode='analytic', mask_n=2.73):
    src = Image.open(src_path).convert('RGBA')
    if mode == 'auto':
        mode, _ = detect(src)
        print(f'[auto] 判定为 {mode} 模式')

    size = int(round(canvas * plate_ratio))   # round 而不是截断：256×0.906 应得 232（0.9062）
    mask = squircle_mask(canvas, size, mask_mode, mask_n)

    plate = Image.new('RGBA', (canvas, canvas), (0, 0, 0, 0))
    color = plate_color
    if mode == 'zoom' and color is None:
        px = src.getpixel((int(src.width * 0.04), src.height // 2))
        color = px if px[3] == 255 else (255, 255, 255, 255)
        print(f'[zoom] 从源图取底板色 rgba{color}')
    color = color or (255, 255, 255, 255)
    if len(color) == 4 and color[3] == 255:
        # 不透明底板：rgb 恒为底板色、只让 alpha 走掩膜。
        # 别用 plate.paste(color, (0,0), mask) —— 会把边缘半透明像素往透明黑混，
        # 浅色底板上就是一圈灰边（2026-12 teleagent / variety 都踩过）。
        chans = [Image.new('L', (canvas, canvas), v) for v in color[:3]]
        plate = Image.merge('RGBA', chans + [mask.convert('L')])
    else:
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
    ap.add_argument('--plate', type=float, default=0.906,
                    help='底板占画布比例（默认 0.906，对齐本机 Fluent-light 主题的 12/256 留白；'
                         '要严格对齐补全计划图标包的满版用 1.0）')
    ap.add_argument('--glyph', type=float, default=0.54, help='图形占底板比例（本机固定偏好 0.54，要饱满用 0.62 / 0.70）')
    ap.add_argument('--plate-color', default=None, help='底板颜色 #RRGGBB，默认白')
    ap.add_argument('--inner-ratio', type=float, default=None, help='zoom 模式：图形占源图比例')
    ap.add_argument('--out', default=None)
    ap.add_argument('--mask', default='analytic', choices=['analytic', 'bitmap'],
                    help='底板形状来源：analytic=解析式超椭圆（默认，边缘平滑）；bitmap=assets 位图（会锯齿）')
    ap.add_argument('--mask-n', type=float, default=2.73, help='超椭圆指数，2.73 对齐图标包 res/ 实测轮廓（2.6~2.8）')
    ap.add_argument('--preview', default=None, help='另存一张 256 灰底预览')
    a = ap.parse_args()

    color = parse_color(a.plate_color) if a.plate_color else None
    out = a.out or os.path.join(os.getcwd(), 'plate.png')
    mode, im, size = build(a.src, a.mode, a.canvas, a.plate, a.glyph, color, a.inner_ratio, out,
                           a.mask, a.mask_n)
    print(f'{os.path.basename(a.src)} -> {out}  {im.size}  mode={mode}  '
          f'底板 {a.plate:.0%}（{size}px）  图形 {a.glyph:.0%}')

    if a.preview:
        prev = Image.new('RGBA', (256, 256), (238, 238, 240, 255))
        prev.alpha_composite(im.resize((256, 256), Image.LANCZOS))
        prev.convert('RGB').save(a.preview)
        print('预览:', a.preview)


if __name__ == '__main__':
    sys.exit(main())
