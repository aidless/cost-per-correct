# 五问：cost-per-correct（2026-12-04）

题面：`.agent-memory/prompts/five-questions.md`。本轮改动：三条输入边界修复（`0783b4a`）+ ruff 自动修复（`85e9dba`）。
底物：`git log -1 --oneline` → `0783b4a fix(core): 挡掉 NaN 正确率、负 token 数、bool 正确率`；`git status --porcelain` → 空。

## verifier（本轮实跑）

- `python3 -m pytest -q` → `24 passed in 0.08s`（原 20，新增 4）。
- `PYTHONPATH=src python3 -m costpercorrect.cli examples.json` → `winner: composite (最贵可判方案 / 胜方 = 14.32×)`，端到端 `0.06s`。
- `git ls-files "*.py" | xargs wc -l` → `875` 行；`ruff check .` → `Found 2 errors`（修前 7）。
- 三条边界修前后对照（同一 `python3 - <<PY` 探针）：
  - 修前 `accuracy=NaN` → `{'cost_per_correct': nan, 'verdict_basis': 'computed'}`；修后 `ValueError: b: accuracy 必须有限，收到 nan`。
  - 修前 `tokens_in=-5` → `{'cost_per_task': 1.999995, 'verdict_basis': 'computed'}`；修后 `ValueError: 步骤 tokens_in 不能为负`。
  - 修前单体型 `accuracy=True` → 通过（`float(True)=1.0`）；修后 `ValueError: accuracy 必须是数值，收到 True`。

## 第 1 条：性能 100 倍

**不采纳。** 基线：整份 `examples.json` 端到端 `0.06s`（含 Python 启动），核心是几十次浮点乘除。100 倍 = 0.6ms，低于解释器启动。真实耗时在**读模型价格表的准确性**（`fixtures.ai-club-model-prices-2026-11-23.csv` 的逐字段校验），不在算力；那张表错了，快 100 倍也只是更快地给错答案。

## 第 2 条：删掉一半代码

**不采纳。** 875 行里：`core.py` 是口径本体（验证/链正确率/成本账/对比判决），`cli.py` 是渲染，`tests/` 3 个文件是口径的复算断言（含 CSV 逐字段交叉核对 `test_ai_club_fixture.py`）。删一半只能删断言或删字段校验，都是题面第 2 条禁止的“缩功能”。ruff 仅 2 条风格项，无死代码证据。

## 第 3 条：边界与漏洞

本轮实测表（修前 → 修后）：

| 类 | 修前行为 | 修后行为 |
|---|---|---|
| `accuracy = NaN` | 与 `0<=x<=1` 比较恒 False → 通过，`cost_per_correct=nan` 且 `verdict_basis="computed"` | `ValueError: 必须有限` |
| `accuracy = inf` | 区间检查已拦住（`越界 inf`） | 不变 |
| `tokens_in = -5` | 靠 `tokens_out` 把总成本拉回正区 → 通过，成本账被污染 | `ValueError: 步骤 tokens_in 不能为负` |
| 单体型 `accuracy = True` | `float(True)=1.0` → 通过（chain 形态一直拒绝 bool，两路不一致） | 先验类型再转 float → `ValueError: 必须是数值` |
| `accuracy = 0` | `cost_per_correct=None` + `verdict_basis="accuracy_zero"`，排除出胜负（不折成“无穷贵”） | 不变——这是正确设计，已由测试钉住 |
| 空 `steps` | `ValueError: steps 为空` | 不变（fail-closed） |
| 缺价格字段 | `ValueError: 步骤缺字段 price_in_per_1m` | 不变 |
| 负总成本 | `ValueError: 步骤成本为负` | 不变 |
| `chain_accuracy([])` | 返回 `1.0`（空乘积） | 记录为**已知语义**：`option_cost_per_correct` 不会走到空链（空 `steps` 先抛），直接调用纯函数时 1.0 是数学恒等元，不修，写进待办加注释 |

## 第 4 条：无限时间重审

**核心不动。** 最贵的决定：**用“成本 / 正确率”而不是“成本 / token”做判决**，并对 `accuracy=0` 返回 unavailable 而非无穷大。这是全仓最贵的决定，因为它决定“证据缺失 ≠ 最差方案”的边界；代价是调用方要处理 `None`，收益是不会把没跑成功的方案排成最贵。

若重做：会把 `verdict_basis` 升级成枚举 schema（现在三种字符串：`computed` / `accuracy_zero` / `accuracy_below_floor`），并让 CLI 对未知 basis 报错而不是渲染。迁移成本一次 schema，回滚点删校验。

## 第 5 条：打磨

1. `ruff` 剩 2 条：`TRY004`（`raise ValueError` 用于类型检查）与一处风格项；前者是设计选择（对外只暴露 ValueError），**裁决：保留并加 `noqa` 理由**。→ 待办。
2. `chain_accuracy([])` 的 1.0 语义未写进 docstring：补一句“空链是恒等元，正常调用路径不可达”。→ 待办。
3. CI 存在（`.github/workflows/`），已闭合。

## 待办 / 未做

- [ ] `chain_accuracy` 空链语义写进 docstring。
- [ ] 2 条 ruff 余项加 `noqa` 理由。
- 未测量：超大方案数（千级）性能——当前示例为个位数方案，不冒充已验。

## 一句话

**最值得先做的是把 `verdict_basis` 枚举化**——它是这个仓对外输出的“判决理由”，现在还是自由字符串。
