---
name: app-icon-plate
description: 把 Linux 桌面应用的图标规整成「补全计划」图标包风格（超椭圆 squircle 底板 + 统一留白），并通过用户层 .desktop 覆盖安装生效；同时排查"任务栏/Dock 显示齿轮"这类窗口归不到入口的问题。适用于用户要求「匹配图标 / 换图标 / 重绘图标 / 做成补全计划风格 / 图标加白底」，或反馈某个应用图标没换过来、任务栏是齿轮。
agent_created: true
---

# 补全计划风格图标：匹配 + 重绘 + 安装

把任意应用图标做成「补全计划」图标包的样子并装到桌面，顺带解决任务栏不显示自定义图标的问题。

核心两点，别搞反：

1. **图形只是几何规整，不重画、不改配色。** 底板形状/留白对齐图标包，图形本身保持原样。
2. **任务栏齿轮 ≠ 图标文件问题。** 齿轮说明 Shell 没把窗口归到任何 `.desktop`，
   要改的是窗口身份匹配（`StartupWMClass`），此时换图标文件完全无效。

详细规格、踩坑与已知实例见 `references/spec-and-pitfalls.md`，动手前若遇到异常先读它。

## 何时使用

- "把 X 匹配成补全计划图标" / "X 图标重绘一下" / "图标加个白色背景，做成补全计划那样"
- 应用图标换了但菜单/任务栏没变、任务栏显示齿轮
- 需要把应用自带图标批量规整成统一风格

## 步骤

### 1. 定位入口与源图

```bash
cat /usr/share/applications/<id>.desktop 2>/dev/null
cat ~/.local/share/applications/<id>.desktop 2>/dev/null   # 用户层优先级更高
```

源图优先级：`/opt/<app>/resources/icon.png` → `~/.local/share/icons/hicolor/*/apps/<name>.png` →
应用安装目录里的 `icon.png` / `*.ico`（Wine 程序看安装目录）。

### 2. 判断源图类型，选构建模式

用 Read/ViewImage 看一眼源图，然后：

| 源图特征 | 模式 | 说明 |
|---|---|---|
| 自带底色/满版方形 art（Qoder、MiniMax） | `clip` | 裁 alpha 边 → 缩到画布 92% → squircle 掩膜 |
| 透明底图形，没有底板（GaussView、GIMP） | `glyph` | 铺底板（默认白）→ 图形最长边 = 底板 78% |
| 自带底板但图形明显偏小（TeleAgent 只占 64%） | `zoom` | 整张源图放大到「图形 = 底板 78%」再叠，靠同色消接缝 |

拿不准就用 `--mode auto`（包围盒占满画布 → `clip`，否则 `glyph`）。
`zoom` 需要先量出图形占源图的比例，传给 `--inner-ratio`：

```bash
/usr/bin/python3 -c "
from PIL import Image; import numpy as np
im=Image.open('<源图>').convert('RGBA'); a=np.array(im).astype(int)
d=255*3-a[:,:,:3].sum(axis=2); m=(a[:,:,3]>200)&(d>24)
ys,xs=np.where(m); print((xs.max()-xs.min()+1)/im.width, (ys.max()-ys.min()+1)/im.height)"
```

### 3. 出图

```bash
SK=~/.workbuddy/skills/app-icon-plate
python3 $SK/scripts/build_icon.py <源图> --mode auto --glyph 0.78 \
        --out ~/icon-work/<app>-plate.png --preview ~/icon-work/<app>-preview.png
```

- 底板占比默认 92%（别改，改了就和图标包不齐）。
- 图形占比默认 78%（本机偏好：主体偏小、留白多）；想更饱满再上 84%，86% 会顶边。要求"加白色背景"用 `--mode glyph`。
- 非白底板传 `--plate-color '#RRGGBB'`。
- **看图验收**：ViewImage 打开 preview，确认底板完整、图形居中、没被裁切。比例不对就调 `--glyph` 重跑。

### 4. 安装到桌面

```bash
$SK/scripts/set-app-icon.sh ~/icon-work/<app>-plate.png <id>.desktop --pad 1.0
```

- 产物已是「底板占画布 92%」，**必须 `--pad 1.0`**，否则二次留白会显小。
- 脚本自动把原入口备份为 `.bak.<时分秒>`，只改 `Icon=` 一行，并用 Gio 验证
  `FileIcon` + 路径一致 + 同 ID 无重复条目。
- 图标生效不需要注销。但运行中的窗口不会换图，要**完全退出应用再启动**。

### 5. 任务栏还是齿轮时

```bash
$SK/scripts/diagnose-icon.sh <id>.desktop
```

按诊断输出抓真实 `app_id` / `WM_CLASS`（Wayland 原生 Electron 用 `WAYLAND_DEBUG=1` 看 `set_app_id`；
X11/Wine 用 `xprop`），把入口的 `StartupWMClass` 改成那个值，
`update-desktop-database ~/.local/share/applications`，再重启应用。

不要为了让 app_id 命中而另建 `<app_id>.desktop` 影子入口——Dock 会分裂成两个项。

## 禁忌

- ❌ 往 `~/.local/share/icons/<theme>/scalable/apps/` 或 `hicolor` 逐尺寸铺图（本机实测无效）
- ❌ `sudo` / `pkexec`（容器 no-new-privs，必失败）
- ❌ 改配色/描边/重画成"更像某家应用"——除非用户明确要求
- ❌ 给成品图再套一层 `--pad 0.92`（二次留白）
