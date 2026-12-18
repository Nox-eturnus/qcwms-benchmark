"""Bounded reversible C5 scores and Boolean mark; no intermediate measurement.

The public image builder composes fresh accepted C4 executable arithmetic.
The independent counter builder accepts quantum signed responses and C4 flags,
making sign, counter, and threshold boundaries testable without image lookup.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts import b1_bit_exact_response as b1
from scripts import b2_exact_maxima_chain as b2
from scripts import c2_structured_arithmetic as c2
from scripts import c3_reversible_reuse as c3
from scripts import c4_local_maximum as c4

ABLATIONS = ("ONE_SCALE", "MULTISCALE_WITHOUT_MAXIMA",
             "MAXIMA_WITHOUT_CHAIN_THRESHOLD", "FULL_CHAIN")
ROOT = Path(__file__).resolve().parents[1]


def _choice(value, choices, name):
    if type(value) is not str:
        raise TypeError(f"{name} must be a strict string")
    if value not in choices:
        raise ValueError(f"{name} must be one of {choices}")
    return value


def configuration(bit_depth, j_max, weight_family, coverage_rational,
                  sign_policy, fine_floor, ablation):
    """Validate before allocation; J<=3 is inherited from the C4 executable."""
    b = c4._strict_positive(bit_depth, "bit_depth", maximum=8)
    j = c4._strict_positive(j_max, "j_max", maximum=3)
    _choice(weight_family, ("UNIFORM", "COARSE_LINEAR"), "weight_family")
    p, q = c3.validate_rational(coverage_rational)
    _choice(sign_policy, ("OFF", "ANCHOR_FINE"), "sign_policy")
    _choice(fine_floor, ("OFF", "ON_AT_PRIMARY_THRESHOLD"), "fine_floor")
    _choice(ablation, ABLATIONS, "ablation")
    effective_j = 1 if ablation == "ONE_SCALE" else j
    weights = b2.weights_for(weight_family, effective_j)
    threshold = b2.score_threshold(effective_j, weight_family, p, q)
    if ablation in ("ONE_SCALE", "MAXIMA_WITHOUT_CHAIN_THRESHOLD"):
        threshold = 1
    return dict(bit_depth=b, requested_j_max=j, j_max=effective_j,
                weight_family=weight_family, coverage_rational=[p, q],
                sign_policy=sign_policy, fine_floor=fine_floor, ablation=ablation,
                weights=weights, score_width=sum(weights).bit_length(),
                maximum_score=sum(weights), l_min=threshold)


def build_controlled_increment(width, weight):
    """|enable,L> -> |enable,L+enable*weight mod 2**width>, without scratch.

    C5 uses a proven wide-enough clean counter, so the modular circuit never
    wraps on reachable scores. Arbitrary counter inputs retain a total unitary.
    """
    from qiskit import QuantumCircuit
    width = c4._strict_positive(width, "score_width", maximum=16)
    weight = c4._strict_positive(weight, "weight", maximum=(1 << width) - 1)
    circuit = QuantumCircuit(width + 1, name=f"C5_ADD_{weight}")
    for low in range(width):
        if (weight >> low) & 1:
            for high in range(width - 1, low, -1):
                c2._append_mcx(circuit, [0] + list(range(1 + low, 1 + high)), 1 + high)
            circuit.cx(0, 1 + low)
    return circuit


def build_chain_counter(bit_depth, j_max, weight_family, coverage_rational,
                        sign_policy, fine_floor, ablation="FULL_CHAIN", budget=None):
    """Clean XOR of L_H, L_V, orientation marks and final OR into arbitrary outputs.

    Inputs are central two's-complement responses and (threshold,GE,GT) bits
    for H then V at each scale. All inputs are preserved, all scratch is zero
    on exit. Input flags may be arbitrary; image consistency is supplied by C4.
    ONE_SCALE is the B3 finest-scale threshold-response ablation. The other
    ablations retain sign and floor policies, changing only the named component.
    """
    from qiskit import QuantumCircuit, QuantumRegister
    cfg = configuration(bit_depth, j_max, weight_family, coverage_rational,
                        sign_policy, fine_floor, ablation)
    limits = c3.validate_budget(budget)
    j_max, w = cfg["j_max"], cfg["score_width"]
    # Exact wire count, generous polynomial gate bound, checked before registers.
    input_count = sum(2 * (b1.signed_response_width(j, bit_depth) + 3)
                      for j in range(1, j_max + 1))
    extra_count = 10 * j_max + 5 * w + 7
    gate_bound = 1000 * j_max * (bit_depth + 2 * j_max + w * w + 1)
    if input_count + extra_count > limits["max_qubits"]:
        raise ValueError("C5 counter qubit budget exceeded before allocation")
    if input_count + extra_count > limits["max_storage_bits"]:
        raise ValueError("C5 counter storage budget exceeded before allocation")
    if gate_bound > limits["max_gate_count"]:
        raise ValueError("C5 counter gate budget exceeded before allocation")
    responses, flags = {}, {}
    inputs = []
    for j in range(1, j_max + 1):
        for o in ("H", "V"):
            key = f"{o}_J{j}"
            responses[key] = QuantumRegister(b1.signed_response_width(j, bit_depth), f"in_{key}")
            flags[key] = QuantumRegister(3, f"flags_{key}")
            inputs.extend([responses[key], flags[key]])
    nz = QuantumRegister(2 * j_max, "c5_nonzero")
    equal = QuantumRegister(2 * j_max, "c5_equal_sign")
    signs = QuantumRegister(2 * j_max, "c5_signs")
    maxima = QuantumRegister(2 * j_max, "c5_maxima")
    eligible = QuantumRegister(2 * j_max, "c5_eligible")
    scores = {o: QuantumRegister(w, f"L_{o}") for o in ("H", "V")}
    passed = QuantumRegister(2, "c5_score_pass")
    marks = QuantumRegister(2, "c5_orientation_marks")
    borrow = QuantumRegister(w, "c5_threshold_borrow")
    output = QuantumRegister(2 * w + 3, "c5_output")
    work = [nz, equal, signs, maxima, eligible, *scores.values(), passed, marks, borrow]
    compute = QuantumCircuit(*inputs, *work, name="C5_COMPUTE")
    update_ledger = []
    for i, key in enumerate(responses):
        r = list(responses[key])
        compute.x(nz[i])
        c2._append_open_mcx(compute, r, [True] * len(r), nz[i])
    for i, key in enumerate(responses):
        o, j_text = key.split("_J")
        j = int(j_text)
        anchor_i = 0 if o == "H" else 1
        compute.x(equal[i])
        if j != 1:
            compute.cx(responses[key][-1], equal[i])
            compute.cx(responses[f"{o}_J1"][-1], equal[i])
        if sign_policy == "OFF" or ablation == "ONE_SCALE":
            compute.x(signs[i])
        else:
            controls = [nz[i], equal[i]]
            if i != anchor_i:
                controls.append(nz[anchor_i])
            c2._append_mcx(compute, controls, signs[i])
        c2._append_mcx(compute, list(flags[key]), maxima[i])
        selected = (flags[key][0] if ablation in ("ONE_SCALE", "MULTISCALE_WITHOUT_MAXIMA")
                    else maxima[i])
        compute.ccx(selected, signs[i], eligible[i])
        block = build_controlled_increment(w, cfg["weights"][j - 1])
        block.name = f"C5_SCORE_{o}_J{j}"
        compute.append(block.to_gate(), [eligible[i], *scores[o]])
        primitive_cost = len(c2.compile_permutation_program(block, c4._c2_budget(limits)))
        update_ledger.append(dict(orientation=o, scale=j, weight=cfg["weights"][j - 1],
                                  forward_updates=1, inverse_updates=1,
                                  forward_primitive_gates=primitive_cost,
                                  inverse_primitive_gates=primitive_cost))
    for k, o in enumerate(("H", "V")):
        threshold = c2.build_structured_threshold_circuit(w, cfg["l_min"], c4._c2_budget(limits))
        compute.compose(threshold, qubits=[*scores[o], passed[k], *borrow], inplace=True)
        if fine_floor == "OFF" or ablation == "ONE_SCALE":
            compute.cx(passed[k], marks[k])
        else:
            compute.ccx(passed[k], flags[f"{o}_J1"][0], marks[k])
    circuit = QuantumCircuit(*inputs, *work, output, name=f"C5_{ablation}")
    circuit.compose(compute, qubits=compute.qubits, inplace=True)
    for i, source in enumerate([*scores["H"], *scores["V"], *marks]):
        circuit.cx(source, output[i])
    # a OR b = a XOR b XOR ab, even when the output starts at one.
    circuit.cx(marks[0], output[-1])
    circuit.cx(marks[1], output[-1])
    circuit.ccx(marks[0], marks[1], output[-1])
    circuit.compose(compute.inverse(), qubits=compute.qubits, inplace=True)
    positions = lambda reg: [circuit.find_bit(q).index for q in reg]
    indices = dict(responses={k: positions(v) for k, v in responses.items()},
                   flags={k: positions(v) for k, v in flags.items()},
                   outputs={"L_H": positions(output[:w]), "L_V": positions(output[w:2*w]),
                            "orientation_H": positions([output[2*w]]),
                            "orientation_V": positions([output[2*w+1]]),
                            "g_t": positions([output[-1]])},
                   workspace=[p for reg in work for p in positions(reg)])
    program = c2.compile_permutation_program(circuit, c4._c2_budget(limits))
    if len(program) > gate_bound:
        raise ValueError("C5 measured counter gates exceed admission")
    return dict(circuit=circuit, compute_circuit=compute, input_registers=inputs,
                extra_registers=[*work, output], register_indices=indices,
                configuration=cfg, primitive_program=program,
                diagnostic_indices=dict(nonzero=positions(nz), sign_consistent=positions(signs),
                                        maxima=positions(maxima), eligible=positions(eligible),
                                        L_H=positions(scores["H"]), L_V=positions(scores["V"]),
                                        orientation_marks=positions(marks)),
                resources=dict(score_updates=update_ledger, primitive_gate_count=len(program),
                               conservative_gate_bound=gate_bound, extra_qubits=extra_count))


def build_chain_circuit(image, bit_depth, j_max, lambda_rational, weight_family,
                        coverage_rational, sign_policy, fine_floor, policy,
                        ablation="FULL_CHAIN", budget=None):
    """Compose actual C4 arithmetic, C5 counters, and exact arithmetic reversal.

    Supports the accepted C4 bounded b<=8, J<=3 domain and the same three reuse
    policies. Does not claim C6 phase-oracle or C7 symbolic resource acceptance.
    """
    cfg = configuration(bit_depth, j_max, weight_family, coverage_rational,
                        sign_policy, fine_floor, ablation)
    limits = c3.validate_budget(budget)
    p, q = c3.validate_rational(lambda_rational)
    c3.validate_policy(policy)
    _, height, width = c3.c1._validate_image(image, bit_depth)
    j = cfg["j_max"]
    layout = c3.preflight_layout(height, width, bit_depth, j, policy, limits)
    mag, signed = b1.magnitude_width(j, bit_depth), b1.signed_response_width(j, bit_depth)
    diag_extra = sum(6 * b1.magnitude_width(s, bit_depth) + 6 for s in range(1, j + 1)) + 3 * mag + 3 * signed - 1
    tail_extra = 10 * j + 5 * cfg["score_width"] + 7
    qubit_bound = layout["admission_upper_bounds"]["total_qubits"] + diag_extra + tail_extra
    storage_bound = layout["admission_upper_bounds"]["combined_storage_bits"] + diag_extra + tail_extra
    gate_bound = 2 * layout["admission_upper_bounds"]["conservative_forward_gate_bound"]
    gate_bound += 2 * sum(6 * (2 * (24 * b1.signed_response_width(s, bit_depth) + 16) + b1.magnitude_width(s, bit_depth))
                          + 2 * (16 * b1.magnitude_width(s, bit_depth) + 8)
                          + 4 * (24 * b1.magnitude_width(s, bit_depth) + 8) for s in range(1, j + 1))
    gate_bound += 1000 * j * (bit_depth + 2 * j + cfg["score_width"] ** 2 + 1)
    if qubit_bound > limits["max_qubits"]:
        raise ValueError("C5 total qubit budget exceeded before C4 allocation")
    if storage_bound > limits["max_storage_bits"]:
        raise ValueError("C5 total storage budget exceeded before C4 allocation")
    if gate_bound > limits["max_gate_count"]:
        raise ValueError("C5 total gate budget exceeded before C4 allocation")
    local = c4.build_local_max_circuit(image, bit_depth, j, (p, q), policy,
                                     limits, include_diagnostics=True)
    tail = build_chain_counter(bit_depth, j_max, weight_family, coverage_rational,
                               sign_policy, fine_floor, ablation, limits)
    result = _compose(local, tail, limits)
    result["configuration"] = cfg | dict(lambda_rational=[p, q], policy=policy)
    result["resources"]["admission"] = dict(qubit_upper_bound=qubit_bound,
                                              combined_storage_upper_bound_bits=storage_bound,
                                              primitive_gate_upper_bound=gate_bound)
    if result["circuit"].num_qubits > qubit_bound or len(result["primitive_program"]) > gate_bound:
        raise ValueError("C5 measured resources exceed preallocation bounds")
    return result


def _compose(local, tail, limits):
    from qiskit import QuantumCircuit
    # This private composition only receives freshly constructed C4 and C5
    # circuits. Programs and inverses are freshly compiled from the executable.
    diag, di = local["diagnostic_circuit"], local["diagnostic_indices"]
    circuit = QuantumCircuit(*diag.qregs, *tail["extra_registers"], name="C5_IMAGE_CHAIN")
    mapping = []
    for key in tail["register_indices"]["responses"]:
        o, j = key.split("_J")
        mapping.extend(circuit.qubits[n] for n in di["signed_responses"][f"{o}_CENTER_J{j}"])
        for flag in ("threshold", "ge", "gt"):
            mapping.extend(circuit.qubits[n] for n in di["comparisons"][key][flag])
    mapping.extend(q for reg in tail["extra_registers"] for q in reg)
    circuit.compose(diag, qubits=diag.qubits, inplace=True)
    circuit.compose(tail["circuit"], qubits=mapping, inplace=True)
    circuit.compose(diag.inverse(), qubits=diag.qubits, inplace=True)
    compiler_budget = c4._c2_budget(limits)
    program, spans = c2.compile_permutation_program_with_spans(circuit, compiler_budget)
    inverse_program, inverse_spans = c2.compile_permutation_program_with_spans(circuit.inverse(), compiler_budget)
    outputs = {k: [circuit.find_bit(mapping[n]).index for n in v]
               for k, v in tail["register_indices"]["outputs"].items()}
    address = di["base_row"] + di["base_column"]
    protected = set(address + [n for v in outputs.values() for n in v])
    workspace = [n for n in range(circuit.num_qubits) if n not in protected]
    diag_program = c2.compile_permutation_program(diag, compiler_budget)
    if len(program) != 2 * len(diag_program) + len(tail["primitive_program"]):
        raise ValueError("C5 gate accounting does not reconcile with executable components")
    if len(spans) != local["resources"]["query_span_count"] or len(inverse_spans) != len(spans):
        raise ValueError("C5 actual C1 query multiplicity differs from C4 compute/uncompute")
    if circuit.num_qubits > limits["max_qubits"] or len(program) > limits["max_gate_count"]:
        raise ValueError("C5 measured resources exceed budget")
    diagnostic = QuantumCircuit(*circuit.qregs, name="C5_DIAGNOSTIC")
    diagnostic.compose(diag, qubits=diag.qubits, inplace=True)
    diagnostic.compose(tail["compute_circuit"], qubits=mapping[:tail["compute_circuit"].num_qubits], inplace=True)
    def remap(value):
        return [circuit.find_bit(mapping[n]).index for n in value]
    return dict(circuit=circuit, primitive_program=program, inverse_primitive_program=inverse_program,
                register_indices=dict(base_row=list(di["base_row"]), base_column=list(di["base_column"]),
                                      outputs=outputs, workspace=workspace),
                diagnostic_circuit=diagnostic,
                diagnostic_indices={k: remap(v) for k, v in tail["diagnostic_indices"].items()},
                c4_diagnostic_indices=di, c4_bundle=local,
                resources=dict(num_qubits=circuit.num_qubits, allocated_workspace_qubits=len(workspace),
                               combined_storage_bits=circuit.num_qubits + local["resources"]["classical_table_storage_bits"],
                               primitive_gate_count=len(program), inverse_primitive_gate_count=len(inverse_program),
                               c4_compute_gates=len(diag_program), c4_uncompute_gates=len(diag_program),
                               counter_gates=len(tail["primitive_program"]),
                               score_updates=tail["resources"]["score_updates"],
                               query_load_occurrences=sum(s[3] == "loads" for s in spans),
                               query_unload_occurrences=sum(s[3] == "unloads" for s in spans),
                               inverse_query_load_occurrences=sum(s[3] == "loads" for s in inverse_spans),
                               inverse_query_unload_occurrences=sum(s[3] == "unloads" for s in inverse_spans),
                               c3_query_attribution=local["resources"]["resource_attribution"]["shared"]["c3_actual_query_attribution"],
                               classical_table_storage_bits=local["resources"]["classical_table_storage_bits"],
                               live_workspace_measured=False, analytic_fallback_used=False))


def reference_point(reference, row, column, ablation):
    """Independent integer reference for the explicitly declared ablations."""
    _choice(ablation, ABLATIONS, "ablation")
    cfg = reference["configuration"]
    scores, marks = {}, {}
    scales = [1] if ablation == "ONE_SCALE" else list(reference["per_scale"])
    for o in ("H", "V"):
        score = 0
        for j in scales:
            node = reference["per_scale"][j][o]
            key = "threshold_pass" if ablation in ("ONE_SCALE", "MULTISCALE_WITHOUT_MAXIMA") else "local_maximum"
            sign = 1 if ablation == "ONE_SCALE" else node["sign_consistent"][row][column]
            score += cfg["weights"][j - 1] * node[key][row][column] * sign
        threshold = 1 if ablation in ("ONE_SCALE", "MAXIMA_WITHOUT_CHAIN_THRESHOLD") else cfg["l_min"]
        floor = 1 if ablation == "ONE_SCALE" else reference["fine_floor_pass"][o][row][column]
        scores[o] = score
        marks[o] = int(score >= threshold and floor)
    return dict(L_H=scores["H"], L_V=scores["V"], orientation_H=marks["H"],
                orientation_V=marks["V"], g_t=marks["H"] | marks["V"])


def input_basis(bundle, row, column, outputs=None):
    indices = bundle["register_indices"]
    def checked(value, positions, name):
        c4._strict_int(value, name)
        if not 0 <= value < (1 << len(positions)):
            raise ValueError(f"{name} exceeds its encoded register domain")
        return value
    checked(row, indices["base_row"], "row")
    checked(column, indices["base_column"], "column")
    basis = c4._put_register_value(0, indices["base_row"], row)
    basis = c4._put_register_value(basis, indices["base_column"], column)
    for key, value in (outputs or {}).items():
        if key not in indices["outputs"]:
            raise ValueError(f"unknown C5 output role: {key}")
        checked(value, indices["outputs"][key], key)
        basis = c4._put_register_value(basis, indices["outputs"][key], value)
    return basis


def output_values(bundle, basis):
    return {k: c4._register_value(basis, v) for k, v in bundle["register_indices"]["outputs"].items()}
