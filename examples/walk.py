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
    elif name == 'union':
        inter = [
            {'modulus':[2,3,1],'residue':[4,4]},
            {'modulus':[1,0,1],'residue':[3,1]},
            {'modulus':[2,2,1],'residue':[2,4]},
            {'modulus':[4,0,1],'residue':[3,3]},
        ]
        result = run('crt_union')['result']
        assert result['status'] == 'solved'
        assert result['residue'] == [3,2,0,1] and result['modulus'] == [4,0,0,0,1]
        assert result['least_degree'] == 3
        assert result['all_matches'] and all(c['verified'] for c in result['congruences'])
        assert result['solution_space']['form'] == 'X = R + M * Q'
        receipt = run('crt_union')
        assert call(port,'verify',receipt) == receipt
        routed = call(port,'union',{'p':5,'constraints':inter})
        assert routed['result']['status'] == 'solved' and routed['result']['modulus'] == [4,0,0,0,1]
        nonmonic = run('crt_union',5,{'constraints':[
            {'modulus':[2,4,2],'residue':[0,3,1]},
            {'modulus':[3,1,3],'residue':[0,3,1]}]})['result']
        assert nonmonic['status'] == 'solved'
        assert nonmonic['modulus'] == [1,2,1] and nonmonic['residue'] == [4,1]
        assert [c['quotient'] for c in nonmonic['congruences']] == [[2],[3]]
        conflict_args = {'constraints':[
            {'modulus':[2,3,1],'residue':[4,4]},
            {'modulus':[1,0,1],'residue':[3,1]},
            {'modulus':[2,2,1],'residue':[2,4]},
            {'modulus':[1,0,1],'residue':[0,1]}]}
        conflict = run('crt_union',5,conflict_args)['result']
        assert conflict['status'] == 'conflict'
        pair = conflict['conflict_pair']
        assert pair == sorted(pair) and all(isinstance(i,int) and 0 <= i < 4 for i in pair)
        cert = conflict['conflict']
        assert cert['indices'] == pair
        assert cert['division']['remainder'] and cert['division']['identity']
        assert cert['bezout']['identity'] and cert['shared_gcd']
        conflict_receipt = run('crt_union',5,conflict_args)
        assert call(port,'verify',conflict_receipt) == conflict_receipt
        b0 = run('crt_union',5,{'constraints':inter,'division_budget':0})['result']
        assert b0['status'] == 'budget_exhausted' and b0['budget']['limit'] == 0
        b2 = run('crt_union',5,{'constraints':inter,'division_budget':2})['result']
        assert b2['status'] == 'budget_exhausted' and b2['budget']['division_steps_used'] == 3
        bok = run('crt_union',5,{'constraints':inter,'division_budget':10**9})['result']
        assert bok['status'] == 'solved' and bok['residue'] == [3,2,0,1]
        balias = run('crt_union',5,{'constraints':inter,'budget':3})['result']
        assert balias['status'] == 'budget_exhausted'
        cap = run('crt_union',5,{'constraints':[
            {'modulus':[1,0,0,0,3,0,0,0,1],'residue':[2,1]} for _ in range(20)]})['result']
        assert cap['status'] == 'solved'
        assert cap['input_summary']['sum_modulus_degree'] == 160
        assert cap['modulus'] == [1,0,0,0,3,0,0,0,1]
        run('crt_union',5,{'constraints':inter,'division_budget':-1},expected=422)
        run('crt_union',5,{'constraints':[
            {'modulus':[1]+[0]*99+[1],'residue':[1]},
            {'modulus':[2]+[0]*99+[1],'residue':[2]}]},expected=422)
        run('crt',5,{'constraints':[{'modulus':[1,1],'residue':[1]}, {'modulus':[2,2],'residue':[1]}]},422)
        print('union: 广义综合正常、交错因子/等价非首一模证据、冲突原始对溯源、预算三态、容量与旧接口兼容通过')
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
    names = ['normalize','arithmetic','divide','gcd','evaluate','interpolate','multiplicity','power','crt','union','verify','compare']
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
