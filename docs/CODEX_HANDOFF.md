# 交给 Codex 的下一项任务

## 目标
由你亲自向 Codex 驱动一次完整开发闭环：为 Historia 增加“参数化数值对照实验”，但不改变正式游戏数据。

## 操作

```powershell
Set-Location "D:\pi\historia"
git switch -c feat/parameter-experiment
codex
```

将下面任务书完整发给 Codex：

```text
请先阅读 AGENTS.md、README.md、app/decision.py、tools/verify.py 和 docs/EXPERIMENTS.md，再实现一个小型参数对照工具。不要修改正式案件 data/decision_case.json，不实现网页，不接入模型，不安装依赖。

新增 tools/compare_experiment.py：
1. 支持命令行参数 --scene、--option、--stat、--value。
2. 深拷贝正式 case，只修改内存副本中指定选项的 delta。
3. 分别枚举基线与实验组全部 243 条路径。
4. 输出基线/实验组各结局数量与差值。
5. 输出发生 ending_id 或最终 state 变化的具体路径清单。
6. 验证 total 始终为 243。
7. 支持 --output 将结构化 JSON 报告写入指定路径。
8. 参数非法、场景/选项/状态不存在时给出清晰错误并非零退出。
9. 正式 case 对象和 JSON 文件不得被修改。

新增 tests/test_experiment.py：
1. 使用 unittest 和标准库。
2. 覆盖正常对照、非法场景、非法选项、非法 stat、value 非整数、输出 JSON。
3. 验证实验后正式 case 的 delta 不变。
4. 运行 python -m unittest discover -v 和 python tools/verify.py，确保既有测试无回归。
5. 用 --scene s1424 --option B --stat finance --value -3 运行一次实验并报告真实结果。

先给简短实现计划，再修改；完成后列出文件、实际命令和真实输出。不要提交 Git，我会审查后自己提交。
```

## 你的验收动作

```powershell
git status
git diff
python -m unittest discover -v
python tools/verify.py
python tools/compare_experiment.py --scene s1424 --option B --stat finance --value -3 --output docs/experiment-finance-minus-3.json
```

核对：

- 正式 `data/decision_case.json` 无 diff；
- 两次枚举仍为 243；
- 变化路径清单与数量一致；
- JSON 可重新读取；
- 非法输入不会静默成功；
- 全部测试通过。

提交：

```powershell
git add tools/compare_experiment.py tests/test_experiment.py docs/experiment-finance-minus-3.json docs/AI_WORKFLOW.md
git diff --cached
git commit -m "feat: add parameterized decision regression experiments"
git switch main
git merge --no-ff feat/parameter-experiment
```

如果测试失败，不要提交；把真实错误继续交给 Codex 修复，或记录到 `AI_WORKFLOW.md`。
