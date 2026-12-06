"""Bounded demonstrations through the real HTTP interface."""
import json
import sys
from threading import Thread
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from polyanvil.web.server import create_server


def call(port, route, data=None, expected=200):
    request = Request(f'http://127.0.0.1:{port}/anvil/v1/{route}',
                      data=None if data is None else json.dumps(data).encode(),
                      headers={'Content-Type':'application/json'})
    try:
        response = urlopen(request, timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        payload = json.load(response)
        assert response.status == expected, (response.status, expected, payload)
    return payload


def walkthrough(port, name):
    samples = call(port, 'samples')
    def run(operation, p=None, args=None, expected=200):
        sample = samples[operation]
        return call(port, 'run', {'p': sample['p'] if p is None else p,
                         'operation': operation, 'arguments': sample['arguments'] if args is None else args}, expected)

    if name == 'normalize':
        r = run('normalize')
        assert r['result']['poly'] == [6] and r == run('normalize', 7, {'poly':[6]})
        run('normalize', 9, expected=422)
    elif name == 'arithmetic':
        assert run('arithmetic')['result']['product'] == [4,2,2,1]
        assert run('arithmetic', 5, {'a':[], 'b':[3]})['result']['product'] == []
        run('arithmetic', args={'a':[True],'b':[1]}, expected=422)
    elif name == 'divide':
        result = run('divide')['result']
        assert result['quotient'] == [4,1,3] and result['remainder'] == [3] and result['identity']
        assert run('divide', 5, {'a':[1], 'b':[0,1]})['result']['quotient'] == []
        run('divide', args={'a':[1],'b':[5]}, expected=422)
    elif name == 'gcd':
        result = run('gcd')['result']
        assert result['gcd'] == [1,1] and result['combination'] and result['divides']
        assert run('gcd', args={'a':[], 'b':[]})['result']['gcd'] == []
        run('gcd', args={'a':[1],'b':'bad'}, expected=422)
    elif name == 'evaluate':
        assert [r['y'] for r in run('evaluate')['result']['rows']] == [2,6,4,6,4]
        run('evaluate',args={'poly':[1],'xs':[]}, expected=422)
    elif name == 'interpolate':
        result = run('interpolate')['result']
        assert result['poly'] == [2,1,3] and result['matches']
        assert run('interpolate',args={'points':[[3,4],[0,2],[1,6]]}) == run('interpolate')
        run('interpolate',7,{'points':[[1,2],[8,3]]},422)
    elif name == 'multiplicity':
        assert run('multiplicity')['result']['status'] == 'inseparable'
        assert run('multiplicity', 5, {'poly':[1,2,1]})['result']['status'] == 'repeated'
        assert run('multiplicity', 5, {'poly':[1,1]})['result']['status'] == 'squarefree'
        run('multiplicity', args={'poly':[0]*130}, expected=422)
    elif name == 'power':
        assert run('power')['result']['residue'] == [0,1]
        assert run('power', 5, {'base':[], 'modulus':[2,0,1], 'exponent':0})['result']['residue'] == [1]
        run('power', args={'base':[1],'modulus':[1],'exponent':2}, expected=422)
    elif name == 'crt':
        result = run('crt')['result']
        assert result['residue'] == [0,2] and result['matches'] == [True,True]
        run('crt',5,{'constraints':[{'modulus':[1,1],'residue':[1]}, {'modulus':[2,2],'residue':[1]}]},422)
    elif name == 'recurrence':
        # 预置样例：p=2 低特征，训练前缀在阶 3 有 8 组候选，留出 2 条约束排除 6 组，
        # 剩余两组相容关系在远处 T=8 给出不同值（余式幂证据 + 直接仿真交叉核对）。
        r = run('recurrence')
        res = r['result']
        assert res['status'] == 'multiple' and res['p'] == 2
        assert res['min_order'] == 3 and res['train_min_order'] == 3
        assert [c['coeffs'] for c in res['candidates']] == [[0,1,0],[1,1,0]]
        assert res['candidate_count'] == 2 and res['analysis_state'] == 'complete'
        pd = res['prediction']
        assert pd['target'] == 8 and pd['determinate'] is False and pd['distinct_values'] == [0,1]
        witness = {tuple(w['coeffs']): w['value'] for w in pd['witnesses']}
        assert witness[(0,1,0)] == 1 and witness[(1,1,0)] == 0
        assert all(w['remainder_power_steps'] for w in pd['witnesses'])
        assert all(c['direct_check'] is True for c in res['candidates'])
        assert call(port, 'verify', r) == r

        # 要求示例一：低特征下同一最低阶存在多组候选；留出样本逐一检验后排除部分候选。
        # train=[1,1,0]：阶 1 冲突；阶 2 仅有一条方程 c0+c1=0，候选 (0,0)/(1,1)。
        q = run('recurrence', 2, {'train':[1,1,0], 'holdout':[1], 'max_order':2,
                                 'target':5, 'budget':64})['result']
        assert q['status'] == 'unique' and q['min_order'] == 2
        scan = {e['order']: e for e in q['train_scan']}
        assert scan[1]['consistent'] is False and scan[2]['candidate_count'] == 2
        verdicts = {tuple(v['coeffs']): v for v in q['holdout_screen']['verdicts']}
        assert set(verdicts) == {(0,0),(1,1)}
        assert verdicts[(0,0)]['passed'] is False
        assert verdicts[(0,0)]['first_failure']['holdout_index'] == 0
        assert verdicts[(0,0)]['first_failure']['residual'] == 1
        assert verdicts[(1,1)]['passed'] is True
        assert q['candidates'][0]['coeffs'] == [1,1]
        assert q['prediction']['determinate'] is True and q['prediction']['distinct_values'] == [0]

        # 要求示例二：全零前缀。最低阶 1 在 F_2 下有 c=0/1 两组候选，全零留出全部通过，
        # 零初始状态使任何候选在远处都预测 0（多组关系但预测同值）。
        z = run('recurrence', 2, {'train':[0,0,0,0], 'holdout':[0,0,0],
                                 'max_order':2, 'target':10})['result']
        assert z['status'] == 'multiple' and z['min_order'] == 1 and z['candidate_count'] == 2
        assert [c['coeffs'] for c in z['candidates']] == [[0],[1]]
        assert all(v['passed'] for v in z['holdout_screen']['verdicts'])
        assert z['prediction']['determinate'] is True and z['prediction']['distinct_values'] == [0]

        # 预算与未判定状态：F_1009 全零前缀在阶 1 有 1009 组候选，预算 8 只物化 8 组。
        b = run('recurrence', 1009, {'train':[0,0,0,0], 'holdout':[0], 'max_order':1,
                                     'target':7, 'budget':8})['result']
        assert b['status'] == 'multiple' and b['candidate_count'] == 1009
        assert b['analysis_state'] == 'undetermined'
        assert b['candidate_budget']['compatible_materialized'] == 8
        assert b['candidate_budget']['compatible_exhaustive'] is False
        assert b['holdout_screen']['exhaustive'] is False
        assert b['prediction']['state'] == 'zero_initial_invariant'
        assert b['prediction']['distinct_values'] == [0]

        # 不存在关系：max_order=1 时 [1,1,0] 的相邻转移 c=1 与 0=c 冲突。
        n = run('recurrence', 2, {'train':[1,1,0], 'holdout':[1], 'max_order':1})['result']
        assert n['status'] == 'no_relation' and n['min_order'] is None
        assert n['train_scan'][0]['contradiction'] == [0,1]

        # 标准唯一递推：F_5 Fibonacci 型 s_{n+2}=s_n+s_{n+1}，T=10 -> 4；余式幂照常使用。
        f = run('recurrence', 5, {'train':[1,1,2,3], 'holdout':[0,3,3],
                                  'max_order':4, 'target':10})['result']
        assert f['status'] == 'unique' and f['min_order'] == 2
        assert f['candidates'][0]['coeffs'] == [1,1]
        assert f['prediction']['distinct_values'] == [4]
        assert f['prediction']['witnesses'][0]['remainder'] == [4]

        # 留出段排除全部最低阶候选：两组阶 2 候选分别在不同留出样本上失败；
        # 合并消元精确证明交集为空（而非抽查一组），升阶到 3 后出现两组相容关系且远值不同。
        e = run('recurrence', 2, {'train':[1,1,0], 'holdout':[1,0],
                                  'max_order':3, 'target':8})['result']
        assert e['status'] == 'multiple' and e['min_order'] == 3 and e['train_min_order'] == 2
        assert e['holdout_screen']['passed_materialized'] == 0
        assert e['holdout_screen']['rejected_materialized'] == 2
        assert e['escalation']['resolved_order'] == 3
        assert [c['coeffs'] for c in e['candidates']] == [[0,1,0],[1,0,1]]
        assert e['prediction']['distinct_values'] == [0,1]

        # 拒绝路径
        run('recurrence', 2, {'train':[1,0], 'holdout':[], 'max_order':1}, expected=422)
        run('recurrence', 2, {'train':[1,0], 'holdout':[1], 'max_order':1, 'target':1}, expected=422)
        run('recurrence', 9, {'train':[1,0], 'holdout':[1], 'max_order':1}, expected=422)
        run('recurrence', 2, {'train':[1,0], 'holdout':[1], 'max_order':129}, expected=422)
        run('recurrence', 2, {'train':[1,0], 'holdout':'bad', 'max_order':1}, expected=422)
        run('recurrence', 2, {'train':[1,0], 'holdout':[1], 'max_order':1, 'budget':0}, expected=422)
        run('recurrence', 2, {'train':[1,0], 'holdout':[1], 'max_order':1, 'extra':1}, expected=422)
        print('recurrence: 多同阶候选/全零前缀/留出筛选/远预测同异值/预算未判定/无关系/升阶/拒绝路径 通过')
    elif name == 'verify':
        r = run('gcd')
        assert call(port,'verify',r) == r
        r['result']['gcd'] = [1]
        call(port,'verify',r,422)
    elif name == 'compare':
        a = run('multiplicity')
        b = run('multiplicity',5,{'poly':[1,2,1]})
        compared = call(port,'compare',{'left':a,'right':b})
        assert not compared['same_domain'] and any(d['field']=='status' for d in compared['differences'])
        call(port,'compare',{'left':a,'right':run('divide')},422)
    else:
        raise ValueError(name)
    print(f'{name}: 生产流程正常及拒绝路径通过')


if __name__ == '__main__':
    names = ['normalize','arithmetic','divide','gcd','evaluate','interpolate','multiplicity','power','recurrence','crt','verify','compare']
    chosen = sys.argv[1] if len(sys.argv) > 1 else 'all'
    with create_server(0) as server:
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for name in names if chosen == 'all' else [chosen]:
                walkthrough(server.server_port,name)
        finally:
            server.shutdown()
            thread.join()
