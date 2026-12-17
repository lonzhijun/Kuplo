# Kuplo 多平台找人内测

一次搜索由创作者助手执行。运行 `search.py --routes --brief 全平台 --query 陶艺` 只生成本地搜索计划和已有候选。明确发起搜索后使用 `--discover` 代替 `--routes` 启动已开通的账号查询。也可指定 `--platform douyin,xiaohongshu`。只传公开关键词，不把整段业务需求发给数据源。按任务、查询条件和平台复用编号。助手负责轮询任务和操作获授权的浏览器，汇总、去重并标出缺失证据。联系人和发送权限不变。

## 当前覆盖

| 平台 | 内测使用方式 |
|---|---|
| TikTok | 账号和视频接口。作品历史对比需另开 posts，免费模式不推断爆发倍数 |
| 抖音 | 账号接口。无 sec_uid 的结果须走浏览器核实主页 |
| 知乎、西瓜视频 | 用户搜索、视频作者提取 |
| YouTube | 公开频道搜索，另有可选接口 |
| Instagram、小红书、B站、快手、微博、X、Reddit、微信公众号、视频号 | 浏览器路径。已编写接口适配，未开通付费请求。微信按账号类型过滤，缺主页不入库 |
| Facebook、LinkedIn、Pinterest、Twitch | 浏览器助手 |

网页可能需要登录、验证或原生应用。未能核实的站点不得标记已完成。已有 Monid 任务沿用原来源，Instagram 已知账号查询仍可手动使用 Monid。

## 本机试用

内测 Mac 独立目录中的后端通过标准输入接收单次请求。专用凭证保存在用户私有文件，禁止放入仓库、日志、发布包和聊天。仅管理员在已配置的 Mac 执行 `python3 services/discovery/install_pilot.py` 安装或刷新本机服务。通常不需要常驻进程。正式版与 Dev 使用独立授权，需客户端代码支持。每份授权每天 20 次、两者合计 30 次，限制按 UTC 计算。当前仅允许 5 个登记时支持免费额度的端点。此白名单不能代替供应商侧的余额控制，价格和免费资格可能变化。付费前应重新核实 [接口定价](https://user.tikhub.io/dashboard/pricing)。

## 云端部署

从仓库根目录执行 `docker build -f services/discovery/Dockerfile -t kuplo-discovery .`。只向构建器提供 Dockerfile 和两份 Python 运行文件。单实例运行，持久卷挂载到 /data，允许 UID 65532 写入，通过 HTTPS 反向代理发布 POST /v1/discover，禁止记录请求头和请求体，限制请求速率和请求体大小。多实例前需共享原子配额存储。

DISCOVERY_MODES 指定服务端允许的模式，默认 accounts,viral,douyin,zhihu,xigua。其余可选键见 social.py 的 SEARCH，以及 TikTok 历史作品 posts。先验证真实回包和计价再开放。通过服务平台的密钥和环境配置提供以下值，缺失时不调用上游。

- TIKHUB_API_KEY 仅供服务端持有，不放在桌面配置、安装包或源码中。
- DISCOVERY_ACCESS_HASHES 为逗号分隔的授权摘要，移除对应摘要并重启可撤销。
- DISCOVERY_DAILY_TOTAL 和 DISCOVERY_DAILY_USER 分别限制每天所有授权及每份授权的上游请求数。按 UTC 重置。初次联调可同时设为 1，仅测试账号搜索。上线前按实际单价和预算核定，调用次数无法保证美元上限，供应商侧也应限制余额并关闭自动充值。
- DISCOVERY_DB 默认使用 /data/attempts.sqlite。每次预留记录授权摘要、随机任务号、步骤和日期，保留用于防重。禁止复用临时磁盘或随部署清空。连接失败也占用额度，结果不明时不重试。服务器不保存搜索词或结果正文。

## 云端内测开通

管理员在获授权的 Mac 上执行 `python3 services/discovery/provision.py https://实际服务域名`。Dev 另加 `--home "$HOME/.KuploDev/creators"`。--platforms 指定与部署匹配的逗号分隔平台 ID。输出仅为摘要，将其登记到服务端。文件 discovery-access.json 权限须为 0600，已有文件不会被覆盖。每个安装独立授权，正式和 Dev 分别计数。当前是受邀内测方式，公开自助开通仍需接入用户认证与授权发放。不要分发共用令牌。

## 验证与发布

执行 `PYTHONPATH=Agentcore/lib python3 -m unittest discover -s services/discovery`。先用无授权请求核验 401，再以合成词测试账号搜索。确认账单后再验证潜力搜索，一次最多 1 次视频搜索与 5 次近期作品读取。只发关键词或公开账号标识及任务元数据，地区和粉丝条件留在桌面计算。搜索不会触发联系。取消后停止后续步骤，无法撤回在途请求。

公开前核实 [TikHub 条款](https://docs.tikhub.io/9453286m0) 对应用内提供搜索结果的授权要求、上游平台条款和数据处理要求。未验证授权、真实回包、价格和访问额度前不要开放公众使用。
