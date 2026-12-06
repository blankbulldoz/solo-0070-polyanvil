# 系数砧 PolyAnvil

素数有限域多项式计算引擎，提供十种可独立提交的计算操作、确定性过程证据和可复算凭证。面向需要验证符号计算结果的计算平台工程师。使用 Python 标准库和原生 HTML、CSS、JavaScript。

## 运行

需要 Python 3.10 或更新版本，无第三方依赖。

```sh
python3 -m polyanvil
```

浏览器打开 `http://127.0.0.1:8786`。可以通过环境变量 `POLYANVIL_PORT` 更改服务端口。工作面预置每种算法的样例，可以编辑域特征及 JSON 参数。结果可导出、复算，并与同种运算的结果对照。

系数数组按低次到高次排列，空数组表示零。输入系数归约到 `[0,p)` 并删除尾部零。素数范围 2 至 1009，单输入次数最多 128。计算结果允许更高次数。

递推恢复（`recurrence`）从有限连续样本恢复齐次线性递推 `s_{n+k}=c_0 s_n+...+c_{k-1}s_{n+k-1}`。参数为 `train`（训练前缀，1 至 1024 个整数）、`holdout`（随后的留出样本段，1 至 1024 个整数）、`max_order`（1 至 128），可选 `target`（不小于训练+留出总长的绝对下标，预测该远处位置）与 `budget`（逐个物化候选关系的预算，默认 64，上限 4096）。结果给出 `status`：`no_relation`（界内不存在关系）、`unique`（最低阶关系唯一）或 `multiple`（同一最低阶存在多组相容关系）；先对训练前缀逐阶高斯消元得到精确候选空间，再把每条留出样本作为线性约束筛选**全部**最低阶候选（而非抽查一组），并在 `holdout_screen.verdicts` 中给出每组候选的逐条残差与排除位置。若留出排除了训练最低阶的全部候选，会精确证明交集为空并自动向更高阶升阶（`escalation`）。指定 `target` 时复用余式幂 `x^T mod R_c(x)` 计算远期预测，`prediction` 区分全部相容候选同值（`determinate: true`）与存在不同值（`false`，`witnesses` 给出两组具体关系、余式与二进制前缀证据）；候选空间超过 `budget` 时 `analysis_state` 为 `undetermined`，但解空间维数与分类仍由精确消元给出。

API：`GET /anvil/v1/samples` 提供样例。`POST /anvil/v1/run` 接收 `p`、`operation`、`arguments`，返回凭证。`POST /anvil/v1/verify` 接收凭证并完整复算。`POST /anvil/v1/compare` 接收 `left`、`right` 两份凭证。错误返回 422 和说明。操作与参数参见样例。

凭证仅存于用户浏览器及下载文件，服务无共享可变计算状态。凭证摘要用于内容身份，复算用于验证结果。

## 验证

```sh
python3 -m compileall -q polyanvil examples
python3 -m examples.walk all
python3 -m examples.walk recurrence
python3 -m examples.recurrence_demo
python3 -m unittest discover -s tests -v
```

验证入口使用真实 HTTP 服务、临时监听端口及合成输入，覆盖正常和拒绝路径。`examples/walk.py recurrence` 与 `examples/recurrence_demo.py` 专门验证低特征下多个同阶候选、全零前缀、留出样本排除部分候选、多相容候选的远期同值/异值及具体关系证据、预算未判定、无关系与升阶；`tests/test_recurrence.py` 用独立全系数枚举预言机对数百组随机小序列交叉核对。自动化测试目录目前仅含递推恢复套件，其余操作仍由限量生产工作流验证。

浏览器中的 JSON 整数请使用 JavaScript 安全整数范围；服务接口可接收更大的整数并在指定域内归约。
