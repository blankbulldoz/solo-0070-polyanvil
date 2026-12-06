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
python3 -m compileall -q polyanvil examples
python3 -m examples.walk all
python3 -m examples.evidence
```

验证入口使用真实 HTTP 服务、临时监听端口及合成输入，覆盖正常和拒绝路径。`examples/evidence.py` 演示计算状态、证据收集与操作层的边界：同一套内核在不同调用范围内实际收集的记录及节省的中间空间。自动化测试套件留待后续独立工作，目前不包含测试目录。

浏览器中的 JSON 整数请使用 JavaScript 安全整数范围；服务接口可接收更大的整数并在指定域内归约。
