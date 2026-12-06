class MeteredRing:
    """Quotient ring wrapper counting every real residue-ring multiplication."""

    def __init__(self, ring):
        self.ring = ring
        self.field = ring.field
        self.modulus = ring.modulus
        self.multiplications = 0

    def reduce(self, value):
        return self.ring.reduce(value)

    def multiply(self, left, right):
        self.multiplications += 1
        return self.ring.multiply(left, right)


def modular_power(ring, base, exponent):
    result = ring.reduce((1,))
    base = ring.reduce(base)
    steps = []
    for bit in bin(exponent)[2:] if exponent else '':
        result = ring.multiply(result, result)
        if bit == '1':
            result = ring.multiply(result, base)
        steps.append({'bit': int(bit), 'residue': result})
    return result, steps


def chain_cost(exponent):
    """Shared squaring-chain multiplications needed by a positive exponent."""
    return max(0, exponent.bit_length() - 1)


def accumulation_cost(exponent):
    """Per-exponent result-chain multiplications, never shared."""
    return max(0, bin(exponent).count('1') - 1)


def standalone_cost(exponent):
    """What a single modular-power call for this exponent would cost."""
    return chain_cost(exponent) + accumulation_cost(exponent)


def _build_chain(metered, chain_length, chain, budget, evidence):
    """Extend the shared squaring chain; return False once the budget is exhausted."""
    while len(chain) < chain_length:
        previous_index = len(chain) - 1
        if metered.multiplications >= budget:
            return False
        residue = metered.multiply(chain[-1], chain[-1])
        entry = {'index': len(chain), 'left_chain_index': previous_index,
                 'right_chain_index': previous_index, 'residue': residue,
                 'multiplication_number': metered.multiplications}
        chain.append(residue)
        evidence.append(entry)
    return True


def _build_item(metered, exponent, chain_length, chain, budget, evidence):
    """Run the private result chain of one exponent, reusing shared prefixes."""
    bit_indices = [position for position in range(chain_length - 1, -1, -1)
                   if (exponent >> position) & 1]
    anchor_index = bit_indices[0]
    accumulations = []
    if accumulation_cost(exponent) == 0:
        return {'anchor_chain_index': anchor_index, 'bit_indices': bit_indices,
                'accumulations': accumulations, 'residue': chain[anchor_index]}
    result = chain[anchor_index]
    for position in bit_indices[1:]:
        if metered.multiplications >= budget:
            return None
        factor = chain[position]
        residue = metered.multiply(result, factor)
        accumulations.append({'left_residue': result, 'right_chain_index': position,
                              'right_residue': factor, 'residue': residue,
                              'multiplication_number': metered.multiplications})
        result = residue
    return {'anchor_chain_index': anchor_index, 'bit_indices': bit_indices,
            'accumulations': accumulations, 'residue': result}


def _incremental_cost(exponent, chain_length):
    """New residue-ring multiplications if this exponent were processed now."""
    chain_extra = max(0, chain_cost(exponent) + 1 - chain_length)
    return chain_extra + accumulation_cost(exponent)


def batch_modular_power(ring, base, entries, budget):
    """Same-base modular powers for many exponents under one multiplication budget.

    entries: sequence of (position, exponent, required) tuples.
    Shared squaring-chain residues are produced once; duplicated exponents still
    pay their private accumulation multiplications. Required exponents are
    completed first. No residue is ever reported for an unfinished exponent.
    """
    metered = MeteredRing(ring)
    base_residue = metered.reduce(base)
    chain = [base_residue]
    chain_evidence = []
    items = [{'position': position, 'exponent': exponent, 'required': required,
              'projected_chain_squarings': chain_cost(exponent),
              'projected_accumulations': accumulation_cost(exponent),
              'status': 'incomplete'}
             for position, exponent, required in entries]

    def process(index):
        exponent = items[index]['exponent']
        if exponent == 0:
            items[index].update(status='complete', residue=metered.reduce((1,)),
                                anchor_chain_index=None, bit_indices=[],
                                accumulations=[], chain_squarings_used=0,
                                accumulations_used=0, multiplications_used=0)
            return True
        needed = _incremental_cost(exponent, len(chain))
        if metered.multiplications + needed > budget:
            return False
        squarings_before = len(chain) - 1
        built = _build_chain(metered, chain_cost(exponent) + 1,
                             chain, budget, chain_evidence)
        if not built:
            return False
        chain_used = (len(chain) - 1) - squarings_before
        private = _build_item(metered, exponent, len(chain), chain, budget, chain_evidence)
        if private is None:
            return False
        items[index].update(status='complete', **private,
                            chain_squarings_used=chain_used,
                            accumulations_used=len(private['accumulations']),
                            multiplications_used=chain_used + len(private['accumulations']))
        return True

    # Required exponents first, in the caller's request order.
    for index, item in enumerate(items):
        if item['required']:
            process(index)

    # Optional exponents: cheapest additional work first, request order as tie-break.
    while True:
        candidates = [index for index, item in enumerate(items)
                      if not item['required'] and item['status'] == 'incomplete']
        if not candidates:
            break
        choice = min(candidates, key=lambda idx:
                     (_incremental_cost(items[idx]['exponent'], len(chain)), idx))
        if not process(choice):
            break

    completed = sum(1 for item in items if item['status'] == 'complete')
    required_total = sum(1 for item in items if item['required'])
    required_done = sum(1 for item in items if item['required']
                        and item['status'] == 'complete')
    return {
        'base': base_residue,
        'chain': chain_evidence,
        'items': items,
        'budget': budget,
        'multiplications_used': metered.multiplications,
        'budget_remaining': budget - metered.multiplications,
        'completed': completed,
        'required_total': required_total,
        'required_completed': required_done,
    }
