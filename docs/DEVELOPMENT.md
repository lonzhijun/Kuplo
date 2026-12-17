# 开发与发布

日常开发只维护一个固定的开发版应用，不重复完整打包。只有明确要求发布新版本时才做生产构建。

## 开发版应用

首次组装（或改过 `desktop/Kuplo.swift`、启动器之后）执行一次：

```sh
python3 Agentcore/scripts/dev-app.py --install
open "/Applications/Kuplo Dev.app"
```

脚本把 `Kuplo Dev.app` 放在 `Agentcore/.dev/` 并可选复制到 `/Applications`。应用包里的 `Contents/Resources/Agentcore` 是指向当前源码目录的软链接，`python` 与 `node` 复用已安装 Kuplo 的运行时，因此之后改代码不需要再组装。`Agentcore/.dev/` 已被 git 忽略，不属于发布产物。

开发版使用独立的 bundle id（`com.kuplo.desktop.dev`）和独立数据目录 `~/.KuploDev/`，不会改动正式版 `~/.Kuplo/` 的用户数据。需要换一个目录时设置 `KUPLO_HOME`。

### 改了代码之后

| 改动 | 生效方式 |
|---|---|
| `Agentcore/console/**/*.py`、`Agentcore/lib/**/*.py` | 保存后服务自动重启（同一 PID `exec`，窗口保留） |
| `Agentcore/console/static/` 的 HTML/CSS/JS | 页面在约 1 秒内自动刷新 |
| `Agentcore/desktop/Kuplo.swift`、`scripts/launch.py` 的启动参数 | 重新运行 `python3 Agentcore/scripts/dev-app.py --install` |
| `~/.KuploDev/content/` 里的剧本、知识库 | 数据改动，不需要重启 |
| 依赖（`runtime`、`browser`） | 重新组装一次开发版 |

日志在 `~/.KuploDev/logs/desktop.log`。服务重启时窗口会短暂重连；页面刷新由开发版服务注入的 `/static/dev-reload.js` 完成，正式包不会加载它。

`dev-app.py` 只做一次 `swiftc` 编译和组装，不做 zip/dmg，也不写入 `Agentcore/dist/`。安装时若开发版正在运行会提示先退出，避免覆盖正在执行的进程。

## 发布新版本

仅在明确要求发布时执行，先改版本号再构建：

```sh
python3 Agentcore/scripts/release.py --version 0.2.26 \
  --python /Applications/Kuplo.app/Contents/Resources/python/bin/python3
```

产物在 `Agentcore/dist/releases/0.2.26/`：

- `Kuplo.app`
- `Kuplo-0.2.26-macOS-arm64.zip`、`.dmg`（除非 `--no-archive`）及对应的 `.sha256`
- `release.json`：版本、构建时间、git 提交与是否脏工作树、Python/Node 版本、每个产物的字节数与 SHA-256

已有同名目录时脚本拒绝执行，必须显式 `--force`；不会静默覆盖历史版本。构建先在临时目录组装，完成后才落位，失败不会破坏已有包。

## 历史产物

`python3 Agentcore/scripts/dist-report.py` 只读盘点 `Agentcore/dist/`：总大小、每个条目的类型和时间、内容相同的重复包、超过 90 天的旧包。脚本不删除任何文件。

约定：

- `Agentcore/dist/releases/<version>/` 是正式产物的唯一入口；新版本不要再散落在 `dist/` 根目录。
- 开发版在 `Agentcore/.dev/`，不进 `dist/`，也不是发布版本。
- 旧版本的 zip/dmg 与 `~/.Kuplo/`、`~/.KuploDev/` 均由用户决定是否清理；工具不会自动删除。
- `dist/.DS_Store`、`dist/.wrangler/`（构建缓存）可以在确认无用后由用户手动清理。

## 测试

```sh
cd Agentcore/console/tests && python3 -m unittest test_message_ownership test_autopilot test_inbox_router
python3 -m unittest discover -s Agentcore/console/tests -p 'test_*.py'
```

从仓库根运行全量测试；从 `tests/` 目录直接跑 `discover` 会因既有的 `Agentcore` 导入路径限制报错。
