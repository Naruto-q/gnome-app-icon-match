#!/usr/bin/env python3
"""在「补全计划」图标包 APK 里按关键词找现成图标，并可直接导出 PNG。

图标包（com.nurke.perfectone 之类）的结构：
  assets/appfilter.xml   ComponentInfo{包名/Activity} -> drawable 名
  assets/drawable.xml    <item name="中文名" drawable="xxx" />
  resources.arsc         drawable 名 -> res/XXXX.png（图标文件名被混淆成短名）
  res/XXXX.png           226x226、满版超椭圆（alpha 包围盒就是整张画布）

用法：
  ./find-pack-icon.py <图标包.apk> 夸克              # 列出命中项
  ./find-pack-icon.py <图标包.apk> 夸克 --extract ~/icon-work   # 同时导出 PNG
  ./find-pack-icon.py <图标包.apk> com.quark.clouddrive --extract ~/icon-work

导出的 PNG 是「满版占满画布」，装桌面时用 set-app-icon.sh <png> <id>.desktop（默认 --pad auto，
会自动缩到本机主题的 0.906），
与 build_icon.py 成品同一标准，直接原样投放。
"""
import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile


def _parse_string_pool(buf, off):
    typ, hsize, size = struct.unpack_from('<HHI', buf, off)
    count, _style_count, flags, strings_start, _styles_start = struct.unpack_from('<IIIII', buf, off + 8)
    utf8 = bool(flags & 0x100)
    offs = struct.unpack_from('<%dI' % count, buf, off + hsize)
    base = off + strings_start
    out = []
    for o in offs:
        p = base + o
        if utf8:
            n = buf[p]; p += 1
            if n & 0x80:
                p += 1
            n2 = buf[p]; p += 1
            if n2 & 0x80:
                n2 = buf[p]; p += 1
            out.append(buf[p:p + n2].decode('utf-8', 'replace'))
        else:
            n = struct.unpack_from('<H', buf, p)[0]; p += 2
            if n & 0x8000:
                n2 = struct.unpack_from('<H', buf, p)[0]; p += 2
                n = ((n & 0x7fff) << 16) | n2
            out.append(buf[p:p + n * 2].decode('utf-16-le', 'replace'))
    return out, size


def drawable_map(arsc_path):
    """返回 {drawable 名: [res 相对路径, ...]}（不同 density 各一条）。"""
    data = open(arsc_path, 'rb').read()
    typ, hsize, _total = struct.unpack_from('<HHI', data, 0)
    if typ != 0x0002:
        raise SystemExit('不是 resources.arsc')
    glob, sz = _parse_string_pool(data, hsize)
    p = hsize + sz
    typ, hsize, size = struct.unpack_from('<HHI', data, p)
    if typ != 0x0200:
        raise SystemExit('没找到 package chunk')
    type_strings_off = struct.unpack_from('<I', data, p + 268)[0]
    tstr, _ = _parse_string_pool(data, p + type_strings_off)
    end = p + size
    q = p + hsize
    result = {}
    while q < end:
        ctyp, chsize, csize = struct.unpack_from('<HHI', data, q)
        if ctyp == 0x0001:                      # 类型名池 / 键名池
            pool, _ = _parse_string_pool(data, q)
            if pool and pool[0] in ('drawable', 'string', 'mipmap', 'xml', 'layout'):
                cur_keys = pool
            else:
                cur_keys = pool
            q += csize
            continue
        if ctyp == 0x0201:                      # ResTable_type
            t_id, _flags, _res, entry_count, entries_start = struct.unpack_from('<BBHII', data, q + 8)
            tname = tstr[t_id - 1] if 0 < t_id <= len(tstr) else ''
            offs = struct.unpack_from('<%dI' % entry_count, data, q + chsize)
            for o in offs:
                if o == 0xFFFFFFFF:
                    continue
                e = q + entries_start + o
                esize, eflags, ekey = struct.unpack_from('<HHI', data, e)
                if eflags & 0x0008:
                    continue
                vsize, _r, vtype, vdata = struct.unpack_from('<HBBI', data, e + esize)
                if vtype == 0x03 and ekey < len(cur_keys):
                    k = cur_keys[ekey]
                    result.setdefault(k, []).append((tname, glob[vdata]))
        q += csize
    return result


def read_zip_text(zf, name):
    try:
        return zf.read(name).decode('utf-8', 'replace')
    except KeyError:
        return ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('apk')
    ap.add_argument('keyword', help='中文名、包名或 drawable 名的一部分')
    ap.add_argument('--extract', default=None, help='把命中的 PNG 导出到这个目录')
    a = ap.parse_args()

    dmap = {}
    with zipfile.ZipFile(a.apk) as zf, tempfile.TemporaryDirectory() as tmp:
        if 'resources.arsc' not in zf.namelist():
            raise SystemExit('APK 里没有 resources.arsc')
        arsc = os.path.join(tmp, 'resources.arsc')
        with zf.open('resources.arsc') as src, open(arsc, 'wb') as dst:
            shutil.copyfileobj(src, dst)
        dmap = drawable_map(arsc)

        kw = a.keyword.lower()
        appfilter = read_zip_text(zf, 'assets/appfilter.xml')
        drawable_xml = read_zip_text(zf, 'assets/drawable.xml')

        all_comps = {}   # drawable -> [component...]
        for comp, dr in re.findall(
                r'<item\s+component="ComponentInfo\{([^}]+)\}"\s+drawable="([^"]+)"',
                appfilter, re.S):
            all_comps.setdefault(dr, []).append(comp)
        all_names = {dr: name for name, dr in re.findall(
            r'<item\s+name="([^"]*)"\s+drawable="([^"]+)"', drawable_xml, re.S)}

        hits = {}
        for dr, comps in all_comps.items():
            if kw in dr.lower() or any(kw in c.lower() for c in comps) or kw in all_names.get(dr, '').lower():
                hits[dr] = [all_names.get(dr, ''), list(comps)]
        for dr, name in all_names.items():
            if dr not in hits and (kw in name.lower() or kw in dr.lower()):
                hits[dr] = [name, list(all_comps.get(dr, []))]
        if not hits:
            print('没命中：', a.keyword)
            return 1

        out_dir = a.extract and os.path.expanduser(a.extract)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        for dr, (name, comps) in sorted(hits.items()):
            files = dmap.get(dr, [])
            print(f'{name or "(无中文名)":<12} {dr}')
            for comp in comps:
                print('    组件:', comp)
            for tname, path in files:
                print('    资源:', tname, path)
            if out_dir and files:
                _, path = files[0]
                dst = os.path.join(out_dir, dr + '.png')
                with zf.open(path) as src, open(dst, 'wb') as f:
                    shutil.copyfileobj(src, f)
                print('    导出:', dst)
    return 0


if __name__ == '__main__':
    sys.exit(main())
