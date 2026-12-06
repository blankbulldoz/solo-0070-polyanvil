# PolyAnvil 独立正确性验证套件（`verification/`）

本目录是为「带余除法 `divide`、扩展公因式 `gcd`、余式幂 `power`」三个工作流
新补的一套**独立、可重复执行**的正确性验证。它不修改 `polyanvil/` 服务代码，
保留并复用现有 `examples/walk.py` 生产工作流；验证方自带一套独立的
GF(p)[x] 关系核验与预言机（`indalgebra.py`，不导入被测的
`algebra/divide.py`、`algebra/gcd.py`、`algebra/power.py`、
`algebra/quotient.py`）。

## 为什么需要它

现有 `POST /anvil/v1/verify` 的做法是「从规范请求重跑同一套算法，完整比对
凭证」。这能发现凭证被篡改或确定性不一致，但**重算与生产共用同一套算法**：
若算法或证据组织存在语义错误（例如恒等式成立却给出未归约余式、返回一个能
整除但不是最大的公因式、前缀轨迹错误而终值碰巧正确），同源复算无法提供独立
判断。本套件的判据直接核验产物所**声明的代数关系**，并在小域上做无遗漏枚举、
在 GF(5) 大次数边界上做构造案例与独立第二实现交叉。

## 运行入口

在仓库根目录（`/workspace`）执行，仅需 Python 3.10+ 标准库：

```sh
python3 -m verification.runner all            # 全量：穷举 + GF(5) 边界 + 变异 + HTTP
python3 -m verification all                    # 等价写法（经 verification/__main__.py）
./run_verification.sh all                     # 根目录 shell 包装，可从任意目录调用
python3 -m verification.runner all --quick     # 快速冒烟档（约 3 秒，1.3 万格）
python3 -m verification.runner exhaustive     # 仅 GF(2)/GF(3) 完整覆盖域
python3 -m verification.runner boundary        # 仅 GF(5) 近 128 次边界
python3 -m verification.runner mutations       # 仅三类缺陷变异负控
python3 -m verification.runner http            # 仅真实 HTTP 服务抽样
python3 -m verification.runner matrix          # 打印矩阵计数与预算常量（不执行）
```

退出码：`0` 全部通过；`1` 有真实失败或变异漏检；`2` 用法/案例文件错误。

产物写入 `verification/reports/`：

- `verification-report.json`：机器可读总报告（预算对照、每 lane 计数、约束
  计数、全部失败证据）；
- `VERIFICATION_REPORT.md`：人读报告，含矩阵表、边界构造依据、变异检出表、
  覆盖边界结论与约束目录；
- `mutation-evidence.json`：每个变异的预期/实际约束、首个断裂步与定位证据、
  旧凭证复算 lane 的反应；
- `failures/failure-*.json`：真实 lane 失败时的完整请求与判定报告。

把一个失败输入缩到具体代数约束：

```sh
# 案例文件形态：{"p":3,"operation":"divide","arguments":{...},"result":{...}}
python3 -m verification.runner locate --case case.json
# 也接受完整凭证 JSON 或 reports/failures/failure-*.json；加 --json 输出机读报告
```

`locate` 对每个约束给出 PASS/FAIL、约束编号、代数含义与证据（首个不一致系数
下标、次数对比、断裂的前缀步号等），并以退出码反映是否通过。

`verification/cases/` 内置三个从真实服务正确产物变异生成的 canonical 失败
案例，可直接复验定位能力（每个文件带 `_evidence.expected_constraints`）：

```sh
python3 -m verification.runner locate --case verification/cases/m1-divide-identity-holds-remainder-degree-wrong.json
python3 -m verification.runner locate --case verification/cases/m2-gcd-divides-but-not-maximal.json
python3 -m verification.runner locate --case verification/cases/m3-power-prefix-wrong-final-correct.json
```

三者分别在 `DIV_REMAINDER_BOUND`（deg r=deg b=1 的最小越界）、
`G_MAXIMAL_ENUM`（声明 deg1、枚举最大 deg2 并点名真 gcd）、
`P_PREFIX_CHAIN`+`P_FINAL_LINK`（第 5 条前缀断裂且与终值脱链）处定位。

