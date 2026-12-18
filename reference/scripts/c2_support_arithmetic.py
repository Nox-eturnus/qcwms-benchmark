"""Phase C2 reversible H/V support arithmetic (QUANTUM-EXACT).

Reusable executable reversible coordinate shift/reflection, intensity-fetch,
signed accumulation, add/subtract, absolute-value and threshold-comparator
blocks, plus their composition into an exact H or V support response using
the accepted C1 intensity oracle.

Mathematical authority is algorithm_spec.md (frozen A2 support, reflection,
widths, thresholds, registers and downstream invariants) together with the
accepted B1 response authority, B2 rational threshold rules and the accepted
C1 XOR-load oracle.  No new tuning, operating-point selection or
confirmatory experiment is performed here.

Register conventions (all blocks):

- Register order is documented per builder; every register is little-endian
  with qubit 0 as least-significant bit.  Qiskit statevector bit j is
  circuit qubit j.
- Unsigned values use binary encoding; signed values use two's complement
  with the documented width.  Noninjective functions (reflection and
  absolute value) preserve their input and XOR their result into a clean
  output (``|x>|0> -> |x>|f(x)>`` and ``|x>|y> -> |x>|y XOR f(x)>`` for
  arbitrary ``y``).
- Every block documents clean-work preconditions and provides an explicit
  inverse constructor.  XOR-write blocks are self-inverse; the in-place
  accumulator adds forward and subtracts in reverse.
- No measurement, reset, initialize, opaque unitary/isometry or classical
  response-table lookup appears in any C2 circuit.  Only X, CX, CCX and
  MCX appear logically (fetch gates are labelled C1 oracle calls whose
  definitions use only those gates).

Coordinate addressing follows A2: offsets ``[-2**(j-1), 2**(j-1)-1]``,
negative/positive halves, edge-inclusive reflection with period ``2L``
independently per axis (including ``L=1`` and multi-period spans).
Padded INVALID centre encodings never become valid by reflection: fetches
are gated on a quantum validity flag so the composed response is identity
(zero outputs, clean work) there.

Intensity fetch composes accepted C1 XOR loading for every target value.
Each raw offset contributes one load AND one unload per orientation
compute (``2 * 4**j`` oracle applications forward, same count inverse),
even when reflection duplicates a pixel.  H/V responses are never
precomputed and loaded as a QROM.

Add/subtract and accumulator blocks retain their input addends (XOR-write
add/sub preserve both; the accumulator preserves the intensity while
updating the sum).  Exact A2 role widths are provisioned
(``half_sum_width=b+2*j-1``, ``signed_response_width=b+2*j``,
``magnitude_width=b+2*j-1``) with left-minus-right / top-minus-bottom
sign.  Physical support arithmetic on clean inputs never overflows,
clips or saturates; modular wrap is documented only as the reversible
extension outside the physical domain.

The standalone absolute-value block declares full-domain handling of the
two's-complement minimum (extra output bit).  Composition uses the
narrower physical domain (minimum unreachable) with an explicit check.

The threshold block XORs ``(magnitude >= tau)`` into a flag for both
flag values, preserving magnitude, with exact compile-time reduced
``p/q`` (``0<p<=q``) and ``tau=ceil(p*n_half(j)*(2**b-1)/q)``.  H and V
share the threshold.  No per-image statistics or hidden defaults exist.

Explicit construction is bounded BEFORE any image copy, support
enumeration or allocation (C1 tiny-image limits kept, plus C2 caps).
A shape-only analytic interface covers large dimensions without
allocation.  Resource reports derive from actual circuits and labelled
call structure; UNKNOWN hardware costs stay UNKNOWN.

Public API:

    half_sum_width, signed_response_width, magnitude_width (A2 roles)
    threshold_value_for (exact ceiling via B2)
    addr_width_for (via C1)
    build_shift_circuit / build_shift_inverse_circuit
    build_reflection_circuit / build_reflection_inverse_circuit
    build_centre_to_reflected_circuit
    build_add_circuit / build_add_inverse_circuit
    build_sub_circuit / build_sub_inverse_circuit
    build_accumulator_circuit / build_accumulator_inverse_circuit
    build_abs_circuit / build_abs_inverse_circuit
    build_threshold_circuit / build_threshold_inverse_circuit
    build_valid_flag_circuit
    build_intensity_fetch_circuit / intensity_fetch_gate
    build_support_response_circuit / build_support_inverse_circuit
    build_clean_threshold_wrapper_circuit
    support_registers
    logical_gate_counts, transpiled_resources
    count_support_queries, decompose_to_basis, evaluate_basis_bitstring
    analytic_support_resources, support_resource_summary
    CountedSupportQueries
"""

from __future__ import annotations

import math
from contextvars import ContextVar
from functools import lru_cache
from typing import Any

from scripts import b1_bit_exact_response as b1
from scripts import b2_exact_maxima_chain as b2
from scripts import c1_image_oracle as c1

__all__ = [
    "MAX_C2_TRUTH_INPUTS",
    "MAX_C2_EXPLICIT_QUBITS",
    "MAX_C2_EXPLICIT_J",
    "MAX_C2_EXPLICIT_PIXELS",
    "MAX_C2_EXPLICIT_BIT_DEPTH",
    "CountedSupportQueries",
    "addr_width_for",
    "half_sum_width",
    "signed_response_width",
    "magnitude_width",
    "threshold_value_for",
    "support_offsets_for",
    "support_registers",
    "build_shift_circuit",
    "build_shift_inverse_circuit",
    "build_reflection_circuit",
    "build_reflection_inverse_circuit",
    "build_centre_to_reflected_circuit",
    "build_add_circuit",
    "build_add_inverse_circuit",
    "build_sub_circuit",
    "build_sub_inverse_circuit",
    "build_accumulator_circuit",
    "build_accumulator_inverse_circuit",
    "build_abs_circuit",
    "build_abs_inverse_circuit",
    "build_threshold_circuit",
    "build_threshold_inverse_circuit",
    "build_valid_flag_circuit",
    "build_intensity_fetch_circuit",
    "intensity_fetch_gate",
    "build_support_response_circuit",
    "build_support_inverse_circuit",
    "build_clean_threshold_wrapper_circuit",
    "logical_gate_counts",
    "transpiled_resources",
    "count_support_queries",
    "decompose_to_basis",
    "evaluate_basis_bitstring",
    "analytic_support_resources",
    "support_resource_summary",
    "structured_support_response_circuit",
    "structured_support_inverse_circuit",
    "structured_clean_threshold_wrapper_circuit",
]


MAX_C2_TRUTH_INPUTS = 10
MAX_C2_EXPLICIT_QUBITS = 40
MAX_C2_EXPLICIT_J = 2
MAX_C2_EXPLICIT_PIXELS = 16
MAX_C2_EXPLICIT_BIT_DEPTH = 32

_UNKNOWN = "UNKNOWN"
_MATRIX_PROOF_ACTIVE = ContextVar("c2_matrix_definition_proof", default=False)
_MATRIX_ACTIVE_IDS = ContextVar("c2_matrix_provider_ids", default=frozenset())


@lru_cache(maxsize=1)
def _native_x_types() -> tuple[frozenset[type], frozenset[type]]:
    """Exact library identities, not names or custom base_gate metadata.

    Qiskit singleton and mutable standard primitives have distinct exact
    types. Custom subclasses/ControlledGate definitions are deliberately not
    admitted here: their executable definitions, including phases, must be
    traversed. Ancillary MCX variants still face the caller's width check.
    """
    from qiskit.circuit.library import (
        XGate, CXGate, CCXGate, C3XGate, C4XGate, MCXGate,
        MCXGrayCode, MCXRecursive, MCXVChain,
    )

    singles = frozenset((XGate, type(XGate())))
    controls = frozenset((CXGate, CCXGate, C3XGate, C4XGate, MCXGate,
                          MCXGrayCode, MCXRecursive, MCXVChain,
                          type(CXGate()), type(CCXGate()),
                          type(C3XGate()), type(C4XGate())))
    return singles, controls


def _is_native_x(op: Any) -> bool:
    return type(op) in _native_x_types()[0]


def _is_native_controlled_x(op: Any) -> bool:
    return type(op) in _native_x_types()[1]


@lru_cache(maxsize=1)
def _native_idle_types() -> frozenset[type]:
    from qiskit.circuit import Barrier, Delay
    from qiskit.circuit.library import IGate

    return frozenset((IGate, type(IGate()), Barrier, Delay))


def _is_genuine_idle(op: Any) -> bool:
    """Return True only for genuine Qiskit idle/directive classes.

    Uses exact IGate/Barrier/Delay library identities, never operation names.
    Custom Gate('id'/'barrier'/'delay') with misleading names return False
    even when their name matches; opaque fakes must never disappear.
    """
    return type(op) in _native_idle_types()


def _has_independent_matrix(op: Any) -> bool:
    """Detect alternate matrix semantics without calling a matrix provider."""
    if _MATRIX_PROOF_ACTIVE.get():
        return False
    from inspect import getattr_static
    from qiskit.circuit import Gate

    values = vars(op) if hasattr(op, "__dict__") else {}
    native = _is_native_x(op) or _is_native_controlled_x(op) or _is_genuine_idle(op)
    if native and "to_matrix" not in values:
        return False
    if type(op) is Gate and "to_matrix" not in values:
        return False
    missing = object()
    raw = getattr_static(op, "to_matrix", missing)
    try:
        resolved = getattr(op, "to_matrix", missing)
    except Exception as exc:
        raise ValueError("unreadable matrix provider metadata") from exc
    if raw is missing and resolved is missing:
        return False
    return not (raw is Gate.to_matrix and getattr(resolved, "__func__", None) is raw
                and getattr(resolved, "__self__", None) is op)


