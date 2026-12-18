"""C6 clean kickback oracle, composed from the accepted scalable C5 circuit.

The caller supplies the phase target in |->. No preparation or measurement is
hidden in O_P. C5 score/mark outputs become C6 work and are all uncomputed.
"""
from __future__ import annotations

from scripts import c2_structured_arithmetic as c2
from scripts import c5_scalable_chain as c5

DEFAULT_BUDGET = c5.DEFAULT_BUDGET | dict(
    max_gates=2*c5.DEFAULT_BUDGET['max_gates']+1,
    max_qubits=c5.DEFAULT_BUDGET['max_qubits']+1,
    max_storage_bits=c5.DEFAULT_BUDGET['max_storage_bits']+1)


def limits_for(budget=None):
    """C6 defaults preserve admission of two complete default C5 calls."""
    return c5.limits_for(DEFAULT_BUDGET if budget is None else budget)


def kickback_circuit(compute, mark, budget=None):
    """Return U, CX(mark,phase), U.inverse(), in circuit execution order.

    U must be an admitted phase-zero reversible permutation. This generic
    composition does not itself claim that U computes the registered predicate.
    The image builder below supplies that executable U.
    """
    limits = limits_for(budget)
    if type(mark) is not int or not 0 <= mark < compute.num_qubits:
        raise ValueError("mark must identify one compute qubit")
    if compute.num_qubits + 1 > min(limits['max_qubits'], limits['max_storage_bits']):
        raise ValueError("C6 kickback qubit/storage budget before allocation")
    forward, forward_spans = c2.compile_permutation_program_with_spans(compute, limits)
    if 2 * len(forward) + 1 > limits['max_gates']:
        raise ValueError("C6 kickback gate budget before allocation")
    from qiskit import QuantumCircuit, QuantumRegister
    phase = QuantumRegister(1, 'c6_phase')
    circuit = QuantumCircuit(*compute.qregs, phase, name='C6_O_P')
    circuit.compose(compute, qubits=circuit.qubits[:-1], inplace=True)
    circuit.cx(mark, phase[0])
    circuit.compose(compute.inverse(), qubits=circuit.qubits[:-1], inplace=True)
    # Fresh compilation checks the actual composed circuit, never cached metadata.
    program, spans = c2.compile_permutation_program_with_spans(circuit, limits)
    inverse = c2.compile_permutation_program(circuit.inverse(), limits)
    n = len(forward)
    expected = forward + [(1 << mark, 1 << mark, 1 << compute.num_qubits)] + list(reversed(forward))
    if program != expected or inverse != program:
        raise ValueError("C6 executable conjugation/involution structure differs")
    if len(spans) != 2 * len(forward_spans):
        raise ValueError("C6 actual query spans do not reconcile")
    return dict(circuit=circuit, primitive_program=program,
                inverse_primitive_program=inverse, query_spans=spans,
                phase_index=compute.num_qubits, kickback_primitive_index=n,
                resources=dict(num_qubits=circuit.num_qubits,
                               primitive_gates=len(program),
                               c5_forward_primitive_gates=n,
                               c5_inverse_primitive_gates=n,
                               kickback_cx=1, c5_forward_queries=len(forward_spans),
                               c5_inverse_queries=len(spans)-len(forward_spans),
                               query_calls=len(spans)))


def build_phase_oracle(image, bit_depth, j_max, lambda_rational, weight_family,
                       coverage_rational, sign_policy, fine_floor, policy,
                       ablation='FULL_CHAIN', budget=None):
    """|r,c,0_work,-> -> (-1)^g_T(r,c)|r,c,0_work,->.

    Exact C5 b/J domain under explicit finite host budgets. Padded addresses
    have g_T=0. Resource limits cover the complete C6 circuit, including its
    inverse C5 call and the extra phase wire; preparation X,H is caller-owned.
    """
    limits = limits_for(budget)
    inner = limits | dict(max_qubits=limits['max_qubits']-1,
                         max_storage_bits=limits['max_storage_bits']-1,
                         max_gates=(limits['max_gates']-1)//2)
    c5.limits_for(inner)  # Reject impossible budgets before any C5 allocation.
    chain = c5.build_chain_circuit(
        image, bit_depth, j_max, lambda_rational, weight_family, coverage_rational,
        sign_policy, fine_floor, policy, ablation, inner)
    idx = chain['register_indices']
    bundle = kickback_circuit(chain['circuit'], idx['outputs']['g_t'][0], limits)
    address = idx['base_row'] + idx['base_column']
    work = [i for i in range(chain['circuit'].num_qubits) if i not in address]
    bundle.update(configuration=chain['configuration'],
                  register_indices=dict(base_row=idx['base_row'],
                                        base_column=idx['base_column'],
                                        workspace=work, phase=[bundle['phase_index']],
                                        c5_outputs=idx['outputs']),
                  budget=limits)
    resources = bundle['resources']
    if resources['c5_forward_queries'] != chain['resources']['query_calls']:
        raise ValueError('C6 fresh queries differ from actual C5 construction')
    resources.update(allocated_work_qubits=len(work), phase_qubits=1,
                     address_qubits=len(address),
                     original_pixel_chunks_per_query=chain['resources']['original_pixel_chunks_per_query'],
                     conservative_gate_bound=2*chain['resources']['gate_bound']+1,
                     conservative_qubit_bound=chain['resources']['qubit_bound']+1,
                     c5_resources=chain['resources'])
    return bundle


def input_basis(bundle, row, column, phase=0):
    """Pack an encoded address and computational phase-target bit; work is zero."""
    idx = bundle['register_indices']
    value = 0
    for name, number, positions in (('row', row, idx['base_row']),
                                     ('column', column, idx['base_column']),
                                     ('phase', phase, idx['phase'])):
        if type(number) is not int or not 0 <= number < 1 << len(positions):
            raise ValueError(f'{name} outside strict encoded domain')
        value |= sum(((number >> k) & 1) << q for k, q in enumerate(positions))
    return value


def execute_basis(bundle, inputs, inverse=False):
    """Exact sparse native-permutation execution; no dense statevector allocation."""
    if type(inverse) is not bool:
        raise ValueError('inverse must be Boolean')
    # Compile afresh so a mutated executable cannot be hidden by cached programs.
    circuit = bundle['circuit'].inverse() if inverse else bundle['circuit']
    program = c2.compile_permutation_program(circuit, bundle['budget'])
    return c5.execute_lanes(program, circuit.num_qubits, inputs,
                            bundle['register_indices']['workspace'], bundle['budget'])
