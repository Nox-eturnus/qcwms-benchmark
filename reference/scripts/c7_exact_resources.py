"""C7 compositional exact resource expressions for the accepted C6 implementation.

Costs are multisets of named reversible kernels, not asymptotic gate guesses.
Alternate adder/comparator costs require an explicit complete valuation; only
the accepted RIPPLE_ACC/PREFIX realization is certified against C6 circuits.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

from scripts import c5_scalable_chain as s
from scripts import c6_clean_phase_oracle as c6


def positive(x, name):
    return s.positive(x, name)


def support_model(bit_depth, scales, channels, policy, adder='RIPPLE_ACC', comparator='PREFIX'):
    """Image-independent symbolic schedule from signed support multiplicities.

scales is a list of channel -> three coefficient maps (centre, minus, plus).
Offsets identify pixel-query locations, so overlap and signed cancellation are
explicit inputs. Support cardinalities alone cannot determine cache savings.
"""
    b = positive(bit_depth, 'bit_depth')
    s.c3.validate_policy(policy)
    if (type(channels) not in (tuple, list) or not channels or
            any(type(c) is not str or not c for c in channels) or len(set(channels)) != len(channels)):
        raise ValueError('channels must be distinct nonempty names')
    if type(scales) is not list or not scales:
        raise ValueError('scales must be a nonempty list')
    for choice in (adder, comparator):
        if type(choice) is not str or not choice.isidentifier():
            raise ValueError('kernel choice must be an explicit identifier')
    coefficients = {}
    for j, scale in enumerate(scales, 1):
        if type(scale) is not dict or set(scale) != set(channels):
            raise ValueError('every scale must contain every channel')
        for c in channels:
            if type(scale[c]) is not list or len(scale[c]) != 3:
                raise ValueError('three support maps required per channel')
            for p, mapping in zip((0, -1, 1), scale[c]):
                if type(mapping) is not dict:
                    raise ValueError('support must be a coefficient map')
                for off, value in mapping.items():
                    if (type(off) is not tuple or len(off) != 2 or
                            any(type(v) is not int for v in off) or type(value) is not int or value == 0):
                        raise ValueError('strict integer offset and nonzero signed coefficient required')
                coefficients[j, c, p] = mapping
    keys = list(coefficients)
    offsets = sorted(set().union(*(set(m) for m in coefficients.values())))
    groups = []
    if policy == 'RECOMPUTE':
        groups = [([off], {key: v}) for key, m in coefficients.items() for off, v in m.items()]
    else:
        buckets = {}
        for off in offsets:
            vector = tuple(coefficients[k].get(off, 0) for k in keys)
            key = vector if policy == 'REUSE_PARTIAL_SUMS' else off
            buckets.setdefault(key, ([], {k: v for k, v in zip(keys, vector) if v}))[0].append(off)
        groups = list(buckets.values())
    # Four arithmetic traversals: U=B copy B^-1, then U^-1 around kickback.
    per_offset = 4 if policy == 'REUSE_PARTIAL_SUMS' else 2
    attribution = Counter()
    for offs, consumers in groups:
        owners = '+'.join(c for c in channels if any(k[1] == c for k in consumers))
        attribution[owners] += 4 * per_offset * len(offs)
    return dict(bit_depth=b, j_max=len(scales), channels=list(channels), policy=policy,
                adder=adder, comparator=comparator, coefficients=coefficients, groups=groups,
                offset_count=len(offsets), nonzero_support_entries=sum(map(len, coefficients.values())),
                compute_queries=per_offset * sum(len(g[0]) for g in groups),
                Q_P=4 * per_offset * sum(len(g[0]) for g in groups),
                query_attribution=dict(attribution))


def geometry_model(height, width, bit_depth, j_max, policy):
    """Count the periodic geometry used by C5 without loading an image/circuit."""
    for x, name in ((height, 'height'), (width, 'width'), (j_max, 'j_max')):
        positive(x, name)
    positive(bit_depth, 'bit_depth')
    # Explicit finite host guard; symbolic formulas below have no such science cap.
    if 24 * height * width * j_max > 10_000_000 or bit_depth + 2*j_max > 4096:
        raise ValueError('C7 geometry host budget exceeded before allocation')
    scales = [{o: [s.support_coefficients(height, width, j, o, p) for p in (0, -1, 1)]
               for o in ('H', 'V')} for j in range(1, j_max+1)]
    return support_model(bit_depth, scales, ('H', 'V'), policy)


def expression(case, adder='RIPPLE_ACC', comparator='PREFIX'):
    """Exact multiset G_P=4 G_B+2 G_copy+G_kickback and allocation for C6.

