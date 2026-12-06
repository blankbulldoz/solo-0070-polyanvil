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

## 高阶点约束

`hermite` 接收 `degree`（次数上限 0 至 128）与 `observations`（1 至 256 条记录）。每条记录 `{x, order, value}`（或三元数组 `[x, order, value]`）表示在归约后的坐标 `x` 处，展开式 `P(x + T) = Σ D_k T^k` 中 `T^order` 的系数须等于 `value`。该系数是 Hasse 导数 `D_k = Σ_i C(i,k) a_i x^(i-k)`，不是普通导数除以 `k!`；特征小于阶数时阶乘不可逆，只能用前者。同一归约坐标的多条记录可以给不同阶，中间阶允许缺失，重复记录不会改变解集。

结果 `status` 为 `unique`、`multiple` 或 `inconsistent`：

- `unique` / `multiple` 给出 `poly`（低次到高次、已规范化）、`degree`、`rank`、`dimension` 与逐条 `checks`（每条的 `index`、归约后 `x`、`order`、`value`、由结果复算的 `derived` 和 `holds`），可直接对回原记录。`multiple` 的 `freedom` 每项含一个 `column`、单位向量的自由方向 `vector` 与在全部观测上的零残差 `residues`，把它的任意域倍数加到 `poly` 得到的 `partner` 同样满足全部观测，`dimension` 即自由参数个数。
- `inconsistent` 给出 `weights`（按原始记录顺序的权重，未涉及的记录为 0）与 `terms`（只列非零项）。其 `functional` 为把各记录系数行按这些权重线性组合得到的行（零多项式），`residue` 为按同一权重组合观测值得到的域元素；它非零，故权重组合给出矛盾。`support` 列出涉及记录的序号。

一阶齐次记录（全部 `order` 为零且归约后坐标互异）与既有点值插值等价：`degree` 取点数减一时二者给出同一多项式。

凭证仅存于用户浏览器及下载文件，服务无共享可变计算状态。凭证摘要用于内容身份，复算用于验证结果。

## 验证

```sh
python3 -m compileall -q polyanvil examples
python3 -m examples.walk all
```

验证入口使用真实 HTTP 服务、临时监听端口及合成输入，覆盖正常和拒绝路径，其中包括高阶点约束的唯一、多解、无解、归约后坐标重合、中间阶缺失与特征为 2 的例子。自动化测试套件留待后续独立工作，目前不包含测试目录。

浏览器中的 JSON 整数请使用 JavaScript 安全整数范围；服务接口可接收更大的整数并在指定域内归约。
