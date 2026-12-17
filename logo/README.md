# 库宝

静态品牌标志以 [kuplo.svg](kuplo.svg) 为准。用 `python3 logo/render_app_assets.py` 同步透明标志、网页图标、Icon Composer 图层和蓝底应用图标。桌面构建通过 `Agentcore/scripts/app_icon.py` 生成十种尺寸的 ICNS。

Three.js 模型与 14 组动作位于 `logo/model/kupo.js`。三渲二材质和轮廓见 `cel.js`，SVG 备用道具见 `props.mjs`。
首页可见时按需加载本地 WebGL2 模块，指针在角色上移动时转头。

回复工位在 `office.js` 中共用一个 WebGL2 画布。
`room.js` 按 1 至 6 个实际工位安排座次，`furniture.js` 提供 3D 道具和家具。
只读取现有展示层的动作名。离开可视区时暂停，减少动态效果时仅在布局或状态变化时重绘。
只改办公室时运行 `npm --prefix logo/model run office`，再运行 `python3 whitebox/checks/verify_duty_view.py`。

其他场景和不支持 WebGL2 的设备使用同一模型生成的 SVG 动画。
减少动态效果时停用实时渲染并显示静帧。历史手绘素材保留供追溯。

从仓库根目录执行以下命令。构建需要 Node、Chrome 和 Pillow。

```sh
npm --prefix logo/model ci
npm --prefix logo/model run build
python3 logo/render_app_assets.py
python3 whitebox/checks/verify_kupo.py
```

前两步构建本地模块和透明帧带。更新 Three.js 时同步复制其 LICENSE 到
`Agentcore/console/static/art/kupo/THREE-LICENSE.txt`。
使用已有帧带时可直接运行第三步生成 35 个 SVG、侧栏标志、网页和应用图标及 Icon Composer 图层。加 `--preview DIR` 单独预览。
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
