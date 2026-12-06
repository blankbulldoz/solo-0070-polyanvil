# 系数砧 PolyAnvil

素数有限域多项式计算引擎，提供十种可独立提交的计算操作、确定性过程证据和可复算凭证。面向需要验证符号计算结果的计算平台工程师。使用 Python 标准库和原生 HTML、CSS、JavaScript。

## 运行

需要 Python 3.10 或更新版本，无第三方依赖。

```sh
python3 -m polyanvil
```

浏览器打开 `http://127.0.0.1:8786`。可以通过环境变量 `POLYANVIL_PORT` 更改服务端口。工作面预置每种算法的样例，可以编辑域特征及 JSON 参数。结果可导出、复算，并与同种运算的结果对照。

系数数组按低次到高次排列，空数组表示零。输入系数归约到 `[0,p)` 并删除尾部零。素数范围 2 至 1009，单输入次数最多 128。计算结果允许更高次数。

API：`GET /anvil/v1/samples` 提供样例。`POST /anvil/v1/run` 接收 `p`、`operation`、`arguments`，返回凭证。`POST /anvil/v1/verify` 接收凭证并完整复算。`POST /anvil/v1/compare` 接收 `left`、`right` 两份凭证。错误返回 422 和说明。操作与参数参见样例。

模约束有两个并列入口：

- `crt`（互素模合并，原接口）：要求各模两两互素、模次数之和 ≤ 128，共享因子时返回 422；其请求规范化、结果与既有凭证保持不变。
- `crt_union`（广义模综合，独立入口；别名 `general_crt`、`crt_general`、`congruence_union`、`union_crt`）：允许模共享非平凡因子与非首一等价模。每项模次数仍 ≤ 128；全部模次数之和不设上限（可超过 128），但最终首一公共模（最小公倍式）次数必须 ≤ 128，否则返回 422。请求形如 `{"constraints":[{"modulus":[...],"residue":[...]}], "division_budget": 可选非负整数}`，也可用独立路由 `POST /anvil/v1/union`（路径别名 `/anvil/v1/crt_union`、`/anvil/v1/general_crt`）。结果有三种确定状态：
  - `solved`：给出最低次标准余式 `residue`、首一公共模 `modulus`、解范围 `solution_space`（全部解为 `R + M·Q`，`Q` 为域上任意多项式），以及每项针对*原始*模的 `congruences` 同余恒等式证据和增量 `merge_steps`；
  - `conflict`：`conflict` 凭据直接给出两个原始下标 `indices`、两项原始模/余式、首一公因式、非零余式与除法/贝祖恒等式；即使矛盾在合并一批相容约束后才暴露，也会回查定位到具体原始对；
  - `budget_exhausted`：除法消项步数预算用尽且尚未判明，带 `budget`/`work` 计量与部分进展，明确区别于已证实无解的 `conflict`。预算按带余除法消项步数计量（扩展欧几里得内部除法同样计数），`null` 或省略表示不限。

凭证仅存于用户浏览器及下载文件，服务无共享可变计算状态。凭证摘要用于内容身份，复算用于验证结果。

## 验证

```sh
python3 -m compileall -q polyanvil examples
python3 -m examples.walk all
python3 -m examples.walk union
python3 -m examples.union_check
python3 -m examples.union_bench
```

`examples.walk` 经真实 HTTP 服务覆盖全部工作流（含 `union` 广义综合的正常、冲突溯源、预算三态与拒绝路径）。`examples.union_check` 是 GF(5) 专项验证：四个二次模构成交错共享因子环、两条等价非首一模、总次数和 160 而公共模 8 次、批次合并后冲突定位原始对 `[2,5]`、预算区分与 40 组随机系统性质核对。`examples.union_bench` 对比 120 条重复约束（模次数和 1200）与 24 个两两互素三次不可约模（和 72）的 gcd/除法步数与墙钟时间，并附朴素两两预检对照。

浏览器中的 JSON 整数请使用 JavaScript 安全整数范围；服务接口可接收更大的整数并在指定域内归约。
