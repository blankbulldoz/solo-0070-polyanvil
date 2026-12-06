"""过程证据的收集层。

计算内核只把过程记录写入显式提供的 Trace；没有 Trace 的调用
范围不构造任何记录，不为未公开的内部过程分配空间。每个 Trace
只属于一个计算范围，交错或并发的计算各自持有自己的 Trace，
证据不会混入其他计算。操作层在计算结束后读取 entries 发布。
"""


class Trace:
    """一个计算范围的过程证据收集器，entries 按产生顺序排列。"""

    __slots__ = ('entries',)

    def __init__(self):
        self.entries = []

    def record(self, entry):
        self.entries.append(entry)

    def child(self):
        """为嵌套的子计算建立独立范围，由父计算决定如何并入。"""
        return Trace()
