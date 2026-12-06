# 可选模型接口

项目默认使用 `OfflineProvider`，不读取令牌，也不发起网络请求。离线状态下，玩家可以完整完成五幕调查，并复现两份项目内的演示案卷。

## 本地启用 DeepSeek

DeepSeek 提供 OpenAI 兼容的 Chat Completions 接口。Historia 采用服务端环境变量方式，不要求把令牌放入项目文件。

PowerShell 示例：

```powershell
$env:HISTORIA_AI_ENABLED = "1"
$env:DEEPSEEK_API_KEY = "你的 DeepSeek 个人令牌"
$env:DEEPSEEK_MODEL = "deepseek-chat"
python server.py
```

默认 API 根地址为 `https://api.deepseek.com`，服务端请求其 `/chat/completions` 端点。可通过 `DEEPSEEK_BASE_URL` 或通用变量 `HISTORIA_BASE_URL` 覆盖。也可设置 `HISTORIA_MODEL` 和 `HISTORIA_API_KEY`，它们优先于 DeepSeek 专用变量。

当前终端关闭后，环境变量不再可用。不要把真实令牌写进 `config.json`、源码、截图或 Git。启动后 `/api/health` 和 `/api/bootstrap` 只返回模式和模型名，不返回令牌或服务地址。浏览器请求只发往本地服务，服务端再访问配置的模型服务。

## 调用边界

- 模型只负责分歧案卷叙述；玩家状态、最后假设是否成立和游戏结局由 Python 确定性代码决定；
- 未命中离线演示且未启用模型时返回不可用错误，不伪造新结果；
- 新输出必须通过 JSON 解析、节点数量、年份、引用和标签校验；
- 输出记录模型名、完整提示词、生成时间、风险标记和 SHA-256 指纹；
- 调用失败或结构错误时不将其当作有效推演展示。

## 真实模型验收状态

接口实现对齐训练营中的 OpenAI 兼容调用形式，使用个人令牌的真实端到端调用尚未验证。启用前需确认账户额度、当前模型名称和服务限制。无令牌的测试只验证配置和离线逻辑，不声称模型已联调。

