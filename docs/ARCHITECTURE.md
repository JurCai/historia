# 架构与数据流

## 1. 设计目标

Historia 将“游玩”和“生成”拆开：玩家结论是否成立由确定性代码负责，模型只可在未来承担叙事表达。任何生成内容都不能覆盖真实资料的身份。

## 2. 决策数据流

```text
POST /api/decision/start
  → 创建内存会话与初始状态
  → public_scene() 删除选项 delta

POST /api/decision/choose
  → 校验会话、步骤与选项
  → apply_choice() 累加并按 0—12 截断
  → 第五幕后按 rules 顺序匹配首个结局
  → final_result() 生成解释与 replay_fingerprint
```

结局规则是有优先级的有序列表。例如财政不高于 2 会先进入“国库空虚”，不会继续匹配较正面的结局。批量枚举与实时 API 使用同一套 `apply_choice` 语义和 `decide`，测试逐项比较 243 条路径，避免两套规则漂移。

## 3. 时间线数据流

```text
节点 + 用户原话
  → 从 timeline.json 与 prompts/ 构建实际 system/user 提示词
  → 同时匹配节点、原话、完整提示词
      ├── 命中：返回上游存档的深拷贝，cached=true
      └── 未命中：调用 provider.generate_timeline()
                    ├── OfflineProvider：明确抛出不可用
                    └── OpenAICompatibleProvider：请求并解析 JSON
  → 校验后续节点数量、年份、ref、推测标签
  → 运行确定性文本风险标记
  → 计算 SHA-256 回放身份并返回
```

提示词或时间线内容变化会导致完整提示词不再相等，因此旧存档不会被错误标记为新提示词的实验结果。

## 4. AI 与密钥边界

- 密钥只从服务端环境变量读取；
- `/api/health` 和 `/api/bootstrap` 只返回模式与模型名，不返回 base URL 或 key；
- 浏览器不提供自由代理地址；
- 默认绑定 `127.0.0.1`，不是公网服务；
- 在线输出需通过结构和标签校验，但该校验不等于事实核查。

## 5. 存档

决策存档包含 case 版本、路径、每幕前后状态、规则、分数、指纹和 `ai_involved_in_verdict=false`。时间线响应保留用户原话、模型、生成时间、提示词、下游节点、风险审查与指纹。

## 6. 有意的简化

内存会话、单案例和两份固定存档是为了让第一份作品可展示、可测试、可交接。它们不是生产级并发、持久化或历史事实验证方案。
