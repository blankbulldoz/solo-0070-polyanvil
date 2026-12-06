"""除法次数预算的计量与中断信号。

预算按带余除法的“消项步数”计量：``polyanvil.algebra.divide.divide`` 每完成
一次最高项消去记一步，扩展欧几里得内部的每次带余除法同样计入。预算是
计算资源上限，不是代数判定：预算用尽时结果只能是 ``budget_exhausted``
（尚未判明），必须与已证实的矛盾 ``conflict`` 区分。
"""

from .errors import InputError


class BudgetExhaustedError(Exception):
    """计量器越过预算时抛出，携带已用步数、预算与所处阶段。"""

    def __init__(self, used, limit, stage):
        self.used = used
        self.limit = limit
        self.stage = stage
        super().__init__(f'除法消项步数预算已用尽：已用 {used} 步，预算 {limit}（阶段：{stage}）')


class DivisionMeter:
    """一次综合计算内的除法工作量计数器（确定性，可进入凭证复算）。"""

    def __init__(self, limit=None):
        if limit is not None and (type(limit) is not int or isinstance(limit, bool) or limit < 0):
            raise InputError('division_budget 须为非负整数或 null')
        self.limit = limit
        self.steps = 0
        self.calls = 0
        self.gcd_calls = 0
        self.stage = 'init'

    def set_stage(self, stage):
        self.stage = stage

    def note_call(self):
        self.calls += 1

    def note_step(self):
        self.steps += 1
        if self.limit is not None and self.steps > self.limit:
            raise BudgetExhaustedError(self.steps, self.limit, self.stage)

    def note_gcd(self):
        self.gcd_calls += 1

    def snapshot(self):
        return {
            'limit': self.limit,
            'division_calls': self.calls,
            'division_steps': self.steps,
            'gcd_calls': self.gcd_calls,
            'stage': self.stage,
        }
