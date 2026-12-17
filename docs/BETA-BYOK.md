# Kuplo Beta 1 · 0.2.35

本次为 Apple 芯片 Mac 的内测构建。Kuplo 测试版免费，不会发起订阅或将第三方充值当成会费。安装包使用本地临时签名，尚未完成 Apple Developer ID 签名和公证。外部分发前应使用分发证书签名并公证，不建议关闭系统安全保护。

## 设置

在工作环境的「模型服务」打开 [DeepSeek 密钥页](https://platform.deepseek.com/api_keys) 配置助手。创作者搜索的第三方服务在「数据来源」里，按需选择即可，无需全部注册。点击获取密钥，登录后创建，再回到 Kuplo 点「连接」保存。管理入口可以替换或断开。不要在聊天里发送密钥。

| 服务 | 获取入口 | 使用方式 |
|---|---|---|
| TikHub | [API 密钥](https://user.tikhub.io/dashboard/api) | 创作者 → 高级搜索。选择账号或潜力创作者查询，确认调用次数。仅开通对应的端点组 |
| Monid | [API Keys](https://app.monid.ai/access/api-keys) | TikTok 和已知 Instagram 用户，使用查询预算 |
| Apify | [API & Integrations](https://console.apify.com/settings/integrations) | 创建 Token，明确要求助手使用 Apify 查找 Instagram 账号 |
| Modash | [Developer Portal](https://marketer.modash.io/developer) | 需要 API 套餐，明确要求助手使用 Modash 搜索 |

[TikHub 充值](https://user.tikhub.io/dashboard/add-credit) 在外部浏览器中完成。充值前请确认登录的是创建该密钥的账号。TikHub 按接口计费，免费额度并非适用于所有端点。一次账号查询最多调用一次，潜力创作者查询最多六次。Kuplo 不代扣、不代充、不读取支付资料。

## 订阅扩展

当前 `GET /api/entitlements` 返回 schema、plan、subscription 和 features。测试版的 subscription 为 disabled，creator_search 和 byok 已开放。写入凭证和新建搜索由控制台检查权限，读取已有结果和断开服务不依赖订阅。新增密钥在打包的 macOS 应用中使用钥匙串，开发测试使用权限为 0600 的文件。历史 connections.json 中的旧配置在对应来源重新保存或断开时清理。

上线订阅时，按 Kuplo 账号从服务端获取权益，保留这个只读响应结构。服务端校验支付回调与去重，记录到期日和请求额度，并在处理共享资源请求时再次核验。客户端的展示状态不应成为计费依据。个人密钥、Kuplo 托管额度和订阅状态分别管理，续费失败不得自动切换到用户的付费 API。当前没有支付、续费、共享生产密钥或收款服务。
