# 在 Gnome 桌面匹配图标

把 Linux 桌面应用的图标统一成「补全计划」图标包的样子 —— **超椭圆（squircle）底板 + 统一留白 + 统一主体比例**，并装到用户层 `.desktop` 入口，顺带解决「任务栏 / Dock 里显示齿轮」的老问题。

本仓库是一个 WorkBuddy / Claude 风格的 **Skill**（技能包），也可以完全当普通 Python 脚本用。

```
app-icon-plate/
├── SKILL.md                      # 技能入口：什么时候用、六步流程、禁忌
├── references/
│   └── spec-and-pitfalls.md      # 规格细节 + 踩过的坑（app_id、缓存、权限）
├── scripts/
│   ├── find-pack-icon.py         # ① 先在图标包 APK 里找现成图标（默认第一步）
│   ├── build_icon.py             # ② 包里没有才自建：clip / glyph / zoom 三种模式
│   ├── set-app-icon.sh           # 装进用户层入口（Icon= 绝对路径）+ Gio 校验 + 备份
│   ├── check-icon.py             # ③ 验收：六项指标 PASS/WARN/FAIL（退出码 1 = 有 FAIL）
│   └── diagnose-icon.sh          # 排查「图标不生效 / 显示齿轮」
└── assets/
    ├── squircle-alpha.png        # 底板轮廓的 alpha 通道（226×226）
    └── squircle-alpha.txt        # 同一份数据的文本版（zlib + base64），仓库可纯文本携带
```

## 优先匹配，实在没有再自己画

图标包里**本来就有**的同款图标，永远优先用它 —— 那是这个风格的正品，自己复刻得再准也差点意思。

```bash
# 关键词可用：中文名 / 包名 / drawable 名
./scripts/find-pack-icon.py "$HOME/下载/补全计划One_5.0.5(26年8月更新).apk" 夸克网盘 --extract ~/icon-work/pack
```

输出形如：

```
夸克网盘         kuakewangpan_com_quark_clouddrive
    组件: com.quark.clouddrive/com.ucpro.MainActivity
    资源: drawable res/bAb.png
    导出: /home/uer/icon-work/pack/kuakewangpan_com_quark_clouddrive.png
```

命中且**确实是这个应用**就直接装（包内图是 226×226 满版超椭圆，默认 `--pad auto` 会缩到 0.906）：

```bash
./scripts/set-app-icon.sh ~/icon-work/pack/kuakewangpan_com_quark_clouddrive.png <desktop-id>
```

`res/` 里的文件名被混淆成 `bAb.png` 这种，所以 `find`/`grep` 搜不到，必须走脚本（它解析 `resources.arsc` 把 drawable 名还原成路径）。搜到「夸克浏览器」不等于「夸克网盘」，宁可自建。

## 为什么需要它（自建路径）

Linux 桌面上，一个应用的图标往往有三种互不相干的来源：系统图标主题、应用自带 PNG、`.desktop` 里的 `Icon=`。想让一屏图标长得一样，靠 theme 是拼不齐的 —— 各家底板形状、留白、主体大小全不同。

这里只做一件事：**把每张源图重新描一遍，套进同一块底板**。

| 源图长什么样 | 用什么模式 | 怎么做 |
|---|---|---|
| 自带满版方形底板（art 撑满画布） | `clip` | 按 alpha 裁边 → 缩放到画布 100% → squircle 掩膜裁形状 |
| 透明底图形，没有底板 | `glyph` | 画一块底板（默认纯白）→ 图形缩到「最长边 = 底板 54%」居中 |
| 自带底板，但里面图形明显偏小 | `zoom` | 画同色底板 → 整张源图放大到「图形 = 底板 54%」叠上去，靠底色相同消接缝 |

不确定就看一眼源图：**art 有没有铺满画布**、**有没有自己的底板**、**底板里的图形占多少**，三问定模式。

## 用法

```bash
# 1) 出图（不给 --out 就写到当前目录 plate.png）
python3 scripts/build_icon.py icon.png                     # 自动判模式
python3 scripts/build_icon.py gv256.png --mode glyph --glyph 0.54 --preview prev.png
python3 scripts/build_icon.py app.png --mode zoom --inner-ratio 0.641
python3 scripts/build_icon.py app.png --mode clip --plate-color '#ffffff'

# 2) 改装（会先备份原入口为 .bak.HHMMSS）
./scripts/set-app-icon.sh plate.png <desktop-id>

# 3) 验收（六项：底板 0.906 / IoU n=2.73 / 主体 0.54 / 居中 / 边缘 rgb / 64px 复测）
./scripts/check-icon.py <desktop-id>
./scripts/check-icon.py <desktop-id> --quiet; echo rc=$?    # rc=1 表示有 FAIL

# 4) 没生效？先诊断
./scripts/diagnose-icon.sh <desktop-id>
```

