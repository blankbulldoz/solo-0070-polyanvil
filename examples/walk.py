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
        # 显式给出 n-1 次数界与零错误预算时，结果与经典插值一致；
        # 未知字段与越界限制仍被拒绝。
        assert run('interpolate',7,{'points':[[0,2],[1,6],[3,4]],
                                    'max_degree':2,'max_errors':0})['result']['poly'] == [2,1,3]
        run('interpolate',7,{'points':[[0,2]],'max_degree':129},422)
        run('interpolate',7,{'points':[[0,2]],'max_errors':2},422)
        run('interpolate',7,{'points':[[0,2]],'unexpected':1},422)
    elif name == 'interpolate_robust':
        from examples.robust_cases import ROBUST_KEYS, assert_case, build_request
        receipts = {}
        for key in ROBUST_KEYS:
            receipt = call(port, 'run', build_request(key))
            assert_case(key, receipt)
            # 新运算结果同样走凭证完整复算与比对。
            assert call(port, 'verify', receipt) == receipt
            receipts[key] = receipt
        # 同一参数重复提交，凭证身份逐位确定。
        assert call(port, 'run', build_request('interpolate_noisy'))['receipt_id'] == \
               receipts['interpolate_noisy']['receipt_id']
        # 默认预算下的大组合输入不得给出虚假的唯一/无解结论。
        big = build_request('interpolate_budget')
        big['arguments'] = {k: v for k, v in big['arguments'].items() if k != 'budget_ticks'}
        big_result = call(port, 'run', big)['result']
        assert big_result['status'] == 'budget_limited' and big_result['candidates']
        assert big_result['proven'] is False
        # 只有次数限制、不填错误预算时，缺省 E=0 的约束插值仍可判定。
        constrained = call(port, 'run', {'p': 7, 'operation': 'interpolate',
                                         'arguments': {'points': [[0, 0], [1, 1], [2, 0]],
                                                       'max_degree': 1}})['result']
        assert constrained['status'] == 'none'
        print('interpolate_robust: 多解/唯一含错/无解/预算受限/凭证复算与确定性通过')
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
    names = ['normalize','arithmetic','divide','gcd','evaluate','interpolate',
             'interpolate_robust','multiplicity','power','crt','verify','compare']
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
