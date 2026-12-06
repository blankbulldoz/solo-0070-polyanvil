SAMPLES = {
    'normalize': (7, {'poly': [-1,14,7]}),
    'arithmetic': (5, {'a':[1,0,3], 'b':[4,2]}),
    'divide': (5, {'a':[1,0,3,1], 'b':[2,2]}),
    'gcd': (5, {'a':[2,3,1], 'b':[3,4,1]}),
    'evaluate': (7, {'poly':[2,1,3], 'xs':[0,1,3,8,-1]}),
    'interpolate': (7, {'points':[[0,2],[1,6],[3,4]]}),
    # 含错候选搜索的预置场景：不填 max_degree/max_errors 时仍为上面的经典插值。
    'interpolate_ambiguous': (7, {'points':[[0,2],[1,6],[3,4]],
                                  'max_degree':5, 'max_errors':0}),
    'interpolate_noisy_gf7': (7, {'points':[[0,2],[1,6],[2,2],[3,4],[4,0],[5,5],[6,4]],
                                   'max_degree':2, 'max_errors':1}),
    'interpolate_noisy': (11, {'points':[[0,1],[1,6],[2,10],[3,1],[4,2],[5,5],[6,0],[7,8]],
                               'max_degree':2, 'max_errors':2}),
    'interpolate_many_low_errors': (101, {'points':[[0,2],[1,6],[2,54],[3,52],[4,79],[5,84],
                                                     [6,88],[7,83],[8,32],[9,71],[10,4],[11,10],
                                                     [12,37],[13,4],[14,3],[15,97],[16,17],[17,7],
                                                     [18,33],[19,52],[20,46],[21,5],[22,92],[23,37]],
                                          'max_degree':4, 'max_errors':1}),
    'interpolate_few_many_errors': (7, {'points':[[0,1],[1,1],[2,6],[3,2]],
                                        'max_degree':2, 'max_errors':2}),
    'interpolate_none': (7, {'points':[[0,0],[1,1],[2,0],[3,1]],
                             'max_degree':1, 'max_errors':0}),
    'interpolate_budget': (101, {'points':[[0,1],[1,6],[2,100],[3,85],[4,100],[5,62],[6,55],
                                           [7,0],[8,30],[9,63],[10,67],[11,81],[12,30],[13,84],
                                           [14,46],[15,87],[16,23],[17,23],[18,51],[19,57]],
                                 'max_degree':6, 'max_errors':8, 'budget_ticks':4000}),
    'multiplicity': (3, {'poly':[2,0,0,1]}),
    'power': (5, {'base':[0,1], 'modulus':[2,0,1], 'exponent':17}),
    'crt': (5, {'constraints':[{'modulus':[4,1],'residue':[2]}, {'modulus':[3,1],'residue':[4]}]})
}


def samples():
    return {name:{'p':p,'operation':name.split('_')[0] if name.startswith('interpolate_') else name,
                  'arguments':args} for name,(p,args) in SAMPLES.items()}
