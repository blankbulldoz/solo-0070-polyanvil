# PolyAnvil 独立正确性验证报告

- 生成时间（UTC）：2026-12-06T18:18:04Z
- 入口命令：`python3 -m verification.runner all`
- Python：3.11.2；工作目录：`/workspace`
- 总耗时：77.3s；声明总预算：420s；预算判定：通过
- 结论：**全部通过**；穷举用例 229150，边界案例 16，变异夹具 10（检出 10），HTTP 调用 26

## 1. 覆盖矩阵与预算

计数公式：GF(p) 次数 ≤ D 的规范多项式恰有 p^(D+1) 个；首一候选数 Σ_{k=0}^D p^k。预算常量见 `verification/matrix.py` 的 `BUDGET`。

| lane | 域 | 次数界 | 操作 | 计划格数 | 通过 | 失败 | 预期拒绝 | 耗时s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gf2-d5-divide | GF(2) | ≤5 | divide | 4096 | 4032 | 0 | 64 | 0.377 |
| gf2-d5-gcd | GF(2) | ≤5 | gcd | 4096 | 4096 | 0 | 0 | 1.865 |
| gf2-d5-power | GF(2) | ≤5 | power | 39680 | 39680 | 0 | 0 | 11.288 |
| gf3-d4-divide | GF(3) | ≤4 | divide | 59049 | 58806 | 0 | 243 | 5.382 |
| gf3-d4-gcd | GF(3) | ≤4 | gcd | 59049 | 59049 | 0 | 0 | 39.589 |
| gf3-d3-power | GF(3) | ≤3 | power | 63180 | 63180 | 0 | 0 | 15.546 |

穷举 lane 耗时 74.047s / 预算 300s；组合类别覆盖计数：`{"zero_input": 1224, "zero_divisor_rejected": 307, "reducible_divisor": 45840, "both_zero": 2, "reducible_operand": 58400, "zero_base": 1400, "reducible_modulus": 71220, "base_shares_modulus_factor": 39500, "nonmonic_divisor": 29403, "nonmonic_operand": 44165, "nonmonic_modulus": 31590}`

必备组合类别检查（零输入 / 零除式拒绝 / 非首一除式或模 / 可约模 / 两零）：

```json
{
  "zero_input": true,
  "zero_divisor_rejected": true,
  "nonmonic_divisor": true,
  "nonmonic_modulus": true,
  "reducible_modulus": true,
  "both_zero": true,
  "zero_base": true
}
```

同一格内条件共现的组合计数（组合验证的直接证据）：

```json
{
  "counts": {
    "divide:zero_b_rejection": 307,
    "gcd:both_zero": 2,
    "power:zero_base+reducible_m": 98,
    "power:shared_factor+reducible_m": 3608,
    "divide:zero_a+nonmonic_b": 121,
    "divide:nonmonic_b+reducible_b": 21384,
    "gcd:zero_operand+nonmonic_other": 242,
    "gcd:nonmonic+reducible_operand": 35024,
    "power:zero_base+nonmonic_m": 39,
    "power:nonmonic_m+reducible_m": 2025
  },
  "required_coverage": {
    "divide:zero_a+nonmonic_b": true,
    "divide:nonmonic_b+reducible_b": true,
    "gcd:both_zero": true,
    "gcd:zero_operand+nonmonic_other": true,
    "power:zero_base+nonmonic_m": true,
    "power:zero_base+reducible_m": true,
    "power:nonmonic_m+reducible_m": true,
    "power:shared_factor+reducible_m": true
  }
}
```

## 2. GF(5) 近次数边界案例

