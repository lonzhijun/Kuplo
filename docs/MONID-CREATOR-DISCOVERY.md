# Monid 找红人接入 Kuplo：接入说明

2026-12-16 已按确认方案接入源码。工作环境 → 数据来源 → Monid 保存密钥，创作者页选择搜索方式。真实 API 和结算待验证。

当前实现使用专用研究任务接口，普通搜索保留原门槛。Monid 不设隐含粉丝下限。时间不足 48 小时的作品直接排除。地区未核实的候选仅在任务中展示。首版只走已适配的 TikHub 接口，不自动换源。任务收据保留，研究明细在 30 天后启动或查询时清理。以下为原设计与验收依据。

## 目标与首版范围

用户在 Kuplo 说出领域、平台与筛选条件，获得带来源的创作者名单，可继续加入现有短名单和联系流程。新增“发现潜力创作者”模式：从相关视频找作者，再比较作品播放与该作者近期基线。

建议首版接入 Monid 的 TikTok 搜索和近期作品；Instagram 支持已知账号资料补全，YouTube 保留当前来源。Instagram 全局搜索、其他平台、邮箱购买、内容生成及 Monid 外发工具不列入首版。后续按实测端点质量扩展。

## 已核实的外部能力

[官方找红人教程](https://monid.ai/tutorial/how-to-monid-find-creators) 展示按领域搜索、用 TikTok `sec_uid` 读取近期作品、按播放量与账号中位数的比值排序。示例也明确存在旧视频与新基线跨年比较、Instagram 搜索端点降级的问题。因此这些页面只证明官方提供该流程，不能当成本项目实测。

教程列出的 TikHub 候选端点：

- `/api/v1/tiktok/app/v3/fetch_user_search_result`
- `/api/v1/tiktok/app/v3/fetch_video_search_result`
- `/api/v1/tiktok/app/v3/fetch_user_post_videos`
- `/api/v1/instagram/v1/fetch_user_info_by_username`

[API 合约](https://monid.ai/docs/api-reference/runs/start-an-endpoint-run.md) 使用 Bearer 鉴权、`provider`、`endpoint` 和复合 `input`（`body`、`queryParams`、`pathParams`）；202 需要轮询，200 也可能是 `BLOCKED`，`COMPLETED` 仍需核对上游状态。支持幂等请求键。`maxCost` 限制估算费用，按量或按结果计费可能超过估算，因此不能把它宣称为结算硬上限。

[当前发现接口](https://monid.ai/docs/api-reference/discover/semantic-endpoint-search-ranked-cards.md) 是 `POST /v1/discover/endpoints`；旧快速入门的 `/v1/discover` 已弃用。先发现候选，再[检查端点合约、价格与健康状态](https://monid.ai/docs/api-reference/inspect/get-full-endpoint-details.md)，再执行。不得照抄旧教程请求体。

以上端点的当前输入输出样本、地区筛选质量、账号可用性、实际价格与计费尚待凭证实测。页面存在 $0.001 与 $0.0015 等不同价格口径；实现使用当次 inspect 报价和实际账单，不硬编码营销价格。

## Kuplo 接入点与影响

| 现有位置 | 源码事实 | 拟变更 |
| --- | --- | --- |
| `Agentcore/skills/creator-search/SKILL.md` | 默认使用浏览器，指定 API 才走确定性搜索 | 保留浏览器能力；用户明确选择 Monid 后，允许执行受限搜索与作品核查 |
| `Agentcore/lib/creatorops/providers/` | 已有 Provider 接口与注册表 | 新增 `monid.py`；封装固定 API 主机、输入校验、错误脱敏、幂等调用与轮询 |
| `Agentcore/lib/creatorops/engine.py` | 合并、过滤、评分、入库；默认最低 1,000 粉；未核实地区/领域进入 unverified | Monid 显式启用，移除无条件的 1,000 粉门槛；有门槛时未知粉丝量不合格；地区和领域不能由查询条件冒充事实 |
| `Agentcore/lib/creatorops/plan.py`、`score.py` | 条件解析及关键词等加权评分 | 增加搜索模式与时间窗；保留匹配分，另列爆款倍数和证据质量，避免把爆款倍数混成合作效果 |
| `Agentcore/lib/creatorops/index.py` | SQLite 创作者、来源、粉丝快照、项目与短名单；没有作品基线/费用字段 | 增量增加研究任务、作品样本、分析结果与调用收据表；已有创作者 ID、阶段和短名单保持 |
| `Agentcore/console/server.py` | `/api/discovery` 同步执行并保存；连接字段仅包含既有来源 | 增加 Monid 连接与受限研究任务接口；长任务由本地任务状态查询，避免页面请求一直等待 |
| `Agentcore/console/static/discovery.js` | 自动选择所有可用非浏览器来源，还含 seed 回退 | 增加明确来源选择和任务预算；Monid 配置成功不等于自动参与搜索；真实模式禁止 seed 回退 |
| `Agentcore/console/static/workbench.js` | 工作环境与连接入口 | 显示 Monid 已配置/未配置及连接测试结果；测试只鉴权和 inspect，不自动购买数据 |

`creator-search/search.py` 同步提供来源、模式与预算参数；助手路径和页面路径必须使用同一套限制，不能出现 UI 有预算而 Agent 可绕过的分支。

## 用户流程与默认值（本方案待确认）

1. 在工作环境配置 `MONID_API_KEY`，复用现有凭证管理路径；界面只返回已配置状态。公开搜索请求只携带必要的领域、账号、地区和分页条件。
2. 保留普通找人流程；用户选择 Monid 时才展示费用说明与本次预算。建议首次设置为每任务最多 $0.10、最多 20 个候选、最多分析前 5 位，每位最多读取 20 条作品。
3. 普通模式先查账号；潜力模式先查相关视频并按平台账号去重，达到用户指定播放门槛后才读取历史。没有填写粉丝门槛时允许小体量账号。
4. 首版默认观察最近 30 天。基线排除目标作品，要求至少 5 条有时间和有效播放量的其他作品；播放中位数为 0、日期缺失、样本不足时显示“无法可靠比较”。旧于观察窗的作品不能作为近期爆款。未满 48 小时的作品标记观察期不足，不与成熟作品一起排名。
5. 每行显示匹配原因、主页、粉丝量、目标作品链接和日期、近期播放中位数、样本量、倍数、抓取时间及费用。倍数只表示观察值，不承诺真实粉丝、转化、合作质量或因果关系。
6. 搜索结果沿用当前本地候选入库，保留待核实项；加入短名单和联系使用既有明确动作。搜索成功不触发联系、发送或自动值班。

## 调用、预算与恢复边界

- 先使用固定端点白名单；动态 discover 仅用于寻找替代建议，未经实现适配和核验的端点不能直接执行。不给 Agent 开放 Monid 全目录购买权限。
- 首版自动执行只支持已核验的按次固定计费端点；无法确认结算上界的按量/按结果端点不执行。每次使用实时价格预留预算、限制页数与调用数，调用后结算实际金额，并展示是否仍有未结算费用。
- 相同逻辑步骤使用稳定 `idempotency-key`；网络超时先恢复已存在 run，不能用新键重复购买。429 按响应限时重试；失败换源也消耗同一预算，首版最多一个已适配替代源。无可靠报价时停止购买。
- 检查任务状态、上游 httpStatus、响应形状与实际数据；空列表、接口异常、余额不足和预算阻止分开呈现。数据缺失保持未知，不能补写筛选词作为地区或领域证据。
- 任务持久化 pending/running/completed/partial/failed/cancelled、步骤、runId、预算预留与实际费用；取消停止后续调用，尝试停止当前可停止 run，仍记录已发生费用。重启后按 runId 恢复查询，避免重新收费。

## 保存与外发

Monid 及其上游会接收查询词和所查公开账号标识。调用前仅构建必要字段，不转发品牌知识库、私信、客户内容、完整提示词、浏览器 Cookie 或生产数据库。

本地增量表建议：`discovery_jobs`、`discovery_calls`、`creator_posts`、`creator_analyses`。调用收据保存 runId、上游来源、时间、报价与实际费用；作品保存必要指标与来源链接，分析保存样本 ID 和规则版本。常规结果列表持久化必要摘要；作品样本和临时研究明细建议保留 30 天后清理，任务费用摘要保留供回查。清理不得级联删除创作者、既有短名单、合作阶段或私信。

迁移为增量建表，使用合成旧库验证重复迁移、原 ID 与业务状态不变。关闭 Monid 停止新调用；历史结果仍可读。生产凭证仅在运行时读取，不写进源码、审计、截图、Figma 或测试夹具。

## 实施批次与验收

1. 先补隔离测试与固定回包，完成客户端、鉴权缺失、报价、幂等、同步/异步状态、预算和脱敏。测试验证 `COMPLETED` 携带上游错误、HTTP 200 的 `BLOCKED`、超时后恢复、空结果与重复点击不重复计费。
2. 完成 TikTok 解析、去重、硬筛选和时间窗分析。覆盖少于 1,000 粉、有明确粉丝条件、地区未核实、目标作品不进入基线、零中位数、样本不足、近期作品与旧作品等情况。
3. 完成 SQLite 增量迁移、任务恢复和统一的 Agent/页面入口；验证用户取消、页面刷新、进程重启后不会重复购买。
4. 用合成数据核查未配置、就绪、搜索中、部分结果、预算用尽、余额不足、接口降级、空结果、待核实、完成和取消等 UI 状态。
5. 凭证就绪后做小额真实调用，记录真实平台、端点、时间和费用；与隔离测试分开。没有真实调用前不得宣称功能已完成接通。

复用白箱稳定 ID：`FEAT-DISCOVERY`、`MOD-DISCOVERY`、`MOD-SEARCH-PLAN`、`MOD-SCORE`、`DATA-INDEX`、`UI-DISCOVERY`、`API-0087`。新增 Monid provider、任务/费用/作品存储及状态记录在实施时登记为独立 ID；复核来源证据、Explorer 场景和已有 Figma 映射。当前未创建或修改 Figma，设计同步不作为已完成项。

## 验证记录

详见 ../whitebox/evidence/monid.json。真实联调仍需 Monid 密钥。
