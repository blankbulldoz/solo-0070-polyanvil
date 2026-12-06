SAMPLES = {
    'normalize': (7, {'poly': [-1,14,7]}),
    'arithmetic': (5, {'a':[1,0,3], 'b':[4,2]}),
    'divide': (5, {'a':[1,0,3,1], 'b':[2,2]}),
    'gcd': (5, {'a':[2,3,1], 'b':[3,4,1]}),
    'evaluate': (7, {'poly':[2,1,3], 'xs':[0,1,3,8,-1]}),
    'interpolate': (7, {'points':[[0,2],[1,6],[3,4]]}),
    'multiplicity': (3, {'poly':[2,0,0,1]}),
    'power': (5, {'base':[0,1], 'modulus':[2,0,1], 'exponent':17}),
    'crt': (5, {'constraints':[{'modulus':[4,1],'residue':[2]}, {'modulus':[3,1],'residue':[4]}]}),
    # GF(5) 四个二次模构成交错共享因子环：
    # A=(x+1)(x+2)，B=(x+2)(x+3)，C=(x+3)(x+4)，D=(x+4)(x+1)；
    # 相邻模分别共享 x+2、x+3、x+4、x+1，公共模 lcm=x^4+4=[4,0,0,0,1]，
    # 预置未知多项式 X=x^3+2x+3=[3,2,0,1]。
    'crt_union': (5, {'constraints': [
        {'modulus': [2,3,1], 'residue': [4,4]},
        {'modulus': [1,0,1], 'residue': [3,1]},
        {'modulus': [2,2,1], 'residue': [2,4]},
        {'modulus': [4,0,1], 'residue': [3,3]},
    ]})
}


def samples():
    return {name:{'p':p,'operation':name,'arguments':args} for name,(p,args) in SAMPLES.items()}
