# 补全计划图标风格：规格与踩坑记录

## 0. 第一步永远是查图标包（命中就别自己画）

用户的原话：**「优先匹配，实在没有再自己画」**。包里那张图就是这个风格的正品，复刻再准也差点意思。

包：`~/下载/补全计划One_*.apk`（`com.nurke.perfectone`，约 38MB）

```bash
SK=~/.workbuddy/skills/app-icon-plate
APK="$(ls "$HOME"/下载/*补全计划*.apk "$HOME"/Downloads/*补全计划*.apk 2>/dev/null | head -1)"
$SK/scripts/find-pack-icon.py "$APK" 夸克 --extract "$HOME/icon-work/pack"
```

结构（搜不到时看这里）：

| 文件 | 内容 |
|---|---|
| `assets/appfilter.xml` | `ComponentInfo{包名/Activity}` → drawable 名 |
| `assets/drawable.xml` | `<item name="中文名" drawable="xxx" />` |
| `resources.arsc` | drawable 名 → `res/bAb.png`（**文件名被混淆成短名**） |
| `res/*.png` | 全部 **226×226、满版超椭圆**（alpha 包围盒 = 整张画布） |

因为 `res/` 里的文件名和 drawable 名对不上，`find` / `grep` 文件名一律搜不到，必须走脚本
（脚本解析 `resources.arsc`，UTF-8 与 UTF-16 两种字符串池都要处理）。

实测例子：`夸克网盘` → `kuakewangpan_com_quark_clouddrive` → `res/bAb.png`
（紫底白云套吻痕，组件 `com.quark.clouddrive/com.ucpro.MainActivity`）。
同关键词还会带出 `kuake_com_quark_browser`（夸克浏览器）、`kuakesaomiaowang_com_quark_scanking`（夸克扫描王），
**这些不是同一个应用，别凑合。**

安装用 **默认 `--pad auto`**（原图满版，脚本会自动缩到本机主题的 0.906）：

```bash
$SK/scripts/set-app-icon.sh ~/icon-work/pack/<drawable>.png <id>.desktop
```

不要再 `build_icon.py` 套掩膜。实测 512 下 alpha 包围盒：包内原图 **512px（无留白）**，
`build_icon.py` 新成品也是 **512px**，差 0；旧的「92% 标准」是 472px、左上留白 20px，已废弃
（2026-12 用户要求外圈大小/轮廓直接对齐包内图）。

## 1. 图标长什么样（规格）

### 1.0 包里图标有两种排版，别以为「图形太小」就自己放大

抽了 36 张包内图标，量 alpha 与墨迹包围盒（相对 226 画布）：

- **满版型**（占 1.00）：微信、淘宝、网易云音乐、Chrome 各家衍生、Brave、Vivaldi……
  整块底色铺满超椭圆，路径和 Qoder / MiniMax 一样走 `clip`。
- **白底+小图形型**（占 0.50~0.62）：**Chrome 0.58、Edge 0.58、360 浏览器 0.55、企业微信 0.62**。
  这类浏览器的包内图标就是「白超椭圆 + 五成多的 logo」，是设计选择，不是做小了。

结论：包内图标**直接原样用**，不要按「主体应占 54%」去放大——放大就只能裁自己的底板，
四角会被切烂。54% 是自建时的目标值，跟包内成品不是同一套标准。


- 底板形状：**超椭圆 squircle**（不是普通圆角矩形），指数 **n≈2.73**。
  由图标包 `res/` 里 400 张 226×226 满版图标取 alpha 平均后逐角度拟合得到
  （中位数 2.737，p25 2.66 / p75 2.77，与平均轮廓 IoU 0.995）；n=3.0 偏方，n=4/5 更方。
  `assets/squircle-alpha.png` 是同一批图标的平均 alpha（226×226），仅作 bitmap 兜底。
  不要自己用 `rounded_rectangle` 画：圆角半径和"鼓"的程度对不上，一排图标里会一眼看出异类。