## 判据（约束编号见 `checks.py` 的 `CONSTRAINT_CATALOG`）

### 带余除法 `divide`

- `DIV_IDENTITY`：用验证方自己的卷积逐系数核验 `a = b·q + r`——**不重算 q**。
- `DIV_REMAINDER_BOUND`：独立核验 `deg r < deg b`（零余式次数记 −1）。
  这是捕获「恒等式成立但余式次数错误」的专用判据：`b·q+r=a` 只保证分解
  存在，不保证 r 是规范余式。
- `DIV_CANONICAL` / `DIV_SHAPE`：系数归约、删尾零、字段完整。
- `DIV_REPORTED_FLAGS`：服务自报 `identity`/`remainder_bound` 必须与独立判定
  一致（被篡改产物上的旧标志不会自动更新）。
- `DIV_TRACE_SIGNATURE` / `DIV_TRACE_DEGREE`：步骤 `(power_offset, factor)`
  与商的非零系数降序位置一一对应，`remaining_degree` 与独立消项轨迹逐点一致。

### 扩展公因式 `gcd`

- `G_MONIC`：非零 gcd 最高系数为 1；`G_ZERO_PAIR_CONTRACT`：两零返回零。
- `G_DIVIDES_A` / `G_DIVIDES_B`：用自检除法判定 `g|a`、`g|b`。
- `G_BEZOUT`：逐系数核验 `u·a + v·b == g`。该恒等式连同整除性在数学上
  **单独蕴含最大性**（任何公因式 d 都整除线性组合 g），对任意次数域都是
  证明级判据。
- `G_TRACE_CHAIN` / `G_TRACE_FINAL`：欧几里得历史每条满足
  `left = q·right + r` 且余式越界检查成立，链末端首一余式等于声明 gcd。
- `G_MAXIMAL_ENUM`（GF(2)/GF(3) 穷举层）：枚举域内**全部首一公因式**
  （数量有限、无遗漏），要求声明 g 次数最大且每个枚举公因式都整除 g。
  这是不依赖服务返回的 u/v 见证的独立最大性证明，专门识别
  「能整除但并非最大」。
- `G_MAXIMAL_ORACLE`（GF(5) 边界层）：验证方自带的**递归**欧几里得
  （与服务的迭代扩展写法不同）给出第二意见。

### 余式幂 `power`

- `P_BITS`：步骤位序列与 `exponent` 的二进制展开逐位一致。
- `P_RESIDUE_BOUND` / `P_CANONICAL`：最终与每条前缀余式都规范且
  `deg < deg m`。
- `P_PREFIX_CHAIN`：对每条前缀 k 核验局部同余
  `R_k ≡ R_{k-1}² · base^{bit_k} (mod m)`，`R_{-1}=1`；
  每个转移用一次**自检除法**同时取得规范余式与同余商。链在首个断裂步停止，
  因此中间前缀被篡改时直接定位到步号与期望/实际余式。
- `P_FINAL_LINK`：`e>0` 时 `result.residue == steps[-1].residue`；
  `e=0` 时轨迹为空且 residue 为单位元 `(1,)`。这是捕获
  「前缀错误而最后结果碰巧正确」的关键链接。
- `P_ORACLE_FINAL`：验证方独立的 LSB 二进制模幂（与服务 MSB 前缀循环
  不同代码路径）复算终值。
- `P_DIRECT_PREFIX`（小指数穷举层）：对指数集 E_CORE 的每个二进制前缀，
  用最直白的重复乘 `base^prefix mod m` 逐前缀直算并与证据比对（第三套
  计算风格）。

## 覆盖域与边界（预算可复核）

矩阵常量与计数公式在 `matrix.py` 的 `exhaustive_lanes()` / `BUDGET`；
`python3 -m verification.runner matrix` 可随时复算：

