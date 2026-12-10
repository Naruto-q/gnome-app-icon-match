#!/usr/bin/env bash
# 诊断「某个 .desktop 的图标为什么没生效 / 任务栏为什么显示齿轮」
#
# 用法： ./diagnose-icon.sh <desktop-id 或 desktop 文件路径>
# 例：   ./diagnose-icon.sh gaussview6.desktop
#         ./diagnose-icon.sh teleagent
#
# 检查顺序：入口优先级 → 字段 → Gio 解析到的图标 → 窗口 WM_CLASS 是否能对上
set -uo pipefail

TARGET="${1:-}"
if [ -z "$TARGET" ]; then sed -n '2,9p' "$0"; exit 2; fi

case "$TARGET" in
  */*) FOUND="$TARGET"; ID="$(basename "$TARGET")" ;;
  *)   ID="$TARGET"; case "$ID" in *.desktop) ;; *) ID="$ID.desktop" ;; esac
       FOUND=""
       for c in "$HOME/.local/share/applications/$ID" \
                "$HOME/.local/share/flatpak/exports/share/applications/$ID" \
                "/var/lib/flatpak/exports/share/applications/$ID" \
                "/usr/share/applications/$ID"; do
         [ -f "$c" ] && { FOUND="$c"; break; }
       done ;;
esac

if [ -z "$FOUND" ] || [ ! -f "$FOUND" ]; then
  echo "找不到入口: $ID" >&2; exit 1
fi

echo "== 入口 =="
echo "文件      : $FOUND"
grep -E '^(Name|Exec|Icon|StartupWMClass|Type)=' "$FOUND" | sed 's/^/  /'

echo
echo "== 同名入口（优先级：用户层 > 系统层，用户层会覆盖系统层）=="
for d in "$HOME/.local/share/applications" /usr/share/applications \
         "$HOME/.local/share/flatpak/exports/share/applications"; do
  [ -f "$d/$ID" ] && echo "  $d/$ID"
done

echo
echo "== Gio 实际解析到的图标（Shell 也走这条路）=="
/usr/bin/python3 - "$ID" <<'PY' 2>/dev/null
import sys, warnings
warnings.filterwarnings("ignore")
import gi; gi.require_version("Gio", "2.0"); from gi.repository import Gio
did = sys.argv[1]
info = Gio.DesktopAppInfo.new(did)
if info is None:
    print("  解析失败：Gio 找不到该 ID"); raise SystemExit(1)
ic = info.get_icon()
print("  图标类型 :", type(ic).__name__)
path = ic.get_file().get_path() if hasattr(ic, "get_file") and ic.get_file() else None
print("  图标路径 :", path or "(主题名) " + (ic.to_string() if ic else "None"))
print("  StartupWMClass :", info.get_startup_wm_class() or "(未设置)")
dups = [a.get_id() for a in Gio.AppInfo.get_all()
        if a.get_id() and a.get_id().lower() == did.lower()]
print("  同 ID 条目数 :", len(dups))
if path:
    import os
    print("  文件存在 :", os.path.exists(path))
PY

echo
echo "== 正在运行的窗口（仅 X11/XWayland 可见；Wayland 原生窗口查不到）=="
WMCLS=""
if command -v xprop >/dev/null 2>&1 && [ -n "${DISPLAY:-}" ]; then
  for w in $(xprop -root _NET_CLIENT_LIST 2>/dev/null | grep -o '0x[0-9a-f]*'); do
    line=$(xprop -id "$w" -notype WM_CLASS _NET_WM_NAME 2>/dev/null | tr '\n' ' ')
    cls=$(printf '%s' "$line" | sed -n 's/.*WM_CLASS = "\([^"]*\)", "\([^"]*\)".*/\2/p')
    printf '  %s %s\n' "$w" "$line"
    if [ -n "$cls" ]; then WMCLS="$WMCLS $cls"; fi
  done
else
  echo "  （没有 xprop 或没有 DISPLAY，跳过）"
fi

echo
echo "== 结论提示 =="
SWM=$(sed -n 's/^StartupWMClass=//p' "$FOUND" | head -1)
MATCH=0
if [ -n "$SWM" ]; then
  for c in $WMCLS; do
    [ "$(printf '%s' "$c" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$SWM" | tr 'A-Z' 'a-z')" ] && MATCH=1
  done
fi
IDLOW=$(printf '%s' "${ID%.desktop}" | tr 'A-Z' 'a-z')
for c in $WMCLS; do
  [ "$(printf '%s' "$c" | tr 'A-Z' 'a-z')" = "$IDLOW" ] && MATCH=1
done

if [ "$MATCH" = "1" ]; then
  echo "  窗口类名与入口对上了（StartupWMClass=${SWM:-未设置} / ID=$IDLOW）→ 任务栏应能取到入口图标"
else
  cat <<EOS
  上面的窗口里没有能对上本入口的类名（也可能是 Wayland 原生窗口，xprop 看不到）。
  任务栏按窗口 app_id / WM_CLASS 反查入口，规则是：
    · app_id 逐字等于某个 <id>.desktop  → 直接命中
    · 否则比对各入口的 StartupWMClass（必须逐字相等，大小写敏感）
  抓 app_id 的办法（先完全退出应用）：
    env -u ELECTRON_RUN_AS_NODE -u NODE_OPTIONS WAYLAND_DEBUG=1 <可执行文件> <app.asar> ... 2>&1 | grep set_app_id
  抓到形如 "@xxx/electron" 的值后：StartupWMClass=<该值>，再 update-desktop-database
EOS
fi
echo
echo "  改完入口记得: update-desktop-database ~/.local/share/applications"
echo "  图标主题缓存没刷新: gsettings set org.gnome.desktop.interface icon-theme 'Adwaita' && 再切回原主题"
echo "  运行中的窗口不会自动换图标/重新匹配，必须完全退出应用再启动"