- 底板占画布 **90.6%**（2026-12 实测修正，别再按图标包做满版）：
  包内 226×226 图标确实是满版（alpha 包围盒 = 整张画布），但**本机 Fluent-light 主题给所有
  系统应用画的是 0.906** —— 256 画布上四周各留 12px 透明边，QQ / Chrome / Zotero / Nautilus
  / Ptyxis 实测全是 0.906，68 个主题 SVG 抽样也是 0.906。
  按包做满版（1.000）的图标混进 Dock / 应用列表会**明显比旁边大一圈**（2026-12 用户报过两次）。
  要「和图标包逐像素一致」才用 `--plate 1.0`。
- 图形占底板：
  - 满版作品（Qoder、MiniMax 这类自带底色的 art）：直接缩到 100% 被 squircle 裁切；
  - 透明底图形（GaussView、GIMP）：最长边 **54%~70%**。本机用户偏好主体偏小、留白多，**默认 54%**；要更饱满可用 62%，70% 已接近顶边；
  - 自带白底板但图形偏小（TeleAgent 只有 64%）：把整张源图放大到「图形 = 底板 54%」再叠，
    底板同色时看不出接缝。
- 配色：**不改原图配色**。除非用户明确要求（如"加白色背景"），否则只做几何规整，
  不换色、不描边、不加重绘元素——换色容易变成"看起来像别家的应用"。

### 1.1 不透明底板的边缘必须「rgb 恒定、只让 alpha 变」

做底板时唯一正确的写法：

```python
white = Image.new('L', (size, size), 255)
base = Image.merge('RGBA', [white, white, white, mask])   # rgb 恒为底板色
```

**别用** `base.paste(Image.new('RGBA', ..., color), (0, 0), mask)`：`paste` 的 mask 语义是
「按 mask 把源叠到目标上」，边缘半透明像素会跟底层（透明黑 `(0,0,0,0)`）做混合，
rgb 被拉向黑色，浅色底板上就是**一圈灰边**。

实测数据（半透明像素的 rgb 均值，白底板应为 255）：

| 图标 | 错误写法 | 正确写法 |
|---|---|---|
| variety 第一版 | 166.8 | 255.0 |
| TeleAgent v3 | 130（三通道一致） | 255.0 |
| `fix2/gimp-512.png` | 163.9 | 未修 |

肉眼感受：在白/浅色背景上看是「底板边缘有一道脏灰描边」，在深色背景上不明显，所以容易漏。
`check-icon.py` 的「边缘 rgb 偏差」项就是查这个：variety/teleagent/avogadro 都是 **0.0**，
带灰边的是 **131~144**（FAIL），旧 `rebuild-plate.py` 二次合成的轻微暗边是 **20~56**（WARN）。

### 1.2 怎么正确量「主体占多少」（别量成整块底板）

- **纯色底板**：主体 = 「到白色/底板色的距离」大于阈值。**不要**用二次曲面拟合底板
  （`_quad_plate`）—— 主体很大时会把握把拉偏，连主体中心都会被判成底板（TeleAgent 踩过）。
- **主体可能是多块连通域**：TeleAgent 是「A 形 + 右上星芒」两块，按面积阈值（≥150px）全保留，
  只取 `largest` 会把星芒吃掉。
- **量 bbox 时要排掉底板边缘**：加两个约束 `alpha > 250` 且距画布边 > 6%，
  否则抗锯齿边缘/暗边会被算进主体，量出来直接是 0.906（整个底板）。
- **渐变/图案底板**（Clash Verge、icalingua++ 这类 clip 满版图）本来没有「= 0.54 的主体」这一层，
  硬量没有意义。量之前必须**逐行**取板色（板边环带中位色）再逐像素比，用全局板色会把整块渐变算成主体
  （zcode 报过 `#ffffff`、0.96 这种假数）；阈值也要抬到 0.20，否则逐行残差（0.05~0.10）会污染。
- 验收一律用 `scripts/check-icon.py`，它已经处理好上面这些坑。

