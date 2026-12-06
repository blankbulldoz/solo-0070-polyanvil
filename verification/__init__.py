"""PolyAnvil 独立正确性验证套件。

本包不修改 ``polyanvil`` 服务代码，只通过公开服务入口（``engine.run`` /
HTTP）取得被验证产物，再用本包内独立的代数判据检查“产物是否真的满足声明的
代数关系”。

模块分层：

- :mod:`verification.indalgebra`：验证方自己的有限域多项式原语与独立预言机。
  它不导入 ``polyanvil.algebra.divide/gcd/power/quotient``，避免把被测算法
  换个名字重跑一遍。所有用于判定整除/同余的除法结果都会先被关系等式自检。
- :mod:`verification.checks`：面向三类产物的关系判据，每个约束有稳定编号。
- :mod:`verification.matrix`：覆盖矩阵、预算常量与构造依据。
- :mod:`verification.mutations`：三类缺陷的变异负控夹具。
- :mod:`verification.runner`：可重复执行入口与报告/证据落盘。
"""

__version__ = "1.0.0"