| lane | 域 | 次数界 | 操作 | 格数 |
|---|---|---|---|---|
| gf2-d5-divide | GF(2) | ≤5（64 个多项式） | divide 全对（含 64 个 b=0 拒绝格） | 4 096 |
| gf2-d5-gcd | GF(2) | ≤5 | gcd 全对 + 枚举最大性 | 4 096 |
| gf2-d5-power | GF(2) | ≤5 | (base × 正次数模 62 个) × 10 指数 | 39 680 |
| gf3-d4-divide | GF(3) | ≤4（243 个多项式） | divide 全对（含 243 个 b=0 拒绝格） | 59 049 |
| gf3-d4-gcd | GF(3) | ≤4 | gcd 全对 + 121 个首一候选内穷举 | 59 049 |
| gf3-d3-power | GF(3) | ≤3（81 个多项式） | (base × 78 个模) × 10 指数 | 63 180 |

合计 **229 150** 个穷举格（预算上限 260 000；声明总耗时预算 420s，
各 lane 另有分项预算；报告记录实测耗时与预算判定）。

构造依据：

- 规范多项式与 `F_p^(D+1)` 系数向量通过「尾部补零/修剪」双射，所以
  `p^(D+1)` 个多项式无遗漏、无重复；
- 首一多项式数量为 `Σ_{k=0}^D p^k`；任意非零公因式都有唯一首一相伴元，
  整除性在非零数乘下不变，故枚举首一候选即覆盖全部公因式类；
- 指数集 `E_CORE=(0,1,2,3,4,7,8,15,16,31)` 覆盖 e=0 单位元、单前导 1、
  零位长串（2/8/16）、全 1 位串（3/7/15/31）与小连续值；最大前缀 31，
  使逐前缀重复乘成本可忽略；53 位指数边界在 GF(5) lane 覆盖。

组合条件进入矩阵的方式（报告 `required_tag_coverage` 与各 lane
`tag_counts` 给出计数）：

- **零输入**：枚举天然包含 `a=()` 的全部除法对、`b=()` 拒绝格、
  `(0,b)/(a,0)/(0,0)` 公因式对、`base=()` 的全部幂格；GF(5) 另钉
  零被除数/两零/零底 e=0 案例；
- **非首一除式**：GF(2) 首系数只能为 1，故非首一组合由 GF(3) 全枚举
  （首系数 2 大面积出现于除式与模）和 GF(5) 显式非首一 128 次除式/模/
  输入承担；
- **可约模**：枚举包含域内全部模（可约者自然在列，套件还用首一因子枚举
  统计 `reducible_modulus` 计数并要求非零）；GF(5) 边界模由
  `product_of_known_factors()` 用固定因子表精确构造到 128 次
  （64 线性 + 32 二次等），因子表写入案例 `construction` 证据；
- 另有底与模共享因子的 GF(5) 幂案例（模幂不要求互素）。

GF(5) 边界 lane 共 16 个案例（`matrix.boundary_cases()`），全部贴近服务
输入硬上限 `MAX_DEGREE=128` 与指数上限 `2^53-1`：精确整除的
128 次乘积（非首一 b）、双 128 次随机对、零输入大除式、已知因子积的
可约/非首一除式；共享 64 次已知 G 的 gcd 构造（A/B 用固定 LCG 种子并经
独立 gcd 认证互素）、非首一输入、`gcd(0,128 次)`、随机满次数对；
`e=2^53-1`（53 个 1）与 `e=2^52`（52 个纯平方步）的 128 次可约/非首一
模幂、零底 e=0、共享因子、固定种子随机大指数。

## 三类缺陷的分离检出（变异负控）

`mutations.py` 从**真实服务的正确产物**出发构造 10 个变异夹具，`mutations`
lane 同时要求：源结果本身全部通过（阳性对照）、每个变异被指定约束捕获、
指定的「不应被破坏」约束仍通过、旧凭证复算对篡改凭证返回 422/不符。