### 1.3 换主体素材时的源图优先级

1. 应用自带的 SVG/大图（`rsvg-convert -w 1024` 渲染，别拉伸小 PNG）：
   flatpak 在 `/var/lib/flatpak/exports/share/icons/**/scalable/apps/*.svg`，
   deb 包里的资源常在 `/usr/lib/python3/dist-packages/<app>/data/media/*.svg`（Variety 就是这样）。
2. `~/.local/share/icons/hicolor/**/<name>.png`（512 / 256）。
3. `/opt/<app>/resources/icon.png`。

**「用应用原始图标、不用主题图标」**时特别注意：Fluent-light 主题里同名 SVG 是重绘版，
外观和应用官方图标完全不同（Variety 就是主题版是蓝色壁纸显示器、官方版是黄绿屏显示器）。
用户说「用原始图标」时要去应用自己的目录找，不要拿主题 SVG。

## 2. 装到桌面的正确姿势

`.desktop` 的 `Icon=` 一律改成 **PNG 绝对路径**（Gio 解析为 `FileIcon`），绕开图标主题查找。

**用户层主题目录其实有效，前提是放对「当前真正在用的主题」**（2026-12-13 实测修正旧结论）：
`gsettings get org.gnome.desktop.interface icon-theme` 在本机是 **`Fluent-dark`**（不是 Fluent-light！），
把图标放到 `~/.local/share/icons/Fluent-dark/scalable/apps/<name>.svg` 后，
`Gtk.IconTheme.set_custom_theme('Fluent-dark')` 在 16/32/48/64/256 全部解析到用户层那份；
当年「往主题目录铺图无效」是因为铺在了 `Fluent-light`，而 Shell 用的是 `Fluent-dark`。
注意两点：① 固定尺寸目录（`256x256/apps`）**打不过**系统主题里的 `scalable/apps/*.svg`，
必须放 `scalable/apps/`；② 同理把图标复制进 `Fluent-light` 用户层，换主题时也不会回退到系统原图。

```bash
# App 会自己重写 Icon=（ZCode / Qoder 这类 Electron AppImage）时，主题层是唯一稳的兜底
gsettings get org.gnome.desktop.interface icon-theme            # Fluent-dark
mkdir -p ~/.local/share/icons/Fluent-dark/scalable/apps
cp <app>.svg ~/.local/share/icons/Fluent-dark/scalable/apps/<name>.svg
gtk-update-icon-cache -f -t ~/.local/share/icons/Fluent-dark
```

`scripts/set-app-icon.sh <源PNG> <desktop-id> [--pad auto|0~1]` 已封装：
写 `~/.local/share/icons/<app>/<app>-{256,512}.png` → 备份并重写用户层入口（只动 `Icon=`）
→ `update-desktop-database` → Gio 验证 `FileIcon` + 路径 + 同 ID 条目数。

**`--pad` 默认 `auto`，一般不用给**：脚本会量源图 alpha 包围盒——
满版（>0.95）自动缩到 **0.906**，已经留过白（如 `build_icon.py` 成品）就原样投放，
所以「包原图」和「自建成品」都能一步到位，也不会二次缩小。
手动给数字时按字面执行：`1.0` 不缩（满版，Dock 里会大一圈），`0.92` 缩到 92%。

## 3. 任务栏/Dock 显示"齿轮"（最常见故障）

齿轮 = `application-x-executable`，意思是 Shell 把这个窗口当成**没有归属的窗口**，
压根没用入口里的图标。所以此时换多少图标文件都没用，问题在**窗口身份匹配**。

GNOME Shell 的匹配顺序（`libshell` 里的 `shell_app_system_lookup_wmclass`）：

1. 取窗口的 `WM_CLASS`（X11）或 `app_id`（Wayland）；
2. 先拼 `<小写后的值>.desktop` 当成入口 ID 去找；
3. 找不到 → 遍历所有入口，比对各入口的 `StartupWMClass`（符号
   `shell_app_system_lookup_startup_wmclass` + `g_desktop_app_info_get_startup_wm_class`）。

