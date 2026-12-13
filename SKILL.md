---
name: app-icon-plate
description: 把 Linux 桌面应用的图标规整成「补全计划」图标包风格（超椭圆 squircle 底板 + 统一留白），并通过用户层 .desktop 覆盖安装生效；同时排查"任务栏/Dock 显示齿轮"这类窗口归不到入口的问题。适用于用户要求「匹配图标 / 换图标 / 重绘图标 / 做成补全计划风格 / 图标加白底」，或反馈某个应用图标没换过来、任务栏是齿轮。**默认先在图标包 APK 里找现成图标（find-pack-icon.py），命中就直接用，没命中才自己画。**
agent_created: true
---

# 补全计划风格图标：先匹配、再自建、后安装

把任意应用图标做成「补全计划」图标包的样子并装到桌面，顺带解决任务栏不显示自定义图标的问题。

核心三点，别搞反：

0. **先在图标包里找现成图标，命中就用原图，不再自己画。** 包里那张就是这个风格的原始出处，
   复刻得再好也比不上原图；只有包里确实没有这个应用（或只有不相关的同名应用）时才走自建流程。
   查法见下面「步骤 1」，一条命令的事。
1. **自建时图形只是几何规整，不重画、不改配色。** 底板形状/留白对齐图标包，图形本身保持原样。
2. **任务栏齿轮 ≠ 图标文件问题。** 齿轮说明 Shell 没把窗口归到任何 `.desktop`，
   要改的是窗口身份匹配（`StartupWMClass`），此时换图标文件完全无效。

详细规格、踩坑与已知实例见 `references/spec-and-pitfalls.md`，动手前若遇到异常先读它。

## 参数速查（本机锁死，别自己调）

| 参数 | 值 | 含义 |
|---|---|---|
| 底板占画布 | **0.906** | 256 画布四周各留 12px 透明边；对齐本机 Fluent-light 主题（QQ / Chrome / Zotero 实测都是 0.906） |
| 底板轮廓 | **超椭圆 n=2.73**（解析式） | 与图标包 `res/` 400 张平均轮廓逐角度拟合，IoU 0.995；`n=3.0` 偏方 |
| 主体占底板 | **0.54** | 画布上约 **0.489**；主体偏小、留白多（用户偏好，2026-12 定） |
| `build_icon.py --plate` | `0.906` | 默认值已是标准值 |
| `build_icon.py --glyph` | `0.54` | 同上 |
| `set-app-icon.sh --pad` | `auto` | 满版源（>0.95）自动缩到 0.906，已留白源原样投放 |
| 底板 rgb | 恒等于底板色 | 不透明底板必须用 `Image.merge`，不能 `paste(color, mask)`，否则边缘一圈灰 |

装完用 `scripts/check-icon.py <id>.desktop` 验收，六项全 PASS 才算完（见第 5 步）。

## 何时使用

- "把 X 匹配成补全计划图标" / "X 图标重绘一下" / "图标加个白色背景，做成补全计划那样"
- 应用图标换了但菜单/任务栏没变、任务栏显示齿轮
- 需要把应用自带图标批量规整成统一风格

## 步骤

### 1. 先查图标包（默认第一步，命中就结束）

```bash
SK=~/.workbuddy/skills/app-icon-plate
APK="$(ls "$HOME"/下载/*补全计划*.apk "$HOME"/Downloads/*补全计划*.apk 2>/dev/null | head -1)"
$SK/scripts/find-pack-icon.py "$APK" 夸克 --extract "$HOME/icon-work/pack"
```

关键词可以是**中文名**（夸克网盘）、**包名**（com.quark.clouddrive）或 **drawable 名**，模糊匹配。
脚本会打印「中文名 / 组件 `ComponentInfo{包名/Activity}` / 资源 `res/xxx.png`」，并把 PNG 导出来。

- **命中，而且确实是这个应用** → 直接用包里的原图装：
  ```bash
  $SK/scripts/set-app-icon.sh "$HOME/icon-work/pack/<drawable>.png" <id>.desktop
  ```
  导出的图是 226×226 **满版超椭圆**（alpha 包围盒就是整张画布，四角透明、四边贴边）。
  直接跑脚本即可：默认 `--pad auto` 会把它缩到本机主题的 **0.906**（见第 4 步），
  不缩的话混在 Dock / 应用列表里会比 QQ / Chrome 大一圈。
  这一步不需要 `build_icon.py`，也不要再套掩膜——原图本身就是那个形状。