`--pad`：默认 `auto`，量源图底板占比——满版就缩到 **0.906**（对齐本机 Fluent-light 主题里 QQ / Chrome / Zotero 的尺寸），已留白就原样投放，不会二次缩小。手动 `--pad 1.0` 是图标包满版尺寸，Dock 里会大一圈。

常用参数：`--canvas 1024` `--plate 0.906` `--glyph 0.54` `--plate-color '#RRGGBB'` `--inner-ratio 0.641` `--preview 输出.png`

## 一套锁死的数值

| 参数 | 值 | 说明 |
|---|---|---|
| 底板占画布 | **0.906** | 四周留 12/256 透明边；对齐 Fluent-light 主题（QQ / Chrome / Zotero 实测都是 0.906）。满版 1.000 在 Dock 里会明显大一圈 |
| 底板轮廓 | **超椭圆 n=2.73** | 解析式 4× 超采样；`n=3.0` 偏方，`rounded_rectangle` 更方 |
| 主体占底板 | **0.54** | 画布上约 0.489，主体偏小、留白多 |
| `--pad` | **`auto`** | 满版源自动缩到 0.906，已留白源原样投放（不二次缩小） |
| 底板 rgb | **恒等于底板色** | 不透明底板必须 `Image.merge([R,G,B,mask])`；`paste(color, mask)` 会留一圈灰边 |

这些值不是随手定的，都是量出来的：0.906 来自主题里 68 个 SVG 抽样 + Dock 里 QQ/Chrome/Zotero；
2.73 来自图标包 `res/` 400 张平均轮廓逐角度拟合（IoU 0.995）；0.54 是用户偏好。
`check-icon.py` 就是把这张表变成可执行断言。

## 安装机制（为什么不是改系统目录）

1. 从 `/usr/share/applications/<id>.desktop` 复制一份到 `~/.local/share/applications/`（同名覆盖，用户层优先）；
2. **只改 `Icon=` 一行**，写成 PNG 绝对路径 —— 绕开图标主题查找，Shell 拿到的是 `FileIcon` 而不是主题名；
3. 出图存到 `~/.local/share/icons/<id>/<id>-{256,512}.png`；
4. `update-desktop-database`，再用 Gio 校验 `FileIcon` 类型 + 路径 + 同 ID 只有一条。

改主题目录（`hicolor`、`~/.local/share/icons/<theme>/scalable/apps/`）在这条链路上是**无效**的：GTK 查得到，Shell 不采用。详见 `references/spec-and-pitfalls.md`。

## 任务栏显示齿轮？

齿轮是 GNOME 的兜底图标 `application-x-executable`，意思是「这个窗口没匹配到任何 `.desktop`」。跟图标文件本身无关，改图没用。

- **Wayland 原生应用（Electron / Chromium）**：窗口自报的是 app_id，用协议调试抓：
  ```bash
  WAYLAND_DEBUG=1 <可执行文件> <参数> > /tmp/o 2>/tmp/e
  grep set_app_id /tmp/e        # -> xdg_toplevel#48.set_app_id("@mmx-agent/electron")
  ```
  把入口的 `StartupWMClass=` **逐字**改成这个 app_id，再完全退出应用重开（匹配只在窗口创建时算一次）。
- **X11 / Wine 程序**：`xprop -root _NET_CLIENT_LIST` 拿窗口，`xprop -id <win> WM_CLASS` 看类名，对应 `StartupWMClass`。

`diagnose-icon.sh` 会把这两条链路都跑一遍并给出结论。

## 环境要求

- Python 3 + Pillow（`python3-pil`），可选 numpy（仅文本掩膜回退时需要）
- GNOME（脚本按 GNOME 目录约定写，X11 部分对其他 DE 也适用）
- 不需要 root：全部走用户层

## 已知限制

- 装完后该应用图标不再跟随图标主题（通常正是想要的效果）
- 应用升级 / `flatpak update` 后若官方 `.desktop` 的 `Exec`、`MimeType` 变了，需要按新模板重建用户层入口（重建时仍只保留 `Icon=` 改动）
- `Icon=` 里是绝对路径，仓库不携带任何具体路径，迁移到别的机器要重跑安装步骤

## 许可

脚本与文档可自由取用（MIT）。`assets/squircle-alpha.*` 只是几何轮廓数据（一块圆角方形），不含任何第三方美术素材；**请勿把他人应用图标再分发**——本工具只在本机重排比例，不改变图形本身。
