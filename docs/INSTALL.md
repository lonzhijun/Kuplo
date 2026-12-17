# 安装与迁移

Kuplo 是 macOS 桌面应用。应用包内包含 Python、Node、DeepSeek Harness 和 Playwright CLI，用户无需单独安装这些依赖。工作浏览器使用本机 Google Chrome；模型服务需要用户自己的 DeepSeek API Key。

## 新安装

将 `Kuplo.app` 放入 `/Applications`，双击打开。首次启动自动创建 `~/.Kuplo/`，打开现有产品界面。应用菜单提供「打开数据文件夹」，无需在 Finder 中手动显示隐藏文件。

关闭窗口不会退出应用，值班继续运行。菜单栏图标可以重新打开窗口；「退出 Kuplo」停止调度与助手会话，退出本地服务。

当前产物为 Apple Silicon 构建，最低部署目标 macOS 13，实际验收版本以发布说明为准。开发构建使用 ad-hoc 签名；正式对外分发需要 Developer ID 签名和公证。

## 从源码版迁移

在旧版完成正在运行的任务并关闭值班，然后执行：

```sh
python3 Agentcore/scripts/install-desktop.py --migrate-from "$PWD/Agentcore"
```

安装器仅停止指定源码目录对应的空闲旧服务；若还有运行或等待中的任务，会保留服务并停止安装。它关闭旧版管理的工作浏览器后复制资料，保留浏览器配置。用户自己附加的浏览器不会被关闭。

迁移包含旧 `console/.state`、`console/creatorops`、Harness 的 `home` 和本地 `.env`。SQLite 使用备份接口读取已提交数据，包括浏览器的无扩展名数据库及 WAL 内容。迁移只复制缺失文件，不覆盖目标中已有的业务资料；失败后可重新执行。原目录保留，可作为回退依据。

旧 `com.creatorops.local-web` 登录服务会停用，配置备份至 `~/.Kuplo/backups/`，避免两个执行环境同时值班。后续以 Kuplo.app 为入口。

拖放安装适用于新用户；从源码版升级应运行上面的显式迁移命令，应用不会扫描用户硬盘猜测旧项目位置。

## 数据与程序

| 位置 | 内容 |
|---|---|
| `/Applications/Kuplo.app` | 窗口、服务代码、引擎、浏览器驱动、Python、Node |
| `~/.Kuplo/state/` | 任务、会话档案、值班状态、模型配置、API 密钥 |
| `~/.Kuplo/content/` | 剧本、身份、说话风格、知识库、自建工具 |
| `~/.Kuplo/browser/` | 浏览器配置、登录会话与观察记录 |
| `~/.Kuplo/creators/` | 创作者索引 |
| `~/.Kuplo/harness/` | Harness 原生会话与 SDK profile |
| `~/.Kuplo/product/`、`skills/` | 应用维护的产品规则和工具入口 |
| `~/.Kuplo/logs/desktop.log` | 桌面服务日志 |

目录仅当前用户可访问，新建资料默认私有。密钥当前保存在本机受限权限文件中，不进入安装包。模型调用仍会把必要上下文发送给 DeepSeek。

更新安装器将旧应用备份在安装位置旁的隐藏 `.Kuplo-previous-*.app` 中，并保留用户资料。替换包先完成复制和校验，再停用空闲旧服务；迁移失败时恢复旧应用并尝试重新启动旧服务。删除 Kuplo.app 不会删除用户数据；彻底清理需要用户自行备份并删除 `~/.Kuplo/`。系统管理的窗口偏好与 WebKit 缓存可能位于 macOS 标准应用目录。

## 构建

需要 macOS、Xcode 命令行工具、Node.js 24.9+，以及可搬移的 python-build-standalone Python 3.11+。

日常开发不需要写正式版本：`Agentcore/scripts/dev-app.py` 只组装一次固定的 `Agentcore/.dev/Kuplo Dev.app`（或 `/Applications/Kuplo Dev.app`），它直接加载源码并监听改动，数据在 `~/.KuploDev/`。改 Python 会自动重启服务，改页面前端会自动刷新；只有改 `desktop/Kuplo.swift` 或启动器本身时才需要重新运行一次脚本。详见 [DEVELOPMENT.md](DEVELOPMENT.md)。

发布新版本时才做完整生产构建，且只在明确要求发布时执行：

```sh
npm install --prefix Agentcore/runtime @deepseek-ai/dsh@0.2.2-rc.1
npm ci --prefix Agentcore/browser
pip install dmgbuild  # 可选：需要带背景和图标布局的 DMG
python3 Agentcore/scripts/release.py --version "$(cat VERSION)"   --python /Applications/Kuplo.app/Contents/Resources/python/bin/python3
```

`release.py` 调用底层的 `build-desktop.py`，把产物放进 `Agentcore/dist/releases/<version>/`，执行桌面冒烟测试并记录 `release.json`（含每个产物的 SHA-256），不会覆盖已存在的版本。构建只选择程序模块与资源，不复制源码目录中的用户资料或凭证。历史产物可用 `python3 Agentcore/scripts/dist-report.py` 只读盘点。

DMG 的窗口背景由 `Agentcore/scripts/dmg/make-background.py` 生成（`background.png` 与 2 倍图），布局写在 `Agentcore/scripts/dmg/settings.py`，通过 dmgbuild 应用。没装 dmgbuild 时 `--dmg` 退回无背景的朴素磁盘映像。

界面字体 MiSans 的许可允许嵌入应用，但不允许再分发字体文件本身，所以 `Agentcore/console/static/fonts/MiSans-*.woff2` 不入库。构建前从 https://hyperos.mi.com/font/en/ 下载，把这三个 woff2 放进该目录；缺失时构建照常完成，只是界面回退到系统字体。

发布包按 `profiles/sdk/package.json` 的 bundle 和已审计的 DSH 启动器依赖选择运行模块，不再整目录携带 DSH 的其他界面、语音及实验 profile。普通模块的依赖、已安装的可选依赖、peer、嵌套版本、类型声明、许可证和资源均保留，只排除 source map 等发布时不执行的调试文件。开发目录中的 `node_modules` 不会被删除。每个应用包内的 `Contents/Resources/runtime-package-audit.json` 记录各依赖的保留或排除依据。

启动器审计绑定 DSH 版本和全部启动器 JavaScript 的摘要；升级 DSH 后，构建会要求重新审计，不会沿用旧的排除清单。npm 的启动入口保留包内相对链接，避免搬移应用后丢失相邻模块。

## 开发与隔离测试

`./Agentcore/start.sh` 保留网页开发入口，调用与桌面版相同的启动器和目录管理。直接执行 `console/server.py` 也走同一单实例锁。

`KUPLO_HOME` 可以指定独立工作目录。已有 `CONSOLE_STATE`、`CREATOROPS_CONTENT`、`CREATOROPS_HOME` 等覆盖项继续兼容，供测试与既有集成使用。

桌面本地服务只绑定 `127.0.0.1`，每次启动使用随机凭证，窗口通过认证访问。端口自动选择并保存，优先在下次启动复用，以保留网页存储来源；若端口被其他程序占用则自动改用空闲端口。

```sh
python3 -m unittest discover -s Agentcore/console/tests -v
python3 Agentcore/scripts/smoke.py
```