- **命中但不是这个应用**（要装「夸克网盘」，只搜到「夸克浏览器 / 夸克扫描王」）→ **不要凑合用**，
  走自建。
- **完全没命中** → 走自建（第 2 步起）。

包里搜不到的原因通常是文件被混淆了：`assets/appfilter.xml` 存 ComponentInfo→drawable 名，
`assets/drawable.xml` 存中文名→drawable 名，真正的路径在 `resources.arsc`（drawable 名 → `res/bAb.png`
这种短名），所以 `find`/`grep` 文件名一律搜不到，必须走脚本。

### 2. 定位入口与源图（自建时才做，以下都属自建流程）

```bash
cat /usr/share/applications/<id>.desktop 2>/dev/null
cat ~/.local/share/applications/<id>.desktop 2>/dev/null   # 用户层优先级更高
```

源图优先级：`/opt/<app>/resources/icon.png` → `~/.local/share/icons/hicolor/*/apps/<name>.png` →
应用安装目录里的 `icon.png` / `*.ico`（Wine 程序看安装目录）。

### 3. 判断源图类型，选构建模式

用 Read/ViewImage 看一眼源图，然后：

| 源图特征 | 模式 | 说明 |
|---|---|---|
| 自带底色/满版方形 art（Qoder、MiniMax） | `clip` | 裁 alpha 边 → 缩到画布 100% → squircle 掩膜 |
| 透明底图形，没有底板（GaussView、GIMP） | `glyph` | 铺底板（默认白）→ 图形最长边 = 底板 54% |
| 自带底板但图形明显偏小（TeleAgent 只占 64%） | `zoom` | 整张源图放大到「图形 = 底板 54%」再叠，靠同色消接缝 |

拿不准就用 `--mode auto`（包围盒占满画布 → `clip`，否则 `glyph`）。
`zoom` 需要先量出图形占源图的比例，传给 `--inner-ratio`：

```bash
/usr/bin/python3 -c "
from PIL import Image; import numpy as np
im=Image.open('<源图>').convert('RGBA'); a=np.array(im).astype(int)
d=255*3-a[:,:,:3].sum(axis=2); m=(a[:,:,3]>200)&(d>24)
ys,xs=np.where(m); print((xs.max()-xs.min()+1)/im.width, (ys.max()-ys.min()+1)/im.height)"
```

### 4. 出图

```bash
SK=~/.workbuddy/skills/app-icon-plate
python3 $SK/scripts/build_icon.py <源图> --mode auto --glyph 0.54 \
        --out ~/icon-work/<app>-plate.png --preview ~/icon-work/<app>-preview.png
```

- 底板占比默认 **90.6%**（2026-12 实测修正）：图标包 `res/` 里的图确实是满版 100%，
  但本机 Fluent-light 主题给所有系统应用画的是「底板占画布 90.6%」（256 画布上四周各留 12px 透明），
  满版的图标放进 Dock / 应用列表会**明显大一圈**。要严格对齐图标包本身才 `--plate 1.0`。
- 底板形状默认走**解析式超椭圆**（`--mask analytic --mask-n 2.73`，按 4 倍超采样算边缘覆盖率，任意画布尺寸都平滑）。
  旧行为 `--mask bitmap` 读 `assets/squircle-alpha.png`（只有 226px），放大到 1024 会出现肉眼可见的阶梯/振翅，除非特殊需要别用。
  `--mask-n` 的 2.73 是对图标包 `res/` 400 张 226×226 满版图标平均轮廓逐角度拟合出来的
  （中位数 2.737，p25 2.66 / p75 2.77；IoU 0.995）。n=3.0 会明显偏方，n=4/5 或 `ImageDraw.rounded_rectangle` 更方，别自己拍。
- 图形占比默认 **54%**（相对底板；画布上约 48.9%，本机固定偏好，2026-12 用户定：主体偏小、留白多）；
  要更饱满用 62%，70% 已接近顶边。要求"加白色背景"用 `--mode glyph`。
- 非白底板传 `--plate-color '#RRGGBB'`。
- **不透明底板的 rgb 必须恒定**：脚本内部已用 `Image.merge([R,G,B,mask])` 保证 rgb 恒为底板色、只让 alpha 走掩膜。
  别改回 `plate.paste(color, (0,0), mask)` —— 那会把边缘半透明像素往透明黑混，浅色底板上就是一圈灰边
  （实测：variety 第一版边缘 rgb 均值 166.8、teleagent v3 = 130，正解后都是 255）。