| 案例 | 操作 | 结果 | 失败约束 | 耗时s |
| --- | --- | --- | --- | --- |
| GF5-DIV-exact-nonmonic-d128 | divide | OK |  | 0.002 |
| GF5-DIV-pair-d128-nonmonic | divide | OK |  | 0.001 |
| GF5-DIV-zero-a-d128-b | divide | OK |  | 0.0 |
| GF5-DIV-small-a-large-b | divide | OK |  | 0.0 |
| GF5-DIV-reducible-nonmonic-b | divide | OK |  | 0.001 |
| GF5-GCD-shared-G-d64 | gcd | OK |  | 0.017 |
| GF5-GCD-nonmonic-inputs | gcd | OK |  | 0.019 |
| GF5-GCD-zero-b-d128 | gcd | OK |  | 0.001 |
| GF5-GCD-both-zero | gcd | OK |  | 0.0 |
| GF5-GCD-random-d128-pair | gcd | OK |  | 0.027 |
| GF5-POW-max-exp-reducible-m128 | power | OK |  | 0.954 |
| GF5-POW-powerof2-exp-nonmonic-m | power | OK |  | 0.474 |
| GF5-POW-zero-base-exp0-m128 | power | OK |  | 0.0 |
| GF5-POW-shared-factor-base | power | OK |  | 0.47 |
| GF5-POW-sample-anchor | power | OK |  | 0.0 |
| GF5-POW-random-m128-seeded | power | OK |  | 0.752 |

构造依据（每个案例的因子/种子/次数关系）：
- `GF5-DIV-exact-nonmonic-d128`：b=2·B0 deg=64（B0 为 seed=101 固定多项式），q=Q(seed=202) deg=64；a=b·q deg=128=128；服务商必须等于构造 q、余式为零
- `GF5-DIV-pair-d128-nonmonic`：a=LCG(seed=303, lead=4) deg128；b=LCG(seed=404, lead=2) deg128；等次数相除商为单个域元素，余式次数 <=127
- `GF5-DIV-zero-a-d128-b`：a=零多项式；b=LCG(seed=505, lead=3) deg128；契约要求 q=r=()
- `GF5-DIV-small-a-large-b`：a deg3（seed=606），b deg128（seed=707, lead=4）；deg a<deg b，q=()、r=a
- `GF5-DIV-reducible-nonmonic-b`：b=2·∏_{r∈{0..4}}(x-r)^25，deg=125→规范后 deg125（长度126）；另取 a=LCG(seed=808) deg128
- `GF5-GCD-shared-G-d64`：主边界格：G 为 16 个已知线性因子乘积 deg64（可约、含重根结构）
- `GF5-GCD-nonmonic-inputs`：输入 a,b 最高系数分别为 2,3（非首一），共享首一 G deg48；服务必须先首一化并返回 G
- `GF5-GCD-zero-b-d128`：a=0，b=LCG(seed=909) 首一 deg128（可约性不影响契约）；gcd(0,b)=monic(b)
- `GF5-GCD-both-zero`：两零输入契约格（GF2/GF3 穷举层已全覆盖，GF5 再钉一次）
- `GF5-GCD-random-d128-pair`：近满次数随机对：G=(1) 常数（构造器以首一常数为共享因子），A/B 各 deg127 且经认证互素，a,b 均 deg127
- `GF5-POW-max-exp-reducible-m128`：m=64 个已知线性因子 + 32 个已知二次因子的乘积，deg=128（因子表由 product_of_known_factors 固定生成，可逐因子复核）；base=LCG(seed=111) deg120；e=2^53-1=9007199254740991（53 个二进制 1）；链长 53
- `GF5-POW-powerof2-exp-nonmonic-m`：m=2·M（M 同 P-B1 的 128 次已知因子积）首系数 2；e=2^52，二进制为 1 后接 52 个 0，证据链含 52 次纯平方步
- `GF5-POW-zero-base-exp0-m128`：base=0，e=0：规格规定指数零返回单位元余式 (1,)，轨迹为空
- `GF5-POW-shared-factor-base`：m=(x-1)^32·∏_{r=2,3,4}(x-r)^32 deg128；base 含 (x-1)^3 与固定随机因子，与模共享因子；e=9876543210123（<2^53-1，约 44 位）；模幂不要求互素，同余链仍必须成立
- `GF5-POW-sample-anchor`：与 polyanvil/service/samples.py 的 power 样例一致：x^17 mod (x²+2)
- `GF5-POW-random-m128-seeded`：m=LCG(seed=444) deg128 首一；base=LCG(seed=555, lead=2) deg127 非首一；e=412345678901234（50 位）；固定种子可复现

## 3. 三类缺陷的变异检出证据