The geometry is value independent; QUERY is a symbolic original-b-bit pixel
query cost. Actual QROM gates additionally depend on stored pixel bit patterns.
"""
    H, W, b = len(case['image']), len(case['image'][0]), case['bit_depth']
    J = 1 if case.get('ablation', 'FULL_CHAIN') == 'ONE_SCALE' else case['j_max']
    m = geometry_model(H, W, b, J, case['policy'])
    for name in (adder, comparator):
        if type(name) is not str or not name.isidentifier():
            raise ValueError('explicit kernel choice identifier required')
    m.update(adder=adder, comparator=comparator)
    lp, lq = s.c3.validate_rational(case['lambda_rational'])
    cp, cq = s.c3.validate_rational(case['coverage_rational'])
    s.old._choice(case['weight_family'], ('UNIFORM', 'COARSE_LINEAR'), 'weight_family')
    s.old._choice(case['sign_policy'], ('OFF', 'ANCHOR_FINE'), 'sign_policy')
    s.old._choice(case['fine_floor'], ('OFF', 'ON_AT_PRIMARY_THRESHOLD'), 'fine_floor')
    ablation = case.get('ablation', 'FULL_CHAIN')
    s.old._choice(ablation, s.old.ABLATIONS, 'ablation')
    weights = s.b2.weights_for(case['weight_family'], J)
    sw = sum(weights).bit_length()
    pw, mw = b + (4*H*W).bit_length(), b + 2*J
    nr, nc = s.c1.addr_width(H), s.c1.addr_width(W)
    terms = Counter({('VALID', H, W): 1})

    def add(source, dest, value, multiplicity=1):
        for shift in range(abs(value).bit_length()):
            if (abs(value) >> shift) & 1 and shift < dest:
                terms[adder, dest-shift, min(source, dest-shift)] += multiplicity

    for offs, consumers in m['groups']:
        passes = 2 if m['policy'] == 'REUSE_PARTIAL_SUMS' else 1
        for r, c in offs:
            terms[('QUERY',)] += 2*passes
            terms['REFLECT', H, nr, r] += 2*passes
            terms['REFLECT', W, nc, c] += 2*passes
            if passes == 2:
                add(b, pw, 1, 2)
        for (j, o, p), v in consumers.items():
            add(pw if passes == 2 else b, b+2*j, v)
    for j in range(1, J+1):
        n = b+2*j
        for o in ('H', 'V'):
            terms['ABS', n] += 3
            terms['THRESHOLD', n, s.b2.threshold_value(j,b,lp,lq)] += 1
            terms[comparator, n, True] += 1
            terms[comparator, n, False] += 1
            # nonzero, same sign, sign-policy conjunction, maxima, contribution.
            terms[('X',)] += 2 + 2*n
            terms['MCX', n] += 1
            if j != 1:
                terms['MCX', 1] += 2
            if case['sign_policy'] == 'OFF' or ablation == 'ONE_SCALE':
                terms[('X',)] += 1
            else:
                terms['MCX', 2 if j == 1 else 3] += 1
            terms['MCX', 3] += 1
            terms['MCX', 2] += 1
            terms['INCREMENT', sw, weights[j-1]] += 1
    lmin = 1 if ablation in ('ONE_SCALE','MAXIMA_WITHOUT_CHAIN_THRESHOLD') else s.b2.score_threshold(J,case['weight_family'],cp,cq)
    terms['THRESHOLD', sw, lmin] += 2
    terms['MCX', 1 if case['fine_floor'] == 'OFF' or ablation == 'ONE_SCALE' else 2] += 2
    complete = Counter({k: 4*v for k,v in terms.items()})
    # Each C5 copies two scores, two orientations, then a three-gate OR.
    complete['MCX', 1] += 2*(2*sw+4)+1
    complete['MCX', 2] += 2
    scratch = max(2*max(mw,pw), s.c2._fused_workspace_size(H,nr),
                  s.c2._fused_workspace_size(W,nc), nr+nc+8)
    allocated = (2*(nr+nc)+b+pw+scratch+mw+1 +
                 12*sum(b+2*j for j in range(1,J+1))+16*J+4*sw+8)
    return dict(model=m, compute_terms=terms, terms=complete, allocated_qubits=allocated,
                address_qubits=nr+nc, phase_qubits=1, workspace_qubits=allocated-nr-nc-1,
                score_width=sw, response_widths=[b+2*j for j in range(1,J+1)],
                original_pixel_chunks=(b+31)//32)


def histogram(program):
    return Counter(mask.bit_count() for mask, desired, target in program)


def _tiny_component(key):
    """Instantiate only certified arithmetic kernels, never the whole oracle."""
    from qiskit import QuantumCircuit
    kind, *args = key
    if kind == 'RIPPLE_ACC':
        return s.c2.build_structured_accumulator_circuit(*args, c6.DEFAULT_BUDGET)
    if kind == 'ABS':
        return s.c2.build_structured_abs_circuit(args[0], args[0], c6.DEFAULT_BUDGET)
    if kind == 'REFLECT':
        return s.c2.build_structured_centre_to_reflected_circuit(*args, c6.DEFAULT_BUDGET)
    if kind == 'VALID':
        return s.c2.build_structured_valid_flag_circuit(*args, c6.DEFAULT_BUDGET)
    if kind == 'THRESHOLD':
        n, value = args
        qc = QuantumCircuit(n+1)
        s.threshold(qc, list(range(n)), value, n)
    elif kind == 'PREFIX':
        n, inclusive = args
        qc = QuantumCircuit(3*n+1)
        s.compare(qc, list(range(n)), list(range(n,2*n)), 3*n, list(range(2*n,3*n)), inclusive)
    elif kind == 'INCREMENT':
        n, value = args
        qc = QuantumCircuit(n+1)
        s.increment(qc, n, list(range(n)), value)
    else:
        raise ValueError(f'unsupported certified kernel: {key}')
    return qc


@lru_cache(maxsize=1024)
def _kernel_histogram(key):
    if key == ('X',):
        return ((0,1),)
    if key[0] == 'MCX':
        return ((key[1],1),)
    return tuple(sorted(histogram(s.c2.compile_permutation_program(_tiny_component(key), c6.DEFAULT_BUDGET)).items()))


def query_histogram(image, b):
    """Original-pixel C1 chunks plus C5 validity control, including decoder Xs."""
    nr, nc = s.c1.addr_width(len(image)), s.c1.addr_width(len(image[0]))
    out = Counter()
    for start in range(0,b,32):
        chunk = min(32,b-start)
        pixels = [[(v>>start)&((1<<chunk)-1) for v in line] for line in image]
        qc = s.c1.build_budgeted_image_oracle(pixels, chunk, dict(
            max_pixels=4096,max_qubits=16384,max_bit_depth=32,max_storage_bits=1000000,max_gates=100000000))
        for mask, desired, target in s.c2.compile_permutation_program(qc,c6.DEFAULT_BUDGET):
            out[mask.bit_count()+1] += 1
            out[0] += 2*(mask & ~desired).bit_count()
    return +out


def value_expression(terms, costs):
    """Exact linear functional for a supplied adder/comparator cost choice.

