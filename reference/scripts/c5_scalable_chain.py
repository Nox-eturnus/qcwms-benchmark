"""Resource-budgeted C5 extension, preserving the accepted bounded C5 path.

Only original pixel bits enter QROM. Periodic support coefficients depend on
geometry, never on image values. Native reversible arithmetic produces scores.
"""
from __future__ import annotations

from scripts import c1_image_oracle as c1
from scripts import c2_structured_arithmetic as c2
from scripts import c3_reversible_reuse as c3
from scripts import c5_cross_scale_chain as old
from scripts import b2_exact_maxima_chain as b2

DEFAULT_BUDGET = dict(max_qubits=16384, max_gates=100000000,
                      max_samples=65536, max_table_entries=1000000,
                      max_storage_bits=1000000, max_width=256, max_pixels=4096)


def limits_for(budget=None):
    if budget is not None and (type(budget) is not dict or set(budget) != set(DEFAULT_BUDGET)):
        raise ValueError("budget must contain exactly the documented resource keys")
    return c2._check_budget_dict(DEFAULT_BUDGET if budget is None else budget)


def positive(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive strict integer")
    return value


def support_coefficients(height, width, j, orientation, probe):
    """Exact signed multiplicities modulo reflection periods; no image access.

    For [a,b), count residue t mod p using floor differences. This includes
    every raw support occurrence even when the scale exceeds image dimensions.
    Probe displacement is applied before reflection, as required by B1/B2.
    """
    h = 1 << (j - 1)
    dr, dc = ((0, probe) if orientation == "H" else (probe, 0))
    def count(a, b, t, p):
        return (b - 1 - t) // p - (a - 1 - t) // p
    out = {}
    for r in range(2 * height):
        for c in range(2 * width):
            full_r = count(-h + dr, h + dr, r, 2 * height)
            full_c = count(-h + dc, h + dc, c, 2 * width)
            if orientation == "H":
                v = full_r * (count(-h + dc, dc, c, 2 * width)
                              - count(dc, h + dc, c, 2 * width))
            else:
                v = full_c * (count(-h + dr, dr, r, 2 * height)
                              - count(dr, h + dr, r, 2 * height))
            if v:
                out[r, c] = v
    return out


def threshold(circuit, bits, value, target):
    """Clean XOR of unsigned bits >= constant, by disjoint prefix terms."""
    if value <= 0:
        circuit.x(target)
        return
    if value >= 1 << len(bits):
        return
    for k in range(len(bits)):
        if not (value >> k) & 1:
            controls = [bits[k], *bits[k + 1:]]
            opens = [False] + [not bool((value >> i) & 1) for i in range(k + 1, len(bits))]
            c2._append_open_mcx(circuit, controls, opens, target)
    c2._append_open_mcx(circuit, bits,
                        [not bool((value >> i) & 1) for i in range(len(bits))], target)


def compare(circuit, left, right, target, equal_bits, inclusive):
    """Clean unsigned GT/GE. Equality wires are temporary, not truth tables."""
    for a, b, e in zip(left, right, equal_bits):
        circuit.x(e)
        circuit.cx(a, e)
        circuit.cx(b, e)
    for i in range(len(left)):
        c2._append_open_mcx(circuit, [left[i], right[i], *equal_bits[i + 1:]],
                            [False, True] + [False] * (len(left) - i - 1), target)
    if inclusive:
        c2._append_mcx(circuit, equal_bits, target)
    for a, b, e in zip(left, right, equal_bits):
        circuit.cx(b, e)
        circuit.cx(a, e)
        circuit.x(e)


def increment(circuit, enable, score, value):
    for low in range(len(score)):
        if (value >> low) & 1:
            for high in range(len(score) - 1, low, -1):
                c2._append_mcx(circuit, [enable, *score[low:high]], score[high])
            circuit.cx(enable, score[low])


def build_chain_circuit(image, bit_depth, j_max, lambda_rational, weight_family,
                        coverage_rational, sign_policy, fine_floor, policy,
                        ablation="FULL_CHAIN", budget=None):
    """C5 clean XOR outputs for positive b,J subject to caller resource budgets.

    CACHE_INTENSITIES shares each periodic pixel load across all consumers.
    REUSE_PARTIAL_SUMS shares sums of offsets with identical coefficient vectors.
    RECOMPUTE loads each consumer separately. No C3/C4 defaults are mutated.
    """
    lim = limits_for(budget)
    b, requested_j = positive(bit_depth, "bit_depth"), positive(j_max, "j_max")
    if b + 2 * requested_j > lim["max_width"]:
        raise ValueError("response width budget exceeded before allocation")
    old._choice(ablation, old.ABLATIONS, "ablation")
    old._choice(weight_family, ("UNIFORM", "COARSE_LINEAR"), "weight_family")
    old._choice(sign_policy, ("OFF", "ANCHOR_FINE"), "sign_policy")
    old._choice(fine_floor, ("OFF", "ON_AT_PRIMARY_THRESHOLD"), "fine_floor")
    c3.validate_policy(policy)
    lp, lq = c3.validate_rational(lambda_rational)
    cp, cq = c3.validate_rational(coverage_rational)
    J = 1 if ablation == "ONE_SCALE" else requested_j
    if type(image) not in (list, tuple) or not image or type(image[0]) not in (list, tuple) or not image[0]:
        raise ValueError("image must be a nonempty rectangular list/tuple")
    H, W = len(image), len(image[0])
    if H * W > lim["max_pixels"] or H * W * b > lim["max_storage_bits"]:
        raise ValueError("image storage/pixel budget exceeded before allocation")
    for row in image:
        if type(row) not in (list, tuple) or len(row) != W:
            raise ValueError("ragged image")
        if any(type(v) is not int or v < 0 or v.bit_length() > b for v in row):
            raise ValueError("pixel outside strict unsigned bit-depth domain")
    nr, nc = c1.addr_width(H), c1.addr_width(W)
    weights = b2.weights_for(weight_family, J)
    sw = sum(weights).bit_length()
    lmin = 1 if ablation in ("ONE_SCALE", "MAXIMA_WITHOUT_CHAIN_THRESHOLD") else b2.score_threshold(J, weight_family, cp, cq)
    mw = b + 2 * J
    pw = b + (4 * H * W).bit_length()
    scratch_width = max(2 * max(mw, pw), c2._fused_workspace_size(H, nr), c2._fused_workspace_size(W, nc), nr + nc + 8)
    qubit_bound = 2 * (nr + nc) + b + pw + scratch_width + mw + 1
    qubit_bound += 12 * sum(b + 2 * j for j in range(1, J + 1)) + 16 * J + 4 * sw + 7
    entries = 24 * H * W * J
    if max(mw, pw, sw) > lim["max_width"] or qubit_bound > lim["max_qubits"]:
        raise ValueError("total width/qubit budget exceeded before allocation")
    if entries > lim["max_table_entries"] or qubit_bound + H * W * b > lim["max_storage_bits"]:
        raise ValueError("geometry/storage budget exceeded before allocation")
    keys = [(j, o, p) for j in range(1, J + 1) for o in ("H", "V") for p in (0, -1, 1)]
    coeff = {k: support_coefficients(H, W, *k) for k in keys}
    offsets = sorted(set().union(*(set(v) for v in coeff.values())))
    groups = []
    if policy == "RECOMPUTE":
        groups = [([off], {k: v}) for k in keys for off, v in coeff[k].items()]
    else:
        grouped = {}
        for off in offsets:
            vector = tuple(coeff[k].get(off, 0) for k in keys)
            group_key = vector if policy == "REUSE_PARTIAL_SUMS" else off
            grouped.setdefault(group_key, ([], {k: v for k, v in zip(keys, vector) if v}))[0].append(off)
        groups = list(grouped.values())
    # Conservative actual primitive bound, before Qiskit register allocation.
    reflection_bound = max((c2._fused_gate_bound(H, nr, r) + c2._fused_gate_bound(W, nc, c)
                            for r, c in offsets), default=0)
    query_bound = H * W * (b + 4 * (nr + nc) * ((b + 31) // 32))
    gate_bound = 10000 * J * (mw * mw + sw * sw + 1)
    for offs, vector in groups:
        # Partial sums are computed and uncomputed; entire C5 compute is reversed.
        gate_bound += 8 * len(offs) * (2 * reflection_bound + 2 * query_bound + 32 * pw + 16)
        gate_bound += 2 * sum(abs(v).bit_count() * (32 * mw + 16) for v in vector.values())
    if gate_bound > lim["max_gates"]:
        raise ValueError("gate budget exceeded before allocation")
    from qiskit import QuantumCircuit, QuantumRegister
    row, col = QuantumRegister(nr, "row"), QuantumRegister(nc, "col")
    rr, rc = QuantumRegister(nr, "reflected_row"), QuantumRegister(nc, "reflected_col")
    pixel, partial = QuantumRegister(b, "pixel"), QuantumRegister(pw, "partial")
    scratch, equal = QuantumRegister(scratch_width, "scratch"), QuantumRegister(mw, "equal")
    valid = QuantumRegister(1, "valid")
    responses = {k: QuantumRegister(b + 2*k[0], f"response_{k[0]}{k[1]}_{k[2]+1}") for k in keys}
    magnitudes = {k: QuantumRegister(len(v), f"magnitude_{k[0]}{k[1]}_{k[2]+1}") for k, v in responses.items()}
    flags = QuantumRegister(16 * J, "flags")
    scores = {o: QuantumRegister(sw, f"score_{o}") for o in ("H", "V")}
    marks = QuantumRegister(4, "marks")
    output = QuantumRegister(2 * sw + 3, "output")
    regs = [row, col, rr, rc, pixel, partial, scratch, equal, valid, *responses.values(), *magnitudes.values(), flags, *scores.values(), marks]
    compute = QuantumCircuit(*regs, name="C5_SCALABLE_COMPUTE")
    vb = c2.build_structured_valid_flag_circuit(H, W, lim)
    compute.compose(vb, qubits=[*row, *col, *valid, *scratch[:vb.num_qubits-nr-nc-1]], inplace=True)
    query = QuantumCircuit(nr + nc + 1 + b, name="O_I_C5_PIXEL_QUERY")
    # Chunked original-pixel XOR loads retain C1's accepted <=32-bit constructor.
    # Adding the valid control to every admitted primitive preserves identity on
    # invalid base addresses, including the decoder's temporary X operations.
    for start in range(0, b, 32):
        chunk = min(32, b-start)
        pixels = [[(v >> start) & ((1 << chunk)-1) for v in line] for line in image]
        base = c1.build_budgeted_image_oracle(pixels, chunk, dict(max_pixels=lim["max_pixels"], max_qubits=lim["max_qubits"], max_bit_depth=32, max_storage_bits=lim["max_storage_bits"], max_gates=lim["max_gates"]))
        for mask, desired, target in c2.compile_permutation_program(base, lim):
            remap = lambda i: i if i < nr+nc else i+1+start
            controls = [remap(i) for i in range(base.num_qubits) if (mask >> i) & 1]
            opens = [not bool((desired >> i) & 1) for i in range(base.num_qubits) if (mask >> i) & 1]
            c2._append_open_mcx(query, controls + [nr+nc], opens + [False], remap(target.bit_length()-1))
    qgate = query.to_gate()
    cache, add_cache = {}, {}
    query_count = 0
    def add(qc, source, destination, value):
        for shift in range(abs(value).bit_length()):
            if not (abs(value) >> shift) & 1 or shift >= len(destination):
                continue
            n, v = len(destination)-shift, min(len(source), len(destination)-shift)
            key = n, v, value < 0
            if key not in add_cache:
                block = c2.build_structured_accumulator_circuit(n, v, lim)
                add_cache[key] = (block.inverse() if value < 0 else block).to_gate()
            qc.append(add_cache[key], [*destination[shift:], *source[:v], *scratch[:2*n-1]])
    def load(qc, off):
        nonlocal query_count
        c3._append_reflection(qc, height=H, width=W, base_row=list(row), base_col=list(col), refl_row=list(rr), refl_col=list(rc), scratch=list(scratch), offset=off, cache=cache, c2_budget=lim)
        qc.append(qgate, [*rr, *rc, *valid, *pixel])
        query_count += 1
    def unload(qc, off):
        nonlocal query_count
        qc.append(qgate, [*rr, *rc, *valid, *pixel])
        c3._append_reflection(qc, height=H, width=W, base_row=list(row), base_col=list(col), refl_row=list(rr), refl_col=list(rc), scratch=list(scratch), offset=off, cache=cache, c2_budget=lim)
        query_count += 1
    for offs, vector in groups:
        if policy == "REUSE_PARTIAL_SUMS":
            block = QuantumCircuit(*regs, name="C5_PARTIAL")
            for off in offs:
                load(block, off)
                add(block, list(pixel), list(partial), 1)
                unload(block, off)
            compute.compose(block, inplace=True)
            for k, v in vector.items():
                add(compute, list(partial), list(responses[k]), v)
            compute.compose(block.inverse(), inplace=True)
            query_count += 2 * len(offs)
        else:
            off = offs[0]
            load(compute, off)
            for k, v in vector.items():
                add(compute, list(pixel), list(responses[k]), v)
            unload(compute, off)
    for k in keys:
        n = len(responses[k])
        ab = c2.build_structured_abs_circuit(n, n, lim)
        compute.append(ab.to_gate(), [*responses[k], *magnitudes[k], *scratch[:2*n-1]])
    for j in range(1, J+1):
        for oi, o in enumerate(("H", "V")):
            i = 2*(j-1)+oi
            f = list(flags[8*i:8*i+8])
            central = list(responses[j,o,0])
            mag = list(magnitudes[j,o,0])
            threshold(compute, mag, b2.threshold_value(j,b,lp,lq), f[0])
            compare(compute, mag, list(magnitudes[j,o,-1]), f[1], list(equal[:len(mag)]), True)
            compare(compute, mag, list(magnitudes[j,o,1]), f[2], list(equal[:len(mag)]), False)
            compute.x(f[3])
            c2._append_open_mcx(compute, central, [True]*len(central), f[3])
            compute.x(f[4])
            if j != 1:
                compute.cx(central[-1], f[4])
                compute.cx(responses[1,o,0][-1], f[4])
            if sign_policy == "OFF" or ablation == "ONE_SCALE":
                compute.x(f[5])
            else:
                controls = [f[3], f[4]] + ([] if j == 1 else [flags[8*oi+3]])
                c2._append_mcx(compute, controls, f[5])
            c2._append_mcx(compute, f[:3], f[6])
            chosen = f[0] if ablation in ("ONE_SCALE", "MULTISCALE_WITHOUT_MAXIMA") else f[6]
            compute.ccx(chosen, f[5], f[7])
            increment(compute, f[7], list(scores[o]), weights[j-1])
    for oi, o in enumerate(("H", "V")):
        threshold(compute, list(scores[o]), lmin, marks[oi])
        if fine_floor == "OFF" or ablation == "ONE_SCALE":
            compute.cx(marks[oi], marks[2+oi])
        else:
            compute.ccx(marks[oi], flags[8*oi], marks[2+oi])
    circuit = QuantumCircuit(*regs, output, name="C5_SCALABLE")
    circuit.compose(compute, inplace=True)
    for target, source in zip(output, [*scores['H'], *scores['V'], marks[2], marks[3]]):
        circuit.cx(source, target)
    circuit.cx(marks[2], output[-1])
    circuit.cx(marks[3], output[-1])
    circuit.ccx(marks[2], marks[3], output[-1])
    circuit.compose(compute.inverse(), inplace=True)
    program, query_spans = c2.compile_permutation_program_with_spans(circuit, lim)
    inverse = c2.compile_permutation_program(circuit.inverse(), lim)
    diagnostic_program = c2.compile_permutation_program(compute, lim)
    if circuit.num_qubits > qubit_bound or len(program) > gate_bound:
        raise ValueError("actual circuit exceeds preflight bound")
    if len(query_spans) != 2 * query_count:
        raise ValueError("actual original-pixel query count does not reconcile")
    pos = lambda seq: [circuit.find_bit(q).index for q in seq]
    outputs = dict(L_H=pos(output[:sw]), L_V=pos(output[sw:2*sw]), orientation_H=pos([output[2*sw]]), orientation_V=pos([output[2*sw+1]]), g_t=pos([output[-1]]))
    return dict(circuit=circuit, primitive_program=program, inverse_primitive_program=inverse,
                diagnostic_program=diagnostic_program,
                response_indices={k: pos(reg) for k,reg in responses.items()},
                magnitude_indices={k: pos(reg) for k,reg in magnitudes.items()},
                query_spans=query_spans,
                register_indices=dict(base_row=pos(row), base_column=pos(col), outputs=outputs, workspace=list(range(nr+nc, compute.num_qubits))),
                configuration=dict(bit_depth=b, j_max=J, requested_j_max=requested_j, lambda_rational=[lp,lq], weight_family=weight_family, coverage_rational=[cp,cq], sign_policy=sign_policy, fine_floor=fine_floor, policy=policy, ablation=ablation),
                resources=dict(num_qubits=circuit.num_qubits, primitive_gates=len(program), query_calls=2*query_count, original_pixel_chunks_per_query=(b+31)//32, qubit_bound=qubit_bound, gate_bound=gate_bound, geometry_entries=entries, support_groups=len(groups)),
                geometry=[dict(scale=k[0], orientation=k[1], probe=k[2], raw_occurrences=1 << (2*k[0]), coefficients=[[r,c,v] for (r,c),v in coeff[k].items()]) for k in keys])


def execute_lanes(program, width, basis_inputs, workspace=(), budget=None):
    """Execute admitted native permutations and track nonzero workspace support.

    Peak counts wires not identically zero over the supplied basis support at
    each primitive boundary. This is dynamic occupancy, not a claim of minimal
    allocation or a physical device measurement. Full address support gives an
    exact bound for every superposition on that support with clean workspace.
    """
    lim = limits_for(budget)
    if type(width) is not int or not 0 < width <= lim['max_qubits']:
        raise ValueError('executor width budget')
    if type(program) is not list or len(program) > lim['max_gates']:
        raise ValueError('executor program budget')
    if type(basis_inputs) is not list or not 0 < len(basis_inputs) <= lim['max_samples']:
        raise ValueError('executor lane budget')
    if any(type(x) is not int or x < 0 or x.bit_length() > width for x in basis_inputs):
        raise ValueError('invalid basis input')
    work = set(workspace)
    if len(work) != len(workspace) or any(type(i) is not int or not 0 <= i < width for i in work):
        raise ValueError('invalid workspace indices')
    for item in program:
        if type(item) is not tuple or len(item) != 3 or any(type(x) is not int for x in item):
            raise ValueError('invalid primitive')
        mask, desired, target = item
        if mask < 0 or desired < 0 or target <= 0 or target & (target-1) or (mask|target).bit_length() > width or desired & ~mask or mask & target:
            raise ValueError('invalid primitive controls/target')
    states = [sum(((x >> i)&1) << lane for lane,x in enumerate(basis_inputs)) for i in range(width)]
    live = sum(bool(states[i]) for i in work)
    peak, peak_step = live, 0
    peak_indices = sorted(i for i in work if states[i])
    lane_mask = (1 << len(basis_inputs))-1
    for step,(mask,desired,target) in enumerate(program,1):
        active, rest = lane_mask, mask
        while rest:
            bit = rest & -rest
            s = states[bit.bit_length()-1]
            active &= s if desired & bit else ~s
            rest ^= bit
        i = target.bit_length()-1
        before = bool(states[i])
        states[i] ^= active
        if i in work:
            live += int(bool(states[i]))-int(before)
            if live > peak:
                peak, peak_step = live, step
                peak_indices = sorted(i for i in work if states[i])
    result = [sum(((s >> lane)&1) << i for i,s in enumerate(states)) for lane in range(len(basis_inputs))]
    return result, dict(peak_nonzero_workspace_wires=peak, first_peak_primitive=peak_step,
                        peak_wire_indices=peak_indices, final_nonzero_workspace_wires=live,
                        input_support_size=len(basis_inputs), allocated_workspace_wires=len(work))
