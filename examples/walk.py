"""Bounded demonstrations through the real HTTP interface."""
import json
import sys
from threading import Thread
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from polyanvil.web.server import create_server
from examples import batches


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


def batch_walkthrough(call, port):
    """Re-run the generated families and check the delivery contract."""
    for family, tier, scenario in batches.scenarios():
        receipt = call(port, 'run', scenario)
        result = receipt['result']
        assert call(port, 'verify', receipt) == receipt
        assert result['coordinates']['requested'] == batches.COUNT
        assert result['coordinates']['distinct'] == (batches.COUNT if family == 'distinct' else 4)
        groups = result['groups']
        delivered = [g for g in groups if g['status'] == 'delivered']
        assert len(delivered) == result['counts']['delivered'] == len(result['delivery_order'])
        assert result['delivery_order'] == [g['index'] for g in delivered]
        used = sum(g['work']['mul_add'] for g in delivered)
        assert used == result['work']['mul_add_used'] <= result['budget']['mul_add']
        assert result['work']['retained_peak'] <= result['budget']['retained']
        assert all(g['status'] in ('invalid', 'insufficient_budget', 'incomplete')
                   for g in groups if g['status'] != 'delivered')
        if family == 'distinct':
            required = [g for g in delivered if g['label'].startswith('required')]
            if tier == 'roomy':
                assert len(required) == 5
                assert result['counts']['incomplete'] == 0
            else:
                assert len(required) == 3
                assert all(g['status'] == 'incomplete' for g in groups
                           if g['label'].startswith('required')
                           and g['index'] not in result['delivery_order'])
            for group in delivered:
                assert len(group['rows']) == batches.COUNT
                if group['label'].startswith('required'):
                    assert len(group['polynomials']) == 12
                    assert all(40 <= len(poly) - 1 <= 80 for poly in group['polynomials'])
                    assert group['priority'] == 3
                else:
                    assert group['priority'] == 0
                assert [row['x'] for row in group['rows']] == \
                    [row['x'] for row in singles(call, port, scenario, group)]
                assert [row['values'][0] for row in group['rows']] == \
                    [row['y'] for row in singles(call, port, scenario, group)]
        else:
            for group in delivered:
                assert len(group['rows']) == batches.COUNT
                supports = [tuple(nonzero_powers(poly)) for poly in group['polynomials']]
                assert len({len(support) for support in supports}) > 1 or len(set(supports)) > 1
                assert [row['values'][0] for row in group['rows']] == \
                    [row['y'] for row in singles(call, port, scenario, group)]
    tight = call(port, 'run', batches.scenario_distinct(batches.BUDGETS['distinct']['tight']))['result']
    roomy = call(port, 'run', batches.scenario_distinct(batches.BUDGETS['distinct']['roomy']))['result']
    assert tight['counts']['delivered'] < roomy['counts']['delivered']
    assert all(g['status'] == 'incomplete'
               for g in tight['groups'] if g['index'] in
               {x['index'] for x in roomy['groups'] if x['status'] == 'delivered'}
               and g['status'] != 'delivered')
    reduced = call(port, 'run', batches.scenario_reduced(batches.BUDGETS['reduced']['tight']))['result']
    assert reduced['coordinates']['distinct'] == 4
    assert reduced['counts']['delivered'] == 2


def nonzero_powers(poly):
    return [power for power, value in enumerate(poly) if value]


def singles(call, port, scenario, group):
    """Evaluate one member of the group through the single-poly entry."""
    return call(port, 'run', {'p': scenario['p'], 'operation': 'evaluate',
                              'arguments': {'poly': group['polynomials'][0],
                                            'xs': scenario['arguments']['xs']}
                              })['result']['rows']


def walkthrough(port, name):
    samples = call(port, 'samples')

    def run(operation, p=None, args=None, expected=200):
        sample = samples[operation]
        return call(port, 'run', {'p': sample['p'] if p is None else p,
                         'operation': operation,
                         'arguments': sample['arguments'] if args is None else args}, expected)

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
    elif name == 'batch':
        batch_walkthrough(call, port)
        statuses = [{'label': 'ok', 'priority': 1, 'polynomials': [[1, 2]]},
                    {'label': 'bad', 'priority': 9, 'polynomials': 'not-a-list'}]
        mixed = call(port, 'run', {'p': 257, 'operation': 'evaluate',
                                   'arguments': {'xs': [3], 'groups': statuses,
                                                 'budget': {'mul_add': 2, 'retained': 8}}})
        delivered = [g for g in mixed['result']['groups'] if g['status'] == 'delivered']
        assert mixed['result']['counts'] == {'requested': 2, 'delivered': len(delivered),
                                             'invalid': 1, 'insufficient_budget': 0,
                                             'incomplete': 0}
        assert mixed['result']['groups'][0]['status'] == 'delivered'
        assert mixed['result']['groups'][1]['status'] == 'invalid'
        assert mixed['result']['groups'][0]['work']['mul_add'] == 2
        assert mixed['result']['groups'][1].get('rows') is None
        run_batch = {'g': [[2, 1, 3]]}
        too_tight = call(port, 'run', {'p': 257, 'operation': 'evaluate',
                                       'arguments': {'xs': list(range(128)),
                                                     'groups': [{'label': 'huge', 'priority': 4,
                                                                 'polynomials': run_batch['g'] * 12}],
                                                     'budget': {'mul_add': 1, 'retained': 5000}}})
        assert too_tight['result']['groups'][0]['status'] == 'insufficient_budget'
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
    names = ['normalize','arithmetic','divide','gcd','evaluate','batch','interpolate',
             'multiplicity','power','crt','verify','compare']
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