| 变异 | 缺陷类别 | 判定 | 预期约束 | 实际失败约束 | 定位约束 |
| --- | --- | --- | --- | --- | --- |
| M1-DIV-identity-ok-bad-degree-oversized | 恒等式成立但余式次数错误 | 检出 | DIV_REMAINDER_BOUND | DIV_REMAINDER_BOUND,DIV_REPORTED_FLAGS,DIV_TRACE_SIGNATURE | DIV_REMAINDER_BOUND |
| M1-DIV-identity-ok-bad-degree-boundary | 恒等式成立但余式次数错误 | 检出 | DIV_REMAINDER_BOUND | DIV_REMAINDER_BOUND,DIV_REPORTED_FLAGS,DIV_TRACE_SIGNATURE | DIV_REMAINDER_BOUND |
| M2-GCD-divides-but-not-maximal-constant | 公因式能整除但并非最大 | 检出 | G_MAXIMAL_ENUM | G_BEZOUT,G_REPORTED_FLAGS,G_TRACE_FINAL,G_MAXIMAL_ENUM | G_MAXIMAL_ENUM |
| M2-GCD-divides-but-not-maximal-proper-factor | 公因式能整除但并非最大 | 检出 | G_MAXIMAL_ENUM,G_BEZOUT | G_BEZOUT,G_REPORTED_FLAGS,G_TRACE_FINAL,G_MAXIMAL_ENUM | G_BEZOUT |
| M2-GCD-gf5-oracle-not-maximal | 公因式能整除但并非最大 | 检出 | G_MAXIMAL_ORACLE | G_BEZOUT,G_REPORTED_FLAGS,G_TRACE_FINAL,G_MAXIMAL_ORACLE | G_MAXIMAL_ORACLE |
| M3-POW-mid-prefix-corrupt-final-correct | 幂前缀错误而最后结果碰巧正确 | 检出 | P_PREFIX_CHAIN | P_PREFIX_CHAIN | P_PREFIX_CHAIN |
| M3-POW-last-prefix-wrong-final-correct | 幂前缀错误而最后结果碰巧正确 | 检出 | P_FINAL_LINK,P_PREFIX_CHAIN | P_PREFIX_CHAIN,P_FINAL_LINK | P_PREFIX_CHAIN |
| M3-POW-prefix-shortcut-to-final | 幂前缀错误而最后结果碰巧正确 | 检出 | P_PREFIX_CHAIN | P_PREFIX_CHAIN | P_PREFIX_CHAIN |
| M3-POW-bit-flip | 幂前缀错误而最后结果碰巧正确 | 检出 | P_BITS | P_BITS,P_PREFIX_CHAIN | P_BITS |
| M3-POW-final-corrupt-oracle-catches | 终值错误（额外对照） | 检出 | P_ORACLE_FINAL,P_FINAL_LINK | P_FINAL_LINK,P_ORACLE_FINAL | P_FINAL_LINK |

关键区分度：M1 夹具的 `DIV_IDENTITY` 仍通过而 `DIV_REMAINDER_BOUND` 失败；M2 夹具的 `G_DIVIDES_A/B`、`G_MONIC` 仍通过而最大性约束失败；M3 夹具的 `P_FINAL_LINK`/`P_ORACLE_FINAL`/`P_BITS` 可保持通过，仅 `P_PREFIX_CHAIN`/`P_FINAL_LINK` 定位前缀错误。

## 4. 真实 HTTP 传输层

- 调用数 26（预算上限 60）；抽样案例 12，通过 12；篡改凭证 /verify 422 与 /verify 一致性均已核验：是

## 5. 覆盖边界与证明强度

**证明级（全空间覆盖）**：GF(2) D≤5 与 GF(3) D≤3 的全部多项式组成的 divide/gcd/power 矩阵、GF(3) D≤4 的全部 divide/gcd 对，逐格经过真实 `engine.run`（HTTP 路由共用入口）并通过直接关系判据；gcd 最大性在小域由全部首一公因式枚举给出无遗漏证明；power 指数集 E_CORE 内每条二进制前缀另有重复乘直算。任何这些范围内的输入若破坏声明关系，都会被对应约束编号捕获。

**关系证明但非空间穷举**：所有 lane 的 `DIV_IDENTITY`+`DIV_REMAINDER_BOUND`、`G_DIVIDES*`+`G_MONIC`+`G_BEZOUT`、`P_PREFIX_CHAIN`+`P_FINAL_LINK` 都是对单产物声明关系的直接系数核验，对 GF(5) 128 次边界案例同样构成代数证明；其中 gcd 的贝祖恒等式在数学上单独蕴含最大性。

