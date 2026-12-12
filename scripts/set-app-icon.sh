#!/usr/bin/env bash
# 给 Linux 桌面应用换图标（flatpak / deb 通用）
# 原理：把 desktop 的 Icon= 改成 PNG 绝对路径（FileIcon），绕开图标主题查找。
# 本机 AnduinOS / GNOME Shell 50 上，改主题目录不生效，改这里才生效。
#
# 用法：
#   ./set-app-icon.sh <源PNG> <desktop-id 或 desktop文件路径> [--pad 0.906] [--dry-run]
# 例：
#   ./set-app-icon.sh adobe.png org.kde.okular.desktop
#   ./set-app-icon.sh adobe.png okular.desktop --pad 1.0 --dry-run
# 提示：本机 Fluent-light 主题给系统应用画的是「底板占画布 90.6%」（四周留 12/256 透明边），
#       所以默认 --pad 0.906 才能和别的图标一样大；--pad 1.0 是补全计划图标包的满版尺寸，
#       混在 Dock / 应用列表里会明显大一圈。
# 回滚：删 ~/.local/share/applications/<id>（旁边留有 .bak.* 备份）

set -euo pipefail

SRC_PNG="${1:-}"; TARGET="${2:-}"
PAD="0.906"; DRY=0
shift 2 2>/dev/null || true
while [ $# -gt 0 ]; do
  case "$1" in
    --pad) PAD="${2:-0.906}"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    *) echo "未知参数: $1" >&2; exit 2 ;;
  esac
done

if [ -z "$SRC_PNG" ] || [ -z "$TARGET" ]; then
  sed -n '2,14p' "$0"; exit 2
fi
[ -f "$SRC_PNG" ] || { echo "源图不存在: $SRC_PNG" >&2; exit 1; }

HOME_DIR="${HOME:?}"
case "$TARGET" in
  */*) SRC_DESKTOP="$TARGET"; ID="$(basename "$TARGET")" ;;
  *)   ID="$TARGET"
       SRC_DESKTOP=""
       for c in "$HOME_DIR/.local/share/flatpak/exports/share/applications/$ID" \
                "/var/lib/flatpak/exports/share/applications/$ID" \
                "/usr/share/applications/$ID" \
                "$HOME_DIR/.local/share/applications/$ID"; do
         [ -f "$c" ] && { SRC_DESKTOP="$c"; break; }
       done ;;
esac
[ -n "$SRC_DESKTOP" ] && [ -f "$SRC_DESKTOP" ] || { echo "找不到 desktop 入口: $TARGET" >&2; exit 1; }

APP="${ID%.desktop}"
OUT_DIR="$HOME_DIR/.local/share/icons/$APP"
OUT_PNG="$OUT_DIR/$APP-256.png"
DST_DESKTOP="$HOME_DIR/.local/share/applications/$ID"

echo "模板入口 : $SRC_DESKTOP"
echo "应用 ID   : $APP"
echo "图标目录 : $OUT_DIR"
echo "目标入口 : $DST_DESKTOP"

if [ "$DRY" = "1" ]; then
  echo "--- dry-run：只检查，不写文件 ---"
  grep -E "^(Name|Icon|Exec)=" "$SRC_DESKTOP" | head -5
  /usr/bin/python3 -c "from PIL import Image; im=Image.open('$SRC_PNG'); print('源图:', im.size, im.mode)"
  exit 0
fi

mkdir -p "$OUT_DIR"
/usr/bin/python3 - "$SRC_PNG" "$OUT_DIR" "$APP" "$PAD" <<'PY'
import sys
from PIL import Image
src, outdir, app, pad = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
im = Image.open(src).convert("RGBA")
for size in (256, 512):
    if pad >= 1.0:
        canvas = im.resize((size, size), Image.LANCZOS)
    else:
        inner = im.resize((int(size * pad), int(size * pad)), Image.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        off = (size - inner.width) // 2
        canvas.paste(inner, (off, off), inner)
    canvas.save(f"{outdir}/{app}-{size}.png", optimize=True)
print("图标已生成:", f"{outdir}/{app}-256.png")
PY

if [ -f "$DST_DESKTOP" ]; then
  BAK="$DST_DESKTOP.bak.$(date +%H%M%S)"
  # 注意：本沙箱不允许 cp -p 保留时间戳，用普通 cp
  if cp "$DST_DESKTOP" "$BAK" 2>/dev/null; then
    echo "已备份原入口: $BAK"
  else
    echo "警告：备份失败，继续（原入口仍会被覆盖）" >&2
  fi
fi

/usr/bin/python3 - "$SRC_DESKTOP" "$DST_DESKTOP" "$OUT_PNG" <<'PY'
import io, sys
src, dst, icon = sys.argv[1], sys.argv[2], sys.argv[3]
lines = io.open(src, encoding="utf8").read().split("\n")
hit = False
for i, l in enumerate(lines):
    if l.startswith("Icon="):
        lines[i] = "Icon=" + icon
        hit = True
if not hit:
    raise SystemExit("模板里没有 Icon= 行，放弃（避免写出无图标入口）")
io.open(dst, "w", encoding="utf8").write("\n".join(lines))
print("入口已写入:", dst)
PY

update-desktop-database "$HOME_DIR/.local/share/applications" 2>/dev/null || true

/usr/bin/python3 - "$ID" "$OUT_PNG" <<'PY'
import sys
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio
did, expect = sys.argv[1], sys.argv[2]
import warnings; warnings.filterwarnings("ignore")
info = Gio.DesktopAppInfo.new(did)
if info is None:
    raise SystemExit("验证失败：Gio 找不到 " + did)
ic = info.get_icon()
f = ic.get_file() if hasattr(ic, "get_file") else None
path = f.get_path() if f else None
print("图标类型:", type(ic).__name__)
print("图标路径:", path)
if path != expect:
    raise SystemExit("验证失败：路径不符，期望 " + expect)
dups = [a.get_id() for a in Gio.AppInfo.get_all()
        if a.get_id() and a.get_id().lower() == did.lower()]
print("同 ID 条目数:", len(dups))
print("OK：绝对路径图标已生效，无需注销")
PY
