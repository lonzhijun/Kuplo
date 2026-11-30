# Icon Composer 专用素材

Xcode 26 的 Icon Composer 对导入的 SVG 比浏览器苛刻，这份目录里的文件是专门为它做的：
方形 1024 画板、没有 `<g transform>`、不用 `fill-rule="evenodd"`、没有带孔洞的路径。

## 定稿的 Icon Composer 工程

`logo/kuplo.icon/` 是最终确定的那份工程，可直接用 Icon Composer 打开：

- 背景：`fill: solid "extended-gray:1.0,1.0"`，即白色底板，圆角交给系统裁
- 人物层：`Assets/mascot-layer-mono-halo.svg`（单色线稿 + 白描边）
- 位置：`translation-in-points: [-36, -0.49]`，缩放 1（人物层左移 36/1024，右侧留白更多）
- 阴影：`neutral`，不透明度 0.5；`translucency` 开关 0.3（macOS 26 玻璃质感）
- 只导出 macOS Squares / shared

`mascot-layer-halo.svg`、`mascot-layer-mono-halo.svg` 就是工程里用到的那两份（白描边 24/1024）。
应用侧（favicon、AppIcon）用的也是这个组合，见 [../README.md](../README.md) 的「应用里的品牌素材」。

## 怎么用

1. Icon Composer 里新建图标，尺寸 1024。
2. 背景层：拖 `background.svg`（或 `background.png`）。
3. 人物层：拖 **`mascot-layer.svg`**（彩色）或 **`mascot-layer-mono.svg`**（白色耳罩的单色版）。
   深色底就用 **`mascot-layer-mono-halo.svg`** / `mascot-layer-halo.svg`，它自带一圈白色描边。
4. 如果某个版本又出现奇怪的轮廓，直接用同名 `.png` 兜底 —— PNG 是 1024×1024 透明底，
   Icon Composer 对位图不会有任何解析问题。

## 文件说明

| 文件 | 说明 |
| --- | --- |
| `mascot-layer.svg` | **推荐**。方形 1024、6 条路径、每条路径都没有孔洞（面部单独一层白，五官是独立的实心块） |
| `mascot-layer-mono.svg` | 同上，单色版：头发/描边深色，耳罩、头带、面部留白 |
| `mascot-layer-outlines.svg` | 带孔洞的原始分层版本（`logo/mascot-logo.svg` 的方形版），仅作对照 |
| `mascot-layer-halo.svg` / `mascot-layer-mono-halo.svg` | 同上两版，但外面多一圈白色描边，深色图标底上不会糊成一片 |
| `background.svg` / `.png` | 满版奶油色 `#fdf3ec` 背景，圆角交给 Icon Composer 自己裁 |
| `background-dark.svg` | 满版深灰 `#1c1c1e` 背景，配 `*-halo` 层用 |
| `*.png` | 各 SVG 的 1024×1024 透明底渲染，导入出问题时优先用它 |

## 和主 Logo 的区别

- **画板**：这里是 `0 0 1024 1024` 正方形；`logo/mascot-logo.svg` 是 `132 90 759 844` 的紧贴裁切，
  非方形画板容易被图标工具当成"没铺满"而算错边界。
- **变换**：居中缩放已经乘进坐标里，没有任何 `transform` 属性。
- **白色描边**：`*-halo.svg` 的外圈是偏移后的填充路径（`#art-halo`），不是 stroke，
  不依赖导入器支持描边；粗细 24/1024。
- **填充规则**：全部用默认的非零环绕；`mascot-layer*.svg` 更进一步，连孔洞都没有，
  所有子路径都是独立闭合形状，先铺轮廓再叠白色面，所以不存在"嵌套子路径被拍平"的问题。

改色仍然只改 `fill`：`art-silhouette` / `art-hair` 是深色部分，`art-skin` / `art-band` / `art-blue`
是浅色部分，`art-ink` 是眼睛、眉毛、鼻子、嘴。

## 重新生成

```bash
/tmp/vecenv/bin/python logo/build_logo.py
```

生成脚本不会渲染 PNG，PNG 用 Chrome headless 截图得到（见 `logo/README.md`）。