- **看图验收**：ViewImage 打开 preview，确认底板完整、图形居中、没被裁切。比例不对就调 `--glyph` 重跑。

### 5. 安装到桌面（自建成品）

```bash
$SK/scripts/set-app-icon.sh ~/icon-work/<app>-plate.png <id>.desktop   # 默认 --pad auto
```

- 默认 `--pad auto`：量源图底板占比，满版就缩到 **0.906**，已留白就原样投放（不会二次缩小）。
  手动 `--pad 1.0` 是逐像素对齐图标包满版的用法，混在 Dock 里会大一圈。
- 脚本自动把原入口备份为 `.bak.<时分秒>`，只改 `Icon=` 一行，并用 Gio 验证
  `FileIcon` + 路径一致 + 同 ID 无重复条目。
- 图标生效不需要注销。但运行中的窗口不会换图，要**完全退出应用再启动**。

### 5.1 验收（改完必做，六项全 PASS）

```bash
$SK/scripts/check-icon.py <id>.desktop          # 打全表
$SK/scripts/check-icon.py <id>.desktop --quiet  # 只打非 PASS + 汇总
$SK/scripts/check-icon.py <id>.desktop --quiet; echo rc=$?   # rc=1 表示有 FAIL
```

| 项 | 标准 | 抓什么 |
|---|---|---|
| 底板占画布 | 0.906 ± 0.006 | 满版 1.000 → Dock 里大一圈 |
| 轮廓 IoU vs n=2.73 | ≥ 0.99 | 圆角矩形/别的 squircle 指数 |
| 主体/底板 | 0.54 ± 0.04 | 主体偏大或偏小；渐变底板逐行取板色后再比（能正确量出 0.54，别用全局板色）；图形顶到板边（>0.78，clip 满版型）显示 WARN |
| 主体居中 | 偏移 < 1% | 手工拼图时常见偏心 |
| 边缘 rgb 偏差 | ≤ 8 PASS / ≤ 60 WARN / > 60 FAIL | 灰边（`paste(mask)` 混透明黑） |
| 64px 复测底板 | 0.906 ± 0.006 | 只改了一档尺寸、Dock 小图标漂掉 |

真实样本：variety / teleagent / avogadro 全 PASS（边缘偏差 0.0）；`teleagent-v3` = 131、`gimp` = 144
（灰边，FAIL）；Clash Verge 40（旧脚本二次合成的轻微暗边，WARN）。

批量查所有入口：

```bash
for f in ~/.local/share/applications/*.desktop; do
  $SK/scripts/check-icon.py "$f" --quiet; done
```

### 6. 任务栏还是齿轮时

```bash
$SK/scripts/diagnose-icon.sh <id>.desktop
```

按诊断输出抓真实 `app_id` / `WM_CLASS`（Wayland 原生 Electron 用 `WAYLAND_DEBUG=1` 看 `set_app_id`；
X11/Wine 用 `xprop`），把入口的 `StartupWMClass` 改成那个值，
`update-desktop-database ~/.local/share/applications`，再重启应用。

不要为了让 app_id 命中而另建 `<app_id>.desktop` 影子入口——Dock 会分裂成两个项。

## 禁忌

- ❌ **图标包里明明有该应用却自己画**——第一步永远是查包，命中就用原图（用户的原话：
  「优先匹配，实在没有再自己画」）
- ❌ 搜到同名/近似名就凑合用（夸克浏览器 ≠ 夸克网盘），宁可自建
- ❌ 往 `~/.local/share/icons/<theme>/scalable/apps/` 或 `hicolor` 逐尺寸铺图（本机实测无效）
- ❌ `sudo` / `pkexec`（容器 no-new-privs，必失败）
- ❌ 改配色/描边/重画成"更像某家应用"——除非用户明确要求
- ❌ 用 `--pad 1.0` 投放自建成品（底板满版 100%，在 Dock 里会比系统图标大一圈）
- ❌ 对已留白的成品再手动 `--pad 0.92`（二次留白，会比别的图标小一圈；`auto` 不会犯这个错）
- ❌ 用 `plate.paste(颜色, (0,0), mask)` 画不透明底板（边缘半透明像素混透明黑 → 一圈灰边；必须 `Image.merge`）
- ❌ 自己拍 `--plate` / `--glyph` / `--mask-n` 的数值（标准是 0.906 / 0.54 / 2.73，见开头速查表）
