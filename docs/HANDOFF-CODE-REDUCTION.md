# 代码精简工作交接

更新日期：2026-11-30。

按用户要求暂停重构并收尾。当前改动保留在工作区，尚未提交、构建桌面包或发布。原目标是大幅精简代码并保留现有功能，**目前未达到删除一半或大幅减量的目标**。

## 当前状态与实际减量

工作分支为 `codex/ui-refinement-20261128`，当前 HEAD 为 `8e95f89f59a5476c389671b948345ca1754b81f7`。开始本轮工作时，仓库已有大量未提交改动和未跟踪文件，因此 HEAD 不能作为本轮修改的回退基线。

以下数据对比首次精简请求开始时的实际工作区与收尾代码，包含新增实现；交接文档和本次新增审计产物不参与计算。

| 范围 | 修改前 | 当前 | 净变化 |
| --- | ---: | ---: | ---: |
| 运行代码行数 | 13,821 | 13,553 | −268，约 1.94% |
| 运行代码字节数 | 876,449 | 859,935 | −16,514，约 1.88% |
| 测试行数 | 4,710 | 4,832 | +122 |
| 全部文本行数 | 22,555 | 22,415 | −140 |

运行代码口径：`Agentcore/` 下排除 `tests/`，统计 `.py`、`.js`、`.mjs`、`.css`、`.html`、`.swift`、`.sh`。没有把图片、删除测试或压行算作代码精简。完整度量见 [verification.json](../reports/code-reduction-2026-11-30/verification.json)。

## 已完成的修改

### HTTP 分发与数据库连接

`Agentcore/console/server.py` 的 65 个简单 GET/POST 分支改为延迟执行的路由表，保留认证、来源校验、请求体校验和异常边界。迁移时逐项比较过调用表达式的语法树。复杂分支仍单独处理。

数据库连接清理改用 `contextlib.closing`，显式 `commit()` 保留。私信邀约和邮件邀约共用参数检查与创作者查询，各自的草稿格式保持独立。

### 前端共享状态

`Agentcore/console/static/client.js` 负责 JSON 请求和一条共享状态流。`server.py` 新增 `/api/status`，返回 `duty`、`overview`、`browser`、`chats`，并在 `errors` 中分别记录读取失败。

侧栏、首页、值班页、待处理页和浏览器面板订阅同一状态流。同源 iframe 复用外层窗口的读取；轮询采用当前订阅需要的最快间隔。操作后的失效通知会丢弃旧响应，随后读取新状态。移除页面会释放订阅，浏览器后退缓存保留的页面继续保留订阅。

原 `/api/autopilot`、`/api/overview`、`/api/browser`、`/api/agent/chats` 等接口继续保留。后端仍有多套业务投影，`/api/status` 目前只是统一读取入口，不是跨子系统的原子快照。

普通 JSON 请求使用共享传输，保留错误响应的 `fields` 等数据。HTTP 200 返回的失败任务，例如 `{status: "error", error: "…"}`，仍作为任务数据返回。读取默认有 12 秒期限；引导和交接操作保留各自设置的期限，未给 POST 增加自动重试。

独立审查发现并修复了档案页漏载 `client.js`、后退缓存恢复后订阅丢失两个问题。对应验证位于 `test_shared_client.py` 和 `check_status_identity.mjs`。

### 共享样式归属

字体和基础变量统一放在 `workspace.css`。各页面显式加载 `refinement.css`，`ui.js` 不再动态追加这份样式。

已移除 190 条存在后续覆盖的声明、50 条没有生产代码使用的规则，以及 27 个未引用的旧变量名。没有重新设计页面。覆盖判断采用相同选择器、优先级和条件关系；审查者独立复核过删除集合。

### 创作者资料写入

`Agentcore/lib/creatorops/index.py` 的 `upsert_creator()` 使用同一份可信字段映射生成 INSERT 和 UPDATE，减少手写字段列表与参数列表之间的重复。SQL 列名来自代码内的固定字段，输入值继续使用占位符绑定，未知输入字段不进入 SQL。

部分资料刷新、邮箱验证状态、显式零分、YouTube 地区清除和历史快照逻辑保留。最后一项代码修改是这处字段映射收敛；此次收尾已补跑其后的完整测试。

## 验证结果与覆盖边界

| 检查 | 结果 |
| --- | --- |
| 当前代码完整单元测试 | 306 项通过，0 失败、0 错误 |
| 离线服务冒烟 | 通过，4 位创作者检索结果、2 条草稿 |
| Python 编译检查 | 通过 |
| 23 个前端 JavaScript 文件语法检查 | 通过 |
| 创作者索引差分验证 | 241 次插入或刷新，持久化字段、快照、来源和异常结果与旧实现一致 |
| 本轮差异补丁反向检查 | `git apply --reverse --check` 通过，未执行回退 |
| 工作区空白错误检查 | `git diff --check` 通过 |

共享状态改造阶段，在隔离的 Chromium 页面中验证过切页后的单一轮询定时器、侧栏保留、值班插图节点保留、档案页启动、邀约缺少资料后的补填、草稿编辑保存和知识库文档保存。没有执行真实对外发送。