结论：**`StartupWMClass` 必须逐字等于真实 `app_id` / `WM_CLASS`**。

### 怎么拿到真实值

- **X11 / XWayland（Wine 程序、Qt4 程序、加 `--ozone-platform=x11` 的 Electron）**
  ```bash
  xprop -root _NET_CLIENT_LIST | grep -o '0x[0-9a-f]*' | while read w; do
    xprop -id "$w" -notype WM_CLASS _NET_WM_NAME; done
  ```
- **Wayland 原生（Electron/Chromium 默认）**：Wayland 下客户端自报 `app_id`，
  `--class=` 在 Electron 38 上**会被忽略**。用协议调试直接看：
  ```bash
  env -u ELECTRON_RUN_AS_NODE -u NODE_OPTIONS WAYLAND_DEBUG=1 \
    <可执行文件> <app.asar> --no-sandbox 2>&1 | grep set_app_id
  ```
  会看到 `-> xdg_toplevel#NN.set_app_id("@mmx-agent/electron")` 这样的行，括号里就是要填的值。
  注意：本机 shell 里带着 `ELECTRON_RUN_AS_NODE=1`，不 `env -u` 的话 Electron 会当 node 跑，
  直接报 `Cannot find module 'electron'`。

### 已知实例

| 应用 | 真实 app_id / WM_CLASS | StartupWMClass 应填 |
|---|---|---|
| MiniMax Code | `@mmx-agent/electron` | `@mmx-agent/electron`（原为 `MiniMax`，不匹配） |
| Qoder | X11 下 `qoder` | `qoder` |
| TeleAgent | 未验证（自带单实例锁，探测被拒） | 暂用安装包自带 `teleagent` |

### 应用自管理图标（Qoder CN 这类）——改入口是白费力气

Qoder CN 启动时会做三件事，让"改 desktop Icon"全部失效：

1. 读 `<安装目录>/resources/application-icons/qoder-{dark,light}.png`；
2. 按文件内容 **sha256 命名**复制到 `~/.config/com.qodercn.app.stable/application-icons/<sha256>.png`；
3. **重写** `~/.local/share/applications/qoder-cn.desktop` 的 `Icon=` 指向那个 hash 文件，
   并写一份 `application-icons/linuxShellProjection`（这是**输出**，不是输入，改它没用）。

所以正解是**替换安装目录里的源图**，然后完全退出重启应用：

```bash
sudo cp ~/icon-work/<app>-plate.png /opt/Qoder-CN/resources/application-icons/qoder-dark.png
sudo cp ~/icon-work/<app>-plate.png /opt/Qoder-CN/resources/application-icons/qoder-light.png
# 必须重启；重启后 desktop 的 Icon 会自己变成新图的新 sha256
env -u ELECTRON_RUN_AS_NODE -u NODE_OPTIONS setsid /opt/Qoder-CN/qoder-cn >/tmp/q.log 2>&1 &
grep '^Icon=' ~/.local/share/applications/qoder-cn.desktop   # 值应等于新图的 sha256
sha256sum /opt/Qoder-CN/resources/application-icons/qoder-dark.png   # 与上面文件名一致即通
```

附带好处：hash 文件名随内容变化，天然绕过"同路径改内容 Shell 不刷新"的坑。
`chmod 444` 拦不住（应用是 unlink + create 覆盖）；sudo 在本机可用（`NoNewPrivs=0`）。

**更省事的兜底：让入口一直写主题名，把图放进用户层主题目录**（ZCode 就是这么处理的）。
ZCode 是 AppImage，每次启动把 `zcode.desktop` 重写成 `Icon=zcode`（mtime 会变，绝对路径被抹掉），
所以除了改入口，还要在 `~/.local/share/icons/Fluent-dark/scalable/apps/zcode.svg` 放一份——
`Icon=zcode` 走主题查找时就落到这份，App 下次重写入口也不受影响（顺带 hicolor 逐尺寸铺一份，纯锦上添花）。
SVG 不需要真矢量：本机补全计划主题里的 `zcode.svg` 本身就是 base64 包一张 256 PNG；
用 `to-svg.py` 那种「底板超椭圆 + 轮廓跟踪路径」生成的真矢量更清晰，成本也不高。

