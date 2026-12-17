# 库宝

单独出镜的库宝使用手绘猫咪。原画帧存放在 `logo/frames/`，每条 WebP 横排三帧，静态标志单独使用透明猫头原画 `mark.webp`。
运行 `node logo/kupo.mjs` 将帧带、裁切范围和切帧时序打包为独立 SVG，沿用原来的场景文件名。
系统启用减少动态效果时只显示静帧。私信长桌的猫狗共用图集位于
`Agentcore/console/static/art/kupo/pets/`，由私信页面直接按行切帧。单工位由猫咪值班。

运行 `python3 logo/render_app_assets.py` 可同时更新 SVG、侧栏标志、网页图标和
macOS 图标源文件和 Icon Composer 的猫头图层。需要 Node、Chrome 和 Pillow。使用 `--preview DIR` 单独预览。
开发版与正式版均从同一份 PNG 构建应用图标。原始圆球设计保留在
`Agentcore/console/static/art/kuplo-logo-v3.png`。

# 旧版客服形象 Logo（路径版 SVG）

由 `source.webp`（AI 生图）转成的纯路径矢量图：没有 `<image>`、没有位图、没有滤镜，
每个色块都是一条闭合 `path`，可直接改色、改点、无限放大。

## 文件

| 文件 | 用途 |
| --- | --- |
| `mascot-logo.svg` | 主 Logo，透明底，viewBox `132 90 759 844` |
| `mascot-logo-mono.svg` | 单色版：`#1f201d` + 白，耳罩/头带/面部留白，用于单色印刷、烫金、盖章 |
| `mascot-logo-halo.svg` | 主版 + 白色外描边（keyline），深色底上也能看清 |
| `mascot-logo-mono-halo.svg` | 单色版 + 白色外描边，深色底/深色 UI 用 |
| `mascot-icon.svg` | 1024×1024 app 图标版，圆角奶油色底 |
| `preview-sheet.png` | 一览图：主版、单色版、图标版、256/128/64/32px 缩小 |
| `preview-white.png` / `preview-transparent.png` | 白底 / 透明底预览 |
| `preview-icon.png` / `preview-mono.png` | 图标与单色版预览 |
| `preview-app-icon.png` | 旧版应用的四份素材和尺寸一览 |
| `build_logo.py`, `fitcurve.py` | 从 `source.webp` 重新生成的脚本（可复现） |
| `source.webp` | 原始 AI 生图，仅作溯源 |
| `icon-composer/` | Icon Composer（Xcode 26）专用方形素材，见其中的 README |

## 配色

| 名称 | 色值 | 用途 |
| --- | --- | --- |
| ink | `#1f201d` | 全部描边、五官 |
| hair | `#3c393c` | 头发 |
| skin | `#fce7dc` | 面部 |
| band | `#9e9ea2` | 头带、麦克风臂、麦头 |
| blue | `#0a63fd` | 耳罩 |

单色版只有两色：`ink` / `hair` / `silhouette` 用 `#1f201d`，
`skin` / `band` / `blue` 用 `#ffffff`（耳罩、头带、面部一起留白）。

`*-halo.svg` 里的 `#halo` 是白色外圈：它是把外轮廓向外偏移 20 单位后重新拟合的**填充路径**，
不是 `stroke`，所以不依赖任何描边的渲染/解析支持。要改粗细，调整 `build_logo.py` 里的
`ring = 20`（图标版是 `ring_icon = 24 / art_scale(1024)`）后重新生成。

## 给 Icon Composer 用

`logo/mascot-logo*.svg` 是紧贴内容的非方形画板（`759×844`），浏览器没问题，但图标工具容易算错边界。
`logo/icon-composer/` 里是同一张图的方形 1024 版本：变换已烘进坐标、不用 evenodd、
`mascot-layer.svg` 连孔洞都没有。导入步骤见 [icon-composer/README.md](icon-composer/README.md)。

## 结构

SVG 里 6 条 path 按叠放顺序排列，`id` 即用途：

```xml
<path id="silhouette">  深色底衬，防止相邻色块之间露出背景细缝
<path id="skin">        面部
<path id="hair">        头发（含头带左侧月牙）
<path id="band">        头带 + 麦克风
<path id="blue">        耳罩
<path id="ink">         描边与五官（evenodd，眼睛/眉毛/鼻/嘴是内嵌子路径）
```

改色只需改对应 `fill`；`silhouette` 建议始终与 `ink` 同色，否则会出现细白缝。

## 重新生成

```bash
python3 -m venv /tmp/vecenv
/tmp/vecenv/bin/pip install numpy scipy opencv-python-headless lxml pillow
/tmp/vecenv/bin/python logo/build_logo.py
```

`build_logo.py` 里 `build_paths(error=0.4, smooth=2.2, step=1.4)` 控制拟合精度：
调大 `error` / `smooth` 路径更少更圆润，调小更贴合原图但节点更多。
`fitcurve.py` 是曲线拟合器，其中 `_adaptive_smooth()` 会在高曲率处（发梢、缺口）
保留原坐标，避免尖角被磨圆。
