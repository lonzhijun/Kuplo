<div align="center">

<img src="logo/mascot-icon.svg" width="112" alt="Kuplo">

# Kuplo

**替你值班的私信 Agent**

接管任意网站的收件箱，按剧本回复、跟进、推进对话，<br>
拿不准的事停下来交给你。

[![Version](https://img.shields.io/badge/version-v0.2.34-1f201d?style=flat-square)](https://kuplo.app)
[![macOS](https://img.shields.io/badge/macOS-13%2B%20·%20Apple%20Silicon-1f201d?style=flat-square&logo=apple&logoColor=white)](https://github.com/lonzhijun/Kuplo/releases/latest)
[![Engine](https://img.shields.io/badge/engine-DeepSeek%20Harness-2f5bea?style=flat-square)](THIRD-PARTY-NOTICES.md)
[![CI](https://img.shields.io/github/actions/workflow/status/lonzhijun/Kuplo/ci.yml?style=flat-square&label=CI)](https://github.com/lonzhijun/Kuplo/actions)
[![License](https://img.shields.io/badge/license-MIT-1f201d?style=flat-square)](LICENSE)

[**下载 macOS 版**](https://github.com/lonzhijun/Kuplo/releases/latest) &nbsp;·&nbsp; [官网](https://kuplo.app) &nbsp;·&nbsp; [架构](docs/ARCHITECTURE.md) &nbsp;·&nbsp; [安装与迁移](docs/INSTALL.md)

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/duty-dark.png">
  <img src="docs/images/duty.png" alt="Kuplo 私信值班：值班长盯着收件箱，三个工位正在并行处理对话" width="100%">
</picture>

</div>

<br>

## 为什么是 Kuplo

品牌联络、博主合作、客户咨询，很多生意发生在各个网站的私信里。没有开放接口，消息又多又碎，一不留神就晚回了一天。

Kuplo 是一个会自己干活的 Agent：用**你的浏览器**打开这些收件箱，像一位守规矩的同事那样值班：先看清上下文，再按你写好的剧本回复；报价超出授权、知识库里查不到、对方情绪激动，它就停下来交给你。

<table>
<tr>
<td width="33%" valign="top">

**🖥 只走浏览器**

不需要平台 API。凡是你能在浏览器里登录、读到的私信收件箱，Kuplo 都能值班。

</td>
<td width="33%" valign="top">

**📖 按剧本做事**

目标、推进阶段、交接条件、说话风格都由你定。改完剧本，下一条私信就生效。

</td>
<td width="33%" valign="top">

**🙋 拿不准就交给你**

越权的事不硬做，网站验证不绕过。处理完点「交还助手」，它接着推进。

</td>
</tr>
</table>

## 值班是怎么运转的

```mermaid
flowchart LR
    I[("收件箱<br/>小红书 · Instagram · …")] -->|快照比对<br/>不调用模型| L["值班长<br/>唯一持有浏览器"]
    L -->|派单：对话档案 + 最新消息| D1["工位 01"]
    L --> D2["工位 02"]
    L --> D3["工位 …06"]
    D1 & D2 & D3 -->|回复| S["发送<br/>停顿 · 逐字输入"]
    D1 & D2 & D3 -.->|越权 / 缺事实| H(["需要你处理"])
    S --> I
    H -.->|交还助手| L
```

1. **盯收件箱**：定时给每个收件箱拍快照，去掉时间、在线状态等噪音后比对。没有新消息就不唤醒模型。
2. **值班长派单**：打开需要处理的对话，把网页上可见的上下文交给工位，自己不回复。
3. **工位并行思考**：1–6 个工位同时工作，每个拿到「对话档案 + 最新消息 + 剧本 + 知识库」，决定回复、交给你、标记达成，或无需回复。
4. **像人一样发送**：先停顿，再逐字输入；对方在这期间又发来消息，就退回工位重写。

每段对话的记忆是一份精简的**对话档案**（概括、阶段、已确认事实），而不是一个越聊越长的会话，所以值多久的班都不会耗尽上下文。

## 一眼看懂

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/images/handoff.png" alt="需要你处理">
<p align="center"><b>需要你处理</b><br><sub>报价超出授权、知识库里没有的事实，集中在这里等你决定</sub></p>
</td>
<td width="50%" valign="top">
<img src="docs/images/playbook.png" alt="剧本">
<p align="center"><b>剧本</b><br><sub>总目标、推进阶段、达成标准和交接条件，用表单就能写</sub></p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/images/knowledge.png" alt="知识库">
<p align="center"><b>知识库</b><br><sub>产品、价格、条款、常见问题；助手只引用确认过的事实</sub></p>
</td>
<td width="50%" valign="top">
<img src="docs/images/onboarding.png" alt="首次启动">
<p align="center"><b>三步上手</b><br><sub>连接浏览器 → 搭建收件箱 → 品牌与剧本</sub></p>
</td>
</tr>
</table>

<sub>截图使用虚构的演示数据，品牌「青柚手作」及其中的联系人均不存在。</sub>

## 功能

| | |
|---|---|
| **私信值班** | 添加任意网站的收件箱，开始值班；多个工位并行准备回复，浏览器按顺序发出 |
| **主动联系** | 没有对方消息时，按剧本写开场白，在收件箱里找到对方发出 |
| **自动跟进** | 对方久未回复时按设定的间隔和次数跟进，可限定工作时段 |
| **需要你处理** | 网站验证、人工交接、发送结果待核对，处理完交还助手 |
| **对话档案** | 每位联系人一份档案：阶段、摘要、已确认事实、历次运行会话 |
| **创作者** | 搜索、筛选、整理创作者名单，支持导入 CSV |
| **新任务** | 首页直接交代网页任务：找博主、整理资料、生成进度简报 |

## 开源核心

这个仓库是 Kuplo 的**开源核心**，以 MIT 许可发布：Agent 的值班流水线、剧本、知识库、交接机制和桌面应用，全部在这里，可以自由使用、修改和二次开发。

我们也在准备面向重度用户和团队的 **Kuplo Pro**，会在开源核心之上提供更多高级能力。开源核心会持续维护，不会因为 Pro 而被削减。想第一时间知道进展，可以关注 [kuplo.app](https://kuplo.app) 或给仓库点个 ⭐ Star。

## 安装

1. 下载 [**Kuplo-0.2.34-macOS-arm64.dmg**](https://github.com/lonzhijun/Kuplo/releases/download/v0.2.34/Kuplo-0.2.34-macOS-arm64.dmg)，把 `Kuplo.app` 拖进「应用程序」。
2. 双击打开，按引导连接浏览器、添加收件箱、填写品牌资料。
3. 填入你自己的 DeepSeek API Key。

不需要终端，不需要另装 Python 或 Node。应用包里自带运行时、DeepSeek Harness 和 Playwright；工作浏览器使用本机的 Chrome、Edge 或 Chromium。

> [!NOTE]
> 当前为 **v0.2.34** 公开测试版，仅提供 Apple Silicon 构建（macOS 13+），采用临时签名，尚未经过 Apple 公证。

关闭窗口后 Kuplo 继续在菜单栏值班；选择「退出 Kuplo」才会停止任务和本地服务。下次启动保留数据与值班设置，没确认的发送不会被重放，仍需你核对。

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
- 调用模型时，当前任务所需的上下文会发送到你配置的模型服务。
- 网站验证交给你本人完成；被认真问到“是不是机器人”时，助手不会否认。

应用菜单里的「打开数据文件夹」可以直接查看这些文件。

## 从源码构建

```sh
# 开发依赖（固定当前引擎版本）
npm install --prefix Agentcore/runtime @deepseek-ai/dsh@0.2.2-rc.1
npm ci --prefix Agentcore/browser

# 开发入口：本机网页界面，同样使用 ~/.Kuplo 与单实例保护
./Agentcore/start.sh
```

```sh
# 日常开发：固定一个开发版应用，直接跑源码（热重载，数据在 ~/.KuploDev）
python3 Agentcore/scripts/dev-app.py --install

# 发布新版本（仅在明确要求发布时）：产物进 dist/releases/<version>/
python3 Agentcore/scripts/release.py --version x.y.z \
  --python /path/to/standalone/bin/python3
python3 Agentcore/scripts/desktop-smoke.py Agentcore/dist/releases/x.y.z/Kuplo.app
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
<img src="logo/mascot-logo.svg" width="40" alt="">
<br>
<sub>人不在，班照值。</sub>
</div>