def _validate_matrix_operations(
    operations: list[Any], context: str, circuit: Any = None, total_phase: float = 0.0
) -> None:
    """Compare alternate matrices with compiled definitions within tiny caps.

    Native/definition-only circuits allocate no matrices. Independent providers
    use 10 qubits/2,000 expanded ops, and cumulative 2**21 matrix cells and
    permutation steps. Private proof compilation suppresses only reentrant
    matrix proofs; phase, classical, cycle and traversal guards remain active.
    """
    if _MATRIX_PROOF_ACTIVE.get() or not operations:
        return
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Operator
    from scripts import c2_structured_arithmetic as structured
    from collections import Counter
    import numpy as np

    occurrences = Counter(id(op) for op in operations)
    seen: set[int] = set()
    cells = steps = 0
    error_bound = 0.0
    for op in operations:
        if id(op) in seen:
            continue
        seen.add(id(op))
        if len(seen) > 2000:
            raise ValueError(f"matrix provider budget exceeded in {context}")
        active = _MATRIX_ACTIVE_IDS.get()
        if id(op) in active or len(active) >= 64:
            raise ValueError(f"recursive matrix provider in {context}")
        n = getattr(op, "num_qubits", None)
        if type(n) is not int or n < 0 or n > 10:
            raise ValueError(f"matrix verification qubit budget exceeded in {context}")
        dimension = 1 << n
        if cells + dimension * dimension > 1 << 21:
            raise ValueError(f"matrix verification storage budget exceeded in {context}")
        probe = QuantumCircuit(n)
        probe.append(op, range(n), copy=False)
        proof_token = _MATRIX_PROOF_ACTIVE.set(True)
        try:
            flat = decompose_to_basis(probe, max_depth=64, max_visits=4128).copy()
            if len(flat.data) > 2000:
                raise ValueError("matrix verification operation budget exceeded")
            phase = _strict_global_phase(flat.global_phase, "matrix definition phase")
            flat.global_phase = 0.0
            proof_budget = structured.default_software_budget()
            proof_budget["max_gates"] = 2000
            program = structured.compile_permutation_program(flat, proof_budget)
        except Exception as exc:
            raise ValueError(f"unsupported matrix definition in {context}: {exc}") from exc
        finally:
            _MATRIX_PROOF_ACTIVE.reset(proof_token)
        cost = dimension * max(1, len(program))
        if steps + cost > 1 << 21:
            raise ValueError(f"matrix verification work budget exceeded in {context}")
        cells += dimension * dimension
        steps += cost
        active_token = _MATRIX_ACTIVE_IDS.set(active | {id(op)})
        try:
            matrix = Operator(probe).data
        except Exception as exc:
            raise ValueError(f"unreadable executable matrix in {context}: {exc}") from exc
        finally:
            _MATRIX_ACTIVE_IDS.reset(active_token)
        if matrix.shape != (dimension, dimension) or not np.isfinite(matrix).all():
            raise ValueError(f"invalid executable matrix in {context}")
        targets = []
        for basis in range(dimension):
            output = basis
            for mask, desired, target in program:
                if output & mask == desired:
                    output ^= target
            targets.append(output)
        difference = matrix.copy()
        difference[targets, np.arange(dimension)] -= complex(math.cos(phase), math.sin(phase))
        # A per-gate error below tolerance can exceed it after repetition.
        # Bound the composed operator error with induced matrix norms; do not
        # deduplicate application multiplicity merely because proofs are shared.
        absolute = np.abs(difference)
        norm_bound = math.sqrt(float(np.max(absolute.sum(axis=0)))
                               * float(np.max(absolute.sum(axis=1))))
        error_bound += occurrences[id(op)] * math.log1p(norm_bound)
        if error_bound > math.log1p(1e-12):
            raise ValueError(f"executable matrix differs from compiled definition in {context}")

    # Separately admissible phase and matrix errors can jointly exceed the
    # phase-zero contract. Prove ambiguous tiny cases on the actual circuit,
    # preserving genuine cancellation and orthogonal errors within tolerance.
    residue = math.remainder(total_phase, 2 * math.pi)
    phase_error = 2 * abs(math.sin(residue / 2))
    if abs(residue) > 1e-12 or math.expm1(error_bound) + phase_error <= 1e-12:
        return  # Finite nonzero phases remain available to decomposition.
    n = getattr(circuit, "num_qubits", None)
    if type(n) is not int or n < 0 or n > 10:
        raise ValueError(f"joint matrix verification qubit budget exceeded in {context}")
    dimension = 1 << n
    if cells + dimension * dimension > 1 << 21:
        raise ValueError(f"joint matrix verification storage budget exceeded in {context}")
    proof_token = _MATRIX_PROOF_ACTIVE.set(True)
    try:
        flat = decompose_to_basis(circuit, max_depth=64, max_visits=4128).copy()
        if len(flat.data) > 2000:
            raise ValueError("joint matrix verification operation budget exceeded")
        flat.global_phase = 0.0
        proof_budget = structured.default_software_budget()
        proof_budget["max_gates"] = 2000
        program = structured.compile_permutation_program(flat, proof_budget)
    finally:
        _MATRIX_PROOF_ACTIVE.reset(proof_token)
    if steps + dimension * max(1, len(program)) > 1 << 21:
        raise ValueError(f"joint matrix verification work budget exceeded in {context}")
    active = _MATRIX_ACTIVE_IDS.get()
    if active.intersection(seen):
        raise ValueError(f"recursive matrix provider in {context}")
    active_token = _MATRIX_ACTIVE_IDS.set(active | seen)
    try:
        matrix = Operator(circuit).data
    except Exception as exc:
        raise ValueError(f"unreadable executable matrix in {context}: {exc}") from exc
    finally:
        _MATRIX_ACTIVE_IDS.reset(active_token)
    if matrix.shape != (dimension, dimension) or not np.isfinite(matrix).all():
        raise ValueError(f"invalid executable matrix in {context}")
    targets = []
    for basis in range(dimension):
        output = basis
        for mask, desired, target in program:
            if output & mask == desired:
                output ^= target
        targets.append(output)
    difference = matrix.copy()
    difference[targets, np.arange(dimension)] -= 1.0
    absolute = np.abs(difference)
    norm_bound = math.sqrt(float(np.max(absolute.sum(axis=0)))
                           * float(np.max(absolute.sum(axis=1))))
    if norm_bound > 1e-12:
        raise ValueError(f"joint executable matrix/phase error exceeds tolerance in {context}")


def _read_global_phase_strict(obj: Any, context: str) -> Any:
    """Read global_phase without a silent default.

    Rejects absent attributes, broken getters and unreadable metadata
    fail-closed. Returns the raw value for _strict_global_phase.
    """
    try:
        raw = getattr(obj, "global_phase")
    except AttributeError as exc:
        raise ValueError(f"missing global_phase metadata in {context}") from exc
    except Exception as exc:
        raise ValueError(f"unreadable global_phase getter in {context}") from exc
    return raw


def _require_strict_ctrl_state(op: Any, num_controls: int, context: str) -> int:
    """Validate controlled-X ctrl_state without coercion.

    Rejects missing attributes, booleans/floats/strings and out-of-range
    values fail-closed. Returns the strict integer ctrl_state.
    """
    try:
        raw = getattr(op, "ctrl_state")
    except AttributeError as exc:
        raise ValueError(f"missing ctrl_state metadata in {context}") from exc
    except Exception as exc:
        raise ValueError(f"unreadable ctrl_state getter in {context}") from exc
    if type(raw) is not int:
        raise TypeError(
            f"ctrl_state must be a strict integer in {context}; got {type(raw).__name__}"
        )
    if num_controls < 0:
        raise ValueError(f"invalid control count in {context}: {num_controls}")
    if num_controls == 0:
        if raw != 0:
            raise ValueError(f"ctrl_state out of range in {context}: {raw!r}")
        return raw
    if raw < 0 or raw >= (1 << num_controls):
        raise ValueError(f"ctrl_state out of range in {context}: {raw!r}")
    return raw


def _require_strict_int(value: Any, label: str) -> int:
    if type(value) is not int:
        raise TypeError(
            f"{label} must be an integer (booleans and non-integers rejected); "
            f"got {type(value).__name__}"
        )
    return value


def _validate_custom_controlled_metadata(op: Any, context: str) -> None:
    """Validate custom control metadata without inferring executable semantics."""
    from qiskit.circuit import ControlledGate

    if not isinstance(op, ControlledGate) or _is_native_controlled_x(op):
        return
    try:
        count = op.num_ctrl_qubits
        width = op.num_qubits
        base = op.base_gate
        base_width = 0 if base is None else base.num_qubits
    except Exception as exc:
        raise ValueError(f"unreadable custom control metadata in {context}") from exc
    _require_strict_int(count, f"custom control count in {context}")
    _require_strict_int(width, f"custom controlled width in {context}")
    _require_strict_int(base_width, f"custom controlled base width in {context}")
    if base_width < 0 or count < 1 or count > width - base_width:
        raise ValueError(f"custom control count out of range in {context}")
    _require_strict_ctrl_state(op, count, context)


def _require_positive_int(value: Any, label: str) -> int:
    _require_strict_int(value, label)
    if value < 1:
        raise ValueError(f"{label} must be a positive integer; got {value}")
    return value


def _require_width(value: Any, label: str) -> int:
    return _require_positive_int(value, label)


def _require_orientation(value: Any) -> str:
    if type(value) is not str:
        raise TypeError(f"orientation must be a string; got {type(value).__name__}")
    if value not in ("H", "V"):
        raise ValueError(f"orientation must be 'H' or 'V'; got {value!r}")
    return value


def _require_reduced_rational(num: Any, den: Any) -> tuple[int, int]:
    _require_strict_int(num, "lambda_numerator")
    _require_strict_int(den, "lambda_denominator")
    if num < 1 or den < 1:
        raise ValueError(f"threshold rational must be positive; got {num}/{den}")
    if num > den:
        raise ValueError(f"threshold rational must satisfy 0<p<=q; got {num}/{den}")
    if math.gcd(num, den) != 1:
        raise ValueError(f"threshold rational must be reduced; got {num}/{den}")
    return num, den


def addr_width_for(length: int) -> int:
    """Return max(1, ceil(log2(length))) via the accepted C1 helper."""
    return c1.addr_width(length)


def half_sum_width(j: int, bit_depth: int) -> int:
    """Return frozen A2 half_sum_width via the accepted B1 helper."""
    return b1.half_sum_width(j, bit_depth)


def signed_response_width(j: int, bit_depth: int) -> int:
    """Return frozen A2 signed_response_width via the accepted B1 helper."""
    return b1.signed_response_width(j, bit_depth)


def magnitude_width(j: int, bit_depth: int) -> int:
    """Return frozen A2 magnitude_width via the accepted B1 helper."""
    return b1.magnitude_width(j, bit_depth)


def threshold_value_for(j: int, bit_depth: int, num: int, den: int) -> int:
    """Return exact ceil(p*n_half*(2**b-1)/q) via the accepted B2 helper."""
    return b2.threshold_value(j, bit_depth, num, den)


def _is_single_bitstring_all_valid(height: int, width: int) -> bool:
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    return (1 << n_row) == height or height == 1 and False or (1 << n_row) == height and (1 << n_col) == width


def _needs_valid_flag(height: int, width: int) -> bool:
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    return (1 << n_row) != height or (1 << n_col) != width


def _check_truth_inputs(total_inputs: int) -> None:
    if total_inputs > MAX_C2_TRUTH_INPUTS:
        raise ValueError(
            f"explicit C2 truth-table synthesis capped at {MAX_C2_TRUTH_INPUTS} "
            f"input bits; got {total_inputs}. "
            "Use analytic_support_resources for large-dimension analysis."
        )


def _check_explicit_qubits(n_total: int) -> None:
    if n_total > MAX_C2_EXPLICIT_QUBITS:
        raise ValueError(
            f"explicit C2 construction capped at {MAX_C2_EXPLICIT_QUBITS} qubits; "
            f"got {n_total}. Use analytic_support_resources for large-dimension analysis."
        )


def _check_explicit_bit_depth(bit_depth: int) -> int:
    _require_positive_int(bit_depth, "bit_depth")
    if bit_depth > MAX_C2_EXPLICIT_BIT_DEPTH:
        raise ValueError(
            f"explicit C2 construction capped at bit depth {MAX_C2_EXPLICIT_BIT_DEPTH}; "
            f"got b={bit_depth}. Use analytic_support_resources for large-dimension analysis."
        )
    return bit_depth


def _preflight_explicit_image_shape(image: Any, bit_depth: int, j: int) -> tuple[int, int]:
    """Peek at shape only; reject oversized construction before any copy.

    Returns (height, width) peeked from len() only.  Malformed inputs that
    cannot be peeked at are left for full domain validation.
    """
    _check_explicit_bit_depth(bit_depth)
    _require_positive_int(j, "j")
    if j > MAX_C2_EXPLICIT_J:
        raise ValueError(
            f"explicit C2 support composition capped at j<={MAX_C2_EXPLICIT_J}; "
            f"got j={j}. Use analytic_support_resources for larger scales."
        )
    try:
        height = len(image)  # type: ignore[arg-type]
        first_row = image[0]
        width = len(first_row)
    except Exception:
        return (0, 0)
    if type(height) is not int or type(width) is not int:
        return (0, 0)
    if height < 1 or width < 1:
        return (0, 0)
    if height * width > MAX_C2_EXPLICIT_PIXELS:
        raise ValueError(
            f"explicit C2 construction capped at {MAX_C2_EXPLICIT_PIXELS} pixels; "
            f"got {height}x{width}={height * width}. "
            "Use analytic_support_resources for large-dimension analysis."
        )
    return (height, width)


def _preflight_c1_underlying(height: int, width: int, bit_depth: int) -> None:
    """Enforce accepted C1 explicit caps before any C2 pixel copy/allocation.

    The underlying intensity oracle keeps MAX_EXPLICIT_PIXELS and
    MAX_EXPLICIT_QUBITS (n_row+n_col+bit_depth). C2 never loosens these;
    the added valid control is charged separately in the C2 qubit plan.
    """
    _check_explicit_bit_depth(bit_depth)
    _require_positive_int(height, "height")
    _require_positive_int(width, "width")
    if height * width > c1.MAX_EXPLICIT_PIXELS:
        raise ValueError(
            f"explicit C1 construction capped at {c1.MAX_EXPLICIT_PIXELS} pixels; "
            f"got {height}x{width}={height * width}. "
            "Use CountedImageOracle for large-dimension analysis."
        )
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    n_total = n_row + n_col + bit_depth
    if n_total > c1.MAX_EXPLICIT_QUBITS:
        raise ValueError(
            f"explicit C1 construction capped at {c1.MAX_EXPLICIT_QUBITS} qubits; "
            f"got {n_total}. Use CountedImageOracle for large-dimension analysis."
        )