CSS 差分检查已完成首页、值班、待处理、创作者、档案五个入口，在 1280、820、390 宽度及深浅两种主题下共 30 个组合。比较包含计算样式和 `::before`、`::after`；有意删除的 27 个未引用变量不参与比较，其余计算属性无差异。对比器曾用故意改错侧栏宽度做反向校验。

**剧本各标签页及工作台各视图的 CSS 比较在暂停时中止，尚未完成。** 未验证本轮代码的 macOS 桌面构建、安装迁移、WKWebView 实机表现或真实模型与网站发送。现有绿灯不能替代这些验收。

## 审查与回退材料

[本轮审计目录](../reports/code-reduction-2026-11-30/) 包含：

- `changes.patch`：相对于首次请求开始时工作区的本轮差异，含运行代码、测试及已有架构文档的修改；不含本交接文档和审计目录自身。
- `verification.json`：度量、验证摘要、分支信息和本轮修改文件的 SHA-256。
- `css-core-comparison.json`：已完成的 30 个 CSS 比较结果。
- `css-shadow-certificates.json.gz`、`css-orphan-certificates.json.gz`：覆盖关系及未引用类名的审计记录。

补丁只用于识别和审查本轮修改。需要回退时先检查，再按文件或差异块选择；不要用 `git reset --hard`、`git clean` 或整体快照覆盖当前工作区。当前 Git 差异还包含桌面端、素材、自动值班、界面和测试等原有工作。

```sh
git apply --reverse --check reports/code-reduction-2026-11-30/changes.patch
```

以上命令只检查补丁是否能反向应用，不修改文件。原始工作区快照和临时差分脚本仍在本机临时目录，可能被系统清理；持久交接以仓库中的补丁和审计结果为准。

## 接手顺序

1. 阅读本文件、[架构说明](ARCHITECTURE.md) 和 `changes.patch`，确认是否继续原精简目标。原目标目前保持暂停。
2. 补齐剧本和工作台的深浅色、移动端及弹窗样式比较，再做 WKWebView 验收。字体、变量已集中到 `workspace.css`；`docs/UI.md` 仍包含旧字体、圆角和导航描述，应以当前实现及用户确认的界面为准。
3. 检查 `/api/bootstrap`、`/api/monitor`、`/api/overview`、浏览器手动草稿与自动值班档案之间的重复投影。先列出入口、状态来源和写入方，再决定是否合并；不要只为减少文件数搬运代码。
4. 保留两种发送授权边界：人工审核的网页草稿与自动值班发送。需要发送结果核对时，不得把未知结果当成未发送，也不得在迁移或重试中自动重发。
5. 新一轮开始前记录当前净量和验证基线，按实际运行代码核算减量。当前结果不足以支持“大幅精简已完成”的结论。

本轮临时浏览器空间和隔离服务已停止。后续界面验证应使用隔离目录并关闭真实浏览器驱动和自动值班。仅设置新的 `KUPLO_HOME` 仍可能触发旧数据导入；`smoke.py` 也会继承环境变量，不能在未知的目录覆盖配置下直接启动。

手动页面验收可用下面的独立进程。它清空继承的配置，利用“设置 `CONSOLE_STATE` 且不设置 `KUPLO_HOME`”启用隔离模式，并关闭驱动、旧凭证读取和 `.env` 导入。这个入口只用于测试，不能替代正式启动器：

```sh
KUPLO_VERIFY_PYTHON="$(command -v python3)"
env -i PATH="$PATH" "$KUPLO_VERIFY_PYTHON" - <<'PY'
import os
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='kuplo-handoff-check-') as temporary:
    fixture = Path(temporary)
    os.environ.update(CONSOLE_STATE=str(fixture / 'state'),
                      CREATOROPS_HOME=str(fixture / 'creators'),
                      CONSOLE_PORT='0')
    sys.path.insert(0, str(Path.cwd() / 'Agentcore/console'))
    import server
    server.BROWSER.cli = []
    server.AUTH = fixture / 'no-legacy-auth.json'
    server.load_env = lambda: None
    server.AUTOPILOT.config['on'] = False
    server.main()
PY
```

终端会输出临时服务地址，结束验收时按 Ctrl+C。临时目录会随进程正常退出清理。目录规则见 `app_home.py`；正式安装流程见 [安装说明](INSTALL.md)。

## 常用验证命令

在仓库根目录执行。前两个命令使用清洁环境，避免继承 `KUPLO_HOME`、`CREATOROPS_CONTENT` 或 `DSH_HOME` 等路径覆盖项：

```sh
KUPLO_VERIFY_PYTHON="$(command -v python3)"
env -i PATH="$PATH" "$KUPLO_VERIFY_PYTHON" -m unittest discover -s Agentcore/console/tests
env -i PATH="$PATH" "$KUPLO_VERIFY_PYTHON" Agentcore/scripts/smoke.py
python3 -m compileall -q Agentcore/lib Agentcore/console Agentcore/skills Agentcore/scripts
(
  for f in Agentcore/console/static/*.js; do
    node --check "$f" || exit 1
  done
)
```

数据库差分验证使用了工作前的旧实现作为对照；脚本和旧快照属于本机临时材料。此后的变更仍需重新验证，不能沿用本次通过记录。
