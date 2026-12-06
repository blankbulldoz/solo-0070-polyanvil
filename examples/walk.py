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
    elif name == 'hermite':
        result = run('hermite')['result']
        assert result['status'] == 'unique' and result['poly'] == [1,2,4]
        assert result['matches'] and len(result['checks']) == 3
        assert [row['x'] for row in result['checks']] == [2,2,2]
        assert [row['order'] for row in result['checks']] == [0,1,2]
        assert call(port,'verify',run('hermite')) == run('hermite')

        multiple = run('hermite',7,{'degree':5, 'observations':[{'x':2,'order':0,'value':6},
                                                               {'x':4,'order':0,'value':2}]})['result']
        assert multiple['status'] == 'multiple' and multiple['dimension'] == 4
        assert all(item['residues'] == [0,0] for item in multiple['freedom'])
        assert multiple['rank'] == 2 and all(c['holds'] for c in multiple['checks'])

        conflict = run('hermite',7,{'degree':3, 'observations':[{'x':3,'order':0,'value':2},
                                                               {'x':10,'order':0,'value':5}]})['result']
        assert conflict['status'] == 'inconsistent' and conflict['weights'] == [6,1]
        assert conflict['residue'] == 3 and conflict['functional'] == [0,0,0,0]
        assert sum(w*t['value'] for w,t in zip(conflict['weights'], conflict['terms'])) % 7 == 3

        missing = run('hermite',5,{'degree':2, 'observations':[{'x':2,'order':0,'value':1},
                                                              {'x':7,'order':2,'value':4}]})['result']
        assert missing['status'] == 'multiple' and missing['dimension'] == 1
        assert missing['checks'][0]['holds'] and missing['checks'][1]['holds']
        assert missing['freedom'][0]['vector'] == [3,1,0]

        base = run('hermite',5,{'degree':2, 'observations':[[2,0,1],[7,1,3],[7,2,4]]})['result']
        assert base == result and base['poly'] == [1,2,4]
        repeated = run('hermite',5,{'degree':2, 'observations':[[2,0,1],[12,1,3],[7,2,4]]})['result']
        assert repeated == base
        collision = run('hermite',5,{'degree':2, 'observations':[[2,0,1],[7,0,2]]})['result']
        assert collision['status'] == 'inconsistent' and collision['residue'] == 1
        assert collision['functional'] == [0,0,0]

        characteristic_two = run('hermite',2,{'degree':3, 'observations':[{'x':0,'order':0,'value':1},
                                                                          {'x':0,'order':1,'value':1},
                                                                          {'x':1,'order':2,'value':1},
                                                                          {'x':1,'order':3,'value':1}]})['result']
        assert characteristic_two['status'] == 'unique' and characteristic_two['poly'] == [1,1,0,1]
        # In characteristic 2 the second expansion coefficient of T^2 is 1; the
        # ordinary second derivative divided by 2 would incorrectly give 0.
        hasse_second = run('hermite',2,{'degree':2, 'observations':[{'x':0,'order':0,'value':0},
                                                                  {'x':0,'order':1,'value':0},
                                                                  {'x':0,'order':2,'value':1}]})['result']
        assert hasse_second['status'] == 'unique' and hasse_second['poly'] == [0,0,1]
        inconsistent_two = run('hermite',2,{'degree':2, 'observations':[{'x':0,'order':0,'value':0},
                                                                       {'x':0,'order':1,'value':0},
                                                                       {'x':0,'order':2,'value':1},
                                                                       {'x':1,'order':0,'value':0}]})['result']
        assert inconsistent_two['status'] == 'inconsistent'

        points = run('interpolate')
        legacy = run('hermite',points['request']['p'],
                     {'degree':len(points['request']['arguments']['points'])-1,
                      'observations':[{'x':x,'order':0,'value':y}
                                      for x,y in points['request']['arguments']['points']]})['result']
        assert legacy['status'] == 'unique' and legacy['poly'] == points['result']['poly']
        assert legacy['matches']
        for row, (x,y) in zip(legacy['checks'], points['request']['arguments']['points']):
            assert row['order'] == 0 and row['value'] == y % points['request']['p']
        many = run('hermite',7,{'degree':4,
                                'observations':[{'x':x,'order':0,'value':(x*x+1) % 7} for x in range(5)]})['result']
        assert many['status'] == 'unique' and many['poly'] == [1,0,1]
        combined = run('hermite',11,{'degree':6, 'observations':[
            {'x':0,'order':0,'value':3}, {'x':0,'order':1,'value':1},
            {'x':1,'order':0,'value':3}, {'x':1,'order':1,'value':1},
            {'x':2,'order':0,'value':8}, {'x':2,'order':1,'value':6},
            {'x':4,'order':2,'value':10}, {'x':7,'order':4,'value':8}]})['result']
        assert combined['status'] == 'unique' and combined['poly'] == [3,1,4,1,5,9,2]
        assert combined['matches'] and [c['holds'] for c in combined['checks']] == [True]*8
        run('hermite',7,{'degree':3, 'observations':[{'x':3,'order':0,'value':2},
                                                     {'x':10,'order':0,'value':5},
                                                     {'x':3,'order':0,'value':4}]})
        too_high = run('hermite',7,{'degree':3, 'observations':[{'x':3,'order':9,'value':2}]})['result']
        assert too_high['status'] == 'inconsistent' and too_high['functional'] == [0,0,0,0]
        vacuous = run('hermite',7,{'degree':3, 'observations':[{'x':3,'order':9,'value':0}]})['result']
        assert vacuous['status'] == 'multiple' and vacuous['dimension'] == 4
        run('hermite',7,{'degree':3, 'observations':[{'x':3,'value':2}]},expected=422)
        run('hermite',9,{'degree':3, 'observations':[{'x':3,'order':0,'value':2}]},expected=422)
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
    names = ['normalize','arithmetic','divide','gcd','evaluate','interpolate','multiplicity','power','crt','hermite','verify','compare']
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
