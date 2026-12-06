# 数值与规则实验

## 实验 A：完整决策空间

五幕各三个选择，共有 `3^5 = 243` 条完整路径。`python tools/verify.py` 会枚举所有路径，验证结局可达性、路径总数、两份离线案卷结构和未命中缓存时的失败关闭行为。

实时会话的状态变化与批量枚举逐项对拍。结局规则按列表顺序匹配，因此规则优先级也是案件设计的一部分。

## 实验 B：单参数对照

工具深拷贝正式案件，仅在内存副本中修改指定场景选项的一个状态增量，然后分别枚举基线和实验组。默认输出结局数量变化和每条最终状态或结局发生变化的路径，也可通过 `--output` 导出 JSON。

```powershell
python tools/compare_experiment.py --scene c05 --option B --stat fuel --value -3 --output docs/experiment-fuel-minus-3.json
```

参数表示对原增量的加减。例如 `c05/B` 的 `fuel` 原增量为 `+1`，实验调整 `-3` 后变为 `-2`。报告中的基线和实验组均应有 243 条路径。

## 实验 C：提示词缓存身份

离线档案命中要求节点、玩家原话和完整 system/user 提示词相同。修改提示词后旧样例失配；未启用模型时请求明确返回不可用。

## 实验 D：内容结构和风险提示

反事实内容必须逐个对应原时间线的后续节点，并保持年份、引用和 `推测/虚构` 标签。文本扫描只提示需要复核的数值、设备或协议表达，不作为判断真假或假设对错的依据。

## 复现

```powershell
python -m unittest discover -v
python tools/verify.py --output docs/baseline-verification.json
```