| 缺陷类别 | 夹具 | 关键检出约束 | 区分度证据 |
|---|---|---|---|
| 恒等式成立但余式次数错误 | M1 自洽错误分解 `r'=r+b·x^deg b, q'=q−x^deg b`；M1 最小越界 `r'=b, q'=q−1`（GF2 精确除法格） | `DIV_REMAINDER_BOUND` | `DIV_IDENTITY` 仍 PASS——只查恒等式会漏 |
| 公因式能整除但并非最大 | GF3 构造 `(a,b)=(G·x, G·(x+1))`，真 gcd `G=[2,0,1]`；声称 `1` 或真因子 `x+1`；GF5 同构走 oracle | `G_MAXIMAL_ENUM` / `G_MAXIMAL_ORACLE`（伴随 `G_BEZOUT`） | `G_DIVIDES_A/B`、`G_MONIC` 仍 PASS，枚举证据点名更高次 `best_gcd` |
| 幂前缀错误而最后结果碰巧正确 | 篡改 `steps[2]` 系数；只改错 `steps[-1]` 而顶层 residue 不动；早期前缀替换为终值；翻转 bit | `P_PREFIX_CHAIN`（定位到步号）/ `P_FINAL_LINK` / `P_BITS` | 中间篡改时 `P_FINAL_LINK`、`P_ORACLE_FINAL`、`P_BITS` 可仍 PASS |

每次运行的 `mutation-evidence.json` 保存完整判定报告与定位证据；当前基线
运行结果为 **10/10 检出，0 漏检**。

## 覆盖结论：哪些是独立证明，哪些只覆盖变形关系

1. **可独立证明结果的输入范围**：GF(2) D≤5、GF(3) D≤3 的完整多项式空间
   （三操作）与 GF(3) D≤4 的完整多项式对（divide/gcd）——矩阵逐格执行，
   判据是直接代数关系核验；gcd 最大性另有枚举证明；power E_CORE 内前缀
   有重复乘直算。在此范围内，任何被验证产物违反声明关系都必然被对应编号
   捕获，且覆盖边界由计数公式精确给出。
2. **对任意次数都成立的关系证明**：三个操作的主判据（恒等式+次数界；
   整除+首一+贝祖；前缀同余链+终值链接）是对单产物的有限系数/同余核验，
   不依赖枚举，因此 GF(5) 128 次边界案例上的通过同样是代数正确证明；
   特别是 `G_BEZOUT` 独立蕴含 gcd 最大性。
3. **只覆盖变形/构造关系、不声称全空间**：GF(5) 空间大小为
   `5^129 ≈ 1.46×10^90`，不可穷举；边界 lane 的受控因子构造与固定种子
   随机格覆盖的是「规模边界 + 特定代数结构（非首一、可约、共享因子、
   53 位指数链）」下的关系保持与第二实现一致性，属于变形/构造覆盖，
   不是 GF(5) 全空间证明。HTTP lane 只证明路由、JSON 序列化与凭证端点
   携带同一判定（全量矩阵走的正是 HTTP 路由共用的 `engine.run`）。
4. **与既有凭证复算的分工**：`proof.verify` 的同源复算继续保留在每个
   案例上作为谱系信号（报告中 `RECEIPT_RECOMPUTE`），并在 HTTP lane 验证
   `/verify` 与篡改 422；它回答「凭证是否与确定性重算一致」，本套件回答
   「产物是否真的满足声明的代数关系、覆盖边界是否可说明」。

## 与现有服务工作流的关系

- 不修改 `polyanvil/` 任何文件；现有 `python3 -m examples.walk all`
  十一条生产工作流保持原样并应继续通过。
- 全量矩阵通过 `polyanvil.service.engine.run`（与 `POST /anvil/v1/run`
  同一入口）取得密封凭证，再用独立判据检查 `receipt['request']` 与
  `receipt['result']`；HTTP lane 另起临时端口的真实
  `ThreadingHTTPServer` 做 12 组分层抽样与 `/verify` 往返。
- 套件仅依赖标准库；可用 `python3 -m compileall -q polyanvil examples verification`
  与 `python3 -m verification.runner all` 复核。
