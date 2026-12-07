# 潮痕协议 Tidebound

> 一个原创的可核验调查小游戏。玩家在五个案卷节点中做取舍，最后根据设备日志和公开证据判断伪造求救脉冲的来源。

## 作品定位

这是一个为游戏训练营和作品集准备的个人实践项目。项目保留了 Coding-Agent-Bootcamp 中“规则由代码、表达由模型、过程可追溯”的工程方法，但重新设计了世界观、案卷、数值、结局、提示词和界面体验。

- 原创设定：近未来雾港的航标停电调查；
- 可玩循环：五幕判断 → 四维资源变化 → 证据假设 → 规则判定；
- 可验证结论：状态结局和证据判断均由 Python 确定性代码产生；
- AI 边界：AI 只负责可选的分歧案卷叙述，不决定玩家结局；
- 离线优先：无令牌也能完整游玩，预置案卷可复现；
- 可审计：提示词、模型、时间、风险标记和 SHA-256 指纹会保留在结果中。

## 展示素材

| 游戏首页 | 调查结算 |
| --- | --- |
| ![潮痕协议游戏首页](assets/screenshots/home.png) | ![五幕调查与证据判断结算](assets/screenshots/result.png) |

**60 秒演示视频**：依次展示五幕选择、四维资源变化、终局信号源假设、证据判断、状态结局，以及“北岬误判 / 公开潮痕”两份预置分歧案卷。

[观看或下载 60 秒演示视频](assets/videos/Tidebound-demo.mp4)（MP4，约 58.6 MB）。视频已随仓库提供，无需注册或登录外部视频平台。

## 本地运行

```powershell
Set-Location "D:\pi\historia"
python server.py
```

浏览器打开 `http://127.0.0.1:8866`。

- Python 3.10+ 标准库，无第三方运行依赖；
- 默认完全离线，不需要 API Key；
- 默认只监听 `127.0.0.1`；
- 停止服务时按 `Ctrl+C`。

## 三分钟展示路径

1. 首页进入“开始调查”，连续完成五幕。
2. 在最后一幕选择一个信号源假设，观察系统同时给出状态结局和证据解释。
3. 下载判定档案，展示路径、每幕前后状态、规则、假设是否成立和指纹。
4. 进入“分歧案卷”，点击“公开潮痕”或“北岬误判”，复现预置推演。
5. 展开“溯源 · 查看实际提示词”，展示原创设定、提示词、模型边界和风险审查。

## 验证

```powershell
python -m unittest discover -v
python tools/verify.py --output docs/baseline-verification.json
python tools/compare_experiment.py --scene c05 --option B --stat fuel --value -3 --output docs/experiment-fuel-minus-3.json
```

当前验收包含 35 项标准库测试。决策引擎枚举全部 `3^5 = 243` 条路径，逐路径对拍实时运行，并确认七种结局均可达。参数实验只修改内存副本，正式案件 JSON 不发生变化。

## 令牌与可选 AI

项目默认离线运行。需要生成新的分歧案卷时，可以在“通信终端”选择 DeepSeek 或 ChatGPT，填入对应服务的 API 密钥并连接。密钥只发送给本机 Python 服务，并保存在服务进程内存中。DeepSeek 默认模型为 `deepseek-chat`，ChatGPT 选项使用 OpenAI API 的 `gpt-4o-mini`。

也可以在启动前配置环境变量。DeepSeek 示例：

```powershell
$env:HISTORIA_AI_ENABLED = "1"
$env:DEEPSEEK_API_KEY = "粘贴你自己的 DeepSeek 令牌"
$env:DEEPSEEK_MODEL = "deepseek-chat"
python server.py
```

ChatGPT 示例：

```powershell
$env:HISTORIA_AI_ENABLED = "1"
$env:HISTORIA_PROVIDER = "openai"
$env:OPENAI_API_KEY = "粘贴你自己的 OpenAI API 密钥"
python server.py
```

通用变量 `HISTORIA_MODEL`、`HISTORIA_BASE_URL`、`HISTORIA_API_KEY` 可以覆盖服务商默认项。令牌只由本地 Python 服务读取，不进入浏览器响应，不写入项目文件，也不要放进截图或 Git。

没有令牌时，页面仍可完整游玩，分歧案卷使用项目内的原创离线演示存档。未命中存档的请求会失败关闭，不会伪造模型结果。

## 目录

```text
index.html                 单文件前端和结果展示
server.py                  本地 HTTP 服务与会话 API
app/decision.py            确定性状态机、证据假设与结局规则
app/timeline.py            提示词身份、存档校验和风险审查
app/ai_provider.py         离线提供方与可选 OpenAI 兼容接口
data/decision_case.json    原创五幕调查案件
data/timeline.json         原创分歧案卷时间线
runs/                      两份原创离线演示存档
prompts/                   实际发给模型的提示词模板
tools/                     离线验收和参数对照工具
tests/                     Python 标准库测试
docs/                      架构、实验、验证和展示材料
```

## 个人贡献边界

本项目使用上游训练营的开源方法和部分工程思路，许可与来源见 [NOTICE.md](NOTICE.md)。本项目新增或重组了原创调查世界、案件数据、状态与结局设计、证据假设校验、AI 配置适配、离线案卷、前端体验、实验工具、自动化测试和展示文档。项目不把上游示例、模型存档或风险规则描述成现实事实。