另外注意源图本身：`qoder-light/dark.png` 右上角压着一块 **CN 翻角**，
按亮度阈值抠字形时那块阴影会把 Q 的右上削出一个台阶；`qoder-*-windows.png` 是满版无留白版本，
翻角更小、字形更完整，抠之前先把 `glyph[:150, 700:] = 0` 清掉残留即可。

### 不要做的事

- ❌ 为了让 app_id 命中，额外建一个 `<app_id>.desktop` 的"影子入口"：
  会让入口 ID 分裂，固定图标和运行窗口变成两个 Dock 项。优先改 `StartupWMClass`。
- ❌ 期望运行中的窗口自动换图标：匹配和图标都在窗口创建时确定，**必须完全退出再启动**。

## 4. 排查工具与限制（本机 AnduinOS / GNOME Shell 50.1 / Wayland）

- `scripts/check-icon.py <id>.desktop` —— **验收神器**，一次打出六项指标 + PASS/WARN/FAIL：
  底板占画布、轮廓 IoU vs n=2.73、主体/底板、主体居中、边缘 rgb 偏差、64px 复测底板。
  `--quiet` 只打非 PASS，退出码 1 表示有 FAIL，可以直接放进循环批量查。
- `scripts/diagnose-icon.sh <id>.desktop` —— 查任务栏齿轮（窗口身份匹配）。
- `org.gnome.Shell.Introspect.GetWindows` / `GetRunningApplications` → **AccessDenied**，拿不到窗口表。
- 临时写个 GNOME 扩展探测窗口 → 新扩展目录**不会被热扫描**，`gnome-extensions enable`
  直接报"不存在"，必须注销重登。做一次性诊断不值得。
- `Shell` 的 typelib 在 `/usr/lib/gnome-shell`，独立 gjs 里 `Shell.AppSystem.get_default()`
  会因缺 `Shell.Global` 单例崩掉，**不能**离线复现匹配逻辑。
- `xprop` 只能看到 X11/XWayland 窗口；`/proc` 被 masked（`ps` 只显示 4 个进程），拿不到宿主 PID。
- 沙箱里 `rm` 被转发到回收站；`cp -p` 会因时间戳报"不允许的操作"，备份用普通 `cp` 并 `|| true` 兜住。
- 图标主题缓存没刷新时：`gsettings set org.gnome.desktop.interface icon-theme 'Adwaita'`，
  再切回原主题（本机 `Fluent-light`）；Wayland 没有 Alt+F2 `r`，最彻底是注销重登。
- 新装/改过的 GNOME 扩展一律要重登才加载，扩展代码改动 `disable/enable` 也不重载 ES 模块。

## 5. 一次完整流程（照抄即可）

```bash
SK=~/.workbuddy/skills/app-icon-plate

# 1) 确认入口与现有图标
cat /usr/share/applications/<id>.desktop   # 或 ~/.local/share/applications/

# 2) 找源图：/opt/<app>/resources/icon.png、~/.local/share/icons/hicolor/*/apps/<name>.png
#    或 <app>/icon.png；实在没有就从可执行文件里抽（Wine 程序看安装目录）

# 3) 出图
python3 $SK/scripts/build_icon.py <源图> --mode auto --glyph 0.54 \
        --out ~/icon-work/<app>-plate.png --preview ~/icon-work/<app>-preview.png

# 4) 装
$SK/scripts/set-app-icon.sh ~/icon-work/<app>-plate.png <id>.desktop

# 5) 诊断任务栏
$SK/scripts/diagnose-icon.sh <id>.desktop
```
