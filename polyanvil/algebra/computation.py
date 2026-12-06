"""迭代计算的计算状态协议。

内核把一次计算的全部可变状态收进一个状态对象：done 表示是否
推进完毕，step(trace) 推进一步，result() 返回当前计算结果。
状态只属于这一次计算，因此多个计算可以交错推进而互不干扰；
过程记录只写入显式传入的 Trace，不经过任何共享状态。
"""


class Computation:
    """可步进计算的统一协议：done、step(trace)、result()。

    run(trace) 一次性推进到底。无论是否收集过程证据，计算本身
    只执行一遍；证据来自同一次执行，不为补齐证据重新运算。
    """

    @property
    def done(self):
        raise NotImplementedError

    def step(self, trace=None):
        """推进一步；提供 trace 时记录本步过程，否则不构造任何记录。"""
        raise NotImplementedError

    def result(self):
        raise NotImplementedError

    def run(self, trace=None):
        while not self.done:
            self.step(trace)
        return self.result()
