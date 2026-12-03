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
    names = ['normalize','arithmetic','divide','gcd','evaluate','interpolate','multiplicity','power','crt','verify','compare']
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
