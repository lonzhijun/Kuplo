# 会话、私信档案与响应时间

## 用户看到的会话

侧栏「任务」只列出用户发起的对话。自动值班的扫描、拟稿、发送，即使报错或等待验证，也不进入任务列表；需要人工处理的事项仍保留在原有「需要你处理」入口。

任务支持置顶、收藏、重命名和删除。删除运行中的会话会被拒绝，需要先停止；删除本地会话记录不会撤回已经发出的私信，也不等同于清除 harness 原生审计文件。任务分组、日期分组和私信档案的折叠状态保存在当前浏览器。

任务和档案分区独立滚动；仅在鼠标悬停侧栏（或使用键盘聚焦侧栏）、列表位于顶端且下方还有内容时显示可点击的渐隐滚动提示，稍向下滚动或收起后隐藏，回到顶端再显示。档案按实际渠道名称分组，没有名称时用网页域名，不维护固定平台名单。

「私信档案」使用一个统一视图 `/dossier`。URL 的 `key` 是当前联系人筛选条件，点击联系人只在这个视图中换数据。档案显示摘要、阶段、确认事实，以及关联的扫描、拟稿、发送会话；展开会话可读取任务输入、助手结果、工具过程和耗时。旧版本记录按准确的联系人/平台、任务编号恢复关联，不按姓名子串匹配。

## 稳定对话与上下文继承

按现有的「渠道名＋联系人账号」建立稳定的拟稿会话。每轮续用同一个逻辑 chat ID 和原生 session，并注入当前档案、最新消息和本轮任务编号。扫描和发送保持独立，避免把多个联系人的记忆混进同一拟稿上下文。

harness 自带自动上下文压缩，继续保留。私信拟稿另有边界继承机制：达到 16 轮、上次已知输入用量达到上下文窗口的 70%，或发生明确上下文超限时，在下一次拟稿前新建原生 session。逻辑 chat ID 不变，旧消息保留，并记录上下文代次；最新档案与消息随新任务传入。档案是跨代的记忆来源，不承诺逐字保留原生工具历史。每个逻辑会话保留最近 100 轮工具执行快照、最近 32 次上下文继承索引，harness 原生记录单独保留。

这项继承只针对无浏览器副作用的私信拟稿。发送结果不确定时仍交人工核对，不因上下文错误自动重放发送。

## 输入与延迟

在独立本地测试页，用同一段 111 字符的中英文多行文本实测：原 `type-human` 24.48 秒，`fill` 0.31 秒；内容一致，两者均触发 trusted 输入事件。该结果只衡量本机输入过程，不代表平台投递延迟或反自动化识别率。默认发送改为整段输入，核对输入框内容后提交，再确认对话中的发送结果；逐字输入保留为编辑器兼容选项。意外存在的草稿不能覆盖。

Kuplo 运行 `sdk` profile，SDK 不经过 Web 的 Standard/PTC/Minimal/Cordis 预设；原生工具执行器启用，PTC 关闭。此前没有传入 `reasoningEffort`，本机所装适配器和日志均显示默认 `high`。现在默认显式传 `low`，可用 `CREATOROPS_AGENT_REASONING=off|low|high|max` 覆盖。模型型号和工具能力保留；SDK persona 改为运营助手，不修改 node_modules。

一组相同简单问答的真实 SDK 对照：high 端到端 3.27 秒（启动 1.91 秒），low 2.40 秒（启动 1.08 秒）；样本过少且存在冷启动影响，不能据此断言固定加速比例。近期运行日志还包含多轮工具调用及单次约 60 秒的工具等待。后续按每轮 `timing.startup_ms`、`first_tool_ms`、`total_ms` 与工具 `duration_ms` 区分启动、推理和工具耗时。普通问答无需读取业务文件；业务规则、事实核对和人工接管要求保持有效。

### Contact identity and aliases

A dossier keeps its original canonical key. Stable thread URLs (query/fragment and trailing slash ignored) or observed `conversation_id` / `account_id` identify a contact within the same configured channel and website. Unknown websites can report observed IDs; inbox URLs, display names, and similar message content alone do not establish a stable identity.

The duty lead receives existing keys, aliases, URLs, IDs and summaries. Where stable identity is unavailable it can send `archive_key` plus a concrete `identity_reason` through `duty-dispatch` or `duty-update`. This preserves a record of its contextual decision. Cross-channel associations and conflicting stable IDs are rejected for human review. A newly observed stable thread cannot claim an old unidentified namesake without this explicit association.

On startup, proven duplicate identities are consolidated, retaining the earliest key, aliases, facts, original merged records, historical job links and native session keys. Old archive URLs resolve to the canonical dossier. A timestamped `autopilot-state.before-identity-*.json` preserves the original state. Two legacy dossiers with concurrent open jobs are left separate rather than disrupting running work; the scheduler reconciles them once those jobs finish. No native logs are deleted. Each desk prompt includes the canonical dossier and merged memories.
