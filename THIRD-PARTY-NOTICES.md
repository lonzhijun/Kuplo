# 第三方组件声明

Kuplo 自身以 MIT 许可发布，见 [LICENSE](LICENSE)。本文件列出 `Kuplo.app` 中随附的第三方组件、它们各自的许可，以及这些文本在应用包里的位置。

分发应用时请连同 `LICENSE` 和本文件一起保留。

## DeepSeek Harness

- 组件：`@deepseek-ai/dsh` 与 `@deepseek-ai/*`，版本 0.2.2-rc.1
- 许可：MIT，Copyright (c) 2026 DeepSeek
- 位置：`Kuplo.app/Contents/Resources/Agentcore/runtime`
- 说明：`Agentcore/profiles/sdk/package.json` 声明依赖，打包时整个运行时原样进入应用包。每个包自带的 LICENSE 文件随之保留，完整文本见上述目录。

## Node.js

- 许可：MIT，Copyright Node.js contributors
- 位置：`Kuplo.app/Contents/Resources/bin/node`

## Python

- 组件：python-build-standalone 3.12.13（CPython 及标准库依赖）
- 许可：PSF License（CPython）；发行版内含的第三方原生库各自按其原许可分发
- 位置：`Kuplo.app/Contents/Resources/python`

## Playwright

- 组件：`@playwright/cli` 0.1.25、`playwright`、`playwright-core`
- 许可：Apache-2.0
- 位置：`Kuplo.app/Contents/Resources/Agentcore/browser/node_modules`

## 字体

| 字体 | 许可 | 文本 |
| --- | --- | --- |
| MiSans（小米） | MiSans 字体知识产权许可协议 | `Agentcore/console/static/fonts/LICENSE-MiSans.txt` |
| Noto Serif SC | SIL OFL 1.1 | `Agentcore/console/static/fonts/LICENSE-NotoSerifSC.txt` |
| Instrument Serif / Instrument Sans / IBM Plex Mono | SIL OFL 1.1 | `Agentcore/console/static/fonts/LICENSE-OFL-1.1.txt` |

字体的使用说明与来源见同目录 `NOTICE.txt`。MiSans 的许可允许把字体嵌入应用，但不允许再分发字体软件本身，因此 `Agentcore/console/static/fonts/MiSans-*.woff2` 不入库：构建桌面版前从 https://hyperos.mi.com/font/en/ 下载后放进该目录，缺失时界面回退到系统字体。

## LangBot

- 来源：[LangBot SessionManager](https://github.com/langbot-app/LangBot/blob/6684a91279d3a0ed00ac765539624e9ac3a5199e/src/langbot/pkg/provider/session/sessionmgr.py#L451-L493)，LangBot contributors，Apache License 2.0。
- Kuplo 将历史裁剪改为处理私信字典、保留完整未回复消息并使用独立档案。见 Agentcore/console/duty_bot.py。
- 完整许可随包保存在 Agentcore/templates/LangBot-LICENSE。

## Three.js

首页和回复工位使用 Three.js 0.180.0。MIT 许可全文随应用保存在 `Agentcore/console/static/art/kupo/THREE-LICENSE.txt`。
