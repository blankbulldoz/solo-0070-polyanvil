SAMPLES = {
    'normalize': (7, {'poly': [-1,14,7]}),
    'arithmetic': (5, {'a':[1,0,3], 'b':[4,2]}),
    'divide': (5, {'a':[1,0,3,1], 'b':[2,2]}),
    'gcd': (5, {'a':[2,3,1], 'b':[3,4,1]}),
    'evaluate': (7, {'poly':[2,1,3], 'xs':[0,1,3,8,-1]}),
    'evaluate_batch': (11, {'xs':[0,1,3,3],
                            'groups':[{'label':'required','priority':2,'polynomials':[[2,1,3],[5,0,4]]},
                                      {'label':'tail','priority':0,'polynomials':[[7,6]]}],
                            'budget':{'mul_add':30,'retained':60}}),
    'interpolate': (7, {'points':[[0,2],[1,6],[3,4]]}),
    'multiplicity': (3, {'poly':[2,0,0,1]}),
    'power': (5, {'base':[0,1], 'modulus':[2,0,1], 'exponent':17}),
    'crt': (5, {'constraints':[{'modulus':[4,1],'residue':[2]}, {'modulus':[3,1],'residue':[4]}]})
}

OPERATION = {'evaluate_batch': 'evaluate'}


def samples():
    return {name:{'p':p,'operation':OPERATION.get(name,name),'arguments':args}
            for name,(p,args) in SAMPLES.items()}
