# 系数砧 PolyAnvil

素数有限域多项式计算引擎，提供九种可独立提交的计算操作、确定性过程证据和可复算凭证。面向需要验证符号计算结果的计算平台工程师。使用 Python 标准库和原生 HTML、CSS、JavaScript。

## 运行

需要 Python 3.10 或更新版本，无第三方依赖。

```sh
python3 -m polyanvil
```

浏览器打开 `http://127.0.0.1:8786`。可以通过环境变量 `POLYANVIL_PORT` 更改服务端口。工作面预置每种算法的样例，可以编辑域特征及 JSON 参数。结果可导出、复算，并与同种运算的结果对照。

系数数组按低次到高次排列，空数组表示零。输入系数归约到 `[0,p)` 并删除尾部零。素数范围 2 至 1009，单输入次数最多 128。计算结果允许更高次数。

### 点值插值的含错候选模式

`interpolate` 的参数为 `{"points":[[x,y],...]}` 时，语义与基线完全一致：归约后横坐标必须互异，输出次数严格小于点数的唯一插值多项式、Newton 修正证据与全点核对。

当参数额外给出限制时进入有界候选搜索（仍先做坐标归约与互异校验）：

- `max_degree`：候选多项式最高次数，整数 `0–128`；不填时取 `n-1`（通常插值次数界）。
- `max_errors`：允许与观测值不一致的点数，整数 `0–n`；不填时为 `0`（要求全对）。
- `budget_ticks`：确定性搜索预算（tick 为一次 Horner 系数步或等价域内循环），`256–20000000`；不填时用默认 `2000000`。同一参数的提交计算量有上界，且结果逐位可复现。

结果 `result.status` 取值：

- `unique`：恰有一个候选。顶层给出 `poly`、`mismatch_points`（实际不一致点的序号、x、观测 y、候选期望 y）与 `check`；`proof.kind` 为 `root_count_bound`（当 `n >= max_degree + 2*max_errors + 1` 时根计数判据直接保证唯一）或 `exhaustive_coverage`。
- `multiple`：完备枚举发现至少两个不同候选，`candidates` 给出按固定顺序发现的前 8 组（每组含多项式、不一致点与独立交叉核对），`candidate_count` 为精确总数（`candidate_count_exact=true`）。
- `none`：覆盖性枚举走完整个候选空间且零候选，`proof` 记录生成器、子集/补全总数、实查数与覆盖论证，作为可信判定依据。
- `budget_limited`：tick 预算先耗尽，`proven=false`、`search_exhausted=false`、`candidate_count_exact=false`（`candidate_count` 仅为已发现数）；已找到并核对的候选全部保留在 `candidates` 中，绝不把未完成搜索说成唯一或无解。

搜索策略按输入自动选择并记录在 `result.strategy`：强约束区（`n-max_errors >= max_degree+1`）在 `C(n,max_degree+1)` 锚点子集与 `Σ C(n,e)` 错误子集之间取估计更小者；弱约束区枚举 `n-max_errors` 点锚集的仿射补全 `q_A + L_A·t`（`deg t <= max_degree-(n-max_errors)`）。所有候选都经独立求值实现二次核对。

工作面（浏览器）在选择“点值插值”后显示最高次数、允许错误点数与搜索预算三个输入框及八个场景按钮；修改输入框会同步 JSON，修改 JSON 也会回填输入框，结果按候选卡片渲染不一致点表格与证据。

验证：

```sh
python3 -m examples.robust_cases   # 四类输入 + 无解 + 预算受限，含断言与中文报告
```

该脚本覆盖 GF(7) 三点/次数界 5 点数不足致 343 个多解、GF(11) 八点两错恢复真多项式并定位不一致点、24 样本低错误预算（25 个错误子集假设即由根判据定唯一）、4 样本高错误预算（37 个候选的多解）、无解覆盖判定，以及大组合空间预算耗尽但保留候选的取舍对照；所有场景都经过凭证复算。

API：`GET /anvil/v1/samples` 提供样例（含 `interpolate_ambiguous`、`interpolate_noisy_gf7`、`interpolate_noisy`、`interpolate_many_low_errors`、`interpolate_few_many_errors`、`interpolate_none`、`interpolate_budget` 等含错场景）。`POST /anvil/v1/run` 接收 `p`、`operation`、`arguments`，返回凭证。`POST /anvil/v1/verify` 接收凭证并完整复算。`POST /anvil/v1/compare` 接收 `left`、`right` 两份凭证。错误返回 422 和说明。操作与参数参见样例。

凭证仅存于用户浏览器及下载文件，服务无共享可变计算状态。凭证摘要用于内容身份，复算用于验证结果。

## 验证

```sh
python3 -m compileall -q polyanvil examples
python3 -m examples.walk all
python3 -m examples.robust_cases
```

验证入口使用真实 HTTP 服务、临时监听端口及合成输入，覆盖正常和拒绝路径；`examples.robust_cases` 另以服务入口和凭证复算验证含错插值的多解、唯一、无解与预算受限四类结论。自动化测试套件留待后续独立工作，目前不包含测试目录。

浏览器中的 JSON 整数请使用 JavaScript 安全整数范围；服务接口可接收更大的整数并在指定域内归约。