def _prove_physical_abs_domain(bit_depth: int, j: int, w_signed: int) -> int:
    """Prove the two's-complement minimum is unreachable on clean inputs.

    Returns the maximum reachable magnitude n_half*(2**b-1). Physical
    half sums never exceed it, so signed responses stay within
    [-max_reachable, max_reachable] with max_reachable < 2**(w_signed-1).
    Callers use the narrower A2 magnitude width only after this check.
    """
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j, "j")
    _require_width(w_signed, "w_signed")
    n_half = 1 << (2 * j - 1)
    max_reachable = n_half * ((1 << bit_depth) - 1)
    bound = 1 << (w_signed - 1)
    if not max_reachable < bound:
        raise ValueError(
            f"physical abs domain proof failed: max {max_reachable} "
            f"must be < 2**(w_signed-1)={bound} for b={bit_depth}, j={j}"
        )
    return max_reachable


def _preflight_support_qubits(height: int, width: int, bit_depth: int, j: int) -> dict[str, Any]:
    """Compute explicit qubit/width plan without copying pixels or supports."""
    _preflight_c1_underlying(height, width, bit_depth)
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    w_half = b1.half_sum_width(j, bit_depth)
    w_signed = b1.signed_response_width(j, bit_depth)
    w_mag = b1.magnitude_width(j, bit_depth)
    valid_needed = _needs_valid_flag(height, width)
    n_centre = n_row + n_col
    n_outputs = 2 * w_half + w_signed + w_mag + 1
    n_work = (1 if valid_needed else 0) + n_row + n_col + bit_depth + w_half
    n_total = n_centre + n_outputs + n_work
    _check_explicit_qubits(n_total)
    # Truth-table input bounds for every sub-block (before any synthesis).
    _check_truth_inputs(n_row + n_col if valid_needed else 0)
    _check_truth_inputs(w_half + bit_depth)
    _check_truth_inputs(w_signed)
    _check_truth_inputs(w_mag)
    _check_truth_inputs(max(n_row, n_col))
    _check_truth_inputs(2 * w_half)
    return {
        "n_row": n_row,
        "n_col": n_col,
        "w_half": w_half,
        "w_signed": w_signed,
        "w_mag": w_mag,
        "valid_needed": valid_needed,
        "n_total": n_total,
    }


