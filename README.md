# 系数砧 PolyAnvil

素数有限域多项式计算引擎，提供九种可独立提交的计算操作、确定性过程证据和可复算凭证。面向需要验证符号计算结果的计算平台工程师。使用 Python 标准库和原生 HTML、CSS、JavaScript。

## 运行

需要 Python 3.10 或更新版本，无第三方依赖。

```sh
python3 -m polyanvil
```

浏览器打开 `http://127.0.0.1:8786`。可以通过环境变量 `POLYANVIL_PORT` 更改服务端口。工作面预置每种算法的样例，可以编辑域特征及 JSON 参数。结果可导出、复算，并与同种运算的结果对照。

系数数组按低次到高次排列，空数组表示零。输入系数归约到 `[0,p)` 并删除尾部零。素数范围 2 至 1009，单输入次数最多 128。计算结果允许更高次数。

API：`GET /anvil/v1/samples` 提供样例。`POST /anvil/v1/run` 接收 `p`、`operation`、`arguments`，返回凭证。`POST /anvil/v1/verify` 接收凭证并完整复算。`POST /anvil/v1/compare` 接收 `left`、`right` 两份凭证。错误返回 422 和说明。操作与参数参见样例。

凭证仅存于用户浏览器及下载文件，服务无共享可变计算状态。凭证摘要用于内容身份，复算用于验证结果。

## 验证

```sh
python3 -m compileall -q polyanvil examples verification
python3 -m examples.walk all
```

验证入口使用真实 HTTP 服务、临时监听端口及合成输入，覆盖正常和拒绝路径。十一条生产工作流（`examples/walk.py`）保持为服务级冒烟与拒绝路径检查；`verification/` 是本次新增、面向三类代数运算的独立正确性验证套件（全量约 77 秒，标准库 only）。

针对带余除法、扩展公因式、余式幂另有一套**独立正确性验证套件**（只依赖标准库，不改动服务代码）：

```sh
python3 -m verification.runner all          # 全量：GF(2)/GF(3) 全小次数空间 229150 格 + GF(5) 近 128 次边界 + 10 个缺陷变异 + HTTP
./run_verification.sh all                    # 等价的 shell 入口（可从任意目录调用）
python3 -m verification.runner all --quick   # 约 3 秒冒烟档
python3 -m verification.runner matrix       # 打印覆盖矩阵计数与验证预算
python3 -m verification.runner locate --case case.json   # 把失败输入定位到具体代数约束
```

它不重跑被测算法比对凭证，而是直接核验声明的代数关系（`a=bq+r` 与 `deg r<deg b`、`g|a/g|b` 与 `ua+vb=g` 及穷举最大性、二进制前缀同余链与终值链接），并以变异负控证明能分别查出「恒等式成立但余式次数错误」「公因式可整除但非最大」「幂前缀错误而终值碰巧正确」三类问题；零输入、非首一除式、可约模均在组合矩阵中。覆盖边界、预算计数与失败证据见 `verification/README.md` 与每次运行生成的 `verification/reports/VERIFICATION_REPORT.md`。

浏览器中的 JSON 整数请使用 JavaScript 安全整数范围；服务接口可接收更大的整数并在指定域内归约。