Every used kernel needs a nonnegative integer cost in the SAME declared unit.
This interface permits alternate theoretical implementations without claiming
that their costs were measured on the accepted executable.
"""
    if set(costs) != set(terms):
        raise ValueError('complete exact kernel valuation required')
    if any(type(v) is not int or v < 0 for v in (*terms.values(), *costs.values())):
        raise ValueError('strict nonnegative integer multiplicities/costs required')
    return sum(terms[k]*costs[k] for k in terms)


def predicted_histogram(expr, image):
    if (expr['model']['adder'],expr['model']['comparator']) != ('RIPPLE_ACC','PREFIX'):
        raise ValueError('alternate kernels require an explicit theoretical valuation')
    q = query_histogram(image, expr['model']['bit_depth'])
    result = Counter()
    for key, count in expr['terms'].items():
        h = q if key == ('QUERY',) else dict(_kernel_histogram(key))
        for controls, n in h.items():
            result[controls] += count*n
    return +result


def transpilation(qc):
    """Fixed no-ancilla MCX synthesis, u/cx, no routing or optimization."""
    from qiskit import transpile
    from qiskit.transpiler.passes.synthesis.high_level_synthesis import HLSConfig
    return transpile(qc, basis_gates=['u','cx'], optimization_level=0,
                     seed_transpiler=0, hls_config=HLSConfig(mcx=['noaux_v24']))


@lru_cache(maxsize=256)
def primitive_transpiled_cost(controls):
    from qiskit import QuantumCircuit
    qc = QuantumCircuit(controls+1)
    s.c2._append_mcx(qc, list(range(controls)), controls)
    return tuple(sorted(transpilation(qc).count_ops().items()))


def reconcile(case, transpile_small=False):
    """Fresh executable admission and independent compositional count check."""
    expr = expression(case)
    bundle = c6.build_phase_oracle(**case)
    pg, spans = s.c2.compile_permutation_program_with_spans(bundle['circuit'],bundle['budget'])
    predicted = predicted_histogram(expr,case['image'])
    measured = histogram(pg)
    if predicted != measured or expr['allocated_qubits'] != bundle['circuit'].num_qubits:
        raise ValueError(f'C7 symbolic/executable gate or allocation mismatch: {predicted} vs {measured}')
    if len(spans) != expr['model']['Q_P']:
        raise ValueError('C7 symbolic/executable query mismatch')
    half = bundle['kickback_primitive_index']
    directions = [sum(end<=half for start,end,*_ in spans),sum(start>half for start,end,*_ in spans)]
    if directions != [len(spans)//2]*2:
        raise ValueError('C7 forward/inverse queries mismatch')
    result = dict(Q_P=len(spans), c5_forward_queries=directions[0], c5_inverse_queries=directions[1],
                  primitive_histogram={str(k):v for k,v in sorted(measured.items())},
                  primitive_gates=len(pg), allocated_qubits=expr['allocated_qubits'],
                  workspace_qubits=expr['workspace_qubits'], address_qubits=expr['address_qubits'],
                  query_attribution=expr['model']['query_attribution'],
                  response_widths=expr['response_widths'], score_width=expr['score_width'],
                  original_pixel_chunks=expr['original_pixel_chunks'],
                  terms=[dict(kernel=list(k),multiplicity=v) for k,v in sorted(expr['terms'].items())],
                  transpiled=None)
    if transpile_small:
        if len(pg)>100000 or max(measured,default=0)>16:
            raise ValueError('C7 transpilation host budget exceeded')
        expected = Counter()
        for k,n in measured.items():
            for gate,cost in primitive_transpiled_cost(k):
                expected[gate] += n*cost
        actual = transpilation(bundle['circuit'])
        if Counter(actual.count_ops()) != expected:
            raise ValueError(f'C7 transpiled cost mismatch: {actual.count_ops()} vs {expected}')
        result['transpiled'] = dict(counts=dict(sorted(expected.items())), depth=actual.depth(),
                                    num_qubits=actual.num_qubits, basis=['u','cx'],
                                    optimization_level=0, seed=0, mcx='noaux_v24', routing=None)
    return result