def support_offsets_for(j: int, orientation: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Return (negative_half_offsets, positive_half_offsets) raw (dr,dc) lists.

    For H, rows use row_all and columns split left/right; for V, rows
    split top/bottom and columns use col_all.  Each half holds exactly
    n_half(j)=2**(2*j-1) offsets with multiplicity preserved (list order
    is row-major over the half support).
    """
    _require_positive_int(j, "j")
    _require_orientation(orientation)
    if j > MAX_C2_EXPLICIT_J:
        raise ValueError(
            f"explicit C2 support enumeration capped at j<={MAX_C2_EXPLICIT_J}; "
            f"got j={j}. Use analytic_support_resources for larger scales."
        )
    h = 1 << (j - 1)
    row_all = list(range(-h, h))
    col_all = list(range(-h, h))
    neg_half = list(range(-h, 0))
    pos_half = list(range(0, h))
    if orientation == "H":
        neg = [(dr, dc) for dr in row_all for dc in neg_half]
        pos = [(dr, dc) for dr in row_all for dc in pos_half]
    else:
        neg = [(dr, dc) for dr in neg_half for dc in col_all]
        pos = [(dr, dc) for dr in pos_half for dc in col_all]
    return (neg, pos)


def support_registers(
    height: int, width: int, bit_depth: int, j: int, orientation: str
) -> dict[str, Any]:
    """Describe the one-orientation support register map (shape only).

    No image is copied and no circuit allocated.  Usable at large
    dimensions (for example 1024x1024) for counting.
    """
    _require_positive_int(height, "height")
    _require_positive_int(width, "width")
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j, "j")
    _require_orientation(orientation)
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    w_half = b1.half_sum_width(j, bit_depth)
    w_signed = b1.signed_response_width(j, bit_depth)
    w_mag = b1.magnitude_width(j, bit_depth)
    valid_needed = _needs_valid_flag(height, width)
    order = (
        "centre_row",
        "centre_col",
        "sum_negative",
        "sum_positive",
        "signed_response",
        "magnitude",
        "threshold_flag",
    )
    work_order = ["refl_row", "refl_col", "pix_intensity", "acc_tmp"]
    if valid_needed:
        work_order = ["valid_flag"] + work_order
    return {
        "n_row": n_row,
        "n_col": n_col,
        "w_half": w_half,
        "w_signed": w_signed,
        "w_mag": w_mag,
        "valid_needed": valid_needed,
        "order": order,
        "work_order": tuple(work_order),
        "orientation": orientation,
        "endianness": "little-endian per register, qubit 0 is LSB",
        "sum_negative_label": "left_sum" if orientation == "H" else "top_sum",
        "sum_positive_label": "right_sum" if orientation == "H" else "bottom_sum",
    }


def _append_mcx(circuit: Any, controls: list, target: Any) -> None:
    if len(controls) == 0:
        circuit.x(target)
    elif len(controls) == 1:
        circuit.cx(controls[0], target)
    elif len(controls) == 2:
        circuit.ccx(controls[0], controls[1], target)
    else:
        circuit.mcx(controls, target)


def _controlled_fetch_circuit(
    base: Any, n_row: int, n_col: int, bit_depth: int, gate_name: str
) -> Any:
    """Build ``|r,c,v,y> -> |r,c,v,y XOR (v ? I(r,c) : 0)>`` from accepted C1.

    Reuses the accepted ``base`` oracle's address patterns and intensities:
    X decoding flips stay uncontrolled (they cancel when v=0) while every
    controlled-X load gains the validity flag as an extra positive
    control. Uses only X/CX/CCX/MCX, no u/h, no inline pixel re-enumeration
    from raw image lists. Each returned circuit counts as one query.
    Genuine idle directives are identified by class (IGate/Barrier/Delay);
    custom gates with misleading idle names are expanded when they carry a
    supported X/controlled-X definition and otherwise rejected fail-closed.
    Opaque fakes never disappear.
    """
    from qiskit import QuantumCircuit, QuantumRegister
    from qiskit.circuit import ControlledGate
    from qiskit.circuit.library import XGate

    row_reg = QuantumRegister(n_row, "row")
    col_reg = QuantumRegister(n_col, "col")
    v_reg = QuantumRegister(1, "valid")
    tgt_reg = QuantumRegister(bit_depth, "tgt")
    circuit = QuantumCircuit(row_reg, col_reg, v_reg, tgt_reg, name=gate_name)
    base_row = list(base.qregs[0])
    base_col = list(base.qregs[1])
    base_tgt = list(base.qregs[2])
    base_index = {q: i for i, q in enumerate(base.qubits)}
    ctrl_row = list(row_reg)
    ctrl_col = list(col_reg)
    ctrl_valid = list(v_reg)[0]
    ctrl_tgt = list(tgt_reg)

    def _map_base_qubit(q: Any) -> Any:
        idx = base_index[q]
        if q in base_row:
            pos = base_row.index(q)
            return ctrl_row[pos]
        if q in base_col:
            pos = base_col.index(q)
            return ctrl_col[pos]
        pos = base_tgt.index(q)
        return ctrl_tgt[pos]

    for inst in base.data:
        op = inst.operation
        qubits = list(inst.qubits)
        if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
            raise ValueError("classical control forbidden in controlled fetch composition")
        if _is_native_x(op):
            if len(qubits) != 1:
                raise ValueError("x gate must have one qubit in controlled fetch")
            circuit.x(_map_base_qubit(qubits[0]))
        elif _is_native_controlled_x(op):
            num_controls = int(op.num_ctrl_qubits)
            if type(op.num_ctrl_qubits) is bool or not isinstance(op.num_ctrl_qubits, int):
                raise TypeError("controlled-gate count metadata must be strict int")
            if len(qubits) != num_controls + 1:
                raise ValueError("ancillary controlled-X variant rejected in controlled fetch")
            _require_strict_ctrl_state(op, num_controls, "controlled fetch base gate")
            mapped_controls = [_map_base_qubit(q) for q in qubits[:-1]]
            mapped_target = _map_base_qubit(qubits[-1])
            _append_mcx(circuit, mapped_controls + [ctrl_valid], mapped_target)
        elif _is_genuine_idle(op):
            continue
        else:
            raise ValueError(
                f"unexpected base oracle gate {getattr(op, 'name', '?')!r} "
                "in controlled fetch composition"
            )
    return circuit


def _synth_xor_write(
    circuit: Any,
    input_qubits: list,
    input_widths: list[int],
    output_qubits: list,
    func: Any,
) -> None:
    """Append XOR-write logic ``out ^= func(inputs)`` using X/CX/CCX/MCX.

    ``input_qubits`` is the flat little-endian control list;
    ``input_widths`` partitions it into integer inputs (LSB first);
    ``func`` maps a tuple of input ints to an output int.
    Enumerates all ``2**total_inputs`` combos; for each output bit set,
    applies one MCX with X flips around zero controls.  Works for
    arbitrary initial output contents and is self-inverse.
    """
    total = sum(input_widths)
    if total != len(input_qubits):
        raise ValueError("input qubit/width mismatch in synthesis")
    _check_truth_inputs(total)
    n_out = len(output_qubits)
    # Precompute offsets for decoding.
    offsets: list[int] = []
    acc = 0
    for w in input_widths:
        offsets.append(acc)
        acc += w
    for combo in range(1 << total):
        values: list[int] = []
        for idx, w in enumerate(input_widths):
            values.append((combo >> offsets[idx]) & ((1 << w) - 1))
        out_val = int(func(tuple(values)))
        if out_val == 0:
            continue
        for k in range(n_out):
            if (out_val >> k) & 1:
                zeros = [q for qi, q in enumerate(input_qubits) if ((combo >> qi) & 1) == 0]
                for q in zeros:
                    circuit.x(q)
                _append_mcx(circuit, list(input_qubits), output_qubits[k])
                for q in zeros:
                    circuit.x(q)


def _to_signed(pattern: int, width: int) -> int:
    if pattern >= (1 << (width - 1)):
        return pattern - (1 << width)
    return pattern


def _to_pattern(value: int, width: int) -> int:
    return value & ((1 << width) - 1)


def build_shift_circuit(centre_width: int, raw_width: int, offset: int) -> Any:
    """Build ``|centre>|raw> -> |centre>|raw XOR (centre+offset)>``.

    Centre is unsigned ``centre_width`` bits; offset is a signed Python
    int compile-time constant; raw is signed two's-complement
    ``raw_width`` bits with modular wrap.  Preserves centre, works for
    arbitrary raw contents, self-inverse, no work qubits, only
    X/CX/CCX/MCX.  Truth-table inputs (``centre_width``) preflighted
    before allocation.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_width(centre_width, "centre_width")
    _require_width(raw_width, "raw_width")
    _require_strict_int(offset, "offset")
    _check_truth_inputs(centre_width)
    _check_explicit_qubits(centre_width + raw_width)
    c_reg = QuantumRegister(centre_width, "centre")
    r_reg = QuantumRegister(raw_width, "raw")
    circuit = QuantumCircuit(c_reg, r_reg, name="SHIFT")
    mask = (1 << raw_width) - 1

    def _func(vals: tuple[int, ...]) -> int:
        centre = vals[0]
        return (centre + offset) & mask

    _synth_xor_write(circuit, list(c_reg), [centre_width], list(r_reg), _func)
    return circuit


def build_shift_inverse_circuit(centre_width: int, raw_width: int, offset: int) -> Any:
    """Return the inverse shift circuit (self-inverse XOR-write)."""
    circuit = build_shift_circuit(centre_width, raw_width, offset)
    inverse = circuit.inverse()
    inverse.name = "SHIFT_inv"
    return inverse


def build_reflection_circuit(length: int, raw_width: int, out_width: int) -> Any:
    """Build ``|raw>|out> -> |raw>|out XOR reflect_L(raw)>``.

    Raw is signed two's-complement ``raw_width`` bits (any magnitude
    within width, multi-period spans handled by the A2 formula);
    output is unsigned ``out_width == addr_width(length)`` bits.
    Preserves raw, works for arbitrary output contents, self-inverse,
    no work qubits.  ``L=1`` maps every raw to zero (no gates).
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_positive_int(length, "length")
    _require_width(raw_width, "raw_width")
    _require_width(out_width, "out_width")
    if out_width != c1.addr_width(length):
        raise ValueError(
            f"out_width must equal addr_width({length})={c1.addr_width(length)}; "
            f"got {out_width}"
        )
    _check_truth_inputs(raw_width)
    _check_explicit_qubits(raw_width + out_width)
    r_reg = QuantumRegister(raw_width, "raw")
    o_reg = QuantumRegister(out_width, "refl")
    circuit = QuantumCircuit(r_reg, o_reg, name="REFL")

    def _func(vals: tuple[int, ...]) -> int:
        raw_signed = _to_signed(vals[0], raw_width)
        return b1.reflect_index(raw_signed, length)

    _synth_xor_write(circuit, list(r_reg), [raw_width], list(o_reg), _func)
    return circuit


def build_reflection_inverse_circuit(length: int, raw_width: int, out_width: int) -> Any:
    """Return the inverse reflection circuit (self-inverse XOR-write)."""
    circuit = build_reflection_circuit(length, raw_width, out_width)
    inverse = circuit.inverse()
    inverse.name = "REFL_inv"
    return inverse


def build_centre_to_reflected_circuit(length: int, centre_width: int, offset: int) -> Any:
    """Build fused ``|centre>|out> -> |centre>|out XOR reflect(centre+offset)>``.

    Centre is unsigned; offset is a signed compile-time constant; output
    width is ``addr_width(length)``.  Used per support sample in the
    composed path to avoid separate raw registers.  Self-inverse.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_positive_int(length, "length")
    _require_width(centre_width, "centre_width")
    _require_strict_int(offset, "offset")
    out_width = c1.addr_width(length)
    _check_truth_inputs(centre_width)
    _check_explicit_qubits(centre_width + out_width)
    c_reg = QuantumRegister(centre_width, "centre")
    o_reg = QuantumRegister(out_width, "refl")
    circuit = QuantumCircuit(c_reg, o_reg, name="C2REFL")

    def _func(vals: tuple[int, ...]) -> int:
        centre = vals[0]
        return b1.reflect_index(centre + offset, length)

    _synth_xor_write(circuit, list(c_reg), [centre_width], list(o_reg), _func)
    return circuit


def build_add_circuit(a_width: int, b_width: int, out_width: int) -> Any:
    """Build ``|a>|b>|t> -> |a>|b>|t XOR (a+b mod 2**out)>``.

    Modular unsigned/two's-complement addition (identical mod 2**out).
    Preserves both addends, works for arbitrary target contents,
    self-inverse, no work qubits.  Physical C2 use provisions
    ``out_width`` so no overflow occurs there.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_width(a_width, "a_width")
    _require_width(b_width, "b_width")
    _require_width(out_width, "out_width")
    _check_truth_inputs(a_width + b_width)
    _check_explicit_qubits(a_width + b_width + out_width)
    a_reg = QuantumRegister(a_width, "a")
    b_reg = QuantumRegister(b_width, "b")
    t_reg = QuantumRegister(out_width, "sum")
    circuit = QuantumCircuit(a_reg, b_reg, t_reg, name="ADD")
    mask = (1 << out_width) - 1

    def _func(vals: tuple[int, ...]) -> int:
        return (vals[0] + vals[1]) & mask

    _synth_xor_write(
        circuit, list(a_reg) + list(b_reg), [a_width, b_width], list(t_reg), _func
    )
    return circuit


def build_add_inverse_circuit(a_width: int, b_width: int, out_width: int) -> Any:
    """Return the inverse add circuit (self-inverse XOR-write)."""
    circuit = build_add_circuit(a_width, b_width, out_width)
    inverse = circuit.inverse()
    inverse.name = "ADD_inv"
    return inverse


def build_sub_circuit(a_width: int, b_width: int, out_width: int) -> Any:
    """Build ``|a>|b>|t> -> |a>|b>|t XOR (a-b mod 2**out)>``.

    Modular subtraction preserving both inputs, arbitrary target
    contents, self-inverse, no work qubits.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_width(a_width, "a_width")
    _require_width(b_width, "b_width")
    _require_width(out_width, "out_width")
    _check_truth_inputs(a_width + b_width)
    _check_explicit_qubits(a_width + b_width + out_width)
    a_reg = QuantumRegister(a_width, "a")
    b_reg = QuantumRegister(b_width, "b")
    t_reg = QuantumRegister(out_width, "diff")
    circuit = QuantumCircuit(a_reg, b_reg, t_reg, name="SUB")
    mask = (1 << out_width) - 1

    def _func(vals: tuple[int, ...]) -> int:
        return (vals[0] - vals[1]) & mask

    _synth_xor_write(
        circuit, list(a_reg) + list(b_reg), [a_width, b_width], list(t_reg), _func
    )
    return circuit


def build_sub_inverse_circuit(a_width: int, b_width: int, out_width: int) -> Any:
    """Return the inverse subtract circuit (self-inverse XOR-write)."""
    circuit = build_sub_circuit(a_width, b_width, out_width)
    inverse = circuit.inverse()
    inverse.name = "SUB_inv"
    return inverse


def _append_swap_via_cx(circuit: Any, a_qubits: list, b_qubits: list) -> None:
    for qa, qb in zip(a_qubits, b_qubits):
        circuit.cx(qa, qb)
        circuit.cx(qb, qa)
        circuit.cx(qa, qb)


def build_accumulator_circuit(sum_width: int, val_width: int) -> Any:
    """Build in-place ``|sum>|val>|tmp=0> -> |sum+val>|val>|0>``.

    Sum is ``sum_width`` bits (unsigned half-sum or signed two's
    complement, modular), val is ``val_width`` bits (zero-extended,
    preserved), tmp is a clean ``sum_width``-bit workspace ending clean.
    Construction is add (``tmp ^= sum+val``), SWAP via 3 CX per bit,
    subtract (``tmp ^= sum-val``) to clean tmp; uses only X/CX/CCX/MCX.
    Forward adds; inverse (via ``.inverse()``) subtracts.  Physical use
    provisions widths so no overflow occurs.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_width(sum_width, "sum_width")
    _require_width(val_width, "val_width")
    if val_width > sum_width:
        raise ValueError(
            f"accumulator val_width ({val_width}) must not exceed sum_width ({sum_width})"
        )
    _check_truth_inputs(sum_width + val_width)
    _check_explicit_qubits(2 * sum_width + val_width)
    s_reg = QuantumRegister(sum_width, "sum")
    v_reg = QuantumRegister(val_width, "val")
    t_reg = QuantumRegister(sum_width, "tmp")
    circuit = QuantumCircuit(s_reg, v_reg, t_reg, name="ACC")
    mask = (1 << sum_width) - 1

    def _add_func(vals: tuple[int, ...]) -> int:
        return (vals[0] + vals[1]) & mask

    _synth_xor_write(
        circuit, list(s_reg) + list(v_reg), [sum_width, val_width], list(t_reg), _add_func
    )
    _append_swap_via_cx(circuit, list(s_reg), list(t_reg))

    def _sub_func(vals: tuple[int, ...]) -> int:
        return (vals[0] - vals[1]) & mask

    _synth_xor_write(
        circuit, list(s_reg) + list(v_reg), [sum_width, val_width], list(t_reg), _sub_func
    )
    return circuit


def build_accumulator_inverse_circuit(sum_width: int, val_width: int) -> Any:
    """Return the accumulator inverse (``|sum>|val>|0> -> |sum-val>|val>|0>``)."""
    circuit = build_accumulator_circuit(sum_width, val_width)
    inverse = circuit.inverse()
    inverse.name = "ACC_inv"
    return inverse


def build_abs_circuit(in_width: int, out_width: int) -> Any:
    """Build ``|s>|out> -> |s>|out XOR abs(s)>`` for signed two's complement.

    Input is signed ``in_width`` bits; output is unsigned ``out_width``
    bits.  The public full-domain contract requires
    ``out_width >= in_width`` so the two's-complement minimum
    (``-2**(n-1)`` maps to ``2**(n-1)``) is always representable.
    Narrower outputs are rejected; the composed support path keeps the
    narrower A2 physical width only through the internal checked proof
    ``_prove_physical_abs_domain`` that the minimum is unreachable.
    Preserves input, arbitrary output contents, self-inverse.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_width(in_width, "in_width")
    _require_width(out_width, "out_width")
    if out_width < in_width:
        raise ValueError(
            f"abs out_width ({out_width}) must be >= in_width ({in_width}) "
            "to represent the two's-complement minimum; "
            "narrow physical domains use the internal checked proof, "
            "not this public factory"
        )
    _check_truth_inputs(in_width)
    _check_explicit_qubits(in_width + out_width)
    s_reg = QuantumRegister(in_width, "s")
    m_reg = QuantumRegister(out_width, "mag")
    circuit = QuantumCircuit(s_reg, m_reg, name="ABS")
    mask = (1 << out_width) - 1

    def _func(vals: tuple[int, ...]) -> int:
        signed = _to_signed(vals[0], in_width)
        mag = signed if signed >= 0 else -signed
        return mag & mask

    _synth_xor_write(circuit, list(s_reg), [in_width], list(m_reg), _func)
    return circuit


def build_abs_inverse_circuit(in_width: int, out_width: int) -> Any:
    """Return the inverse absolute-value circuit (self-inverse)."""
    circuit = build_abs_circuit(in_width, out_width)
    inverse = circuit.inverse()
    inverse.name = "ABS_inv"
    return inverse


def build_threshold_circuit(mag_width: int, threshold: int) -> Any:
    """Build ``|mag>|flag> -> |mag>|flag XOR (mag >= threshold)>``.

    Magnitude is unsigned ``mag_width`` bits; threshold is a nonnegative
    compile-time integer (callers pass the exact B2 ceiling).  Preserves
    magnitude, works for both flag values (XOR, accepts equality),
    self-inverse, no work qubits.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_width(mag_width, "mag_width")
    _require_strict_int(threshold, "threshold")
    _check_truth_inputs(mag_width)
    _check_explicit_qubits(mag_width + 1)
    limit = 1 << mag_width
    if threshold < 0 or threshold > limit:
        raise ValueError(f"threshold {threshold} outside {mag_width}-bit domain")
    m_reg = QuantumRegister(mag_width, "mag")
    f_reg = QuantumRegister(1, "flag")
    circuit = QuantumCircuit(m_reg, f_reg, name="THR")

    def _func(vals: tuple[int, ...]) -> int:
        return 1 if vals[0] >= threshold else 0

    _synth_xor_write(circuit, list(m_reg), [mag_width], list(f_reg), _func)
    return circuit


def build_threshold_inverse_circuit(mag_width: int, threshold: int) -> Any:
    """Return the inverse threshold circuit (self-inverse)."""
    circuit = build_threshold_circuit(mag_width, threshold)
    inverse = circuit.inverse()
    inverse.name = "THR_inv"
    return inverse


def build_valid_flag_circuit(height: int, width: int) -> Any:
    """Build ``|r,c>|0> -> |r,c>|(r<H and c<W)>``.

    Row/col are unsigned ``addr_width`` codes (including padded INVALID
    encodings); output is one flag bit XOR-written (works for arbitrary
    flag contents, self-inverse).  Singleton axes keep one address qubit
    with exactly one valid code.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_positive_int(height, "height")
    _require_positive_int(width, "width")
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    _check_truth_inputs(n_row + n_col)
    _check_explicit_qubits(n_row + n_col + 1)
    r_reg = QuantumRegister(n_row, "row")
    c_reg = QuantumRegister(n_col, "col")
    f_reg = QuantumRegister(1, "valid")
    circuit = QuantumCircuit(r_reg, c_reg, f_reg, name="VALID")

    def _func(vals: tuple[int, ...]) -> int:
        return 1 if (vals[0] < height and vals[1] < width) else 0

    _synth_xor_write(
        circuit, list(r_reg) + list(c_reg), [n_row, n_col], list(f_reg), _func
    )
    return circuit


def build_intensity_fetch_circuit(image: Any, bit_depth: int, with_valid: bool) -> Any:
    """Build the intensity-fetch block composing accepted C1 XOR loading.

    Without validity gating (``with_valid=False``) this is exactly the
    accepted ``c1.build_image_oracle`` circuit (``|r,c,y> ->
    |r,c,y XOR I(r,c)>`` for valid codes, identity on invalid codes and
    zero intensities).  With gating, one extra ``valid`` control is
    added: ``|r,c,v,y> -> |r,c,v,y XOR (v ? I(r,c) : 0)>`` using the same
    pixel table and X/CX/CCX/MCX families.  Each application counts as
    one image-oracle query.  Preflights C1 caps before any pixel copy.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    if type(with_valid) is not bool:
        raise TypeError(
            f"with_valid must be a boolean; got {type(with_valid).__name__}"
        )
    _check_explicit_bit_depth(bit_depth)
    peek_h, peek_w = _preflight_explicit_image_shape(image, bit_depth, 1)
    if peek_h != 0:
        _preflight_c1_underlying(peek_h, peek_w, bit_depth)
        _check_explicit_qubits(
            c1.addr_width(peek_h) + c1.addr_width(peek_w)
            + (1 if with_valid else 0) + bit_depth
        )
    table = c1.build_classical_table(image, bit_depth)
    height = table["height"]
    width = table["width"]
    layout = c1.register_layout(height, width, bit_depth)
    n_row = layout["n_row"]
    n_col = layout["n_col"]
    n_target = layout["n_target"]
    _preflight_c1_underlying(height, width, bit_depth)
    _check_explicit_qubits(n_row + n_col + (1 if with_valid else 0) + n_target)
    if not with_valid:
        oracle = c1.build_image_oracle(image, bit_depth)
        oracle.name = "O_I_FETCH"
        return oracle
    base = c1.build_image_oracle(image, bit_depth)
    circuit = _controlled_fetch_circuit(base, n_row, n_col, n_target, "O_I_FETCH_ctrl")
    return circuit


def intensity_fetch_gate(image: Any, bit_depth: int, with_valid: bool) -> Any:
    """Return the intensity-fetch block as a reusable labelled Gate."""
    circuit = build_intensity_fetch_circuit(image, bit_depth, with_valid)
    gate = circuit.to_gate(label=circuit.name)
    return gate


def _append_centre_to_reflected(
    circuit: Any,
    centre_qubits: list,
    centre_width: int,
    out_qubits: list,
    length: int,
    offset: int,
) -> None:
    mask_out = (1 << len(out_qubits)) - 1

    def _func(vals: tuple[int, ...]) -> int:
        return b1.reflect_index(vals[0] + offset, length) & mask_out

    _synth_xor_write(circuit, list(centre_qubits), [centre_width], list(out_qubits), _func)


def _append_add_write(
    circuit: Any,
    a_qubits: list,
    a_width: int,
    b_qubits: list,
    b_width: int,
    out_qubits: list,
    out_width: int,
    subtract: bool,
) -> None:
    mask = (1 << out_width) - 1

    def _func(vals: tuple[int, ...]) -> int:
        if subtract:
            return (vals[0] - vals[1]) & mask
        return (vals[0] + vals[1]) & mask

    _synth_xor_write(
        circuit, list(a_qubits) + list(b_qubits), [a_width, b_width], list(out_qubits), _func
    )


def _append_accumulate(
    circuit: Any, sum_qubits: list, sum_width: int, val_qubits: list, val_width: int, tmp_qubits: list
) -> None:
    _append_add_write(circuit, sum_qubits, sum_width, val_qubits, val_width, tmp_qubits, sum_width, False)
    _append_swap_via_cx(circuit, list(sum_qubits), list(tmp_qubits))
    _append_add_write(circuit, sum_qubits, sum_width, val_qubits, val_width, tmp_qubits, sum_width, True)


def _append_abs_write(
    circuit: Any, s_qubits: list, s_width: int, m_qubits: list, m_width: int
) -> None:
    mask = (1 << m_width) - 1

    def _func(vals: tuple[int, ...]) -> int:
        signed = _to_signed(vals[0], s_width)
        mag = signed if signed >= 0 else -signed
        return mag & mask

    _synth_xor_write(circuit, list(s_qubits), [s_width], list(m_qubits), _func)


def _append_threshold_write(
    circuit: Any, m_qubits: list, m_width: int, flag_qubit: Any, threshold: int
) -> None:
    def _func(vals: tuple[int, ...]) -> int:
        return 1 if vals[0] >= threshold else 0

    _synth_xor_write(circuit, list(m_qubits), [m_width], [flag_qubit], _func)


def _append_valid_write(
    circuit: Any, r_qubits: list, n_row: int, c_qubits: list, n_col: int, flag_qubit: Any,
    height: int, width: int,
) -> None:
    def _func(vals: tuple[int, ...]) -> int:
        return 1 if (vals[0] < height and vals[1] < width) else 0

    _synth_xor_write(
        circuit, list(r_qubits) + list(c_qubits), [n_row, n_col], [flag_qubit], _func
    )


def build_support_response_circuit(
    image: Any, bit_depth: int, j: int, orientation: str, lambda_numerator: int, lambda_denominator: int
) -> Any:
    """Build the exact one-orientation support response circuit.

    Registers in order: centre_row, centre_col, sum_negative,
    sum_positive, signed_response, magnitude, threshold_flag, work
    (valid_flag first when needed, then refl_row, refl_col,
    pix_intensity, acc_tmp).  All little-endian, qubit 0 LSB.

    Centre inputs are preserved (including INVALID superposition
    components and arbitrary coherent phases).  Outputs start clean
    for exact computation (arbitrary-start action is modular/XOR
    reversible).  All work starts/ends ``|0>``.  Intensity work uses
    sequential load/add/unload per raw offset (``2 * 4**j`` labelled
    C1 applications forward) with manual unloads; the inverse circuit
    charges the same count again.  H uses left/right sums and
    ``left-right`` sign; V uses top/bottom and ``top-bottom`` sign.
    Threshold ``tau`` is the exact B2 ceiling for the same ``p/q``.
    Caps preflighted before any pixel copy, support enumeration or
    allocation.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_positive_int(bit_depth, "bit_depth")
    _check_explicit_bit_depth(bit_depth)
    _require_positive_int(j, "j")
    if j > MAX_C2_EXPLICIT_J:
        raise ValueError(
            f"explicit C2 support composition capped at j<={MAX_C2_EXPLICIT_J}; "
            f"got j={j}. Use analytic_support_resources for larger scales."
        )
    _require_orientation(orientation)
    _require_reduced_rational(lambda_numerator, lambda_denominator)
    peek_h, peek_w = _preflight_explicit_image_shape(image, bit_depth, j)
    if peek_h == 0:
        # Unpeekable input: let full validation raise the precise error.
        table = c1.build_classical_table(image, bit_depth)
        height = table["height"]
        width = table["width"]
    else:
        height, width = peek_h, peek_w
        plan = _preflight_support_qubits(height, width, bit_depth, j)
        table = c1.build_classical_table(image, bit_depth)
        height = table["height"]
        width = table["width"]
        plan = _preflight_support_qubits(height, width, bit_depth, j)
    pixels = table["pixels"]
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    w_half = b1.half_sum_width(j, bit_depth)
    w_signed = b1.signed_response_width(j, bit_depth)
    w_mag = b1.magnitude_width(j, bit_depth)
    tau = b2.threshold_value(j, bit_depth, lambda_numerator, lambda_denominator)
    valid_needed = _needs_valid_flag(height, width)
    neg_offsets, pos_offsets = support_offsets_for(j, orientation)
    # Re-verify qubit cap after full validation (same plan).
    _preflight_support_qubits(height, width, bit_depth, j)

    cr = QuantumRegister(n_row, "crow")
    cc = QuantumRegister(n_col, "ccol")
    sneg = QuantumRegister(w_half, "sneg")
    spos = QuantumRegister(w_half, "spos")
    ssg = QuantumRegister(w_signed, "ssgn")
    mag = QuantumRegister(w_mag, "smag")
    flg = QuantumRegister(1, "sflg")
    regs: list[Any] = [cr, cc, sneg, spos, ssg, mag, flg]
    if valid_needed:
        vf = QuantumRegister(1, "valid")
        regs.append(vf)
    rr = QuantumRegister(n_row, "rrow")
    rc = QuantumRegister(n_col, "rcol")
    px = QuantumRegister(bit_depth, "pix")
    tp = QuantumRegister(w_half, "tmp")
    regs.extend([rr, rc, px, tp])
    name = f"C2_{orientation}_J{j}"
    circuit = QuantumCircuit(*regs, name=name)

    vq: list[Any] = list(regs[7]) if valid_needed else []
    idx_work = 8 if valid_needed else 7
    rr_q = list(regs[idx_work])
    rc_q = list(regs[idx_work + 1])
    px_q = list(regs[idx_work + 2])
    tp_q = list(regs[idx_work + 3])
    cr_q = list(cr)
    cc_q = list(cc)
    sneg_q = list(sneg)
    spos_q = list(spos)
    ssg_q = list(ssg)
    mag_q = list(mag)
    flg_q = list(flg)

    if valid_needed:
        _append_valid_write(circuit, cr_q, n_row, cc_q, n_col, vq[0], height, width)

    # Fetch gates compose the accepted C1 oracle; each raw offset costs
    # one load AND one unload per orientation compute. Load/unload roles,
    # orientation and scale are labelled for instrumentation. The padded
    # path controls the accepted C1 gate with the validity flag.
    base_oracle = c1.build_image_oracle(image, bit_depth)
    if not valid_needed:
        load_gate: Any = base_oracle.to_gate(
            label=f"O_I_{orientation}_load_J{j}"
        )
        load_gate.name = f"O_I_{orientation}_load_J{j}"
        unload_gate: Any = base_oracle.to_gate(
            label=f"O_I_{orientation}_unload_J{j}"
        )
        unload_gate.name = f"O_I_{orientation}_unload_J{j}"
    else:
        load_circ = _controlled_fetch_circuit(
            base_oracle, n_row, n_col, bit_depth,
            f"O_I_{orientation}_load_J{j}",
        )
        unload_circ = _controlled_fetch_circuit(
            base_oracle, n_row, n_col, bit_depth,
            f"O_I_{orientation}_unload_J{j}",
        )
        load_gate = load_circ.to_gate(label=f"O_I_{orientation}_load_J{j}")
        load_gate.name = f"O_I_{orientation}_load_J{j}"
        unload_gate = unload_circ.to_gate(label=f"O_I_{orientation}_unload_J{j}")
        unload_gate.name = f"O_I_{orientation}_unload_J{j}"

    def _append_fetch(is_load: bool) -> None:
        gate = load_gate if is_load else unload_gate
        if not valid_needed:
            circuit.append(gate, rr_q + rc_q + px_q)
        else:
            # Controlled-fetch gate order is row, col, valid, tgt.
            n_r = len(rr_q)
            n_c = len(rc_q)
            circuit.append(gate, rr_q + rc_q + vq + px_q)

    # Sequential load/add/unload per raw offset with multiplicity.
    for half_id, offsets in (("neg", neg_offsets), ("pos", pos_offsets)):
        target_sum = sneg_q if half_id == "neg" else spos_q
        for dr, dc in offsets:
            _append_centre_to_reflected(circuit, cr_q, n_row, rr_q, height, dr)
            _append_centre_to_reflected(circuit, cc_q, n_col, rc_q, width, dc)
            _append_fetch(True)
            _append_accumulate(circuit, target_sum, w_half, px_q, bit_depth, tp_q)
            _append_fetch(False)
            # Uncompute reflections (self-inverse re-application).
            _append_centre_to_reflected(circuit, cc_q, n_col, rc_q, width, dc)
            _append_centre_to_reflected(circuit, cr_q, n_row, rr_q, height, dr)

    # Signed response: signed ^= negative - positive.
    _append_add_write(circuit, sneg_q, w_half, spos_q, w_half, ssg_q, w_signed, True)
    # Magnitude on the narrower physical domain with checked proof.
    _prove_physical_abs_domain(bit_depth, j, w_signed)
    _append_abs_write(circuit, ssg_q, w_signed, mag_q, w_mag)
    # Threshold flag: flag ^= (mag >= tau).
    _append_threshold_write(circuit, mag_q, w_mag, flg_q[0], tau)

    if valid_needed:
        # Gate fetches on invalid centres loaded nothing, so sums are
        # already zero there; uncompute the validity flag.
        _append_valid_write(circuit, cr_q, n_row, cc_q, n_col, vq[0], height, width)
    return circuit


def build_support_inverse_circuit(
    image: Any, bit_depth: int, j: int, orientation: str, lambda_numerator: int, lambda_denominator: int
) -> Any:
    """Return the inverse one-orientation support circuit.

    Restores all outputs/work on arbitrary coherent centre states
    (``U_inv * U = I`` and ``U * U_inv = I`` as operators).  Forward
    and inverse each charge ``2 * 4**j`` labelled oracle applications.
    """
    circuit = build_support_response_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator
    )
    inverse = circuit.inverse()
    inverse.name = f"C2_{orientation}_J{j}_inv"
    return inverse


