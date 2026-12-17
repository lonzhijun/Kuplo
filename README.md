<div align="center">

<img src="Agentcore/console/static/art/kuplo-icon.png" width="112" alt="Kuplo">

# Kuplo

**在 Mac 上找创作者、发邀约、跟进私信**

告诉 Kuplo 想找什么样的人。选好名单后，让它按你的剧本跟进。<br>
遇到需要你决定的事，打开卡片就能看到对方的原话。

[![最新发布](https://img.shields.io/github/v/release/lonzhijun/Kuplo?label=Kuplo&style=flat-square)](https://github.com/lonzhijun/Kuplo/releases/latest)
[![macOS](https://img.shields.io/badge/macOS-13%2B%20·%20Apple%20Silicon-1f201d?style=flat-square&logo=apple&logoColor=white)](https://github.com/lonzhijun/Kuplo/releases/latest)
[![Engine](https://img.shields.io/badge/engine-DeepSeek%20Harness-2f5bea?style=flat-square)](THIRD-PARTY-NOTICES.md)
[![CI](https://img.shields.io/github/actions/workflow/status/lonzhijun/Kuplo/ci.yml?style=flat-square&label=CI)](https://github.com/lonzhijun/Kuplo/actions)
[![License](https://img.shields.io/badge/license-MIT-1f201d?style=flat-square)](LICENSE)

[**下载 macOS 版**](https://github.com/lonzhijun/Kuplo/releases/latest) &nbsp;·&nbsp; [官网](https://kuplo.app) &nbsp;·&nbsp; [架构](docs/ARCHITECTURE.md) &nbsp;·&nbsp; [安装与迁移](docs/INSTALL.md)

<br>

<img src="docs/images/kuplo-office.png" alt="Kuplo 私信值班。两个工位正在写回复和跟进，另两个工位空闲。" width="100%">

<sub>界面演示使用合成数据。工位随任务切换状态。</sub>

</div>

## 从一份名单开始

在「创作者」里输入一句话，例如「帮我找墨尔本的美食创作者，粉丝 1 万到 10 万，列出公开的合作邮箱」。Kuplo 会根据平台整理搜索路径和候选人。先核对主页、内容和公开联系方式，再选择想联系的账号。

<img src="docs/images/kuplo-search.png" width="780" alt="创作者的自然语言搜索框与高级搜索入口">

平台目录覆盖 TikTok、Instagram、YouTube、小红书、抖音等 18 个平台。各平台可用的网页搜索、账号查询、数据字段和登录要求不同。详细范围见[平台与查询方式](docs/TIKHUB-DISCOVERY.md)。

## 让每个收件箱按自己的规则值班

- **登录工作浏览器**，添加收件箱。每个收件箱都有自己的 Bot，可以分别设置身份和长期偏好。
- **写好剧本**，注明可以直接回复的内容、报价权限和需要交给你的问题。在知识库补充产品资料。建议先开启演练，检查草稿后再允许自动发送。
- **查看回复工位**，确认哪些对话正在写回复、等待发送或跟进。需要自己操作网页时可以接管浏览器。
- **处理例外**，在「需要你处理」里左右滑动卡片。必须由你决定的事项优先，同类按紧急程度排序。你可以直接处理，也可以点酷宝输入下一步要求。

<img src="docs/images/kuplo-review.png" width="780" alt="需要你处理的对话卡片，可查看原话、选择处理方式或指示助手">

## 安装与费用

1. 在 [GitHub 最新发布页](https://github.com/lonzhijun/Kuplo/releases/latest) 选择 DMG 或 ZIP，将 `Kuplo.app` 放进「应用程序」。适用于 Apple Silicon Mac，需 macOS 13 或更高版本。
2. 使用 Chrome、Edge 或 Chromium 登录需要操作的网站。网页权限、登录状态和平台限制会影响可执行的操作。
3. 在「工作环境 → 模型服务」填写自己的 [DeepSeek API 密钥](https://platform.deepseek.com/api_keys)。密钥请勿发进聊天框。
4. 按需在「数据来源」连接 TikHub、Monid、Apify 或 Modash。只开通所需服务即可。[获取密钥与费用说明](docs/BETA-BYOK.md)

公开测试期间 Kuplo 不收订阅费。模型和数据服务按各自规则计费，TikHub 充值进入该服务的账户。应用内置 Python 和 Node，当前下载包采用临时签名，尚未通过 Apple 公证。

关闭窗口后仍可在菜单栏值班。选择「退出 Kuplo」会停止本地服务。

## 数据与隐私

开源核心把用户数据保存在 `~/.Kuplo/`：

```text
~/.Kuplo/
├── state/      任务、对话档案、值班与设置
├── content/    剧本、知识库、自建 API 工具
├── browser/    工作浏览器配置与登录状态
├── creators/   创作者索引
├── harness/    DeepSeek Harness 会话与配置
├── product/    产品规则（应用维护）
├── skills/     助手工具（应用维护）
├── logs/       本地日志
└── cache/      缓存
```

- 界面只监听 `127.0.0.1`，使用应用私有凭证。
- 剧本和知识库属于你，升级应用不会覆盖；卸载应用也不会删除 `~/.Kuplo/`。
- 模型服务会收到任务所需的上下文。使用外部搜索时，查询条件或账号标识也会发送给所选服务。
- 网站验证交给你本人完成；被认真问到“是不是机器人”时，助手不会否认。

应用菜单里的「打开数据文件夹」可以直接查看这些文件。

## 从源码构建

```sh
# 开发依赖（固定当前引擎版本）
npm ci --prefix Agentcore/runtime
npm ci --prefix Agentcore/browser

# 开发入口：本机网页界面，同样使用 ~/.Kuplo 与单实例保护
./Agentcore/start.sh
```

```sh
# 日常开发：固定一个开发版应用，直接跑源码（热重载，数据在 ~/.KuploDev）
python3 Agentcore/scripts/dev-app.py --install

# 发布新版本（仅在明确要求发布时）：产物进 dist/releases/<version>/
python3 Agentcore/scripts/release.py --version "$(cat VERSION)" \
  --python /path/to/standalone/bin/python3
python3 Agentcore/scripts/desktop-smoke.py Agentcore/dist/releases/$(cat VERSION)/Kuplo.app
```

详见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。

```sh
# 测试
python3 -m unittest discover -s Agentcore/console/tests
python3 Agentcore/scripts/smoke.py
```

> [!TIP]
> 想用一份干净的数据调试？运行前设置 `KUPLO_HOME=/path/to/demo.kuplo`，就会在那里新建一套独立档案，不碰 `~/.Kuplo`。

构建产物默认使用 ad-hoc 签名；对外分发需另行使用 Developer ID 签名并公证。

## 项目结构

```text
Agentcore/
├── desktop/     macOS 原生窗口（Swift · WKWebView）
├── console/     本地服务与界面：值班、助手会话、工作浏览器、内容
├── skills/      助手调用本地接口的工具
├── templates/   首次运行生成的剧本模板
├── lib/         创作者发现（索引、数据源、评分）
└── scripts/     构建、安装、冒烟测试
```

## 文档

| 文档 | 内容 |
|---|---|
| [架构](docs/ARCHITECTURE.md) | 进程结构、值班流水线、剧本与目录边界 |
| [安装与迁移](docs/INSTALL.md) | 新安装、从源码版迁移、数据与程序位置 |
| [界面规范](docs/UI.md) | 界面设计规范 |
| [首次使用引导](docs/ONBOARDING.md) | 首次启动的引导与浏览器准备 |
| [会话](docs/SESSIONS.md) | 会话、私信档案与响应时间 |
| [多收件箱值班](docs/INBOX-ROUTING.md) | 多个收件箱之间的调度 |
| [待处理事项](docs/PENDING-ACTIONS.md) | 待处理事项的操作路由 |
| [任务动态](docs/TASK-ACTIVITY.md) | 任务动态与页面就绪 |
| [创作者联系](docs/CREATOR-CONTACT.md) | 创作者审核与联系 |

## 参与

- 遇到问题或有想法：开一个 [Issue](https://github.com/lonzhijun/Kuplo/issues)
- 想改代码：欢迎 Pull Request，提交前请先跑一遍上面的测试
- 觉得有用：点个 ⭐ Star，这是对独立开发者最直接的支持

## 致谢

Kuplo 的执行引擎基于 DeepSeek Harness，浏览器操作由 [Playwright](https://playwright.dev) 驱动。完整的第三方组件与许可见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。

## 许可

[MIT](LICENSE) © 2026 Kuplo contributors

<div align="center">
<br>
<img src="logo/kuplo.svg" width="40" alt="">
<br>
<sub>人不在，班照值。</sub>
</div>
