# Kuplo 图标

用 Icon Composer 打开 [kuplo.icon](../kuplo.icon) 即可查看当前猫头标志。蓝色底板上的
`Assets/kuplo-cat.png` 居中显示，缩放为 82%。Icon Composer 使用纯蓝预览，ICNS 构建使用蓝色渐变和 macOS 图标留白。在仓库根目录运行
`python3 logo/render_app_assets.py` 可从同一份猫头原画同步生成该图层和应用图标。
开发版与正式版打包时都读取 `Agentcore/console/static/art/kuplo-icon.png`。

## 旧版人形素材

本目录下的 SVG 和 PNG 保留供旧版设计参考。以下说明仅适用于这些历史素材。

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
