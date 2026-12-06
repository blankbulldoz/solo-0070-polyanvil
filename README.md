# 系数砧 PolyAnvil

素数有限域多项式计算引擎，提供九种可独立提交的计算操作、确定性过程证据和可复算凭证。面向需要验证符号计算结果的计算平台工程师。使用 Python 标准库和原生 HTML、CSS、JavaScript。`evaluate` 在单条求值之外还接受分组批次：一批多项式在同一组坐标上联立求值，按优先级在乘加预算和中间系数上限内整组交付。

## 运行

需要 Python 3.10 或更新版本，无第三方依赖。

```sh
python3 -m polyanvil
```

浏览器打开 `http://127.0.0.1:8786`。可以通过环境变量 `POLYANVIL_PORT` 更改服务端口。工作面预置每种算法的样例，可以编辑域特征及 JSON 参数。结果可导出、复算，并与同种运算的结果对照。

系数数组按低次到高次排列，空数组表示零。输入系数归约到 `[0,p)` 并删除尾部零。素数范围 2 至 1009，单输入次数最多 128。计算结果允许更高次数。

API：`GET /anvil/v1/samples` 提供样例。`POST /anvil/v1/run` 接收 `p`、`operation`、`arguments`，返回凭证。`POST /anvil/v1/verify` 接收凭证并完整复算。`POST /anvil/v1/compare` 接收 `left`、`right` 两份凭证。错误返回 422 和说明。操作与参数参见样例。

凭证仅存于用户浏览器及下载文件，服务无共享可变计算状态。凭证摘要用于内容身份，复算用于验证结果。

### 分组批次求值

`operation` 仍为 `evaluate`。请求只带 `poly` 与 `xs` 时为原单条求值，含义不变；改带 `groups` 与 `budget` 时为批次：

```json
{"xs":[...], "groups":[{"label":"g0","priority":3,"polynomials":[[1,2,3],[4,5]]}, ...],
 "budget":{"mul_add":260000,"retained":4000}}
```

- 同一组必须整组交付：一组内每条多项式都会在全部归约后坐标上求出点值，缺一条则整组不出。
- 坐标按域归约，重复坐标保留原请求顺序与位置，行仍有 128 行而点数按互异归约值计算。
- 优先级高的组先服务；同档内尽量多交付完整组，同数时取总代价更小、请求序更靠前者。先到的低优先级组只能影响其后的档。
- 乘加预算按霍纳求值计：每条多项式的每个系数、每个互异归约坐标算一次乘加。中间系数上限是单组同时保留的系数格、每点累加器与每点结果格之和（组按组峰值，不累加）。
- 状态取值：`delivered`（整组交付，附 `evidence_id` 与 `xs`、`polynomials`、`rows` 凭证）、`invalid`（该组输入非法，附原因）、`insufficient_budget`（单项预算已证实小于该组所需）、`incomplete`（当前未完成）。半组不会以 `delivered` 出现。
- 结果附 `delivery_order`、`counts`、`coordinates` 与 `work`（`mul_add_used`、`retained_peak` 等），凭证仍由 `seal` 冻结，可原样复算。

可复跑的两类生成批次（固定种子，各两档预算）在 `examples/batches.py`：

```sh
python3 -m examples.batches            # 打印四份可提交的请求
python3 -m examples.walk batch         # 通过真实 HTTP 复核
```

## 验证

```sh
python3 -m compileall -q polyanvil examples
python3 -m examples.walk all
```

验证入口使用真实 HTTP 服务、临时监听端口及合成输入，覆盖正常和拒绝路径。自动化测试套件留待后续独立工作，目前不包含测试目录。

浏览器中的 JSON 整数请使用 JavaScript 安全整数范围；服务接口可接收更大的整数并在指定域内归约。