def build_clean_threshold_wrapper_circuit(
    image: Any, bit_depth: int, j: int, orientation: str, lambda_numerator: int, lambda_denominator: int
) -> Any:
    """Build a clean XOR threshold wrapper for downstream C4.

    Maps ``|centre>|out> -> |centre>|out XOR threshold_decision>|``
    with all intermediate sums/signed/magnitude/threshold-temp and all
    support work returned clean (Bennett compute-copy-uncompute using
    the support circuit and its inverse).  Centre preserved including
    INVALID/superposition components (invalid gives no flip).
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_positive_int(bit_depth, "bit_depth")
    _check_explicit_bit_depth(bit_depth)
    _require_positive_int(j, "j")
    if j > MAX_C2_EXPLICIT_J:
        raise ValueError(
            f"explicit C2 support composition capped at j<={MAX_C2_EXPLICIT_J}; "
            f"got j={j}. Use analytic_support_resources for larger scales."
        )
    _require_orientation(orientation)
    _require_reduced_rational(lambda_numerator, lambda_denominator)
    peek_h, peek_w = _preflight_explicit_image_shape(image, bit_depth, j)
    if peek_h != 0:
        peek_plan = _preflight_support_qubits(peek_h, peek_w, bit_depth, j)
        _check_explicit_qubits(peek_plan["n_total"] + 1)
    support = build_support_response_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator
    )
    # Mirror the support register structure plus one external output.
    n_row = support.qregs[0].size
    n_col = support.qregs[1].size
    w_half = support.qregs[2].size
    w_signed = support.qregs[4].size
    w_mag = support.qregs[5].size
    valid_needed = any(q.name == "valid" for q in support.qregs)
    cr = QuantumRegister(n_row, "crow")
    cc = QuantumRegister(n_col, "ccol")
    out = QuantumRegister(1, "out")
    sneg = QuantumRegister(w_half, "sneg")
    spos = QuantumRegister(w_half, "spos")
    ssg = QuantumRegister(w_signed, "ssgn")
    mag = QuantumRegister(w_mag, "smag")
    ttmp = QuantumRegister(1, "tthr")
    regs: list[Any] = [cr, cc, out, sneg, spos, ssg, mag, ttmp]
    if valid_needed:
        regs.append(QuantumRegister(1, "valid"))
    # Refl/pix/tmp work mirrors the support work widths.
    # Locate support work widths by register names.
    name_to_size = {q.name: q.size for q in support.qregs}
    # Support qregs order: crow,ccol,sneg,spos,ssgn,smag,sflg,[valid,]rrow,rcol,pix,tmp
    rr = QuantumRegister(n_row, "rrow")
    rc = QuantumRegister(n_col, "rcol")
    px = QuantumRegister(support.qregs[[q.name for q in support.qregs].index("pix")].size, "pix")
    tp = QuantumRegister(w_half, "tmp")
    regs.extend([rr, rc, px, tp])
    wrapper = QuantumCircuit(*regs, name=f"C2_{orientation}_J{j}_THRWRAP")
    # Qubit mapping: support order vs wrapper order.
    # Support order list:
    sup_names = [q.name for q in support.qregs]
    # Wrapper qubits for the support subcircuit (excluding external out):
    # crow,ccol,sneg,spos,ssgn,smag,tthr(as sflg),[valid,]rrow,rcol,pix,tmp
    wrap_map: list[Any] = []
    wrap_map.extend(list(cr))
    wrap_map.extend(list(cc))
    wrap_map.extend(list(sneg))
    wrap_map.extend(list(spos))
    wrap_map.extend(list(ssg))
    wrap_map.extend(list(mag))
    wrap_map.extend(list(ttmp))
    if valid_needed:
        wrap_map.extend(list(regs[8]))
        wrap_map.extend(list(rr))
        wrap_map.extend(list(rc))
        wrap_map.extend(list(px))
        wrap_map.extend(list(tp))
    else:
        wrap_map.extend(list(rr))
        wrap_map.extend(list(rc))
        wrap_map.extend(list(px))
        wrap_map.extend(list(tp))
    _ = sup_names
    _ = name_to_size
    wrapper.append(support.to_gate(label=support.name), wrap_map)
    wrapper.cx(ttmp[0], out[0])
    wrapper.append(support.inverse().to_gate(label=support.name + "_inv"), wrap_map)
    return wrapper


def logical_gate_counts(circuit: Any) -> dict[str, int]:
    """Return the logical operation counts of circuit."""
    counts = circuit.count_ops()
    return {str(key): int(value) for key, value in counts.items()}


def transpiled_resources(
    circuit: Any,
    basis_gates: tuple[str, ...] = ("u", "cx"),
    optimization_level: int = 1,
    seed_transpiler: int = 0,
) -> dict[str, Any]:
    """Return decomposed resource estimates for circuit.

    Transpiled with the given basis, optimization level and seed for
    reproducibility.  Hardware execution cost stays UNKNOWN, never zero.
    """
    from qiskit.compiler import transpile

    if not isinstance(basis_gates, (list, tuple)) or len(basis_gates) == 0:
        raise TypeError("basis_gates must be a nonempty list or tuple of gate names")
    _require_strict_int(optimization_level, "optimization_level")
    _require_strict_int(seed_transpiler, "seed_transpiler")
    if optimization_level < 0 or optimization_level > 3:
        raise ValueError("optimization_level must be in {0, 1, 2, 3}")
    transpiled = transpile(
        circuit,
        basis_gates=list(basis_gates),
        optimization_level=optimization_level,
        seed_transpiler=seed_transpiler,
    )
    return {
        "basis_gates": list(basis_gates),
        "optimization_level": optimization_level,
        "seed_transpiler": seed_transpiler,
        "num_qubits": int(transpiled.num_qubits),
        "depth": int(transpiled.depth()),
        "counts": {str(k): int(v) for k, v in transpiled.count_ops().items()},
        "hardware_two_qubit_cost": _UNKNOWN,
        "hardware_depth_cost": _UNKNOWN,
        "hardware_fidelity_cost": _UNKNOWN,
    }


def count_support_queries(
    circuit: Any, max_depth: int = 64, max_visits: int = 2000128
) -> dict[str, int]:
    """Count labelled image-oracle applications in a support circuit.

    Recursively scans instructions and nested gate definitions for
    operation names/labels containing ``O_I``. Each labelled load and
    unload application counts separately; H/V roles stay distinct by
    construction and forward/inverse circuits are counted separately by
    callers. Observed counts are never replaced by analytic estimates.
    Standalone intensity-fetch blocks without load/unload roles count as
    ``other_labelled``. Genuine idle directives are identified by class;
    custom gates with misleading idle names are traversed when they carry
    a definition and otherwise rejected fail-closed. Opaque fakes never
    disappear. Phase metadata is validated consistently with
    decompose/evaluate (None/absent/nonfinite/symbolic rejected). Bounded
    against cycles, depth overflow and shared-DAG explosion.
    """
    _require_strict_int(max_depth, "max_depth")
    _require_strict_int(max_visits, "max_visits")
    if max_depth < 1 or max_depth > 1024:
        raise ValueError(f"max_depth must satisfy 1<=d<=1024; got {max_depth}")
    if max_visits < 1:
        raise ValueError(f"max_visits must be positive; got {max_visits}")
    loads = 0
    unloads = 0
    other = 0
    visits = 0
    phases: list[float] = []
    active: set[int] = set()
    matrix_operations: list[Any] = []

    from qiskit.circuit import ControlledGate
    from qiskit.circuit.library import XGate

    def _visit(block: Any, depth: int, counting: bool = True) -> None:
        nonlocal loads, unloads, other, visits
        visits += 1
        if visits > max_visits:
            raise ValueError("query-counter traversal budget exceeded")
        if depth > max_depth:
            raise ValueError("query-counter depth overflow")
        if id(block) in active:
            raise ValueError("query-counter cycle detected")
        active.add(id(block))
        try:
            raw_block = _read_global_phase_strict(block, "count_support_queries block")
            phases.append(_strict_global_phase(raw_block, "count_support_queries block"))
            if getattr(block, "num_clbits", 0) != 0:
                raise ValueError("classical bits forbidden in query counter")
            for inst in block.data:
                visits += 1
                if visits > max_visits:
                    raise ValueError("query-counter traversal budget exceeded")
                op = inst.operation
                _validate_custom_controlled_metadata(op, "query counter")
                if _has_independent_matrix(op):
                    matrix_operations.append(op)
                if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
                    raise ValueError("classical control forbidden in query counter")
                name = str(getattr(op, "name", "") or "")
                label = str(getattr(op, "label", "") or "")
                token = (name + " " + label).upper()
                if "O_I" in token:
                    # Strict admission separate from accounting: role labels are
                    # accounting, never an executable-gate whitelist. Validate
                    # the labelled instruction's actual supported
                    # definition/metadata before counting it. Reject opaque,
                    # classical, cyclic and invalid-phase/metadata instructions
                    # even with query labels. Genuine native X/controlled-X use
                    # the same strict admission as unlabelled primitives without
                    # expanding their Qiskit library decomposition (which may
                    # contain u/H). Custom labelled definitions are validated
                    # recursively without counting implementation labels below
                    # the already-counted application boundary.
                    if _is_native_x(op):
                        if len(list(inst.qubits)) != 1:
                            raise ValueError("x gate must have one qubit in query counter")
                    elif _is_native_controlled_x(op):
                        try:
                            raw_cq = getattr(op, "num_ctrl_qubits")
                        except AttributeError as exc:
                            raise ValueError("missing count metadata in query counter") from exc
                        except Exception as exc:
                            raise ValueError("unreadable count metadata in query counter") from exc
                        if type(raw_cq) is bool or type(raw_cq) is not int:
                            raise TypeError(
                                "controlled-gate count metadata must be strict int in query counter"
                            )
                        num_cq = int(raw_cq)
                        if len(list(inst.qubits)) != num_cq + 1:
                            raise ValueError("ancillary controlled-X variant rejected in query counter")
                        _require_strict_ctrl_state(op, num_cq, "query counter controlled gate")
                    elif _is_genuine_idle(op):
                        pass
                    else:
                        definition_q = getattr(op, "definition", None)
                        if definition_q is None:
                            raise ValueError(
                                f"unsupported opaque query gate {getattr(op, 'name', '?')!r} in query counter"
                            )
                        _visit(definition_q, depth + 1, False)
                    if counting:
                        if "UNLOAD" in token:
                            unloads += 1
                        elif "LOAD" in token:
                            loads += 1
                        else:
                            other += 1
                    continue
                if _is_native_x(op):
                    if len(list(inst.qubits)) != 1:
                        raise ValueError("x gate must have one qubit in query counter")
                    continue
                if _is_native_controlled_x(op):
                    try:
                        raw_c = getattr(op, "num_ctrl_qubits")
                    except AttributeError as exc:
                        raise ValueError("missing count metadata in query counter") from exc
                    except Exception as exc:
                        raise ValueError("unreadable count metadata in query counter") from exc
                    if type(raw_c) is bool or type(raw_c) is not int:
                        raise TypeError(
                            "controlled-gate count metadata must be strict int in query counter"
                        )
                    num_c = int(raw_c)
                    qubits_q = list(inst.qubits)
                    if len(qubits_q) != num_c + 1:
                        raise ValueError("ancillary controlled-X variant rejected in query counter")
                    _require_strict_ctrl_state(op, num_c, "query counter controlled gate")
                    continue
                if _is_genuine_idle(op):
                    continue
                definition = getattr(op, "definition", None)
                if definition is not None:
                    _visit(definition, depth + 1, counting)
                else:
                    raise ValueError(
                        f"unsupported opaque gate {getattr(op, 'name', '?')!r} in query counter"
                    )
        finally:
            active.discard(id(block))

    _visit(circuit, 0, True)
    total_phase = math.fsum(phases)
    if not math.isfinite(total_phase):
        raise ValueError("nonfinite accumulated phase in query counter")
    if abs(math.remainder(total_phase, 2 * math.pi)) > 1e-12:
        raise ValueError(f"nonzero accumulated phase in query counter: {total_phase!r}")
    _validate_matrix_operations(matrix_operations, "query counter", circuit, total_phase)
    total = loads + unloads + other
    return {
        "loads": loads,
        "unloads": unloads,
        "other_labelled": other,
        "total_labelled": total,
    }


def _strict_global_phase(value: Any, context: str) -> float:
    """Return a finite float for a global-phase value or raise fail-closed.

    Rejects None/absent (callers must use _read_global_phase_strict),
    unreadable symbolic phases (unbound Parameter expressions and other
    non-numeric metadata) with TypeError and nonfinite floats (NaN/inf)
    with ValueError before any tolerance or remainder arithmetic. Finite
    values, including nonzero phases, are returned unchanged so the caller
    can preserve them for the evaluator's documented 1e-12 zero-modulo-2*pi
    check. Never coerces unknown metadata to zero.
    """
    if value is None:
        raise TypeError(f"missing global phase (None) in {context}")
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise TypeError(
            f"unsupported symbolic global phase {value!r} in {context}"
        ) from exc
    except Exception as exc:
        raise ValueError(
            f"unreadable global phase {value!r} in {context}"
        ) from exc
    if not math.isfinite(number):
        raise ValueError(f"nonfinite global phase {value!r} in {context}")
    return number


def _validate_nested_global_phases(
    block: Any, context: str, max_depth: int = 64, max_visits: int = 2000128
) -> None:
    """Fail closed on any unsupported phase reachable through definitions.

    Walks the block and every nested custom-gate definition (two or more
    levels included) and validates each stored global_phase with
    _strict_global_phase. Preserved X/CX/CCX/MCX and genuine idle classes
    are not descended into, mirroring decompose_to_basis expansion.
    Prevents a one-level decomposition workaround from hiding a deeper
    symbolic or nonfinite phase. Counts repeated shared definitions per
    occurrence (no seen-set phase skipping); cycles, depth overflow and
    traversal budgets raise fail-closed instead of silently continuing.
    """
    from qiskit.circuit import ControlledGate
    from qiskit.circuit.library import XGate

    _require_strict_int(max_depth, "max_depth")
    _require_strict_int(max_visits, "max_visits")
    visits = 0
    active: set[int] = set()
    matrix_operations: list[Any] = []
    # Iterative DFS that preserves per-occurrence strict checks. Finite
    # nonzero phases are preserved here for decompose/evaluate total checks;
    # only None/absent/symbolic/nonfinite are rejected at this stage.
    stack: list[tuple[Any, int, bool]] = [(block, 0, False)]
    phases: list[float] = []
    while stack:
        current_block, depth, exiting = stack.pop()
        if exiting:
            active.discard(id(current_block))
            continue
        visits += 1
        if visits > max_visits:
            raise ValueError(f"phase traversal budget exceeded in {context}")
        if depth > max_depth:
            raise ValueError(f"phase validation depth overflow in {context}")
        if id(current_block) in active:
            raise ValueError(f"phase validation cycle detected in {context}")
        active.add(id(current_block))
        stack.append((current_block, depth, True))
        raw = _read_global_phase_strict(current_block, f"{context} block global_phase")
        phases.append(_strict_global_phase(raw, f"{context} block global_phase"))
        if getattr(current_block, "num_clbits", 0) != 0:
            raise ValueError(f"classical bits forbidden in {context}")
        for inst in getattr(current_block, "data", []):
            visits += 1
            if visits > max_visits:
                raise ValueError(f"phase traversal budget exceeded in {context}")
            op = getattr(inst, "operation", None)
            if op is None:
                continue
            _validate_custom_controlled_metadata(op, context)
            if _has_independent_matrix(op):
                matrix_operations.append(op)
            if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
                raise ValueError(f"classical control forbidden in {context}")
            if _is_native_x(op):
                if len(list(getattr(inst, "qubits", []))) != 1:
                    raise ValueError("x gate must have one qubit in phase validation")
                continue
            if _is_native_controlled_x(op):
                num_cv = op.num_ctrl_qubits
                if type(num_cv) is bool or type(num_cv) is not int:
                    raise TypeError("controlled-gate count metadata must be strict int")
                if len(list(getattr(inst, "qubits", []))) != int(num_cv) + 1:
                    raise ValueError("ancillary controlled-X variant rejected in phase validation")
                _require_strict_ctrl_state(op, int(num_cv), f"{context} controlled gate")
                continue
            if _is_genuine_idle(op):
                continue
            definition = getattr(op, "definition", None)
            if definition is None:
                continue
            def_raw = _read_global_phase_strict(
                definition, f"{context} definition {getattr(op, 'name', '?')!r}"
            )
            _strict_global_phase(
                def_raw,
                f"{context} definition {getattr(op, 'name', '?')!r}",
            )
            stack.append((definition, depth + 1, False))
    if matrix_operations:
        _validate_matrix_operations(matrix_operations, context, block, math.fsum(phases))


def decompose_to_basis(
    circuit: Any, reps: int = 10, max_depth: int = 64, max_visits: int = 2000128
) -> Any:
    """Return circuit decomposed until only X/CX/CCX/MCX/genuine-idle remain.

    Recursively expands actual gate definitions while preserving X and
    multi-controlled X primitives (any strict ctrl_state, no ancilla
    expansion into u/h) and genuine IGate/Barrier/Delay classes. Custom
    gates with misleading idle/primitive names are expanded when they carry
    a definition and otherwise left for the evaluator to reject; opaque
    fakes never disappear. Classical bits/conditions are never dropped
    (rejected fail-closed). Phase metadata uses strict reads (None/absent/
    symbolic/nonfinite rejected, never coerced to zero). Bounded against
    cycles, depth overflow and shared-DAG explosion.
    """
    from qiskit import QuantumCircuit
    from qiskit.circuit import ControlledGate
    from qiskit.circuit.library import XGate

    _require_strict_int(reps, "reps")
    _require_strict_int(max_depth, "max_depth")
    _require_strict_int(max_visits, "max_visits")
    if reps < 1:
        raise ValueError(f"reps must be a positive integer; got {reps}")
    if max_depth < 1 or max_depth > 1024:
        raise ValueError(f"max_depth must satisfy 1<=d<=1024; got {max_depth}")
    if max_visits < 1:
        raise ValueError(f"max_visits must be positive; got {max_visits}")
    if getattr(circuit, "num_clbits", 0) != 0:
        raise ValueError("classical bits forbidden in decompose_to_basis")
    _validate_nested_global_phases(
        circuit, "decompose_to_basis input", max_depth, max_visits
    )
    current = circuit
    for _ in range(reps):
        needs_expand = False
        for inst in current.data:
            op = inst.operation
            if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
                raise ValueError("classical control forbidden in decompose_to_basis")
            if _is_native_x(op):
                if len(list(inst.qubits)) != 1:
                    raise ValueError("x gate must have one qubit in decompose_to_basis")
                continue
            if _is_native_controlled_x(op):
                num_c = op.num_ctrl_qubits
                if type(num_c) is bool or type(num_c) is not int:
                    raise TypeError("controlled-gate count metadata must be strict int")
                if len(list(inst.qubits)) != int(num_c) + 1:
                    raise ValueError("ancillary controlled-X variant rejected in decompose_to_basis")
                _require_strict_ctrl_state(op, int(num_c), "decompose_to_basis controlled gate")
                continue
            if _is_genuine_idle(op):
                continue
            # Opaque fake idle with misleading name and no definition must never disappear.
            if str(getattr(op, "name", "") or "").lower() in ("id", "barrier", "delay"):
                if getattr(op, "definition", None) is None:
                    raise ValueError(
                        f"opaque fake idle {getattr(op, 'name', '?')!r} rejected in decompose_to_basis"
                    )
            if getattr(op, "definition", None) is not None:
                needs_expand = True
                break
        if not needs_expand:
            break
        expanded = QuantumCircuit(*current.qregs, *current.cregs, name=current.name)
        top_raw = _read_global_phase_strict(current, "decompose_to_basis circuit global_phase")
        top_phase = _strict_global_phase(
            top_raw, "decompose_to_basis circuit global_phase"
        )
        expanded.global_phase = top_phase
        new_qubits = list(expanded.qubits)
        old_qubits = list(current.qubits)
        index_of = {q: i for i, q in enumerate(old_qubits)}
        for inst in current.data:
            op = inst.operation
            if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
                raise ValueError("classical control forbidden in decompose_to_basis")
            actual = [new_qubits[index_of[q]] for q in inst.qubits]
            is_primitive = False
            if _is_native_x(op):
                if len(list(inst.qubits)) != 1:
                    raise ValueError("x gate must have one qubit in decompose_to_basis")
                is_primitive = True
            elif _is_native_controlled_x(op):
                num_c2 = op.num_ctrl_qubits
                if type(num_c2) is bool or type(num_c2) is not int:
                    raise TypeError("controlled-gate count metadata must be strict int")
                if len(list(inst.qubits)) != int(num_c2) + 1:
                    raise ValueError("ancillary controlled-X variant rejected in decompose_to_basis")
                _require_strict_ctrl_state(op, int(num_c2), "decompose_to_basis controlled gate")
                is_primitive = True
            elif _is_genuine_idle(op):
                is_primitive = True
            if is_primitive:
                if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
                    raise ValueError("classical control forbidden in decompose_to_basis")
                expanded.append(op, actual)
                continue
            if str(getattr(op, "name", "") or "").lower() in ("id", "barrier", "delay"):
                if getattr(op, "definition", None) is None:
                    raise ValueError(
                        f"opaque fake idle {getattr(op, 'name', '?')!r} rejected in decompose_to_basis"
                    )
            definition = getattr(op, "definition", None)
            if definition is None:
                expanded.append(op, actual)
                continue
            def_raw = _read_global_phase_strict(
                definition,
                f"decompose_to_basis definition {getattr(op, 'name', '?')!r}",
            )
            def_phase = _strict_global_phase(
                def_raw,
                f"decompose_to_basis definition {getattr(op, 'name', '?')!r}",
            )
            expanded.global_phase = float(expanded.global_phase) + def_phase
            if not math.isfinite(float(expanded.global_phase)):
                raise ValueError(
                    "nonfinite accumulated global phase in decompose_to_basis"
                )
            def_qubits = list(definition.qubits)
            if len(def_qubits) != len(actual):
                expanded.append(op, actual)
                continue
            mapping = {dq: aq for dq, aq in zip(def_qubits, actual)}
            for inner in definition.data:
                inner_op = inner.operation
                if len(getattr(inner, "clbits", ())) != 0 or getattr(inner_op, "condition", None) is not None:
                    raise ValueError("classical control forbidden in decompose_to_basis")
                inner_qubits = [mapping[q] for q in inner.qubits]
                expanded.append(inner_op, inner_qubits)
        current = expanded
    # Bound post-expansion depth: never silently continue past a depth limit.
    # If expansion still needed after reps, fail closed rather than returning
    # a partially decomposed circuit that the evaluator might misread.
    for inst in current.data:
        op = inst.operation
        if _is_native_x(op):
            continue
        if _is_native_controlled_x(op):
            continue
        if _is_genuine_idle(op):
            continue
        if getattr(op, "definition", None) is not None:
            raise ValueError(
                "decompose_to_basis depth/budget overflow: definition remains after reps"
            )
    return current


def evaluate_basis_bitstring(circuit: Any, bits: list[int] | tuple[int, ...]) -> list[int]:
    """Evaluate a deterministic reversible circuit on one basis bitstring.

    Executes real X and multi-controlled X gates sequentially on the bit
    list with exact ctrl_state handling; rejects open-control misuse by
    construction through ctrl_state, ancillary MCX variants with extra
    workspace, nonzero/nonfinite/symbolic global phases, classical bits,
    and every non-X-controlled gate (including H/S/U/initialize/oracle
    remnants that were not decomposed). Finite phases that are zero
    modulo 2*pi within 1e-12 are accepted; all other finite-nonzero,
    nonfinite, and symbolic phases raise ValueError or TypeError
    fail-closed. Never calls the implementation's arithmetic helpers for
    expectations. ``bits`` is ordered by circuit qubit index (register
    order, qubit 0 LSB per register). Returns the output bit list.
    """
    import math

    from qiskit.circuit import ControlledGate
    from qiskit.circuit.library import XGate

    if not isinstance(bits, (list, tuple)):
        raise TypeError("bits must be a list or tuple of 0/1")
    state = list(bits)
    if len(state) != circuit.num_qubits:
        raise ValueError(
            f"bitstring length {len(state)} must equal circuit qubits {circuit.num_qubits}"
        )
    for b in state:
        if type(b) is not int or b not in (0, 1):
            raise TypeError("bits must contain only strict 0/1 ints")
    if getattr(circuit, "num_clbits", 0) != 0:
        raise ValueError("classical bits are forbidden in basis evaluator")
    raw_phase = _read_global_phase_strict(circuit, "basis evaluator circuit global_phase")
    phase = _strict_global_phase(raw_phase, "basis evaluator circuit global_phase")
    if abs(math.remainder(phase, 2 * math.pi)) > 1e-12:
        raise ValueError("nonzero global phase in basis evaluator")
    qubit_index = {q: i for i, q in enumerate(circuit.qubits)}
    _validate_matrix_operations([inst.operation for inst in circuit.data
                                 if _has_independent_matrix(inst.operation)], "basis evaluator", circuit, phase)
    for inst in circuit.data:
        op = inst.operation
        _validate_custom_controlled_metadata(op, "basis evaluator")
        if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
            raise ValueError("classical instruction in basis evaluator")
        name = str(getattr(op, "name", "") or "").lower()
        if _is_genuine_idle(op):
            continue
        qubits = [qubit_index[q] for q in inst.qubits]
        if _is_native_x(op):
            if len(qubits) != 1:
                raise ValueError("x gate must have one qubit")
            state[qubits[0]] ^= 1
            continue
        if _is_native_controlled_x(op):
            num_c = op.num_ctrl_qubits
            if type(num_c) is bool or type(num_c) is not int:
                raise TypeError("controlled-gate count metadata must be strict int")
            if len(qubits) != num_c + 1:
                raise ValueError(
                    f"ancillary {name!r} variant with workspace rejected; "
                    "decompose without ancilla or count separately"
                )
            *controls, target = qubits
            ctrl_state = _require_strict_ctrl_state(op, len(controls), "basis evaluator")
            matched = True
            for k, q in enumerate(controls):
                want = (ctrl_state >> k) & 1
                if state[q] != want:
                    matched = False
                    break
            if matched:
                state[target] ^= 1
            continue
        if name in ("measure", "reset", "initialize", "unitary", "h", "delay"):
            raise ValueError(f"nonunitary operation rejected: {name!r}")
        raise ValueError(
            f"unsupported gate {name!r} in basis evaluator; "
            "decompose_to_basis first (H/S/U/oracle remnants rejected)"
        )
    return state


class CountedSupportQueries:
    """Shape-only support query counter for theorem/resource analysis.

    Constructed from shape, bit depth, scale, orientation and threshold
    identity only; holds no image table and allocates no statevector.
    Mirrors the sequential load/add/unload path: each of ``4**j`` raw
    samples costs one load AND one unload per orientation compute, with
    inverse work additionally charged.  Hardware costs stay UNKNOWN.
    """

    def __init__(
        self, height: int, width: int, bit_depth: int, j: int, orientation: str
    ) -> None:
        _require_positive_int(height, "height")
        _require_positive_int(width, "width")
        _require_positive_int(bit_depth, "bit_depth")
        _require_positive_int(j, "j")
        _require_orientation(orientation)
        self._height = height
        self._width = width
        self._bit_depth = bit_depth
        self._j = j
        self._orientation = orientation
        self._forward = 0
        self._inverse = 0

    @property
    def height(self) -> int:
        """Image height H."""
        return self._height

    @property
    def width(self) -> int:
        """Image width W."""
        return self._width

    @property
    def bit_depth(self) -> int:
        """Bit depth b."""
        return self._bit_depth

    @property
    def scale(self) -> int:
        """Scale j."""
        return self._j

    @property
    def orientation(self) -> str:
        """Orientation H or V."""
        return self._orientation

    @property
    def forward_applications(self) -> int:
        """Charged forward oracle applications."""
        return self._forward

    @property
    def inverse_applications(self) -> int:
        """Charged inverse oracle applications."""
        return self._inverse

    @property
    def total_applications(self) -> int:
        """Total charged applications."""
        return self._forward + self._inverse

    def apply(self, count: int = 1) -> int:
        """Charge count forward support-oracle applications."""
        _require_strict_int(count, "count")
        if count < 1:
            raise ValueError(f"count must be a positive integer; got {count}")
        self._forward += count
        return self._forward

    def apply_inverse(self, count: int = 1) -> int:
        """Charge count inverse support-oracle applications."""
        _require_strict_int(count, "count")
        if count < 1:
            raise ValueError(f"count must be a positive integer; got {count}")
        self._inverse += count
        return self._inverse

    def reset(self) -> None:
        """Reset forward and inverse counters."""
        self._forward = 0
        self._inverse = 0

    def report(self) -> dict[str, Any]:
        """Return the explicit support query-accounting report."""
        return {
            "height": self._height,
            "width": self._width,
            "bit_depth": self._bit_depth,
            "scale": self._j,
            "orientation": self._orientation,
            "forward_applications": self._forward,
            "inverse_applications": self._inverse,
            "total_applications": self._forward + self._inverse,
            "hardware_two_qubit_cost": _UNKNOWN,
            "hardware_depth_cost": _UNKNOWN,
            "note": (
                "Abstract support-query count only; no image table, no "
                "statevector, no hardware implication. Sequential "
                "load/add/unload path charges 2 * 4**j per orientation "
                "compute (load plus unload per raw sample)."
            ),
        }


def analytic_support_resources(
    height: int, width: int, bit_depth: int, j: int, orientation: str,
    lambda_numerator: int = 1, lambda_denominator: int = 8,
) -> dict[str, Any]:
    """Return shape-only analytic support resources without allocation.

    Usable at any dimension (for example 1024x1024) with no image table
    and no statevector.  Query counts follow the sequential
    load/add/unload path (``2 * 4**j`` per orientation compute) and are
    the same values the explicit circuit instrumentation reports for
    tiny shapes.  Hardware costs stay UNKNOWN, never zero.
    """
    _require_positive_int(height, "height")
    _require_positive_int(width, "width")
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j, "j")
    _require_orientation(orientation)
    _require_reduced_rational(lambda_numerator, lambda_denominator)
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    w_half = b1.half_sum_width(j, bit_depth)
    w_signed = b1.signed_response_width(j, bit_depth)
    w_mag = b1.magnitude_width(j, bit_depth)
    n_half = 1 << (2 * j - 1)
    n_samples = 1 << (2 * j)
    tau = b2.threshold_value(j, bit_depth, lambda_numerator, lambda_denominator)
    valid_needed = _needs_valid_flag(height, width)
    n_centre = n_row + n_col
    n_outputs = 2 * w_half + w_signed + w_mag + 1
    n_work = (1 if valid_needed else 0) + n_row + n_col + bit_depth + w_half
    return {
        "height": height,
        "width": width,
        "bit_depth": bit_depth,
        "scale": j,
        "orientation": orientation,
        "n_row": n_row,
        "n_col": n_col,
        "w_half": w_half,
        "w_signed": w_signed,
        "w_mag": w_mag,
        "n_half": n_half,
        "n_samples_per_orientation": n_samples,
        "forward_queries_per_compute": 2 * n_samples,
        "inverse_queries_per_uncompute": 2 * n_samples,
        "round_trip_queries": 4 * n_samples,
        "threshold": tau,
        "lambda": f"{lambda_numerator}/{lambda_denominator}",
        "valid_needed": valid_needed,
        "explicit_qubits_if_built": n_centre + n_outputs + n_work,
        "hardware_two_qubit_cost": _UNKNOWN,
        "hardware_depth_cost": _UNKNOWN,
        "note": (
            "Shape-only analytic counts; no image table, no statevector, "
            "no execution. Constructing/loading a classical table is "
            "classical cost, never a query. Explicit construction is "
            f"capped (j<={MAX_C2_EXPLICIT_J}, {MAX_C2_EXPLICIT_QUBITS} qubits, "
            f"{MAX_C2_TRUTH_INPUTS} truth inputs); larger shapes use this "
            "interface."
        ),
    }


def support_resource_summary(
    image: Any, bit_depth: int, j: int, orientation: str,
    lambda_numerator: int, lambda_denominator: int,
) -> dict[str, Any]:
    """Summarize C2 costs with classical and quantum categories distinct.

    Preflights shape/qubit/truth caps before copying any pixel, builds
    the actual explicit support circuit and its inverse, and derives
    logical/decomposed counts, widths, forward/inverse labelled query
    totals (loads plus unloads, H/V kept separate by construction) and
    threshold from them.  Hardware stays UNKNOWN.  Classical table
    construction/loading/storage is reported separately and never as a
    query.
    """
    _check_explicit_bit_depth(bit_depth)
    _require_positive_int(j, "j")
    if j > MAX_C2_EXPLICIT_J:
        raise ValueError(
            f"explicit C2 support composition capped at j<={MAX_C2_EXPLICIT_J}; "
            f"got j={j}. Use analytic_support_resources for larger scales."
        )
    _require_orientation(orientation)
    _require_reduced_rational(lambda_numerator, lambda_denominator)
    peek_h, peek_w = _preflight_explicit_image_shape(image, bit_depth, j)
    if peek_h != 0:
        _preflight_support_qubits(peek_h, peek_w, bit_depth, j)
    table = c1.build_classical_table(image, bit_depth)
    height = table["height"]
    width = table["width"]
    plan = _preflight_support_qubits(height, width, bit_depth, j)
    circuit = build_support_response_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator
    )
    inverse = build_support_inverse_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator
    )
    fwd = count_support_queries(circuit)
    inv = count_support_queries(inverse)
    n_samples = 1 << (2 * j)
    fwd_loads = fwd["loads"]
    fwd_unloads = fwd["unloads"]
    fwd_other = fwd["other_labelled"]
    inv_loads = inv["loads"]
    inv_unloads = inv["unloads"]
    inv_other = inv["other_labelled"]
    tau = b2.threshold_value(j, bit_depth, lambda_numerator, lambda_denominator)
    return {
        "classical_table": {
            "num_pixels": table["num_pixels"],
            "height": height,
            "width": width,
            "bit_depth": bit_depth,
            "table_entries": table["num_pixels"],
            "storage_bits": table["num_pixels"] * bit_depth,
            "loading_operations": table["num_pixels"],
        },
        "layout": support_registers(height, width, bit_depth, j, orientation),
        "widths": {
            "w_half": plan["w_half"],
            "w_signed": plan["w_signed"],
            "w_mag": plan["w_mag"],
            "n_row": plan["n_row"],
            "n_col": plan["n_col"],
            "n_total": plan["n_total"],
        },
        "threshold": tau,
        "lambda": f"{lambda_numerator}/{lambda_denominator}",
        "orientation": orientation,
        "scale": j,
        "logical_counts": logical_gate_counts(circuit),
        "logical_counts_inverse": logical_gate_counts(inverse),
        "transpiled": transpiled_resources(circuit),
        "transpiled_inverse": transpiled_resources(inverse),
        "forward_queries": {
            "loads": fwd_loads,
            "unloads": fwd_unloads,
            "other_labelled": fwd_other,
            "total": fwd_loads + fwd_unloads + fwd_other,
        },
        "inverse_queries": {
            "loads": inv_loads,
            "unloads": inv_unloads,
            "other_labelled": inv_other,
            "total": inv_loads + inv_unloads + inv_other,
        },
        "round_trip_queries": fwd_loads + fwd_unloads + fwd_other + inv_loads + inv_unloads + inv_other,
        "analytic_queries_per_compute": 2 * n_samples,
        "analytic_round_trip_queries": 4 * n_samples,
        "hardware_two_qubit_cost": _UNKNOWN,
        "hardware_depth_cost": _UNKNOWN,
        "note": (
            "Classical table construction/loading/storage, oracle "
            "applications (loads plus manual unloads, forward plus "
            "inverse, H/V separate by construction), logical gates, "
            "decomposed resources and inverse costs are distinct. "
            "Unknown hardware costs stay UNKNOWN."
        ),
    }


def structured_support_response_circuit(
    image: Any, bit_depth: int, j: int, orientation: str, lambda_numerator: int, lambda_denominator: int,
    budget: Any = None,
) -> Any:
    """Structured C2 support response accessible from C2 (additive).

    Delegates to the clearly named structured backend
    scripts.c2_structured_arithmetic without changing the accepted tiny
    reference path or its register/output contracts.  Preserves all tiny
    APIs, state preparation and counted-oracle behavior; structured path
    uses explicit software budgets and actual budgeted C1 gates for every
    support sample with true H/V/load/unload/forward/inverse multiplicity.
    """
    from scripts import c2_structured_arithmetic as _s

    return _s.build_structured_support_response_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator, budget
    )


def structured_support_inverse_circuit(
    image: Any, bit_depth: int, j: int, orientation: str, lambda_numerator: int, lambda_denominator: int,
    budget: Any = None,
) -> Any:
    """Structured C2 support inverse accessible from C2 (additive)."""
    from scripts import c2_structured_arithmetic as _s

    return _s.build_structured_support_inverse_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator, budget
    )


def structured_clean_threshold_wrapper_circuit(
    image: Any, bit_depth: int, j: int, orientation: str, lambda_numerator: int, lambda_denominator: int,
    budget: Any = None,
) -> Any:
    """Structured clean threshold wrapper accessible from C2 (additive)."""
    from scripts import c2_structured_arithmetic as _s

    return _s.build_structured_clean_threshold_wrapper_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator, budget
    )
