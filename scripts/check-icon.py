#!/usr/bin/env python3
"""验收：把一张成品图标（或某个 .desktop 入口）逐项对照本机标准，打印 PASS/FAIL。

标准（2026-12 用户定，别再改）：
  底板占画布   0.906  （对齐本机 Fluent-light 主题；QQ / Chrome / Zotero 都是 0.906）
  轮廓指数     n=2.73 解析式超椭圆，IoU ≥ 0.99
  主体/底板    0.54   （画布上约 0.489，主体偏小、留白多）
  边缘半透明像素 rgb 必须等于底板色（出现灰边 = 用 paste(mask) 混了透明黑）

用法：
  ./check-icon.py ~/.local/share/icons/<app>/<app>-256.png
  ./check-icon.py <id>.desktop          # 先解析 Icon= 再查
  ./check-icon.py <id>.desktop --quiet  # 只打 FAIL 和汇总
退出码：全过 0，有 FAIL 1，入口不是本工具装的（Icon= 是主题名）2。
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('bi', os.path.join(HERE, 'build_icon.py'))
bi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bi)

PLATE = 0.906
PLATE_TOL = 0.006
N = 2.73
IOU_MIN = 0.99
GLYPH = 0.54
GLYPH_TOL = 0.04
EDGE_TOL = 8.0          # 边缘 rgb 与「同位置内侧 4px」的允许偏差（0~255）
EDGE_FAIL = 60.0        # 超过这个数就是肉眼可见的暗边/灰边（真实案例：teleagent v3 = 125，
                        # gimp = 163）；8~60 是轻微暗边，多为旧脚本二次合成边缘留下的
TINY = 64               # 小尺寸复测


def resolve(target):
    """.desktop（id 或路径）→ Icon= 指向的 PNG；否则当作图片路径。"""
    if target.endswith('.png'):
        return target, None
    cands = []
    if os.path.sep in target:
        cands.append(target)
    else:
        name = target if target.endswith('.desktop') else target + '.desktop'
        cands += [os.path.expanduser('~/.local/share/applications/' + name),
                  '/usr/share/applications/' + name,
                  '/var/lib/flatpak/exports/share/applications/' + name,
                  os.path.expanduser('~/.local/share/flatpak/exports/share/applications/' + name)]
    for c in cands:
        if os.path.exists(c):
            txt = open(c, encoding='utf-8', errors='ignore').read()
            m = re.search(r'^Icon=(.*)$', txt, re.M)
            if not m:
                print(f'SKIP  {c}: 这个入口没有 Icon=（动作/文件类型条目）')
                sys.exit(2)
            icon = m.group(1).strip()
            if icon.startswith('/'):
                return (icon if os.path.exists(icon) else None), c
            return None, c
    sys.exit(f'找不到入口: {target}')


def plate_row_colors(rgb, al):
    """每行底板色（边缘环带中位色），用来对抗渐变底板：逐行比较，别拿全局色。"""
    h, w = al.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(xx - (w - 1) / 2.0, yy - (h - 1) / 2.0) / float(min(h, w))
    ring = (r > 0.36) & (r < 0.44) & (al > 250)
    rows = np.zeros((h, 3), np.float64)
    glob = None
    for y in range(h):
        sel = ring[y]
        if sel.any():
            rows[y] = np.median(rgb[y][sel], axis=0)
            glob = rows[y] if glob is None else glob
        else:
            rows[y] = np.nan
    if glob is None:
        px = rgb[al > 250]
        glob = np.median(px, axis=0) if len(px) else np.array([255., 255., 255.])
    # 行内没有环带的（顶部/底部极少数行）用最近的已测行填充
    for y in range(h):
        if np.isnan(rows[y]).any():
            up = next((rows[k] for k in range(y - 1, -1, -1) if not np.isnan(rows[k]).any()), None)
            dn = next((rows[k] for k in range(y + 1, h) if not np.isnan(rows[k]).any()), None)
            rows[y] = up if up is not None else (dn if dn is not None else glob)
    return rows


def plate_color_of(rgb, al):
    """底板色 = 底板边缘环带的中位色。

    不用「出现最多的颜色」：渐变底板没有主导色（会误判成白色主体，zcode 就这样报过 #ffffff），
    大块深色底板 + 白色主体时同理。底板边缘环带（r 0.36~0.44 画布）既在板内、又离主体够远。
    """
    h, w = al.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(xx - (w - 1) / 2.0, yy - (h - 1) / 2.0) / float(min(h, w))
    ring = (r > 0.36) & (r < 0.44) & (al > 250)
    if not ring.any():
        px = rgb[al > 250]
        return np.median(px, axis=0) if len(px) else np.array([255., 255., 255.])
    return np.median(rgb[ring], axis=0)


def measure(im, plate_target=PLATE, n=N):
    a = np.asarray(im.convert('RGBA')).astype(np.float32)
    rgb, al = a[:, :, :3], a[:, :, 3]
    h, w = al.shape

    ys, xs = np.nonzero(al > 127)
    if len(xs) == 0:
        return None
    plate = (xs.max() - xs.min() + 1) / w

    # 理想轮廓要按「底板应有的尺寸」画，不能按整张画布（否则永远对不上）
    msize = max(1, round(w * plate_target))
    std_img = bi.squircle_mask(w, msize, 'analytic', n)
    std = np.asarray(std_img).astype(np.float32) / 255.0
    A, B = al > 127, std > 0.5
    iou = (A & B).sum() / max(1, (A | B).sum())

    pc = plate_color_of(rgb, al)
    rowc = plate_row_colors(rgb, al)
    dist = np.linalg.norm(rgb - rowc[:, None, :], axis=2) / 255.0

    # 纯色底板才谈得上「主体占多少」；渐变/图案底板（clip 模式、包内满版图）不适用
    opaque = al > 250
    # 底板是否「单一色」：逐行色差 <0.05 的占比；渐变底板本来就不是，主体占比对它无意义
    solid = float((dist[opaque] < 0.05).mean()) > 0.60 if opaque.any() else False

    yy, xx = np.mgrid[0:h, 0:w]
    r = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)) / float(min(h, w))
    # 0.20 而不是 0.06：渐变底板逐行校正后仍有 0.05~0.10 的残差，阈值太低会把整块板当主体
    g = (dist > 0.20) & (al > 250) & (r > 0.06)
    if solid and g.any():
        gy, gx = np.nonzero(g)
        glyph = max((gx.max() - gx.min() + 1) / w, (gy.max() - gy.min() + 1) / h)
        offset = max(abs((gx.min() + gx.max() + 1) / 2 / w - 0.5),
                     abs((gy.min() + gy.max() + 1) / 2 / h - 0.5))
    else:
        glyph, offset = None, 0.0

    # 边缘：轮廓边界带上的半透明像素，rgb 应等于「同一位置往内 4px 的颜色」。
    # 用局部对比而不是全局底板色，这样渐变底板也不会误报；
    # 出现灰边（paste(mask) 混了透明黑）时边缘会明显偏暗，这里能抓到。
    # 边缘带按「实测底板尺寸」画，这样底板做大了也照样能查暗边
    msize_meas = max(1, round(w * plate))
    cov_meas = np.asarray(bi.squircle_mask(w, msize_meas, 'analytic', n)).astype(np.float32) / 255.0
    band = (cov_meas > 0.15) & (cov_meas < 0.85) & (al > 40) & (al < 250)
    edge_dev, edge_rgb = 0.0, pc
    if band.any():
        by, bx = np.nonzero(band)
        cy, cx = (h - 1) / 2.0, (w - 1) / 2.0
        vy, vx = cy - by, cx - bx
        nrm = np.maximum(1e-6, np.hypot(vy, vx))
        iy = np.clip((by + 4 * vy / nrm).round().astype(int), 0, h - 1)
        ix = np.clip((bx + 4 * vx / nrm).round().astype(int), 0, w - 1)
        inner = rgb[iy, ix]
        ok_in = al[iy, ix] > 250
        if ok_in.any():
            dev = np.abs(rgb[by, bx] - inner)[ok_in].max(axis=1)
            edge_dev = float(dev.max())
            edge_rgb = rgb[by, bx][ok_in].mean(axis=0)

    tiny = im.convert('RGBA').resize((TINY, TINY), Image.LANCZOS)
    ta = np.asarray(tiny).astype(np.float32)[:, :, 3]
    ty, tx = np.nonzero(ta > 127)
    tiny_plate = (tx.max() - tx.min() + 1) / TINY if len(tx) else 0.0

    return dict(size=(w, h), plate=plate, iou=iou, glyph=glyph, solid=solid,
                glyph_ratio=(glyph / plate) if glyph else None, offset=offset,
                edge_dev=edge_dev, edge_rgb=edge_rgb, plate_rgb=pc, tiny=tiny_plate)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('target')
    ap.add_argument('--quiet', action='store_true', help='只打印 FAIL 与汇总')
    ap.add_argument('--plate', type=float, default=PLATE)
    a = ap.parse_args()

    path, entry = resolve(a.target)
    if not path:
        # 主题图标名（不是我们装的）→ 不适用，退出码 2，批量跑时跳过
        print(f'SKIP  {a.target}: Icon= 是主题图标名或文件缺失，不是本工具装的')
        sys.exit(2)

    res = measure(Image.open(path), a.plate)
    if res is None:
        sys.exit(f'{path} 全透明，量不到东西')

    def glyph_status(ratio):
        if ratio is None:
            return 'PASS'                       # 渐变/图案底板，不适用
        if abs(ratio - GLYPH) <= GLYPH_TOL:
            return 'PASS'
        if ratio > 0.78:
            return 'WARN'                       # clip 满版型，本来就没有「底板+图形」两层
        if ratio < GLYPH:
            return 'WARN'                       # 多半是白色图形被漏计
        return 'FAIL'                           # 明显偏大

    def st(good, warn=False):
        return 'PASS' if good else ('WARN' if warn else 'FAIL')

    edge_ok = res['edge_dev'] <= EDGE_TOL
    edge_warn = res['edge_dev'] <= EDGE_FAIL
    rows = [
        ('底板占画布', f'{res["plate"]:.4f}', f'{a.plate:.3f}±{PLATE_TOL}',
         st(abs(res['plate'] - a.plate) <= PLATE_TOL)),
        (f'轮廓 IoU vs n={N}', f'{res["iou"]:.4f}', f'≥{IOU_MIN}', st(res['iou'] >= IOU_MIN)),
        ('主体/底板', (f'{res["glyph_ratio"]:.4f}' if res['glyph_ratio'] else 'n/a'),
         f'{GLYPH}±{GLYPH_TOL}',
         # 偏小多为「白色图形在白底上被漏计」→ WARN；
         # 明显偏大是自建 glyph 型的真错误 → FAIL；顶到板边是 clip 满版型 → WARN
         glyph_status(res['glyph_ratio'])),
        ('主体居中', f'{res["offset"] * 100:.2f}%', '偏移 <1%',
         st(res['offset'] <= 0.01, warn=res['offset'] <= 0.03)),
        ('边缘 rgb 偏差', f'{res["edge_dev"]:.1f}', f'≤{EDGE_TOL:g}', st(edge_ok, edge_warn)),
        (f'{TINY}px 复测底板', f'{res["tiny"]:.4f}', f'{a.plate:.3f}±{PLATE_TOL}',
         st(abs(res['tiny'] - a.plate) <= PLATE_TOL + 0.002)),
    ]

    ok = all(r[3] != 'FAIL' for r in rows)
    if not a.quiet:
        print(f'文件: {path}')
        if entry:
            print(f'入口: {entry}')
        print(f'尺寸: {res["size"][0]}x{res["size"][1]}   底板色: '
              f'#{int(res["plate_rgb"][0]):02x}{int(res["plate_rgb"][1]):02x}{int(res["plate_rgb"][2]):02x}   '
              f'边缘 rgb: {res["edge_rgb"].round(0).tolist()}')
        print()
        print(f'{"项":16s} {"实测":>10s} {"标准":>14s}   结果')
        for name, val, want, status in rows:
            print(f'{name:16s} {val:>10s} {want:>14s}   {status}')
    else:
        for name, val, want, status in rows:
            if status != 'PASS':
                print(f'{status}  {name} = {val}（标准 {want}）  {path}')
    print()
    if not ok:
        print('有不符合项（见上）')
    elif any(r[3] == 'WARN' for r in rows):
        print('通过，但有 WARN 项（见上）')
    else:
        print('全部通过')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