**仅覆盖变形/构造关系（不声称 GF(5) 全空间）**：GF(5) 近 128 次的受控因子构造、固定种子 LCG 随机格与 53 位指数，用于覆盖规模边界、非首一、可约模、共享因子、最大指数位链等无法穷举的情形；`G_MAXIMAL_ORACLE` 是独立第二实现交叉意见，不构成 5^129 空间的枚举证明。HTTP lane 只覆盖传输/序列化与凭证端点。

## 6. 失败证据

真实服务矩阵与边界 lane 无失败；全部变异均被预期约束检出。变异的完整定位证据见 `mutation-evidence.json`。

## 7. 约束编号目录

| 约束 | 含义 | 定位位置 |
| --- | --- | --- |
| DIV_SHAPE | 除法产物结构 | result.quotient / result.remainder / result.steps |
| DIV_CANONICAL | 除法结果规范形 | result.quotient[], result.remainder[] |
| DIV_IDENTITY | 带余除法恒等式 | 系数下标 i：(b·q+r)[i] 与 a[i] 的第一处不一致 |
| DIV_REMAINDER_BOUND | 余式次数严格界 | remainder_degree 与 divisor_degree |
| DIV_REPORTED_FLAGS | 服务自报布尔与独立判定一致 | result.identity / result.remainder_bound |
| DIV_TRACE_SIGNATURE | 除法步骤与商系数对应 | result.steps[k] vs result.quotient[offset] |
| DIV_TRACE_DEGREE | 除法步骤余次轨迹 | result.steps[k].remaining_degree |
| G_SHAPE | 公因式产物结构 | result.gcd / result.u / result.v / result.steps |
| G_CANONICAL | 公因式结果规范形 | result.gcd[] / result.u[] / result.v[] |
| G_ZERO_PAIR_CONTRACT | 两零输入契约 | result.gcd / result.u / result.v |
| G_MONIC | 首一最大公因式 | result.gcd[-1] |
| G_DIVIDES_A | gcd 整除 a | g 除 a 的关系核验 |
| G_DIVIDES_B | gcd 整除 b | g 除 b 的关系核验 |
| G_BEZOUT | 贝祖线性组合 | 系数下标 i：(u·a+v·b)[i] 与 g[i] 第一处不一致 |
| G_REPORTED_FLAGS | 公因式自报布尔与独立判定一致 | result.combination / result.divides |
| G_TRACE_CHAIN | 欧几里得轨迹链 | result.steps[k] 对应的链上左右多项式 |
| G_TRACE_FINAL | 欧几里得轨迹终点 | result.steps 最后一条的 remainder/quotient |
| G_MAXIMAL_ENUM | 穷举最大性 | 枚举找到的更高次公因式 best 及其次数 |
| G_MAXIMAL_ORACLE | 独立欧几里得最大性 | oracle_gcd 与 result.gcd 的系数差异 |
| P_SHAPE | 模幂产物结构 | result.residue / result.steps[k] |
| P_CANONICAL | 模幂结果规范形 | result.residue[] / result.steps[k].residue[] |
| P_MODULUS_DEGREE | 模正次数 | arguments.modulus |
| P_RESIDUE_BOUND | 余式环次数界 | 越界的 steps[k].residue 或 result.residue |
| P_BITS | 前缀位序列对齐指数 | result.steps[k].bit 与 exponent 对应位 |
| P_PREFIX_CHAIN | 二进制前缀同余链 | step k 的转移：期望规范余式 vs 声明 residue |
| P_FINAL_LINK | 最终结果与末前缀链接 | result.residue 与 result.steps[-1].residue |
| P_ORACLE_FINAL | 独立模幂终值 | oracle_residue 与 result.residue |
| P_DIRECT_PREFIX | 逐前缀直接乘核验 | step k 前缀值 prefix 对应的直接计算余式 |
| CONSTRUCT_EXPECTED_QUOTIENT | 构造依据：预期商 | case.expected_quotient vs result.quotient |
| CONSTRUCT_EXPECTED_REMAINDER | 构造依据：预期余式 | case.expected_remainder vs result.remainder |
| CONSTRUCT_EXPECTED_GCD | 构造依据：预期公因式 | case.expected_gcd vs result.gcd |
