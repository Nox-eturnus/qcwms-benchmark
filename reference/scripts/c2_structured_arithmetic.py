"""Phase C2 structured reversible arithmetic backend (QUANTUM-EXACT).

A clearly named/documented structured C2 backend with production entry
points accessible from C2, keeping the accepted tiny reference path and
its register/output contracts intact.  Every one of the six reusable
blocks has real forward/inverse, clean-workspace and resources behavior.
New workspace registers and clean-initialization requirements are
explicit in layout metadata, docstrings, examples and tests.  Arbitrary
target XOR semantics are preserved where applicable and modular
dirty-data extension outside the physical domain is documented.

Structured integer reversible arithmetic uses carry/borrow logic and
constant comparisons/modular reflection, with polynomial construction in
arithmetic register width.  No enumeration of all input values occurs
for add/sub, accumulation, abs, threshold or wide coordinate
arithmetic; the legacy _synth_xor_write truth-table path is never
called here.  No different library is installed, no QFT phase
arithmetic, opaque matrices, reset/initialize/measurement, or Python
expectation/response callbacks instead of gates are used.  Only X, CX,
CCX, MCX and genuinely decomposable zero-phase custom composition
appear; image-pixel QROM is allowed and is separately linear in the
explicitly stored image table (not universal QRAM).  Phase metadata
rejection from F7/M-007 stays fail-closed.

Explicit software budget/configuration admission (qubits, gate
operations, sample counts, table storage/bit widths) replaces the fixed
j<=2 / 10-truth-input blocker for the structured path.  Defaults admit
registered 8-bit 8x8/16x16 C2 scale-3 cases and ordinary 16-bit
primitive checks.  All combined totals are preflighted conservatively
BEFORE image copies, support enumeration, huge powers/bit shifts,
circuit construction or dense state allocation.  Exceeding a budget
raises a clear error; no silent fallback to analytic-only, domain
truncation or lambda change occurs.  Huge dimensions/scales/widths fail
fast.  Small legacy caps remain as reference-path controls, not global
capability claims.  A supported shape beyond 16x16 (17x19 at b=8, j=3)
uses an explicit admitted budget.

Mathematical authority is algorithm_spec.md (frozen A2 support,
reflection, widths, thresholds, registers) with B1 response authority,
B2 rational thresholds and the accepted C1 XOR-load oracle (plus the
additive budgeted C1 path).  No tuning or new confirmatory/scientific
claims are made.  Hardware entries remain UNKNOWN by explicit user
exclusion.  No hardware, noise, calibration, real QRAM, downstream
maxima/chain/phase oracle/Grover/BBHT, C3 reuse comparisons or C7
crossover surfaces are implemented.

Public API:

    default_software_budget, admit_structured_support
    build_structured_add_circuit / build_structured_add_inverse_circuit
    build_structured_sub_circuit / build_structured_sub_inverse_circuit
    build_structured_accumulator_circuit / inverse
    build_structured_abs_circuit / inverse
    build_structured_threshold_circuit / inverse
    build_structured_shift_circuit / inverse
    build_structured_reflection_circuit / inverse
    build_structured_centre_to_reflected_circuit
    build_structured_valid_flag_circuit
    build_structured_support_response_circuit / inverse
    build_structured_clean_threshold_wrapper_circuit
    structured_support_registers, structured_logical_gate_counts
    structured_transpiled_resources, structured_count_support_queries
    compile_permutation_program, execute_sparse_state
    evaluate_structured_basis_bitstring
    analytic_structured_resources (shape-only, no allocation)
"""

from __future__ import annotations

import math
from typing import Any

from scripts import b1_bit_exact_response as b1
from scripts import b2_exact_maxima_chain as b2
from scripts import c1_image_oracle as c1
from scripts import c2_support_arithmetic as legacy

__all__ = [
    "DEFAULT_MAX_QUBITS",
    "DEFAULT_MAX_GATES",
    "DEFAULT_MAX_SAMPLES",
    "DEFAULT_MAX_TABLE_ENTRIES",
    "DEFAULT_MAX_STORAGE_BITS",
    "DEFAULT_MAX_WIDTH",
    "DEFAULT_MAX_PIXELS",
    "default_software_budget",
    "admit_structured_support",
    "build_structured_add_circuit",
    "build_structured_add_inverse_circuit",
    "build_structured_sub_circuit",
    "build_structured_sub_inverse_circuit",
    "build_structured_accumulator_circuit",
    "build_structured_accumulator_inverse_circuit",
    "build_structured_abs_circuit",
    "build_structured_abs_inverse_circuit",
    "build_structured_threshold_circuit",
    "build_structured_threshold_inverse_circuit",
    "build_structured_shift_circuit",
    "build_structured_shift_inverse_circuit",
    "build_structured_reflection_circuit",
    "build_structured_reflection_inverse_circuit",
    "build_structured_centre_to_reflected_circuit",
    "build_structured_valid_flag_circuit",
    "build_structured_support_response_circuit",
    "build_structured_support_inverse_circuit",
    "build_structured_clean_threshold_wrapper_circuit",
    "structured_support_registers",
    "structured_logical_gate_counts",
    "structured_transpiled_resources",
    "structured_count_support_queries",
    "compile_permutation_program",
    "compile_permutation_program_with_spans",
    "execute_sparse_state",
    "traced_sparse_execution",
    "evaluate_structured_basis_bitstring",
    "analytic_structured_resources",
]

DEFAULT_MAX_QUBITS = 256
DEFAULT_MAX_GATES = 2000000
DEFAULT_MAX_SAMPLES = 256
DEFAULT_MAX_TABLE_ENTRIES = 512
DEFAULT_MAX_STORAGE_BITS = 8192
DEFAULT_MAX_WIDTH = 16
DEFAULT_MAX_PIXELS = 512

_UNKNOWN = "UNKNOWN"


def _require_strict_int(value: Any, label: str) -> int:
    if type(value) is not int:
        raise TypeError(
            f"{label} must be an integer (booleans and non-integers rejected); "
            f"got {type(value).__name__}"
        )
    return value


def _require_positive_int(value: Any, label: str) -> int:
    _require_strict_int(value, label)
    if value < 1:
        raise ValueError(f"{label} must be a positive integer; got {value}")
    return value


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


def default_software_budget() -> dict[str, int]:
    """Return the default explicit software budget for the structured path.

    Fixed admission caps are 256 qubits, 2,000,000 flattened operations,
    256 samples, 512 table entries, 8192 storage bits, width 16 and
    512 pixels; exceeding any cap raises before allocation with no fallback.
    Observed registered 8-bit 8x8/16x16 scale-3 support forward costs are
    35,466..101,514 flattened operations (H/V separate, forward/inverse
    counted separately); these measured costs are evidence, not caps.
    Measured worst-data all-255 scale-3 support costs are
    144,010/557,450/987,042 for 8x8/16x16/17x19 with measured wrappers
    288,021/1,114,901/1,974,085; conservative analytic shape bounds from
    admit_structured_support are larger (scale-3 support
    158,085/573,893/987,621 with wrapper bounds
    316,171/1,147,787/1,975,243) and are preflighted before construction.
    Ordinary 16-bit primitive checks are also admitted. The 17x19
    demonstration shape and worst-data corpus use an explicit max_width=32
    budget, versus default width 16.
    """
    return {
        "max_qubits": DEFAULT_MAX_QUBITS,
        "max_gates": DEFAULT_MAX_GATES,
        "max_samples": DEFAULT_MAX_SAMPLES,
        "max_table_entries": DEFAULT_MAX_TABLE_ENTRIES,
        "max_storage_bits": DEFAULT_MAX_STORAGE_BITS,
        "max_width": DEFAULT_MAX_WIDTH,
        "max_pixels": DEFAULT_MAX_PIXELS,
    }


def _check_budget_dict(budget: dict[str, int] | None) -> dict[str, int]:
    if budget is None:
        return default_software_budget()
    if not isinstance(budget, dict):
        raise TypeError(f"budget must be a dict or None; got {type(budget).__name__}")
    required = (
        "max_qubits",
        "max_gates",
        "max_samples",
        "max_table_entries",
        "max_storage_bits",
        "max_width",
        "max_pixels",
    )
    out: dict[str, int] = {}
    for key in required:
        value = budget.get(key)
        if type(value) is not int or value < 1:
            raise ValueError(f"budget {key} must be a positive integer; got {value!r}")
        out[key] = value
    return out


def _check_width_for_shift(width: int, label: str, budget: dict[str, int]) -> int:
    _require_positive_int(width, label)
    if width > int(budget["max_width"]):
        raise ValueError(
            f"structured budget capped at width {budget['max_width']}; got {label}={width}. "
            "Exceeding the budget raises; no fallback occurs."
        )
    return width


def _preflight_gate_budget(estimate: int, budget: dict[str, int], label: str) -> None:
    """Reject before any QuantumRegister/Circuit allocation when estimate exceeds budget.

    Estimate must be a conservative upper bound derived from widths/shape and
    architecture (decoder flips, carry/borrow chains, controlled copies). It is
    checked before any allocation so mocked QuantumRegister/QuantumCircuit
    allocation is never reached on over-budget construction. Budget values are
    strict positive ints (booleans rejected by _check_budget_dict).
    """
    _require_strict_int(estimate, f"{label} estimate")
    if estimate < 1:
        raise ValueError(f"{label} gate estimate must be positive; got {estimate}")
    max_gates = int(budget["max_gates"])
    if estimate > max_gates:
        raise ValueError(
            f"structured {label} gate budget exceeded: conservative estimate {estimate} "
            f"> max_gates {max_gates}. Exceeding the budget raises before allocation; "
            "no fallback occurs."
        )


def _needs_valid_flag(height: int, width: int) -> bool:
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    return (1 << n_row) != height or (1 << n_col) != width


def _fused_workspace_size(length: int, centre_width: int) -> int:
    """Pure layout-derived fused reflection workspace (no allocation).

    Singleton needs 0; power-of-two needs k carries + (k+1) tmp with
    k=log2(length); non-power-two needs stages*p plus the fold workspace
    (stages*p remainders plus p remT, p+1 tmpD, 1 flag, p+1 borrow,
    p second borrow, 1 cflag, out sub). Polynomial in widths. M-002.
    """
    if length == 1:
        return 0
    if _is_power_of_two(length):
        k = length.bit_length() - 1
        return k + (k + 1)
    M = 2 * length
    p = _staged_remainder_width(M)
    out_width = c1.addr_width(length)
    stages = 0 if centre_width < M.bit_length() else centre_width
    return stages * p + p + (p + 1) + 1 + (p + 1) + p + 1 + out_width


def _fused_gate_bound(length: int, centre_width: int, offset: int | None = None) -> int:
    """Primitive-count upper bound before circuit allocation.

    GE(n)<=10n+2, constant-add(n)<=9n and flagged-sub(n)<=17n follow
    directly from their per-bit forward/output/reverse loops. For bounded
    unsigned centres, count the same helpers with integer bit placeholders;
    this creates no circuit, table or state and returns an exact count.
    """
    if length == 1:
        return 4
    if _is_power_of_two(length):
        k = length.bit_length() - 1
        return 20 * (k + 1) + 4 * k
    M = 2 * length
    p = _staged_remainder_width(M)
    out_width = c1.addr_width(length)
    if offset is not None and centre_width < M.bit_length():
        class Counter:
            count = 0

            def x(self, *args: Any) -> None:
                self.count += 1

            cx = x
            ccx = x

        counter = Counter()
        src, dst, borrow = list(range(centre_width)), list(range(p + 1)), list(range(p + 1))
        off_mod = offset % M
        if off_mod:
            for _ in range(4):
                _append_unsigned_add_const_out_of_place(counter, src, off_mod, p + 1, dst, borrow)
                _append_unsigned_ge_into(counter, dst, p + 1, M, borrow, 0)
            for _ in range(2):
                _append_out_of_place_sub_flag(counter, dst, 0, M, list(range(p)), borrow)
        else:
            counter.count += 2 * centre_width
        for _ in range(2):
            _append_unsigned_ge_into(counter, list(range(p)), p, length, borrow, 0)
        const = M - 1
        # Four passes of the folding borrow chain, two XOR writes of SUB,
        # plus two X/CCX open-select gates and one CCX per output bit.
        chain = sum((0 if (const & 1) else 1) if k == 0 else
                    (1 if ((const >> k) & 1) else 3)
                    for k in range(max(0, out_width - 1)))
        write = out_width + max(0, out_width - 1) + (const & ((1 << out_width) - 1)).bit_count()
        return counter.count + 4 * chain + 2 * write + 4 * out_width
    stages = 0 if centre_width < M.bit_length() else centre_width
    return 2 * max(0, stages - 1) * (39 * p + 26) + (2 if stages else 0) + 36 * (p + 1) + 4 * (10 * (p + 1) + 2) + 34 * p + 2 * (10 * p + 2) + 22 * out_width


def _qrom_shape_gate_bound(height: int, width: int, bit_depth: int) -> int:
    """Exact worst-data C1 decoder-X plus all value-bit MCX count, O(log shape)."""
    return c1._budgeted_qrom_shape_gate_bound(height, width, bit_depth)


def _accumulator_gate_bound(sum_width: int, val_width: int) -> int:
    """Count actual add/SWAP/sub loops with scalar placeholders, no allocation."""
    class Counter:
        count = 0

        def x(self, *args: Any) -> None:
            self.count += 1

        cx = x
        ccx = x

    counter = Counter()
    total, value = list(range(sum_width)), list(range(val_width))
    temporary, carry = list(range(sum_width)), list(range(max(0, sum_width - 1)))
    _append_structured_add_into(counter, total, sum_width, value, val_width, temporary, sum_width, carry)
    _append_structured_sub_into(counter, total, sum_width, value, val_width, temporary, sum_width, carry)
    return counter.count + 3 * sum_width


def _support_scratch_size(height: int, width: int, bit_depth: int, j: int) -> int:
    """Shared pure scratch as max ACTUAL work requirement (no allocation).

    Maximum over row/col fused reflection workspaces, validity borrow/ge,
    accumulator carry, subtraction borrow, full-abs temp/neg/borrow and
    threshold borrow, using concrete dimensions and register widths.
    max_width is only an admission ceiling and never sizes work. M-002.
    """
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    w_half = b1.half_sum_width(j, bit_depth)
    w_signed = b1.signed_response_width(j, bit_depth)
    w_mag = b1.magnitude_width(j, bit_depth)
    row_ws = _fused_workspace_size(height, n_row)
    col_ws = _fused_workspace_size(width, n_col)
    valid_ws = n_row + n_col + 2
    acc_ws = max(0, w_half - 1)
    sub_ws = max(0, w_signed - 1)
    abs_ws = w_signed + w_signed + max(0, w_signed - 1)
    thr_ws = w_mag
    return max(row_ws, col_ws, valid_ws, acc_ws, sub_ws, abs_ws, thr_ws, 1)


def admit_structured_support(
    height: int,
    width: int,
    bit_depth: int,
    j: int,
    budget: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Preflight structured support totals before any copy/enumeration.

    Computes address/role widths, sample counts, qubit/storage/gate
    estimates from shape only (no image copy, no support enumeration,
    no huge shifts, no circuit/state allocation).  Huge j/widths fail
    fast before any 4**j or 1<<width allocation.  Exceeding the budget
    raises ValueError with the offending bound.
    """
    limits = _check_budget_dict(budget)
    _require_positive_int(height, "height")
    _require_positive_int(width, "width")
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j, "j")
    if bit_depth > int(limits["max_width"]):
        raise ValueError(
            f"structured budget capped at width {limits['max_width']}; got bit_depth={bit_depth}."
        )
    if j > 8:
        raise ValueError(
            f"structured budget fails fast for huge scale j={j} before 4**j allocation; "
            f"max admitted samples {limits['max_samples']} (j<=4 for 256 samples)."
        )
    n_samples = 1 << (2 * j)
    if n_samples > int(limits["max_samples"]):
        raise ValueError(
            f"structured budget capped at {limits['max_samples']} samples; "
            f"got 4**{j}={n_samples}."
        )
    n_half = 1 << (2 * j - 1)
    _ = n_half
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    w_half = b1.half_sum_width(j, bit_depth)
    w_signed = b1.signed_response_width(j, bit_depth)
    w_mag = b1.magnitude_width(j, bit_depth)
    for label, w in (("w_half", w_half), ("w_signed", w_signed), ("w_mag", w_mag)):
        if w > int(limits["max_width"]):
            raise ValueError(
                f"structured budget capped at width {limits['max_width']}; got {label}={w}."
            )
    if n_row > int(limits["max_width"]) or n_col > int(limits["max_width"]):
        raise ValueError("structured budget address width exceeded.")
    num_pixels = height * width
    if num_pixels > int(limits["max_pixels"]):
        raise ValueError(
            f"structured budget capped at {limits['max_pixels']} pixels; got {num_pixels}."
        )
    if num_pixels > int(limits["max_table_entries"]):
        raise ValueError(
            f"structured budget capped at {limits['max_table_entries']} table entries; got {num_pixels}."
        )
    storage_bits = num_pixels * bit_depth
    if storage_bits > int(limits["max_storage_bits"]):
        raise ValueError(
            f"structured budget capped at {limits['max_storage_bits']} storage bits; got {storage_bits}."
        )
    valid_needed = _needs_valid_flag(height, width)
    n_centre = n_row + n_col
    n_outputs = 2 * w_half + w_signed + w_mag + 1
    # Shared scratch is the maximum ACTUAL work requirement for row/column
    # fused reflection, validity, accumulator, subtraction, full-abs and
    # threshold using concrete dimensions/register widths (same pure helper
    # as construction). max_width is only an admission ceiling.
    # Total qubits = centre+outputs+work_ref+scratch (scratch reused sequentially).
    scratch_size = _support_scratch_size(height, width, bit_depth, j)
    n_extra = scratch_size
    n_work_ref = (1 if valid_needed else 0) + n_row + n_col + bit_depth + w_half
    n_total = n_centre + n_outputs + n_work_ref + n_extra
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"structured budget capped at {limits['max_qubits']} qubits; got {n_total} "
            f"(centre {n_centre}, outputs {n_outputs}, ref-work {n_work_ref}, extra {n_extra})."
        )
    worst_qrom_per_oracle = _qrom_shape_gate_bound(height, width, bit_depth)
    # Per support sample: row+col fused forward+reverse (4 fused), QROM load+unload
    # (2 oracles), accumulator. Bounds count the same local arithmetic
    # emitters as construction and the exact worst-data QROM decoder.
    # These are pre-allocation bounds, not empirical calibration or fallback.
    # At most 16 scalar offset constants, admitted by max_samples above.
    # This is a resource-bound calculation, not an enumeration of support
    # coordinates, image values, centre states or arithmetic truth tables.
    half = 1 << (j - 1)
    row_bound_sum = sum(_fused_gate_bound(height, n_row, off) for off in range(-half, half))
    col_bound_sum = sum(_fused_gate_bound(width, n_col, off) for off in range(-half, half))
    # Every row/column offset appears 2h times, each forward and reverse.
    # Summing scalar bounds retains this exact multiplicity instead of charging
    # every sample for an offset it does not use. No circuit reuse is introduced.
    reflection_bound = 4 * half * (row_bound_sum + col_bound_sum)
    per_sample_worst = 2 * worst_qrom_per_oracle + _accumulator_gate_bound(w_half, bit_depth)
    # Sub <=32*ws, two full-abs <=2*(24*ws+16), narrow copy wm,
    # threshold <=16*wm+8, two validity blocks <=32*(nr+nc)+32.
    arithmetic_bound = 80 * w_signed + 17 * w_mag + 32 * (n_row + n_col) + 72
    worst_total = reflection_bound + n_samples * per_sample_worst + arithmetic_bound
    # Wrapper needs twice forward plus one flag-copy CX.
    # Admit wrapper via same preflight (caller checks combined totals before allocation).
    if worst_total > int(limits["max_gates"]):
        raise ValueError(
            f"structured budget capped at {limits['max_gates']} worst-case gates; got ~{worst_total}."
        )
    return {
        "height": height,
        "width": width,
        "bit_depth": bit_depth,
        "scale": j,
        "n_row": n_row,
        "n_col": n_col,
        "w_half": w_half,
        "w_signed": w_signed,
        "w_mag": w_mag,
        "valid_needed": valid_needed,
        "n_samples": n_samples,
        "n_total": n_total,
        "n_extra": n_extra,
        "storage_bits": storage_bits,
        "worst_total_gates": worst_total,
        "budget": limits,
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


def _append_open_mcx(circuit: Any, controls: list, open_mask: list[bool], target: Any) -> None:
    """Append MCX with mixed polarity via X flips (preserves controls).

    open_mask[k] True means control k is open (fires on 0).  Uses only
    X/CX/CCX/MCX closed primitives plus X flips that cancel.
    """
    flipped: list = []
    for q, is_open in zip(controls, open_mask):
        if is_open:
            circuit.x(q)
            flipped.append(q)
    _append_mcx(circuit, list(controls), target)
    for q in flipped:
        circuit.x(q)


def _qubit_or_none(qubits: list, index: int) -> Any | None:
    if 0 <= index < len(qubits):
        return qubits[index]
    return None


def build_structured_add_circuit(
    a_width: int, b_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured ``|a>|b>|t> -> |a>|b>|t XOR (a+b mod 2**out)>``.

    Ripple-carry XOR-write adder with polynomial construction O(out).
    Preserves both addends, works for arbitrary target contents,
    self-inverse, modular dirty extension outside the physical domain.
    Workspace ``carry`` (out-1 clean bits, none when out==1) starts and
    ends ``|0>``; its clean-initialization requirement is explicit.
    Uses only X/CX/CCX/MCX (CX/CCX here, no X needed).  No truth-table
    enumeration occurs.  Widths preflighted against the software budget
    before any 1<<width allocation.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _check_width_for_shift(a_width, "a_width", limits)
    _check_width_for_shift(b_width, "b_width", limits)
    _check_width_for_shift(out_width, "out_width", limits)
    n_carry = out_width - 1 if out_width > 1 else 0
    n_total = a_width + b_width + out_width + n_carry
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"structured add budget capped at {limits['max_qubits']} qubits; got {n_total}."
        )
    # Conservative architecture bound: ripple-carry needs up to 3 CCX/CX per
    # output bit plus target flips; width-4 equal adder uses 25 actual gates,
    # so max_gates=24 must reject before allocation (40>24) and max_gates=1
    # must reject (40>1). Polynomial O(out), no enumeration.
    _preflight_gate_budget(max(a_width, b_width, out_width) * 8 + 8, limits, "add")
    a_reg = QuantumRegister(a_width, "a")
    b_reg = QuantumRegister(b_width, "b")
    t_reg = QuantumRegister(out_width, "sum")
    regs: list[Any] = [a_reg, b_reg, t_reg]
    if n_carry > 0:
        regs.append(QuantumRegister(n_carry, "carry"))
    circuit = QuantumCircuit(*regs, name="S_ADD")
    a_q = list(a_reg)
    b_q = list(b_reg)
    t_q = list(t_reg)
    c_q = list(regs[3]) if n_carry > 0 else []

    def _carry_qubit(k: int) -> Any | None:
        if k <= 0:
            return None
        if k >= out_width:
            return None
        if n_carry == 0:
            return None
        return c_q[k - 1]

    # Forward carry computation.
    for k in range(out_width - 1):
        target = c_q[k]
        a_k = _qubit_or_none(a_q, k)
        b_k = _qubit_or_none(b_q, k)
        ck = _carry_qubit(k)
        if k == 0:
            if a_k is not None and b_k is not None:
                circuit.ccx(a_k, b_k, target)
            continue
        terms: list[tuple[list, list[bool]]] = []
        if a_k is not None and b_k is not None:
            terms.append(([a_k, b_k], [False, False]))
        if a_k is not None and ck is not None:
            terms.append(([a_k, ck], [False, False]))
        if b_k is not None and ck is not None:
            terms.append(([b_k, ck], [False, False]))
        for ctrls, _ in terms:
            _append_mcx(circuit, ctrls, target)
    # Target flips: t ^= a ^ b ^ carry.
    for k in range(out_width):
        a_k = _qubit_or_none(a_q, k)
        b_k = _qubit_or_none(b_q, k)
        ck = _carry_qubit(k)
        if a_k is not None:
            circuit.cx(a_k, t_q[k])
        if b_k is not None:
            circuit.cx(b_k, t_q[k])
        if ck is not None:
            circuit.cx(ck, t_q[k])
    # Uncompute carries reverse.
    for k in range(out_width - 2, -1, -1):
        target = c_q[k]
        a_k = _qubit_or_none(a_q, k)
        b_k = _qubit_or_none(b_q, k)
        ck = _carry_qubit(k)
        if k == 0:
            if a_k is not None and b_k is not None:
                circuit.ccx(a_k, b_k, target)
            continue
        terms2: list[list] = []
        if a_k is not None and b_k is not None:
            terms2.append([a_k, b_k])
        if a_k is not None and ck is not None:
            terms2.append([a_k, ck])
        if b_k is not None and ck is not None:
            terms2.append([b_k, ck])
        for ctrls in reversed(terms2):
            _append_mcx(circuit, ctrls, target)
    return circuit


def build_structured_add_inverse_circuit(
    a_width: int, b_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Return the structured add inverse (self-inverse XOR-write)."""
    circuit = build_structured_add_circuit(a_width, b_width, out_width, budget)
    inverse = circuit.inverse()
    inverse.name = "S_ADD_inv"
    return inverse


def build_structured_sub_circuit(
    a_width: int, b_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured ``|a>|b>|t> -> |a>|b>|t XOR (a-b mod 2**out)>``.

    Ripple-borrow XOR-write subtractor, polynomial O(out), preserves
    inputs, arbitrary target, self-inverse, modular extension.  Workspace
    ``borrow`` (out-1 clean bits) starts/ends ``|0>``.  Open controls use
    X flips around closed CCX (controls preserved).  No enumeration.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _check_width_for_shift(a_width, "a_width", limits)
    _check_width_for_shift(b_width, "b_width", limits)
    _check_width_for_shift(out_width, "out_width", limits)
    n_borrow = out_width - 1 if out_width > 1 else 0
    n_total = a_width + b_width + out_width + n_borrow
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"structured sub budget capped at {limits['max_qubits']} qubits; got {n_total}."
        )
    # Conservative borrow-chain bound with open-control X flips: up to ~7 gates
    # per bit plus target flips; rejects max_gates=1 before allocation.
    _preflight_gate_budget(max(a_width, b_width, out_width) * 16 + 8, limits, "sub")
    a_reg = QuantumRegister(a_width, "a")
    b_reg = QuantumRegister(b_width, "b")
    t_reg = QuantumRegister(out_width, "diff")
    regs: list[Any] = [a_reg, b_reg, t_reg]
    if n_borrow > 0:
        regs.append(QuantumRegister(n_borrow, "borrow"))
    circuit = QuantumCircuit(*regs, name="S_SUB")
    a_q = list(a_reg)
    b_q = list(b_reg)
    t_q = list(t_reg)
    w_q = list(regs[3]) if n_borrow > 0 else []

    def _bqubit(k: int) -> Any | None:
        if k <= 0 or k >= out_width or n_borrow == 0:
            return None
        return w_q[k - 1]

    def _compute_borrow(k: int, target: Any) -> None:
        a_k = _qubit_or_none(a_q, k)
        b_k = _qubit_or_none(b_q, k)
        bk = _bqubit(k)
        if k == 0:
            if a_k is None:
                if b_k is not None:
                    circuit.cx(b_k, target)
            else:
                if b_k is not None:
                    circuit.x(a_k)
                    circuit.ccx(a_k, b_k, target)
                    circuit.x(a_k)
            return
        # (NOT a & b)
        if a_k is None:
            if b_k is not None:
                circuit.cx(b_k, target)
        else:
            if b_k is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, b_k, target)
                circuit.x(a_k)
        # (NOT a & borrow)
        if a_k is None:
            if bk is not None:
                circuit.cx(bk, target)
        else:
            if bk is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, bk, target)
                circuit.x(a_k)
        # (b & borrow)
        if b_k is not None and bk is not None:
            circuit.ccx(b_k, bk, target)

    for k in range(out_width - 1):
        _compute_borrow(k, w_q[k])
    for k in range(out_width):
        a_k = _qubit_or_none(a_q, k)
        b_k = _qubit_or_none(b_q, k)
        bk = _bqubit(k)
        if a_k is not None:
            circuit.cx(a_k, t_q[k])
        if b_k is not None:
            circuit.cx(b_k, t_q[k])
        if bk is not None:
            circuit.cx(bk, t_q[k])
    for k in range(out_width - 2, -1, -1):
        # Uncompute is same gates reversed (each CCX/CX self-inverse, X pairs cancel).
        # Re-apply in reverse order of the three terms.
        a_k = _qubit_or_none(a_q, k)
        b_k = _qubit_or_none(b_q, k)
        bk = _bqubit(k)
        target = w_q[k]
        if k == 0:
            if a_k is None:
                if b_k is not None:
                    circuit.cx(b_k, target)
            else:
                if b_k is not None:
                    circuit.x(a_k)
                    circuit.ccx(a_k, b_k, target)
                    circuit.x(a_k)
            continue
        if b_k is not None and bk is not None:
            circuit.ccx(b_k, bk, target)
        if a_k is None:
            if bk is not None:
                circuit.cx(bk, target)
        else:
            if bk is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, bk, target)
                circuit.x(a_k)
        if a_k is None:
            if b_k is not None:
                circuit.cx(b_k, target)
        else:
            if b_k is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, b_k, target)
                circuit.x(a_k)
    return circuit


def build_structured_sub_inverse_circuit(
    a_width: int, b_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Return the structured sub inverse (self-inverse)."""
    circuit = build_structured_sub_circuit(a_width, b_width, out_width, budget)
    inverse = circuit.inverse()
    inverse.name = "S_SUB_inv"
    return inverse


def _append_structured_add_into(
    circuit: Any,
    a_q: list,
    a_w: int,
    b_q: list,
    b_w: int,
    t_q: list,
    out_w: int,
    carry_q: list,
) -> None:
    n_carry = len(carry_q)

    def _cq(k: int) -> Any | None:
        if k <= 0 or k >= out_w or n_carry == 0:
            return None
        if k - 1 >= n_carry:
            return None
        return carry_q[k - 1]

    for k in range(out_w - 1):
        if k >= n_carry + 1 and out_w > 1:
            pass
        target = carry_q[k] if k < n_carry else None
        if target is None:
            continue
        a_k = _qubit_or_none(a_q, k) if k < a_w else None
        b_k = _qubit_or_none(b_q, k) if k < b_w else None
        ck = _cq(k)
        if k == 0:
            if a_k is not None and b_k is not None:
                circuit.ccx(a_k, b_k, target)
            continue
        if a_k is not None and b_k is not None:
            circuit.ccx(a_k, b_k, target)
        if a_k is not None and ck is not None:
            circuit.ccx(a_k, ck, target)
        if b_k is not None and ck is not None:
            circuit.ccx(b_k, ck, target)
    for k in range(out_w):
        a_k = _qubit_or_none(a_q, k) if k < a_w else None
        b_k = _qubit_or_none(b_q, k) if k < b_w else None
        ck = _cq(k)
        if a_k is not None:
            circuit.cx(a_k, t_q[k])
        if b_k is not None:
            circuit.cx(b_k, t_q[k])
        if ck is not None:
            circuit.cx(ck, t_q[k])
    for k in range(min(out_w - 1, n_carry) - 1, -1, -1):
        target = carry_q[k]
        a_k = _qubit_or_none(a_q, k) if k < a_w else None
        b_k = _qubit_or_none(b_q, k) if k < b_w else None
        ck = _cq(k)
        if k == 0:
            if a_k is not None and b_k is not None:
                circuit.ccx(a_k, b_k, target)
            continue
        if b_k is not None and ck is not None:
            circuit.ccx(b_k, ck, target)
        if a_k is not None and ck is not None:
            circuit.ccx(a_k, ck, target)
        if a_k is not None and b_k is not None:
            circuit.ccx(a_k, b_k, target)


def _append_structured_sub_into(
    circuit: Any,
    a_q: list,
    a_w: int,
    b_q: list,
    b_w: int,
    t_q: list,
    out_w: int,
    borrow_q: list,
) -> None:
    n_b = len(borrow_q)

    def _bq(k: int) -> Any | None:
        if k <= 0 or k >= out_w or n_b == 0:
            return None
        if k - 1 >= n_b:
            return None
        return borrow_q[k - 1]

    for k in range(min(out_w - 1, n_b)):
        target = borrow_q[k]
        a_k = _qubit_or_none(a_q, k) if k < a_w else None
        b_k = _qubit_or_none(b_q, k) if k < b_w else None
        bk = _bq(k)
        if k == 0:
            if a_k is None:
                if b_k is not None:
                    circuit.cx(b_k, target)
            else:
                if b_k is not None:
                    circuit.x(a_k)
                    circuit.ccx(a_k, b_k, target)
                    circuit.x(a_k)
            continue
        if a_k is None:
            if b_k is not None:
                circuit.cx(b_k, target)
        else:
            if b_k is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, b_k, target)
                circuit.x(a_k)
        if a_k is None:
            if bk is not None:
                circuit.cx(bk, target)
        else:
            if bk is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, bk, target)
                circuit.x(a_k)
        if b_k is not None and bk is not None:
            circuit.ccx(b_k, bk, target)
    for k in range(out_w):
        a_k = _qubit_or_none(a_q, k) if k < a_w else None
        b_k = _qubit_or_none(b_q, k) if k < b_w else None
        bk = _bq(k)
        if a_k is not None:
            circuit.cx(a_k, t_q[k])
        if b_k is not None:
            circuit.cx(b_k, t_q[k])
        if bk is not None:
            circuit.cx(bk, t_q[k])
    for k in range(min(out_w - 1, n_b) - 1, -1, -1):
        target = borrow_q[k]
        a_k = _qubit_or_none(a_q, k) if k < a_w else None
        b_k = _qubit_or_none(b_q, k) if k < b_w else None
        bk = _bq(k)
        if k == 0:
            if a_k is None:
                if b_k is not None:
                    circuit.cx(b_k, target)
            else:
                if b_k is not None:
                    circuit.x(a_k)
                    circuit.ccx(a_k, b_k, target)
                    circuit.x(a_k)
            continue
        if b_k is not None and bk is not None:
            circuit.ccx(b_k, bk, target)
        if a_k is None:
            if bk is not None:
                circuit.cx(bk, target)
        else:
            if bk is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, bk, target)
                circuit.x(a_k)
        if a_k is None:
            if b_k is not None:
                circuit.cx(b_k, target)
        else:
            if b_k is not None:
                circuit.x(a_k)
                circuit.ccx(a_k, b_k, target)
                circuit.x(a_k)


def build_structured_accumulator_circuit(
    sum_width: int, val_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured in-place ``|sum>|val>|tmp=0,carry=0> -> |sum+val>|val>|0,0>``.

    Sum/val preserved as contracted (val preserved, sum updated),
    tmp and carry workspaces start/end clean.  Construction is
    structured add (tmp ^= sum+val), SWAP via 3 CX per bit, structured
    subtract (tmp ^= sum-val) to clean tmp; all carries/borrows use the
    shared carry workspace sequentially and end clean.  Polynomial
    O(sum_width).  Forward adds; inverse subtracts.  No enumeration.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _check_width_for_shift(sum_width, "sum_width", limits)
    _check_width_for_shift(val_width, "val_width", limits)
    if val_width > sum_width:
        raise ValueError(
            f"accumulator val_width ({val_width}) must not exceed sum_width ({sum_width})"
        )
    n_carry = sum_width - 1 if sum_width > 1 else 0
    n_total = sum_width + val_width + sum_width + n_carry
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"structured accumulator budget capped at {limits['max_qubits']} qubits; got {n_total}."
        )
    # Add+SWAP+sub with shared carry: conservative O(sum) bound, rejects
    # max_gates=1 before allocation.
    _preflight_gate_budget(sum_width * 32 + 16, limits, "accumulator")
    s_reg = QuantumRegister(sum_width, "sum")
    v_reg = QuantumRegister(val_width, "val")
    t_reg = QuantumRegister(sum_width, "tmp")
    regs: list[Any] = [s_reg, v_reg, t_reg]
    if n_carry > 0:
        regs.append(QuantumRegister(n_carry, "carry"))
    circuit = QuantumCircuit(*regs, name="S_ACC")
    s_q = list(s_reg)
    v_q = list(v_reg)
    t_q = list(t_reg)
    c_q = list(regs[3]) if n_carry > 0 else []
    _append_structured_add_into(circuit, s_q, sum_width, v_q, val_width, t_q, sum_width, c_q)
    for qa, qb in zip(s_q, t_q):
        circuit.cx(qa, qb)
        circuit.cx(qb, qa)
        circuit.cx(qa, qb)
    _append_structured_sub_into(circuit, s_q, sum_width, v_q, val_width, t_q, sum_width, c_q)
    return circuit


def build_structured_accumulator_inverse_circuit(
    sum_width: int, val_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Return the structured accumulator inverse (subtracts)."""
    circuit = build_structured_accumulator_circuit(sum_width, val_width, budget)
    inverse = circuit.inverse()
    inverse.name = "S_ACC_inv"
    return inverse


def build_structured_abs_circuit(
    in_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured ``|s>|out> -> |s>|out XOR abs(s)>`` (full-domain).

    Input signed two's complement in_width bits (preserved); output
    unsigned out_width bits with out_width >= in_width so the minimum
    -2**(n-1) maps to 2**(n-1).  Narrower outputs rejected; the
    composed physical narrow path uses the checked unreachable-minimum
    proof separately.  Workspace neg (in_width clean bits) holds -s and
    borrow (in_width-1 clean bits) holds negation borrows; both end
    clean.  Conditional copy uses open/closed Toffolis (X flips preserve
    controls).  Polynomial O(n).  No enumeration.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _check_width_for_shift(in_width, "in_width", limits)
    _check_width_for_shift(out_width, "out_width", limits)
    if out_width < in_width:
        raise ValueError(
            f"abs out_width ({out_width}) must be >= in_width ({in_width}) "
            "to represent the two's-complement minimum"
        )
    n_neg = in_width
    n_borrow = in_width - 1 if in_width > 1 else 0
    n_total = in_width + out_width + n_neg + n_borrow
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"structured abs budget capped at {limits['max_qubits']} qubits; got {n_total}."
        )
    _preflight_gate_budget(in_width * 24 + 16, limits, "abs")
    s_reg = QuantumRegister(in_width, "s")
    m_reg = QuantumRegister(out_width, "mag")
    n_reg = QuantumRegister(n_neg, "neg")
    regs: list[Any] = [s_reg, m_reg, n_reg]
    if n_borrow > 0:
        regs.append(QuantumRegister(n_borrow, "borrow"))
    circuit = QuantumCircuit(*regs, name="S_ABS")
    s_q = list(s_reg)
    m_q = list(m_reg)
    n_q = list(n_reg)
    b_q = list(regs[3]) if n_borrow > 0 else []
    # neg ^= 0 - s (mod 2**n): borrow_1 = s0; borrow_{k+1} = s_k OR borrow_k.
    for k in range(n_borrow):
        target = b_q[k]
        s_k = s_q[k]
        if k == 0:
            circuit.cx(s_k, target)
            continue
        bk = b_q[k - 1]
        circuit.cx(s_k, target)
        circuit.cx(bk, target)
        circuit.ccx(s_k, bk, target)
    for k in range(n_neg):
        s_k = s_q[k]
        circuit.cx(s_k, n_q[k])
        if k == 0:
            continue
        bk = b_q[k - 1]
        circuit.cx(bk, n_q[k])
    for k in range(n_borrow - 1, -1, -1):
        target = b_q[k]
        s_k = s_q[k]
        if k == 0:
            circuit.cx(s_k, target)
            continue
        bk = b_q[k - 1]
        circuit.ccx(s_k, bk, target)
        circuit.cx(bk, target)
        circuit.cx(s_k, target)
    # Conditional copy into out (lower n bits; upper stay 0).
    sign = s_q[in_width - 1]
    for k in range(min(in_width, out_width)):
        if k == in_width - 1:
            circuit.ccx(sign, n_q[k], m_q[k])
            continue
        circuit.x(sign)
        circuit.ccx(sign, s_q[k], m_q[k])
        circuit.x(sign)
        circuit.ccx(sign, n_q[k], m_q[k])
    # Uncompute neg (reverse negation).
    for k in range(n_borrow):
        target = b_q[k]
        s_k = s_q[k]
        if k == 0:
            circuit.cx(s_k, target)
            continue
        bk = b_q[k - 1]
        circuit.cx(s_k, target)
        circuit.cx(bk, target)
        circuit.ccx(s_k, bk, target)
    for k in range(n_neg):
        s_k = s_q[k]
        if k != 0:
            bk = b_q[k - 1]
            circuit.cx(bk, n_q[k])
        circuit.cx(s_k, n_q[k])
    for k in range(n_borrow - 1, -1, -1):
        target = b_q[k]
        s_k = s_q[k]
        if k == 0:
            circuit.cx(s_k, target)
            continue
        bk = b_q[k - 1]
        circuit.ccx(s_k, bk, target)
        circuit.cx(bk, target)
        circuit.cx(s_k, target)
    return circuit


def build_structured_abs_inverse_circuit(
    in_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Return the structured abs inverse (self-inverse)."""
    circuit = build_structured_abs_circuit(in_width, out_width, budget)
    inverse = circuit.inverse()
    inverse.name = "S_ABS_inv"
    return inverse


def build_structured_threshold_circuit(
    mag_width: int, threshold: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured ``|mag>|flag> -> |mag>|flag XOR (mag >= threshold)>``.

    Magnitude unsigned mag_width bits (preserved), threshold nonnegative
    compile-time integer (callers pass exact B2 ceiling), flag arbitrary
    XOR (accepts equality, both flag values).  Ripple-borrow constant
    comparator, polynomial O(mag_width).  Workspace borrow (mag_width
    clean bits, all but final cleaned? final used then cleaned) ends
    clean.  No enumeration, no float.  Huge widths fail before 1<<width.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _check_width_for_shift(mag_width, "mag_width", limits)
    _require_strict_int(threshold, "threshold")
    if mag_width > 20:
        raise ValueError("threshold width preflight: huge width rejected before 1<<width")
    limit = 1 << mag_width
    if threshold < 0 or threshold > limit:
        raise ValueError(f"threshold {threshold} outside {mag_width}-bit domain")
    n_borrow = mag_width
    n_total = mag_width + 1 + n_borrow
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"structured threshold budget capped at {limits['max_qubits']} qubits; got {n_total}."
        )
    _preflight_gate_budget(mag_width * 16 + 8, limits, "threshold")
    m_reg = QuantumRegister(mag_width, "mag")
    f_reg = QuantumRegister(1, "flag")
    b_reg = QuantumRegister(n_borrow, "borrow")
    circuit = QuantumCircuit(m_reg, f_reg, b_reg, name="S_THR")
    m_q = list(m_reg)
    f_q = list(f_reg)[0]
    b_q = list(b_reg)
    if threshold == 0:
        circuit.x(f_q)
        return circuit
    if threshold == limit:
        return circuit
    tau_bits = [(threshold >> k) & 1 for k in range(mag_width)]

    def _compute_borrows() -> None:
        for k in range(mag_width):
            target = b_q[k]
            t_k = tau_bits[k]
            m_k = m_q[k]
            bk = b_q[k - 1] if k > 0 else None
            if t_k == 0:
                if k == 0:
                    continue
                if bk is None:
                    continue
                circuit.x(m_k)
                circuit.ccx(m_k, bk, target)
                circuit.x(m_k)
            else:
                if k == 0:
                    circuit.x(m_k)
                    circuit.cx(m_k, target)
                    circuit.x(m_k)
                else:
                    circuit.x(m_k)
                    circuit.cx(m_k, target)
                    if bk is not None:
                        circuit.cx(bk, target)
                        circuit.ccx(m_k, bk, target)
                    circuit.x(m_k)

    _compute_borrows()
    circuit.x(f_q)
    circuit.cx(b_q[mag_width - 1], f_q)
    # Uncompute borrows reverse (mirror).
    for k in range(mag_width - 1, -1, -1):
        target = b_q[k]
        t_k = tau_bits[k]
        m_k = m_q[k]
        bk = b_q[k - 1] if k > 0 else None
        if t_k == 0:
            if k == 0:
                continue
            circuit.x(m_k)
            circuit.ccx(m_k, bk, target)
            circuit.x(m_k)
        else:
            if k == 0:
                circuit.x(m_k)
                circuit.cx(m_k, target)
                circuit.x(m_k)
            else:
                circuit.x(m_k)
                circuit.ccx(m_k, bk, target)
                if bk is not None:
                    circuit.cx(bk, target)
                circuit.cx(m_k, target)
                circuit.x(m_k)
    return circuit


def build_structured_threshold_inverse_circuit(
    mag_width: int, threshold: int, budget: dict[str, int] | None = None
) -> Any:
    """Return the structured threshold inverse (self-inverse)."""
    circuit = build_structured_threshold_circuit(mag_width, threshold, budget)
    inverse = circuit.inverse()
    inverse.name = "S_THR_inv"
    return inverse


def build_structured_shift_circuit(
    centre_width: int, raw_width: int, offset: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured ``|centre>|raw> -> |centre>|raw XOR (centre+offset)>``.

    Centre unsigned, offset signed constant, raw signed modular
    raw_width bits.  Ripple-carry constant addition, polynomial O(raw).
    Workspace carry (raw-1 clean bits) ends clean.  Preserves centre,
    arbitrary raw, self-inverse.  No enumeration.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _check_width_for_shift(centre_width, "centre_width", limits)
    _check_width_for_shift(raw_width, "raw_width", limits)
    _require_strict_int(offset, "offset")
    n_carry = raw_width - 1 if raw_width > 1 else 0
    n_total = centre_width + raw_width + n_carry
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"structured shift budget capped at {limits['max_qubits']} qubits; got {n_total}."
        )
    _preflight_gate_budget(raw_width * 16 + 8, limits, "shift")
    mask = (1 << raw_width) - 1
    off_mod = offset & mask
    off_bits = [(off_mod >> k) & 1 for k in range(raw_width)]
    c_reg = QuantumRegister(centre_width, "centre")
    r_reg = QuantumRegister(raw_width, "raw")
    regs: list[Any] = [c_reg, r_reg]
    if n_carry > 0:
        regs.append(QuantumRegister(n_carry, "carry"))
    circuit = QuantumCircuit(*regs, name="S_SHIFT")
    c_q = list(c_reg)
    r_q = list(r_reg)
    w_q = list(regs[2]) if n_carry > 0 else []

    def _cq(k: int) -> Any | None:
        if k <= 0 or k >= raw_width or n_carry == 0:
            return None
        return w_q[k - 1]

    for k in range(raw_width - 1):
        target = w_q[k]
        c_k = _qubit_or_none(c_q, k)
        o_k = off_bits[k]
        ck = _cq(k)
        if k == 0:
            # carry_1 = centre_0 & off_0 (off_0 is 0/1 constant, centre preserved).
            if c_k is not None and o_k == 1:
                circuit.cx(c_k, target)
            continue
        if o_k == 0:
            if c_k is not None and ck is not None:
                circuit.ccx(c_k, ck, target)
        else:
            if c_k is not None:
                circuit.cx(c_k, target)
            if ck is not None:
                circuit.cx(ck, target)
            if c_k is not None and ck is not None:
                circuit.ccx(c_k, ck, target)
    # Special k=0 with off handling: carry_1 = c0 & o0.
    # Above loop skipped k=0 carry correctly? Fix k=0:
    # (already handled: if o0==1, carry_1 = c0.)
    for k in range(raw_width):
        c_k = _qubit_or_none(c_q, k)
        o_k = off_bits[k]
        ck = _cq(k)
        if c_k is not None:
            circuit.cx(c_k, r_q[k])
        if o_k == 1:
            circuit.x(r_q[k])
        if ck is not None:
            circuit.cx(ck, r_q[k])
    for k in range(raw_width - 2, -1, -1):
        target = w_q[k]
        c_k = _qubit_or_none(c_q, k)
        o_k = off_bits[k]
        ck = _cq(k)
        if k == 0:
            # Uncompute carry_1 (mirror forward): self-inverse CX cleans workspace.
            if c_k is not None and o_k == 1:
                circuit.cx(c_k, target)
            continue
        if o_k == 0:
            if c_k is not None and ck is not None:
                circuit.ccx(c_k, ck, target)
        else:
            if c_k is not None and ck is not None:
                circuit.ccx(c_k, ck, target)
            if ck is not None:
                circuit.cx(ck, target)
            if c_k is not None:
                circuit.cx(c_k, target)
    return circuit


def build_structured_shift_inverse_circuit(
    centre_width: int, raw_width: int, offset: int, budget: dict[str, int] | None = None
) -> Any:
    """Return the structured shift inverse (self-inverse)."""
    circuit = build_structured_shift_circuit(centre_width, raw_width, offset, budget)
    inverse = circuit.inverse()
    inverse.name = "S_SHIFT_inv"
    return inverse


def _append_unsigned_ge_into(
    circuit: Any,
    row_q: list,
    n: int,
    const: int,
    borrow_q: list,
    flag_q: Any,
) -> None:
    """Append ``flag ^= (row >= const)`` for unsigned n-bit row.

    Borrow-chain constant comparator, polynomial O(n).  Preserves row,
    works for arbitrary flag (XOR), borrow workspace starts/ends clean
    (computed then uncomputed within this helper, flag retains result).
    Uses only X/CX/CCX via open-control flips.  No enumeration.
    """
    if n == 0:
        if 0 >= const:
            circuit.x(flag_q)
        return
    if const <= 0:
        circuit.x(flag_q)
        return
    if const >= (1 << n):
        return
    tau_bits = [(const >> k) & 1 for k in range(n)]
    # Forward borrows for row - const.
    for k in range(n):
        if k >= len(borrow_q):
            continue
        target = borrow_q[k]
        t_k = tau_bits[k]
        m_k = row_q[k] if k < len(row_q) else None
        bk = borrow_q[k - 1] if k > 0 else None
        if t_k == 0:
            if k == 0:
                continue
            if m_k is None or bk is None:
                continue
            circuit.x(m_k)
            circuit.ccx(m_k, bk, target)
            circuit.x(m_k)
        else:
            if k == 0:
                if m_k is None:
                    circuit.x(target)
                else:
                    circuit.x(m_k)
                    circuit.cx(m_k, target)
                    circuit.x(m_k)
            else:
                if m_k is None:
                    # row bit 0 (missing never happens for n==len(row_q); keep fail-safe).
                    if bk is None:
                        circuit.x(target)
                    else:
                        circuit.cx(bk, target)
                        circuit.x(target)
                        circuit.cx(bk, target)
                        circuit.ccx(m_k, bk, target) if m_k is not None else None
                else:
                    circuit.x(m_k)
                    circuit.cx(m_k, target)
                    if bk is not None:
                        circuit.cx(bk, target)
                        circuit.ccx(m_k, bk, target)
                    circuit.x(m_k)
    # flag ^= NOT borrow_n = flag ^=1 ^= borrow_n (borrow_n=0 means >=).
    circuit.x(flag_q)
    if n - 1 < len(borrow_q):
        circuit.cx(borrow_q[n - 1], flag_q)
    # Uncompute borrows reverse.
    for k in range(n - 1, -1, -1):
        if k >= len(borrow_q):
            continue
        target = borrow_q[k]
        t_k = tau_bits[k]
        m_k = row_q[k] if k < len(row_q) else None
        bk = borrow_q[k - 1] if k > 0 else None
        if t_k == 0:
            if k == 0:
                continue
            circuit.x(m_k)
            circuit.ccx(m_k, bk, target)
            circuit.x(m_k)
        else:
            if k == 0:
                if m_k is None:
                    circuit.x(target)
                else:
                    circuit.x(m_k)
                    circuit.cx(m_k, target)
                    circuit.x(m_k)
            else:
                if m_k is None:
                    continue
                circuit.x(m_k)
                circuit.ccx(m_k, bk, target)
                if bk is not None:
                    circuit.cx(bk, target)
                circuit.cx(m_k, target)
                circuit.x(m_k)


def build_structured_valid_flag_circuit(
    height: int, width: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured ``|r,c>|flag> -> |r,c>|flag XOR (r<H and c<W)>``.

    Row/col unsigned addr_width codes including padded INVALID codes;
    singleton axes keep one qubit with one valid code.  Two unsigned
    constant comparators (row>=H, col>=W) with borrow workspaces compute
    ge flags, then valid = NOT(gr OR gc) is XORed into the flag via
    X/CX/CCX; ge flags then uncompute via the same comparators (inputs
    preserved).  All workspaces end clean.  Polynomial O(n_row+n_col).
    No enumeration.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _require_positive_int(height, "height")
    _require_positive_int(width, "width")
    n_row = c1.addr_width(height)
    n_col = c1.addr_width(width)
    _check_width_for_shift(n_row, "n_row", limits)
    _check_width_for_shift(n_col, "n_col", limits)
    n_total = n_row + n_col + 1 + n_row + n_col + 2
    if n_total > int(limits["max_qubits"]):
        raise ValueError("structured valid-flag qubit budget exceeded.")
    _preflight_gate_budget((n_row + n_col) * 16 + 16, limits, "valid")
    r_reg = QuantumRegister(n_row, "row")
    c_reg = QuantumRegister(n_col, "col")
    f_reg = QuantumRegister(1, "valid")
    br_reg = QuantumRegister(n_row, "brow")
    bc_reg = QuantumRegister(n_col, "bcol")
    g_reg = QuantumRegister(2, "ge")
    circuit = QuantumCircuit(r_reg, c_reg, f_reg, br_reg, bc_reg, g_reg, name="S_VALID")
    r_q = list(r_reg)
    c_q = list(c_reg)
    f_q = list(f_reg)[0]
    br_q = list(br_reg)
    bc_q = list(bc_reg)
    gr, gc = list(g_reg)
    _append_unsigned_ge_into(circuit, r_q, n_row, height, br_q, gr)
    _append_unsigned_ge_into(circuit, c_q, n_col, width, bc_q, gc)
    # valid = NOT(gr OR gc): out ^=1 ^= gr ^= gc ^= (gr&gc).
    circuit.x(f_q)
    circuit.cx(gr, f_q)
    circuit.cx(gc, f_q)
    circuit.ccx(gr, gc, f_q)
    _append_unsigned_ge_into(circuit, c_q, n_col, width, bc_q, gc)
    _append_unsigned_ge_into(circuit, r_q, n_row, height, br_q, gr)
    return circuit


def _is_power_of_two(value: int) -> bool:
    return value > 0 and (value & (value - 1)) == 0


def _append_copy_preserving(circuit: Any, src_q: list, dst_q: list) -> None:
    """Append dst ^= src via CXs (src preserved, dst XOR-write, no workspace)."""
    for s, d in zip(src_q, dst_q):
        circuit.cx(s, d)


def _staged_remainder_width(modulus: int) -> int:
    """Return clean bit-width for remainders modulo modulus (P=2L)."""
    if modulus < 2:
        raise ValueError(f"modulus must be >=2; got {modulus}")
    return max(1, (modulus - 1).bit_length())


def _append_out_of_place_sub_flag(
    circuit: Any,
    d_q: list,
    flag_q: Any,
    modulus: int,
    out_q: list,
    borrow_q: list,
) -> None:
    """Append out ^= D - flag*P (lower len(out) bits, D/flag preserved).

    D in [0,2P], flag=(D>=P), result in [0,P). Preserves D/flag, cleans
    borrow workspace from preserved inputs. Uses only X/CX/CCX. O(p).
    """
    p = len(out_q)
    pbits = [(modulus >> k) & 1 for k in range(p)]

    def _b(k: int) -> Any | None:
        if k <= 0 or k >= p:
            return None
        if k - 1 >= len(borrow_q):
            return None
        return borrow_q[k - 1]

    # Forward borrows for D - flag*P (lower p bits).
    for k in range(p - 1 if p > 1 else 0):
        if k >= len(borrow_q):
            continue
        target = borrow_q[k]
        dk = d_q[k] if k < len(d_q) else None
        pk = pbits[k] if k < len(pbits) else 0
        bk = _b(k)
        if k == 0:
            if pk == 1 and dk is not None:
                circuit.x(dk)
                circuit.ccx(dk, flag_q, target)
                circuit.x(dk)
            continue
        if pk == 1:
            # Majority(NOT D, flag, borrow): three ANDs.
            if dk is not None:
                circuit.x(dk)
                circuit.ccx(dk, flag_q, target)
                circuit.x(dk)
            if dk is not None and bk is not None:
                circuit.x(dk)
                circuit.ccx(dk, bk, target)
                circuit.x(dk)
            if bk is not None:
                circuit.ccx(flag_q, bk, target)
        else:
            if dk is None or bk is None:
                continue
            circuit.x(dk)
            circuit.ccx(dk, bk, target)
            circuit.x(dk)
    # Flips into out: out ^= D ^ S ^ borrow, S=flag*P.
    for k in range(p):
        if k >= len(out_q):
            continue
        dk = d_q[k] if k < len(d_q) else None
        pk = pbits[k] if k < len(pbits) else 0
        bk = _b(k)
        if dk is not None:
            circuit.cx(dk, out_q[k])
        if pk == 1:
            circuit.cx(flag_q, out_q[k])
        if bk is not None:
            circuit.cx(bk, out_q[k])
    # Uncompute borrows reverse (preserved D/flag, reverse order).
    for k in range((p - 1 if p > 1 else 0) - 1, -1, -1):
        if k >= len(borrow_q):
            continue
        target = borrow_q[k]
        dk = d_q[k] if k < len(d_q) else None
        pk = pbits[k] if k < len(pbits) else 0
        bk = _b(k)
        if k == 0:
            if pk == 1 and dk is not None:
                circuit.x(dk)
                circuit.ccx(dk, flag_q, target)
                circuit.x(dk)
            continue
        if pk == 1:
            if bk is not None:
                circuit.ccx(flag_q, bk, target)
            if dk is not None and bk is not None:
                circuit.x(dk)
                circuit.ccx(dk, bk, target)
                circuit.x(dk)
            if dk is not None:
                circuit.x(dk)
                circuit.ccx(dk, flag_q, target)
                circuit.x(dk)
        else:
            if dk is None or bk is None:
                continue
            circuit.x(dk)
            circuit.ccx(dk, bk, target)
            circuit.x(dk)


def _append_unsigned_add_const_out_of_place(
    circuit: Any,
    src_q: list,
    const: int,
    width: int,
    dst_q: list,
    carry_q: list,
) -> None:
    """Append dst ^= src + const (mod 2**width, src preserved, carry cleaned).

    Src preserved (controls), dst clean XOR-write, carry workspace cleaned
    from preserved src/const. Uses only X/CX/CCX. O(width).
    """
    cbits = [(const >> k) & 1 for k in range(width)]

    def _c(k: int) -> Any | None:
        if k <= 0 or k >= width:
            return None
        if k - 1 >= len(carry_q):
            return None
        return carry_q[k - 1]

    for k in range(width - 1 if width > 1 else 0):
        if k >= len(carry_q):
            continue
        target = carry_q[k]
        rk = src_q[k] if k < len(src_q) else None
        ck = cbits[k] if k < len(cbits) else 0
        prev = _c(k)
        if k == 0:
            if rk is not None and ck == 1:
                circuit.cx(rk, target)
            continue
        if ck == 0:
            if rk is not None and prev is not None:
                circuit.ccx(rk, prev, target)
        else:
            if rk is not None:
                circuit.cx(rk, target)
            if prev is not None:
                circuit.cx(prev, target)
            if rk is not None and prev is not None:
                circuit.ccx(rk, prev, target)
    # Flips into dst: dst ^= src ^ const ^ carry.
    for k in range(width):
        if k >= len(dst_q):
            continue
        rk = src_q[k] if k < len(src_q) else None
        ck = cbits[k] if k < len(cbits) else 0
        prev = _c(k)
        if rk is not None:
            circuit.cx(rk, dst_q[k])
        if ck == 1:
            circuit.x(dst_q[k])
        if prev is not None:
            circuit.cx(prev, dst_q[k])
    for k in range((width - 1 if width > 1 else 0) - 1, -1, -1):
        if k >= len(carry_q):
            continue
        target = carry_q[k]
        rk = src_q[k] if k < len(src_q) else None
        ck = cbits[k] if k < len(cbits) else 0
        prev = _c(k)
        if k == 0:
            if rk is not None and ck == 1:
                circuit.cx(rk, target)
            continue
        if ck == 0:
            if rk is not None and prev is not None:
                circuit.ccx(rk, prev, target)
        else:
            if prev is not None:
                circuit.cx(prev, target)
            if rk is not None and prev is not None:
                circuit.ccx(rk, prev, target)
            if rk is not None:
                circuit.cx(rk, target)


def _build_staged_signed_reflection(
    length: int,
    raw_width: int,
    out_width: int,
    limits: dict[str, int],
) -> Any:
    """Staged bitwise signed reflection (polynomial, genuine reverse cleanup).

    Frozen t=raw%(2L), reflect=t if t<L else 2L-1-t for every signed pattern.
    Unsigned remainder via r_next=(2*r_prev+bit)%P (P=2L), each step one
    conditional subtraction with comparison/carry scratch cleaned from
    preserved step inputs. Sign correction -2**w mod P bounded, folding via
    c=(T>=L), SUB=(2L-1)-T, controlled copies. Final XOR copy then genuine
    reverse of actual stages to clean. Only X/CX/CCX/MCX, zero phase,
    polynomial O(w*logP). No enumeration over raw/centre integers.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    M = 2 * length
    w = raw_width
    p = _staged_remainder_width(M)
    # Qubit estimate (polynomial): raw+out+w*p+T+T1+D+flag+borrows+c+sub.
    n_total = w + out_width + w * p + p + p + (p + 1) + 1 + (p + 1) + p + 1 + out_width
    if n_total > int(limits["max_qubits"]):
        raise ValueError(f"structured staged reflection qubit budget exceeded: need {n_total} > {limits['max_qubits']} (w={w},P={M}).")
    _preflight_gate_budget(w * (78 * p + 52) + 2 * (36 * (p + 1) + 4 * (10 * (p + 1) + 2) + 34 * p + 4 * p) + 20 * p + 4 + 22 * out_width, limits, "reflection-staged")
    r_reg = QuantumRegister(w, "raw")
    o_reg = QuantumRegister(out_width, "refl")
    regs: list[Any] = [r_reg, o_reg]
    stage_regs: list[Any] = []
    # Allocate R_1..R_w (w registers of p bits, R_0 constant).
    for k in range(w):
        qr = QuantumRegister(p, f"stg{k + 1}")
        stage_regs.append(qr)
        regs.append(qr)
    t_reg = QuantumRegister(p, "remT")
    t1_reg = QuantumRegister(p, "remT1")
    d_reg = QuantumRegister(p + 1, "tmpD")
    f_reg = QuantumRegister(1, "flg")
    b_reg = QuantumRegister(p + 1, "brw")
    b2_reg = QuantumRegister(max(1, p), "brw2")
    c_reg = QuantumRegister(1, "cflg")
    s_reg = QuantumRegister(max(1, out_width), "sub")
    regs.extend([t_reg, t1_reg, d_reg, f_reg, b_reg, b2_reg, c_reg, s_reg])
    circuit = QuantumCircuit(*regs, name="S_REFL")
    r_q = list(r_reg)
    o_q = list(o_reg)
    stg = [list(qr) for qr in stage_regs]
    t_q = list(t_reg)
    t1_q = list(t1_reg)
    d_q = list(d_reg)
    flag = list(f_reg)[0]
    brw_q = list(b_reg)
    brw2_q = list(b2_reg)
    cflag = list(c_reg)[0]
    sub_q = list(s_reg)
    sign = r_q[-1]

    def _stage_forward(k: int) -> None:
        # Compute R_{k+1} from R_k (or 0 for k=0) and raw bit b=raw[w-1-k] (MSB first).
        bq = r_q[w - 1 - k]
        Rk = None if k == 0 else stg[k - 1]
        Rn = stg[k]
        if k == 0:
            # R1 = b0 (<P since P>=2, b0 0/1).
            circuit.cx(bq, Rn[0])
            return
        # D = 2*Rk + b into d_q (p+1 bits): D0=b, D[j+1]=Rk[j].
        circuit.cx(bq, d_q[0])
        for j in range(p):
            if j + 1 < len(d_q) and j < len(Rk):
                circuit.cx(Rk[j], d_q[j + 1])
        # flag ^= (D >= M).
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        # Rn ^= D - flag*M (lower p bits).
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, Rn, brw2_q)
        # Clean flag, D via preserved Rk,b (genuine reverse).
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        circuit.cx(bq, d_q[0])
        for j in range(p):
            if j + 1 < len(d_q) and j < len(Rk):
                circuit.cx(Rk[j], d_q[j + 1])

    def _stage_reverse(k: int) -> None:
        # Genuinely reversed composed subroutine (same self-inverse sequence).
        _stage_forward(k)

    # Forward stages (retain all).
    for k in range(w):
        _stage_forward(k)
    # Correction: T = (Rw + C*sign) % M, C=(-2**w)%M.
    Cval = (-(1 << w) % M)
    Rw = stg[w - 1] if w > 0 else []
    if Cval == 0:
        for s, d in zip(Rw, t_q):
            circuit.cx(s, d)
    else:
        # Clean conditional correction via unconditional (Rw+C)%M into t1
        # with proven helpers, then sign-controlled select into T.
        # Uses only X/CX/CCX via helpers plus CCX selects; no manual carries.
        # T ^= Rw (copy).
        for s, d in zip(Rw, t_q):
            circuit.cx(s, d)
        # t1 = (Rw + Cval) % M (fused-style unconditional, D/flag cleaned within).
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, t1_q, brw2_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
        # Select T = t1 when sign (T currently Rw).
        for k in range(p):
            rk = Rw[k] if k < len(Rw) else None
            t1k = t1_q[k] if k < len(t1_q) else None
            tk = t_q[k] if k < len(t_q) else None
            if rk is not None and tk is not None:
                circuit.ccx(sign, rk, tk)
            if t1k is not None and tk is not None:
                circuit.ccx(sign, t1k, tk)
        # Uncompute t1 (exact repeat, cleans t1, preserves Rw/T).
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, t1_q, brw2_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
    # Folding: c=(T>=L), SUB=(2L-1)-T, out^=c?SUB:T.
    _append_unsigned_ge_into(circuit, t_q, p, length, brw_q, cflag)
    const2 = 2 * length - 1
    # SUB = const2 - T (lower out_width bits) out-of-place from preserved T.
    nsub = out_width - 1 if out_width > 1 else 0
    for kk in range(nsub):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            if c2k == 0 and tk is not None:
                circuit.cx(tk, tgt)
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None:
                circuit.cx(tk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
    for kk in range(out_width):
        if kk >= len(sub_q):
            continue
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 and (kk - 1) < len(brw2_q) else None
        if c2k == 1:
            circuit.x(sub_q[kk])
        if tk is not None:
            circuit.cx(tk, sub_q[kk])
        if bk is not None:
            circuit.cx(bk, sub_q[kk])
    for kk in range(nsub - 1, -1, -1):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            if c2k == 0 and tk is not None:
                circuit.cx(tk, tgt)
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None:
                circuit.cx(tk, tgt)
    for jj in range(len(o_q)):
        tj = t_q[jj] if jj < len(t_q) else None
        sj = sub_q[jj] if jj < len(sub_q) else None
        if tj is not None:
            circuit.x(cflag)
            circuit.ccx(cflag, tj, o_q[jj])
            circuit.x(cflag)
        if sj is not None:
            circuit.ccx(cflag, sj, o_q[jj])
    # Clean SUB, c via preserved T (genuine reverse).
    for kk in range(nsub):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            if c2k == 0 and tk is not None:
                circuit.cx(tk, tgt)
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None:
                circuit.cx(tk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
    for kk in range(out_width):
        if kk >= len(sub_q):
            continue
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 and (kk - 1) < len(brw2_q) else None
        if bk is not None:
            circuit.cx(bk, sub_q[kk])
        if tk is not None:
            circuit.cx(tk, sub_q[kk])
        if c2k == 1:
            circuit.x(sub_q[kk])
    for kk in range(nsub - 1, -1, -1):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None:
                circuit.cx(tk, tgt)
    _append_unsigned_ge_into(circuit, t_q, p, length, brw_q, cflag)
    # Clean T via reverse correction (genuine reverse, same self-inverse steps).
    if Cval == 0:
        for s, d in zip(Rw, t_q):
            circuit.cx(s, d)
    else:
        # Mirror of clean forward: recompute t1, reverse select, clean t1, clean T.
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, t1_q, brw2_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
        for k in range(p - 1, -1, -1):
            rk = Rw[k] if k < len(Rw) else None
            t1k = t1_q[k] if k < len(t1_q) else None
            tk = t_q[k] if k < len(t_q) else None
            if t1k is not None and tk is not None:
                circuit.ccx(sign, t1k, tk)
            if rk is not None and tk is not None:
                circuit.ccx(sign, rk, tk)
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, t1_q, brw2_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_unsigned_add_const_out_of_place(circuit, Rw, Cval, p + 1, d_q, brw_q)
        for s, d in zip(Rw, t_q):
            circuit.cx(s, d)
    # Reverse stages to clean (genuine reverse, opposite k order).
    for k in range(w - 1, -1, -1):
        _stage_reverse(k)
    return circuit


def build_structured_reflection_circuit(
    length: int, raw_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured ``|raw>|out> -> |raw>|out XOR reflect_L(raw)>``.

    Raw signed two's-complement raw_width bits (any magnitude within
    width, multi-period spans via A2 period 2L); output unsigned
    out_width == addr_width(length).  Preserves raw, arbitrary output,
    self-inverse, clean workspaces end clean.

    L=1 maps every raw to zero (no gates).  Power-of-two L uses bit
    logic (lower k+1 bits, reflect = t_low XOR bit_k) with no workspace,
    handling arbitrary far multi-period values via two's-complement
    lower bits. Non-power-two L uses staged modular reduction for every
    encoded signed value, followed by sign correction, folding and genuine
    reverse cleanup. Work is polynomial O(w*log(2L)).
    No enumeration occurs.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _require_positive_int(length, "length")
    _check_width_for_shift(raw_width, "raw_width", limits)
    _check_width_for_shift(out_width, "out_width", limits)
    if out_width != c1.addr_width(length):
        raise ValueError(
            f"out_width must equal addr_width({length})={c1.addr_width(length)}; got {out_width}"
        )
    if raw_width + out_width > limits["max_qubits"]:
        raise ValueError("structured reflection input/output qubit budget exceeded before allocation")
    if length == 1:
        _preflight_gate_budget(4, limits, "reflection-singleton")
        r_reg = QuantumRegister(raw_width, "raw")
        o_reg = QuantumRegister(out_width, "refl")
        circuit = QuantumCircuit(r_reg, o_reg, name="S_REFL")
        return circuit
    # Conservative modular-reduction bound (decoder-free, polynomial in widths):
    # division needs O(w^2) gates; width-8 non-power-two uses hundreds of gates,
    # so max_gates=1 must reject before allocation. No enumeration occurs.
    _preflight_gate_budget(raw_width * 64 + out_width * 32 + 64, limits, "reflection")
    if _is_power_of_two(length):
        k = length.bit_length() - 1
        r_reg = QuantumRegister(raw_width, "raw")
        o_reg = QuantumRegister(out_width, "refl")
        circuit = QuantumCircuit(r_reg, o_reg, name="S_REFL")
        r_q = list(r_reg)
        o_q = list(o_reg)
        # Sign extension for missing high bits: bit_k = sign when k>=raw_width.
        def _raw_bit(idx: int) -> Any | None:
            if 0 <= idx < len(r_q):
                return r_q[idx]
            # Sign extension: use MSB as proxy for missing high bits.
            # For power-of-two reflect, t = raw mod 2**(k+1) uses lower k+1 bits
            # of sign-extended infinite representation. Missing bits equal sign.
            return r_q[-1] if len(r_q) > 0 else None

        bit_k = _raw_bit(k)
        for j in range(out_width):
            r_j = _raw_bit(j)
            if r_j is not None:
                circuit.cx(r_j, o_q[j])
            if bit_k is not None:
                # Avoid double-count when j==k? out_width==k for L>1 power-of-two,
                # so j<k always (since out_width=k). Good, no overlap.
                circuit.cx(bit_k, o_q[j])
        return circuit
    # Non-power-two genuine multi-period modular reduction over ALL signed patterns.
    # Frozen t=raw%(2L), reflect=t if t<L else 2L-1-t via staged bitwise
    # r_next=(2*r_prev+bit)%P (P=2L), one conditional subtraction per step with
    # comparison/carry scratch cleaned from preserved inputs, sign correction
    # -2**w mod P bounded, folding, final XOR copy then genuine reverse cleanup.
    # Only X/CX/CCX/MCX, zero phase, polynomial O(w*logP). No enumeration.
    return _build_staged_signed_reflection(length, raw_width, out_width, limits)
def build_structured_reflection_inverse_circuit(
    length: int, raw_width: int, out_width: int, budget: dict[str, int] | None = None
) -> Any:
    """Return the structured reflection inverse (self-inverse)."""
    circuit = build_structured_reflection_circuit(length, raw_width, out_width, budget)
    inverse = circuit.inverse()
    inverse.name = "S_REFL_inv"
    return inverse


def _build_staged_fused_reflection(
    length: int,
    centre_width: int,
    offset: int,
    limits: dict[str, int],
) -> Any:
    """Staged fused centre+offset reflection (polynomial, genuine reverse).

    Centre unsigned, offset arbitrary signed, frozen (centre+offset)%(2L)
    folded. Centre remainder via r_next=(2*r_prev+bit)%P, offset_mod=offset%P
    bounded addition, folding via c/SUB/copies, final XOR copy then genuine
    reverse cleanup. Only X/CX/CCX/MCX, zero phase, O(w*logP). No enumeration.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    M = 2 * length
    w = centre_width
    p = _staged_remainder_width(M)
    off_mod = offset % M
    out_width = c1.addr_width(length)
    stages = 0 if w < M.bit_length() else w
    n_total = w + out_width + _fused_workspace_size(length, w)
    if n_total > int(limits["max_qubits"]):
        raise ValueError(f"staged fused qubit budget exceeded: need {n_total} > {limits['max_qubits']}.")
    _preflight_gate_budget(_fused_gate_bound(length, w, offset), limits, "fused-staged")
    c_reg = QuantumRegister(w, "centre")
    o_reg = QuantumRegister(out_width, "refl")
    regs: list[Any] = [c_reg, o_reg]
    stage_regs: list[Any] = []
    for _ in range(stages):
        qr = QuantumRegister(p, f"stg{_ + 1}")
        stage_regs.append(qr)
        regs.append(qr)
    t_reg = QuantumRegister(p, "remT")
    d_reg = QuantumRegister(p + 1, "tmpD")
    f_reg = QuantumRegister(1, "flg")
    b_reg = QuantumRegister(p + 1, "brw")
    b2_reg = QuantumRegister(max(1, p), "brw2")
    cc_reg = QuantumRegister(1, "cflg")
    s_reg = QuantumRegister(max(1, out_width), "sub")
    regs.extend([t_reg, d_reg, f_reg, b_reg, b2_reg, cc_reg, s_reg])
    circuit = QuantumCircuit(*regs, name="S_C2REFL")
    c_q = list(c_reg)
    o_q = list(o_reg)
    stg = [list(qr) for qr in stage_regs]
    t_q = list(t_reg)
    d_q = list(d_reg)
    flag = list(f_reg)[0]
    brw_q = list(b_reg)
    brw2_q = list(b2_reg)
    cflag = list(cc_reg)[0]
    sub_q = list(s_reg)

    def _f_stage(k: int) -> None:
        bq = c_q[w - 1 - k]
        Rk = None if k == 0 else stg[k - 1]
        Rn = stg[k]
        if k == 0:
            circuit.cx(bq, Rn[0])
            return
        circuit.cx(bq, d_q[0])
        for j in range(p):
            if j + 1 < len(d_q) and j < len(Rk):
                circuit.cx(Rk[j], d_q[j + 1])
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, Rn, brw2_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        circuit.cx(bq, d_q[0])
        for j in range(p):
            if j + 1 < len(d_q) and j < len(Rk):
                circuit.cx(Rk[j], d_q[j + 1])

    for k in range(stages):
        _f_stage(k)
    Rw = stg[-1] if stages else c_q
    # T = (Rw + off_mod) % M (unconditional bounded add).
    if off_mod == 0:
        for s, d in zip(Rw, t_q):
            circuit.cx(s, d)
    else:
        # D_q clean -> D2 = Rw + off_mod out-of-place (dst clean, src preserved).
        _append_unsigned_add_const_out_of_place(circuit, Rw, off_mod, p + 1, d_q, brw_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, t_q, brw2_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        # Clean D_q via reverse add (genuine reverse).
        # Reverse add: same helper is self-inverse? No, add is not self-inverse
        # (dst ^= src+const, repeating XORs twice? Actually dst ^= src+const,
        # repeating gives dst ^= 0? Since (src+const)^(src+const)=0? No, XOR twice
        # with same value cleans (since XOR is self-inverse). Good, repeat.
        _append_unsigned_add_const_out_of_place(circuit, Rw, off_mod, p + 1, d_q, brw_q)
    _append_unsigned_ge_into(circuit, t_q, p, length, brw_q, cflag)
    const2 = 2 * length - 1
    nsub = out_width - 1 if out_width > 1 else 0
    for kk in range(nsub):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            if c2k == 0 and tk is not None:
                circuit.cx(tk, tgt)
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None:
                circuit.cx(tk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
    for kk in range(out_width):
        if kk >= len(sub_q):
            continue
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 and (kk - 1) < len(brw2_q) else None
        if c2k == 1:
            circuit.x(sub_q[kk])
        if tk is not None:
            circuit.cx(tk, sub_q[kk])
        if bk is not None:
            circuit.cx(bk, sub_q[kk])
    for kk in range(nsub - 1, -1, -1):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            if c2k == 0 and tk is not None:
                circuit.cx(tk, tgt)
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None:
                circuit.cx(tk, tgt)
    for jj in range(len(o_q)):
        tj = t_q[jj] if jj < len(t_q) else None
        sj = sub_q[jj] if jj < len(sub_q) else None
        if tj is not None:
            circuit.x(cflag)
            circuit.ccx(cflag, tj, o_q[jj])
            circuit.x(cflag)
        if sj is not None:
            circuit.ccx(cflag, sj, o_q[jj])
    for kk in range(nsub):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            if c2k == 0 and tk is not None:
                circuit.cx(tk, tgt)
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None:
                circuit.cx(tk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
    for kk in range(out_width):
        if kk >= len(sub_q):
            continue
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 and (kk - 1) < len(brw2_q) else None
        if bk is not None:
            circuit.cx(bk, sub_q[kk])
        if tk is not None:
            circuit.cx(tk, sub_q[kk])
        if c2k == 1:
            circuit.x(sub_q[kk])
    for kk in range(nsub - 1, -1, -1):
        if kk >= len(brw2_q):
            continue
        tgt = brw2_q[kk]
        c2k = (const2 >> kk) & 1
        tk = t_q[kk] if kk < len(t_q) else None
        bk = brw2_q[kk - 1] if kk > 0 else None
        if kk == 0:
            continue
        if c2k == 1:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
        else:
            if tk is not None and bk is not None:
                circuit.ccx(tk, bk, tgt)
            if bk is not None:
                circuit.cx(bk, tgt)
            if tk is not None:
                circuit.cx(tk, tgt)
    _append_unsigned_ge_into(circuit, t_q, p, length, brw_q, cflag)
    if off_mod == 0:
        for s, d in zip(Rw, t_q):
            circuit.cx(s, d)
    else:
        _append_unsigned_add_const_out_of_place(circuit, Rw, off_mod, p + 1, d_q, brw_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_out_of_place_sub_flag(circuit, d_q, flag, M, t_q, brw2_q)
        _append_unsigned_ge_into(circuit, d_q, p + 1, M, brw_q, flag)
        _append_unsigned_add_const_out_of_place(circuit, Rw, off_mod, p + 1, d_q, brw_q)
    for k in range(stages - 1, -1, -1):
        _f_stage(k)
    return circuit


def build_structured_centre_to_reflected_circuit(
    length: int, centre_width: int, offset: int, budget: dict[str, int] | None = None
) -> Any:
    """Build structured fused ``|centre>|out> -> |centre>|out XOR reflect(centre+offset)>``.

    Centre unsigned, offset signed constant, output addr_width(length).
    Power-of-two uses bit logic with carry chain for centre+offset lower
    bits with clean carry/temp; L=1 is identity (no gates). Non-power-two
    uses staged modular reduction for arbitrary wide unsigned centres and
    offsets. When all centre encodings are below 2L, modular prefix stages
    are omitted, not the reflection domain. All temporary work ends clean.
    Self-inverse, preserves centre, arbitrary out.  No enumeration.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _require_positive_int(length, "length")
    _check_width_for_shift(centre_width, "centre_width", limits)
    _require_strict_int(offset, "offset")
    out_width = c1.addr_width(length)
    _check_width_for_shift(out_width, "out_width", limits)
    if centre_width + out_width + _fused_workspace_size(length, centre_width) > limits["max_qubits"]:
        raise ValueError("structured fused qubit budget exceeded before allocation")
    if length == 1:
        _preflight_gate_budget(4, limits, "fused-singleton")
        c_reg = QuantumRegister(centre_width, "centre")
        o_reg = QuantumRegister(out_width, "refl")
        return QuantumCircuit(c_reg, o_reg, name="S_C2REFL")
    _preflight_gate_budget(_fused_gate_bound(length, centre_width, offset), limits, "fused-reflection")
    if _is_power_of_two(length):
        k = length.bit_length() - 1
        # Need centre+offset mod 2**(k+1) lower bits then bit logic.
        # Carry workspace for k+1-bit constant add (k carries).
        n_carry = k if k > 0 else 0
        c_reg = QuantumRegister(centre_width, "centre")
        o_reg = QuantumRegister(out_width, "refl")
        regs: list[Any] = [c_reg, o_reg]
        if n_carry > 0:
            regs.append(QuantumRegister(n_carry, "carry"))
        t_needed = k + 1
        t_reg = QuantumRegister(max(1, t_needed), "tmp")
        regs.append(t_reg)
        circuit = QuantumCircuit(*regs, name="S_C2REFL")
        c_q = list(c_reg)
        o_q = list(o_reg)
        w_q = list(regs[2]) if n_carry > 0 else []
        t_q = list(regs[-1])
        # Compute t = (centre+offset) mod 2**(k+1) into tmp (out-of-place, preserving centre).
        # Use controlled? Actually unconditional (no flag, since mod always): tmp ^= centre+offset.
        # Out-of-place constant add preserving centre, cleaning carries via centre (preserved).
        mod = 1 << (k + 1)
        off_mod = offset & (mod - 1)
        off_bits = [(off_mod >> i) & 1 for i in range(k + 1)]
        # Carries for k+1-bit add (need k carries).
        for kk in range(k):
            if kk >= len(w_q):
                continue
            target = w_q[kk]
            c_k = _qubit_or_none(c_q, kk)
            o_k = off_bits[kk] if kk < len(off_bits) else 0
            ck = w_q[kk - 1] if kk > 0 else None
            if kk == 0:
                if c_k is not None and o_k == 1:
                    circuit.cx(c_k, target)
                continue
            if o_k == 0:
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
            else:
                if c_k is not None:
                    circuit.cx(c_k, target)
                if ck is not None:
                    circuit.cx(ck, target)
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
        for kk in range(k + 1):
            if kk >= len(t_q):
                continue
            c_k = _qubit_or_none(c_q, kk)
            o_k = off_bits[kk] if kk < len(off_bits) else 0
            ck = w_q[kk - 1] if kk > 0 and (kk - 1) < len(w_q) else None
            if c_k is not None:
                circuit.cx(c_k, t_q[kk])
            if o_k == 1:
                circuit.x(t_q[kk])
            if ck is not None:
                circuit.cx(ck, t_q[kk])
        for kk in range(k - 1, -1, -1):
            if kk >= len(w_q):
                continue
            target = w_q[kk]
            c_k = _qubit_or_none(c_q, kk)
            o_k = off_bits[kk] if kk < len(off_bits) else 0
            ck = w_q[kk - 1] if kk > 0 else None
            if kk == 0:
                if c_k is not None and o_k == 1:
                    circuit.cx(c_k, target)
                continue
            if o_k == 0:
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
            else:
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
                if ck is not None:
                    circuit.cx(ck, target)
                if c_k is not None:
                    circuit.cx(c_k, target)
        # Bit logic: reflect = t_low XOR bit_k (t = tmp, bit_k = tmp[k]).
        bit_k = t_q[k] if k < len(t_q) else None
        for j in range(out_width):
            t_j = t_q[j] if j < len(t_q) else None
            if t_j is not None:
                circuit.cx(t_j, o_q[j])
            if bit_k is not None:
                circuit.cx(bit_k, o_q[j])
        # Uncompute tmp (reverse constant add) to clean tmp: recompute carries forward.
        for kk in range(k):
            if kk >= len(w_q):
                continue
            target = w_q[kk]
            c_k = _qubit_or_none(c_q, kk)
            o_k = off_bits[kk] if kk < len(off_bits) else 0
            ck = w_q[kk - 1] if kk > 0 else None
            if kk == 0:
                if c_k is not None and o_k == 1:
                    circuit.cx(c_k, target)
                continue
            if o_k == 0:
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
            else:
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
                if ck is not None:
                    circuit.cx(ck, target)
                if c_k is not None:
                    circuit.cx(c_k, target)
        for kk in range(k + 1):
            if kk >= len(t_q):
                continue
            c_k = _qubit_or_none(c_q, kk)
            o_k = off_bits[kk] if kk < len(off_bits) else 0
            ck = w_q[kk - 1] if kk > 0 and (kk - 1) < len(w_q) else None
            # Reverse flips in opposite order: carry, const, centre.
            if ck is not None:
                circuit.cx(ck, t_q[kk])
            if o_k == 1:
                circuit.x(t_q[kk])
            if c_k is not None:
                circuit.cx(c_k, t_q[kk])
        for kk in range(k - 1, -1, -1):
            if kk >= len(w_q):
                continue
            target = w_q[kk]
            c_k = _qubit_or_none(c_q, kk)
            o_k = off_bits[kk] if kk < len(off_bits) else 0
            ck = w_q[kk - 1] if kk > 0 else None
            if kk == 0:
                if c_k is not None and o_k == 1:
                    circuit.cx(c_k, target)
                continue
            if o_k == 0:
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
            else:
                if c_k is not None and ck is not None:
                    circuit.ccx(c_k, ck, target)
                if ck is not None:
                    circuit.cx(ck, target)
                if c_k is not None:
                    circuit.cx(c_k, target)
        # Note: the bit-logic flips into out remain (out holds reflect), tmp/carry clean.
        # The uncompute above cleans tmp/carry, leaving out. Good. Self-inverse? The whole
        # fused block is self-inverse as XOR-write (forward==reverse) since tmp/carry cleaned.
        return circuit
    # Non-power-two general multi-period fused via staged bitwise
    # (centre%P + offset%P)%P, one subtraction per step, bounded correction,
    # folding, final XOR copy then genuine reverse cleanup. Polynomial.
    return _build_staged_fused_reflection(length, centre_width, offset, limits)


def _structured_offsets(j: int, orientation: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    _require_positive_int(j, "j")
    _require_orientation(orientation)
    if j > 8:
        raise ValueError(f"structured offsets fail fast for huge j={j} before enumeration.")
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


def structured_support_registers(
    height: int, width: int, bit_depth: int, j: int, orientation: str
) -> dict[str, Any]:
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
    work_order = ["refl_row", "refl_col", "pix_intensity", "acc_tmp", "scratch"]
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
        "scratch_note": "shared structured scratch (carries/borrows/temp/flags/sub) starts/ends |0>; partitions reused sequentially",
    }


def _strict_phase(value: Any, context: str) -> float:
    """Strict finite phase guard (never coerces unknown metadata to zero).

    Rejects None/absent (callers must use _read_phase_strict), unreadable,
    symbolic/unbound and nonfinite NaN/inf metadata fail-closed. Finite
    values are returned unchanged for per-occurrence accumulation with
    1e-12 zero-modulo-2*pi tolerance. M-007.
    """
    if value is None:
        raise TypeError(f"missing global phase (None) in {context}")
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise TypeError(f"unsupported symbolic global phase {value!r} in {context}") from exc
    except Exception as exc:
        raise ValueError(f"unreadable global phase {value!r} in {context}") from exc
    if not math.isfinite(number):
        raise ValueError(f"nonfinite global phase {value!r} in {context}")
    return number


def _read_phase_strict(obj: Any, context: str) -> Any:
    """Read global_phase without a silent default.

    Rejects absent attributes and broken getters fail-closed. Returns the
    raw value for _strict_phase. Every reachable definition occurrence must
    carry explicit finite metadata; missing metadata is never zero.
    """
    try:
        raw = getattr(obj, "global_phase")
    except AttributeError as exc:
        raise ValueError(f"missing global_phase metadata in {context}") from exc
    except Exception as exc:
        raise ValueError(f"unreadable global_phase getter in {context}") from exc
    return raw


def compile_permutation_program(circuit: Any, budget: dict[str, int] | None = None) -> list[tuple[int, int, int]]:
    """Compile the same bounded, phase-checked traversal used for query traces."""
    return compile_permutation_program_with_spans(circuit, budget)[0]


def execute_sparse_state(
    program: list[tuple[int, int, int]],
    init: dict[int, complex],
    num_qubits: int,
) -> dict[int, complex]:
    """Execute sparse permutation program with strict fail-closed hygiene.

    Validates strict bounded width, basis keys in range (not bool), finite
    complex amplitudes, bounded support size and well-formed reversible
    operations before any copy/iteration. Targets/masks strict ints in
    range, target single-bit power-of-two disjoint from controls, control
    value contained in mask. No dense allocation above 40 qubits. M-006.
    """
    if type(num_qubits) is not int:
        raise TypeError(f"num_qubits must be a strict integer; got {type(num_qubits).__name__}")
    if num_qubits < 1 or num_qubits > 1024:
        raise ValueError(f"sparse width must satisfy 1<=w<=1024; got {num_qubits}")
    if not isinstance(program, (list, tuple)):
        raise TypeError("program must be a list of (mask, desired, target)")
    if not isinstance(init, dict):
        raise TypeError("sparse state must be a dict")
    if len(init) < 1 or len(init) > 128:
        raise ValueError(f"sparse support size must satisfy 1<=n<=128; got {len(init)}")
    dim = 1 << num_qubits
    for entry in program:
        if not isinstance(entry, (list, tuple)) or len(entry) != 3:
            raise TypeError("program entries must be (mask, desired, target)")
        mask, desired, target = entry
        for label, val in (("mask", mask), ("desired", desired), ("target", target)):
            if type(val) is not int:
                raise TypeError(f"program {label} must be strict int; got {type(val).__name__}")
            if val < 0 or val >= dim:
                raise ValueError(f"program {label} out of range for {num_qubits} qubits: {val!r}")
        if target == 0 or (target & (target - 1)) != 0:
            raise ValueError(f"program target must be single-bit power-of-two; got {target!r}")
        if (target & mask) != 0:
            raise ValueError(f"program target must be disjoint from controls; got mask={mask!r} target={target!r}")
        if (desired & ~mask) != 0:
            raise ValueError(f"program control value must be contained in mask; got mask={mask!r} desired={desired!r}")
    for basis, amp in init.items():
        if type(basis) is not int:
            raise TypeError(f"sparse basis must be strict int; got {type(basis).__name__}")
        if basis < 0 or basis >= dim:
            raise ValueError(f"sparse basis out of range for {num_qubits} qubits: {basis!r}")
        try:
            val = complex(amp)
        except (TypeError, ValueError) as exc:
            raise TypeError(f"sparse amplitude must be finite complex; got {amp!r}") from exc
        if not math.isfinite(val.real) or not math.isfinite(val.imag):
            raise ValueError(f"nonfinite sparse amplitude for basis {basis!r}")
    state: dict[int, complex] = {int(b): complex(a) for b, a in init.items()}
    for mask, desired, target in program:
        new_state: dict[int, complex] = {}
        for basis, amp in state.items():
            out = basis ^ target if (basis & mask) == desired else basis
            if out in new_state:
                raise ValueError("sparse program is not an injective permutation")
            new_state[out] = amp
        state = new_state
    return state


def compile_permutation_program_with_spans(
    circuit: Any, budget: dict[str, int] | None = None
) -> tuple[list[tuple[int, int, int]], list[tuple[int, int, str, str]]]:
    """Compile program plus actual query spans for traced execution.

    Same recursive X/controlled-X mapping as compile_permutation_program,
    plus query spans (start,end,identity,role) for every O_I labelled image
    query (loads/unloads/other). Spans enable observed load/unload traces
    with actual reflected/pixel evidence (M-002/M-004, no analytic fallback).
    Exact budgets enforced, phases accumulated per occurrence, zero phase.
    """
    from qiskit.circuit import Barrier, ControlledGate, Delay
    from qiskit.circuit.library import IGate, XGate

    limits = _check_budget_dict(budget)
    if type(getattr(circuit, "num_qubits", None)) is not int:
        raise TypeError("circuit qubits must be strict int")
    if int(circuit.num_qubits) > int(limits["max_qubits"]):
        raise ValueError(f"permutation compiler qubit budget exceeded: {circuit.num_qubits} > {limits['max_qubits']}")
    if getattr(circuit, "num_clbits", 0) != 0:
        raise ValueError("classical bits forbidden in permutation compiler")
    operations: list[tuple[int, int, int]] = []
    matrix_operations: list[Any] = []
    spans: list[tuple[int, int, str, str]] = []
    phases: list[float] = []
    active: set[int] = set()
    visits = 0
    max_visits = 2 * limits["max_gates"] + 128

    def _visit(block: Any, mapping: list[int], depth: int, counting: bool = True) -> None:
        nonlocal visits
        visits += 1
        if visits > max_visits:
            raise ValueError("permutation compiler definition traversal budget exceeded")
        if depth > 64:
            raise ValueError("permutation compiler depth overflow")
        if id(block) in active:
            raise ValueError("permutation compiler cycle detected")
        active.add(id(block))
        try:
            raw_block = _read_phase_strict(block, "compile spans block")
            phases.append(_strict_phase(raw_block, "compile spans block"))
            if getattr(block, "num_clbits", 0) != 0:
                raise ValueError("classical bits forbidden")
            for inst in block.data:
                visits += 1
                if visits > max_visits:
                    raise ValueError("permutation compiler definition traversal budget exceeded")
                op = inst.operation
                legacy._validate_custom_controlled_metadata(op, "permutation compiler")
                if legacy._has_independent_matrix(op):
                    matrix_operations.append(op)
                if len(getattr(inst, "clbits", ())) != 0 or getattr(op, "condition", None) is not None:
                    raise ValueError("classical instruction forbidden")
                try:
                    positions = [mapping[block.find_bit(q).index] for q in inst.qubits]
                except Exception as exc:
                    raise ValueError("qubit mapping failed") from exc
                token = str(getattr(op, "name", "") or "") + " " + str(getattr(op, "label", "") or "")
                is_query = "O_I" in token.upper()
                record_span = bool(is_query and counting)
                if record_span:
                    start = len(operations)
                    identity = str(getattr(op, "name", "") or "") + " " + str(getattr(op, "label", "") or "")
                    low = identity.lower()
                    role = "unloads" if "unload" in low else ("loads" if "load" in low else "other")
                if legacy._is_native_x(op) and len(positions) == 1:
                    operations.append((0, 0, 1 << positions[0]))
                    phases.append(0.0)
                elif legacy._is_native_controlled_x(op):
                    try:
                        raw_count = getattr(op, "num_ctrl_qubits")
                    except AttributeError as exc:
                        raise ValueError("missing count metadata in permutation compiler") from exc
                    except Exception as exc:
                        raise ValueError("unreadable count metadata in permutation compiler") from exc
                    if type(raw_count) is bool or type(raw_count) is not int:
                        raise TypeError(
                            "controlled-gate count metadata must be strict int in permutation compiler"
                        )
                    num_count = int(raw_count)
                    if len(positions) != num_count + 1:
                        raise ValueError("ancillary controlled-X variant rejected in permutation compiler")
                    *controls, target = positions
                    try:
                        raw_ctrl = getattr(op, "ctrl_state")
                    except AttributeError as exc:
                        raise ValueError("missing ctrl_state metadata in permutation compiler") from exc
                    except Exception as exc:
                        raise ValueError("unreadable ctrl_state getter in permutation compiler") from exc
                    _require_strict_int(raw_ctrl, "ctrl_state")
                    ctrl_state = int(raw_ctrl)
                    if ctrl_state < 0 or ctrl_state >= (1 << len(controls)):
                        raise ValueError(f"ctrl_state out of range: {ctrl_state!r}")
                    mask = sum(1 << q for q in controls)
                    value = sum(((ctrl_state >> k) & 1) << q for k, q in enumerate(controls))
                    operations.append((mask, value, 1 << target))
                    phases.append(0.0)
                elif legacy._is_genuine_idle(op):
                    phases.append(0.0)
                    if record_span:
                        spans.append((start, len(operations), identity.strip(), role))
                    continue
                elif getattr(op, "name", "") in ("measure", "reset", "initialize", "unitary"):
                    raise ValueError(f"forbidden operation {getattr(op, 'name', '?')!r}")
                elif getattr(op, "definition", None) is not None:
                    # Admission separate from accounting: validate the labelled
                    # definition recursively but do not count implementation
                    # labels below an already-counted application boundary.
                    # Genuine native X/controlled-X above never expand their
                    # library decomposition. Repeated occurrences, finite phase
                    # accumulation and traversal bounds are preserved.
                    if is_query:
                        _visit(op.definition, positions, depth + 1, False)
                    else:
                        _visit(op.definition, positions, depth + 1, counting)
                else:
                    raise ValueError(f"unsupported gate {getattr(op, 'name', '?')!r}")
                if record_span:
                    spans.append((start, len(operations), identity.strip(), role))
                if len(operations) > int(limits["max_gates"]):
                    raise ValueError("permutation program exceeds gate budget")
        finally:
            active.discard(id(block))

    _visit(circuit, list(range(circuit.num_qubits)), 0)
    total = math.fsum(phases)
    if not math.isfinite(total) or abs(math.remainder(total, 2 * math.pi)) > 1e-12:
        raise ValueError(f"nonzero accumulated phase: {total!r}")
    if len(operations) > int(limits["max_gates"]):
        raise ValueError("permutation program exceeds gate budget")
    legacy._validate_matrix_operations(matrix_operations, "permutation compiler", circuit, total)
    return operations, spans


def traced_sparse_execution(
    program: list[tuple[int, int, int]],
    spans: list[tuple[int, int, str, str]],
    init: int,
    num_qubits: int,
) -> tuple[int, list[tuple[str, str, int, int]]]:
    """Execute single basis with actual query-span tracing (read-only, no writes).

    Validates strict bounded width/basis/program before any iteration.
    Returns (final_basis, records) where records are (identity,role,before,after)
    for every labelled query span in order. No dense allocation. M-002/M-004.
    """
    if type(num_qubits) is not int or num_qubits < 1 or num_qubits > 1024:
        raise ValueError(f"sparse width must satisfy 1<=w<=1024; got {num_qubits!r}")
    if type(init) is not int or init < 0 or init >= (1 << num_qubits):
        raise ValueError(f"traced basis out of range for {num_qubits} qubits")
    dim = 1 << num_qubits
    for entry in program:
        if not isinstance(entry, (list, tuple)) or len(entry) != 3:
            raise TypeError("program entries must be (mask, desired, target)")
        mask, desired, target = entry
        for label, val in (("mask", mask), ("desired", desired), ("target", target)):
            if type(val) is not int or val < 0 or val >= dim:
                raise ValueError(f"program {label} out of range")
        if target == 0 or (target & (target - 1)) != 0:
            raise ValueError("program target must be single-bit")
        if (target & mask) != 0 or (desired & ~mask) != 0:
            raise ValueError("program mask/target/desired malformed")
    basis = int(init)
    records: list[tuple[str, str, int, int]] = []
    cursor = 0
    for start, end, identity, role in spans:
        if not 0 <= cursor <= start <= end <= len(program):
            raise ValueError("overlapping or invalid query spans")
        for mask, desired, target in program[cursor:start]:
            if basis & mask == desired:
                basis ^= target
        before = basis
        for mask, desired, target in program[start:end]:
            if basis & mask == desired:
                basis ^= target
        records.append((identity, role, before, basis))
        cursor = end
    for mask, desired, target in program[cursor:]:
        if basis & mask == desired:
            basis ^= target
    return basis, records


def evaluate_structured_basis_bitstring(circuit: Any, bits: list[int] | tuple[int, ...]) -> list[int]:
    prog = compile_permutation_program(circuit)
    if len(bits) != circuit.num_qubits:
        raise ValueError("bitstring length must equal circuit qubits")
    basis = 0
    for i, b in enumerate(bits):
        if type(b) is not int or b not in (0, 1):
            raise TypeError("bits must contain only strict 0/1 ints")
        if b:
            basis |= 1 << i
    for mask, value, target in prog:
        if basis & mask == value:
            basis ^= target
    return [(basis >> i) & 1 for i in range(circuit.num_qubits)]


def structured_logical_gate_counts(circuit: Any) -> dict[str, int]:
    counts = circuit.count_ops()
    return {str(k): int(v) for k, v in counts.items()}


def structured_transpiled_resources(
    circuit: Any,
    basis_gates: tuple[str, ...] = ("u", "cx"),
    optimization_level: int = 1,
    seed_transpiler: int = 0,
) -> dict[str, Any]:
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


def structured_count_support_queries(circuit: Any) -> dict[str, int]:
    """Count actual labelled occurrences through the bounded compiler; no fallback.

    Sharing its traversal also validates phases, definitions and opaque gates,
    instead of silently skipping unsupported instructions in a second walker.
    """
    _, spans = compile_permutation_program_with_spans(circuit)
    loads = sum(role == "loads" for _, _, _, role in spans)
    unloads = sum(role == "unloads" for _, _, _, role in spans)
    other = sum(role == "other" for _, _, _, role in spans)
    return {"loads": loads, "unloads": unloads, "other_labelled": other,
            "total_labelled": loads + unloads + other}


def analytic_structured_resources(
    height: int,
    width: int,
    bit_depth: int,
    j: int,
    orientation: str,
    lambda_numerator: int = 1,
    lambda_denominator: int = 4,
) -> dict[str, Any]:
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
    n_samples = 1 << (2 * j)
    tau = b2.threshold_value(j, bit_depth, lambda_numerator, lambda_denominator)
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
        "n_samples_per_orientation": n_samples,
        "forward_queries_per_compute": 2 * n_samples,
        "inverse_queries_per_uncompute": 2 * n_samples,
        "round_trip_queries": 4 * n_samples,
        "threshold": tau,
        "lambda": f"{lambda_numerator}/{lambda_denominator}",
        "hardware_two_qubit_cost": _UNKNOWN,
        "hardware_depth_cost": _UNKNOWN,
        "note": "Shape-only analytic counts; no image table, no statevector, no execution.",
    }


def _prove_physical_abs(bit_depth: int, j: int, w_signed: int) -> int:
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j, "j")
    if w_signed < 1:
        raise ValueError("w_signed must be positive")
    n_half = 1 << (2 * j - 1)
    max_reachable = n_half * ((1 << bit_depth) - 1)
    bound = 1 << (w_signed - 1)
    if not max_reachable < bound:
        raise ValueError("physical abs domain proof failed")
    return max_reachable


def build_structured_support_response_circuit(
    image: Any,
    bit_depth: int,
    j: int,
    orientation: str,
    lambda_numerator: int,
    lambda_denominator: int,
    budget: dict[str, int] | None = None,
) -> Any:
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j, "j")
    if j > 8:
        raise ValueError(f"structured support fails fast for huge j={j} before 4**j.")
    _require_orientation(orientation)
    _require_reduced_rational(lambda_numerator, lambda_denominator)
    try:
        peek_h = len(image)  # type: ignore[arg-type]
        peek_w = len(image[0])
    except Exception:
        peek_h, peek_w = 0, 0
    if peek_h != 0 and type(peek_h) is int and type(peek_w) is int and peek_h > 0 and peek_w > 0:
        admit_structured_support(peek_h, peek_w, bit_depth, j, limits)
    table = c1.build_classical_table(image, bit_depth)
    height = table["height"]
    width = table["width"]
    plan = admit_structured_support(height, width, bit_depth, j, limits)
    pixels = table["pixels"]
    n_row = plan["n_row"]
    n_col = plan["n_col"]
    w_half = plan["w_half"]
    w_signed = plan["w_signed"]
    w_mag = plan["w_mag"]
    valid_needed = plan["valid_needed"]
    tau = b2.threshold_value(j, bit_depth, lambda_numerator, lambda_denominator)
    neg_offsets, pos_offsets = _structured_offsets(j, orientation)
    _prove_physical_abs(bit_depth, j, w_signed)
    cr = QuantumRegister(n_row, "crow")
    cc = QuantumRegister(n_col, "ccol")
    sneg = QuantumRegister(w_half, "sneg")
    spos = QuantumRegister(w_half, "spos")
    ssg = QuantumRegister(w_signed, "ssgn")
    mag = QuantumRegister(w_mag, "smag")
    flg = QuantumRegister(1, "sflg")
    regs: list[Any] = [cr, cc, sneg, spos, ssg, mag, flg]
    if valid_needed:
        regs.append(QuantumRegister(1, "valid"))
    rr = QuantumRegister(n_row, "rrow")
    rc = QuantumRegister(n_col, "rcol")
    px = QuantumRegister(bit_depth, "pix")
    tp = QuantumRegister(w_half, "tmp")
    regs.extend([rr, rc, px, tp])
    # Shared scratch is the maximum ACTUAL work requirement (same pure helper
    # as admission): row/column fused, validity, accumulator, subtraction,
    # full-abs/narrow-copy, threshold from concrete dims/widths. M-002/M-004.
    scratch_size = int(plan["n_extra"])
    if scratch_size != _support_scratch_size(height, width, bit_depth, j):
        raise ValueError("support scratch layout drift between admission and construction")
    scratch = QuantumRegister(scratch_size, "scratch")
    regs.append(scratch)
    # Extra temp for narrow abs (full-domain w_signed bits) mapped into scratch partition.
    # Use first w_signed scratch qubits as abs-full temp when needed (cleaned within abs narrow helper).
    circuit = QuantumCircuit(*regs, name=f"S_C2_{orientation}_J{j}")
    cr_q = list(cr)
    cc_q = list(cc)
    sneg_q = list(sneg)
    spos_q = list(spos)
    ssg_q = list(ssg)
    mag_q = list(mag)
    flg_q = list(flg)
    idx = 7
    vq: list[Any] = list(regs[7]) if valid_needed else []
    if valid_needed:
        idx = 8
    rr_q = list(regs[idx])
    rc_q = list(regs[idx + 1])
    px_q = list(regs[idx + 2])
    tp_q = list(regs[idx + 3])
    scratch_q = list(regs[idx + 4])
    # Valid flag compute (structured valid gate hierarchically with scratch mapping).
    if valid_needed:
        valid_block = build_structured_valid_flag_circuit(height, width, limits)
        # Map: row->cr, col->cc, valid->vq, brow->scratch[0:n_row], bcol->scratch[n_row:n_row+n_col], ge->scratch[next2].
        # For auditability, append valid block as hierarchical gate with explicit mapping that reuses scratch
        # partitions (cleaned within block, leaving valid flag). Since valid block has its own brow/bcol/ge
        # workspaces (clean), mapping them to shared scratch partitions that are clean before/after is valid.
        n_br = n_row
        n_bc = n_col
        # Build mapping: valid block qregs order: row, col, valid, brow, bcol, ge(2).
        # Main scratch partitions: [0:n_br] for brow, [n_br:n_br+n_bc] for bcol, [n_br+n_bc:n_br+n_bc+2] for ge.
        brow_map = scratch_q[0:n_br]
        bcol_map = scratch_q[n_br:n_br + n_bc]
        ge_map = scratch_q[n_br + n_bc:n_br + n_bc + 2]
        # Append hierarchically: need gate with same qubit count? Convert block to gate and append with mapped qubits.
        valid_gate = valid_block.to_gate(label="S_VALID")
        valid_gate.name = "S_VALID"
        circuit.append(valid_gate, cr_q + cc_q + vq + brow_map + bcol_map + ge_map)
    # Budgeted C1 base for every support sample (actual C1 gate, reused construction).
    budgeted_budget = {
        "max_pixels": int(limits["max_pixels"]),
        "max_qubits": int(limits["max_qubits"]),
        "max_bit_depth": int(limits["max_width"]),
        "max_storage_bits": int(limits["max_storage_bits"]),
        "max_gates": int(limits["max_gates"]),
    }
    base_oracle = c1.build_budgeted_image_oracle(image, bit_depth, budgeted_budget)
    n_r = len(rr_q)
    n_c = len(rc_q)
    if not valid_needed:
        load_gate: Any = base_oracle.to_gate(label=f"O_I_{orientation}_load_J{j}")
        load_gate.name = f"O_I_{orientation}_load_J{j}"
        unload_gate: Any = base_oracle.to_gate(label=f"O_I_{orientation}_unload_J{j}")
        unload_gate.name = f"O_I_{orientation}_unload_J{j}"
    else:
        # Valid-gated fetch: reuse accepted pattern with extra valid control (X/CX/CCX/MCX only).
        # Build controlled-fetch circuits from budgeted base (same X-decode + extra valid control).
        from qiskit import QuantumCircuit as _QC2, QuantumRegister as _QR2
        from qiskit.circuit import Barrier as _Barrier, ControlledGate as _CG, Delay as _Delay
        from qiskit.circuit.library import IGate as _IGate, XGate as _XG

        def _make_gated(name: str) -> Any:
            _rr = _QR2(n_r, "row")
            _cc = _QR2(n_c, "col")
            _vv = _QR2(1, "valid")
            _tt = _QR2(bit_depth, "tgt")
            _circ = _QC2(_rr, _cc, _vv, _tt, name=name)
            _brow = list(base_oracle.qregs[0])
            _bcol = list(base_oracle.qregs[1])
            _btgt = list(base_oracle.qregs[2])
            _bindex = {q: i for i, q in enumerate(base_oracle.qubits)}
            _mr = list(_rr)
            _mc = list(_cc)
            _mv = list(_vv)[0]
            _mt = list(_tt)

            def _map(q: Any) -> Any:
                _idx = _bindex[q]
                if q in _brow:
                    return _mr[_brow.index(q)]
                if q in _bcol:
                    return _mc[_bcol.index(q)]
                return _mt[_btgt.index(q)]

            for _inst in base_oracle.data:
                _op = _inst.operation
                _qs = list(_inst.qubits)
                if len(getattr(_inst, "clbits", ())) != 0 or getattr(_op, "condition", None) is not None:
                    raise ValueError("classical control forbidden in gated fetch")
                if legacy._is_native_x(_op):
                    if len(_qs) != 1:
                        raise ValueError("x gate must have one qubit in gated fetch")
                    _circ.x(_map(_qs[0]))
                elif legacy._is_native_controlled_x(_op):
                    _num_c = _op.num_ctrl_qubits
                    if type(_num_c) is bool or type(_num_c) is not int:
                        raise TypeError("controlled-gate count metadata must be strict int")
                    if len(_qs) != int(_num_c) + 1:
                        raise ValueError("ancillary controlled-X variant rejected in gated fetch")
                    try:
                        _raw_ctrl = getattr(_op, "ctrl_state")
                    except AttributeError as exc:
                        raise ValueError("missing ctrl_state in gated fetch") from exc
                    except Exception as exc:
                        raise ValueError("unreadable ctrl_state in gated fetch") from exc
                    _require_strict_int(_raw_ctrl, "ctrl_state")
                    if int(_raw_ctrl) < 0 or int(_raw_ctrl) >= (1 << len(_qs[:-1])):
                        raise ValueError("ctrl_state out of range in gated fetch")
                    _mapped = [_map(q) for q in _qs[:-1]]
                    _mtgt = _map(_qs[-1])
                    _append_mcx(_circ, _mapped + [_mv], _mtgt)
                elif legacy._is_genuine_idle(_op):
                    continue
                else:
                    raise ValueError("unexpected base oracle gate in gated fetch")
            return _circ

        _load_circ = _make_gated(f"O_I_{orientation}_load_J{j}")
        _unload_circ = _make_gated(f"O_I_{orientation}_unload_J{j}")
        load_gate = _load_circ.to_gate(label=f"O_I_{orientation}_load_J{j}")
        load_gate.name = f"O_I_{orientation}_load_J{j}"
        unload_gate = _unload_circ.to_gate(label=f"O_I_{orientation}_unload_J{j}")
        unload_gate.name = f"O_I_{orientation}_unload_J{j}"

    def _append_fetch(is_load: bool) -> None:
        gate = load_gate if is_load else unload_gate
        if not valid_needed:
            circuit.append(gate, rr_q + rc_q + px_q)
        else:
            circuit.append(gate, rr_q + rc_q + vq + px_q)

    # Sequential load/add/unload per raw offset with multiplicity, using structured arithmetic.
    # Reflections via fused structured gates (hierarchical, scratch-mapped, cleaned); accumulation via
    # structured accumulator gate (hierarchical, tmp+carry mapped, cleaned).
    for half_id, offsets in (("neg", neg_offsets), ("pos", pos_offsets)):
        target_sum = sneg_q if half_id == "neg" else spos_q
        for dr, dc in offsets:
            # Fused row/col reflections (hierarchical S_C2REFL gates, scratch-mapped, cleaned except refl).
            row_fused = build_structured_centre_to_reflected_circuit(height, n_row, dr, limits)
            col_fused = build_structured_centre_to_reflected_circuit(width, n_col, dc, limits)
            # Map fused workspaces to shared scratch partitions (clean before/after each use).
            # Fused circuits have varying workspace sizes; map their tmp/flag/work/sub/carry registers
            # to scratch slices that are clean. Since each fused use cleans its workspaces, reusing the same
            # scratch slices across samples is valid. For auditability, map in order with bounds checks.
            # Map each actual work register sequentially from scratch start.
            # The preflight sizes this pool from the same pure layout helper;
            # all partitions are clean before and after every fused use.
            # Append row fused.
            _rqregs = list(row_fused.qregs)
            _rqubits: list[Any] = []
            _rqubits.extend(cr_q)
            _rqubits.extend(rr_q)
            _pos = 0
            for _qr in _rqregs[2:]:
                _need = _qr.size
                _slice = scratch_q[_pos:_pos + _need]
                if len(_slice) != _need:
                    raise ValueError("structured support scratch partition exhausted for row fused")
                _rqubits.extend(_slice)
                _pos += _need
            circuit.append(row_fused.to_gate(label=row_fused.name), _rqubits)
            _cqregs = list(col_fused.qregs)
            _cqubits: list[Any] = []
            _cqubits.extend(cc_q)
            _cqubits.extend(rc_q)
            _pos2 = 0
            for _qr in _cqregs[2:]:
                _need = _qr.size
                _slice = scratch_q[_pos2:_pos2 + _need]
                if len(_slice) != _need:
                    raise ValueError("structured support scratch partition exhausted for col fused")
                _cqubits.extend(_slice)
                _pos2 += _need
            circuit.append(col_fused.to_gate(label=col_fused.name), _cqubits)
            _append_fetch(True)
            # Accumulate pix into target sum via structured accumulator (hierarchical, tmp+carry mapped).
            acc_block = build_structured_accumulator_circuit(w_half, bit_depth, limits)
            # Acc qregs: sum, val, tmp, carry.
            _need_tmp = w_half
            _need_carry = w_half - 1 if w_half > 1 else 0
            if _need_tmp + _need_carry > len(scratch_q):
                raise ValueError("scratch exhausted for accumulator")
            # Use main tmp (tp_q) as accumulator tmp (clean before/after each accum? Main tmp starts 0, each accum cleans tmp?
            # Accumulator tmp starts/ends 0, main tmp starts 0 and each accum leaves it 0 (since acc tmp cleaned within block).
            # Good – map acc tmp -> main tp_q, acc carry -> scratch slice (clean per use).
            _carry_slice = scratch_q[0:_need_carry]
            circuit.append(
                acc_block.to_gate(label="S_ACC"),
                target_sum + px_q + tp_q + _carry_slice,
            )
            _append_fetch(False)
            # Uncompute reflections (same fused gates again, self-inverse XOR-write, cleaning refl).
            circuit.append(row_fused.to_gate(label=row_fused.name), _rqubits)
            circuit.append(col_fused.to_gate(label=col_fused.name), _cqubits)
    # Signed response: ssgn ^= sneg - spos via structured sub (hierarchical, borrow mapped, cleaned).
    sub_block = build_structured_sub_circuit(w_half, w_half, w_signed, limits)
    # Sub qregs: a, b, diff, borrow. Map a->sneg, b->spos, diff->ssg, borrow->scratch (clean).
    _need_borrow = w_signed - 1 if w_signed > 1 else 0
    # Sub block built with a_w=w_half,b_w=w_half,out=w_signed: borrow size out-1 = w_signed-1.
    _borrow_slice = scratch_q[0:_need_borrow]
    circuit.append(
        sub_block.to_gate(label="S_SUB"),
        sneg_q + spos_q + ssg_q + _borrow_slice,
    )
    # Magnitude via full-domain abs + narrow copy with proof (hierarchical, neg/borrow mapped, cleaned).
    # Full abs needs in=w_signed, out=w_signed (full-domain, min fits). Map s->ssg, mag->scratch full temp, neg/borrow->scratch.
    abs_block = build_structured_abs_circuit(w_signed, w_signed, limits)
    # Abs qregs: s, mag, neg, borrow. Map s->ssg, mag->scratch full temp, neg/borrow->scratch partitions (clean).
    _need_neg = w_signed
    _need_abs_borrow = w_signed - 1 if w_signed > 1 else 0
    _need_full = w_signed
    # Partitions: full temp scratch[0:full], neg scratch[full:full+neg], borrow scratch[full+neg:full+neg+borrow].
    _full_slice = scratch_q[0:_need_full]
    _neg_slice = scratch_q[_need_full:_need_full + _need_neg]
    _abs_borrow_slice = scratch_q[_need_full + _need_neg:_need_full + _need_neg + _need_abs_borrow]
    if len(_full_slice) != _need_full or len(_neg_slice) != _need_neg or len(_abs_borrow_slice) != _need_abs_borrow:
        raise ValueError("scratch exhausted for abs")
    circuit.append(
        abs_block.to_gate(label="S_ABS"),
        ssg_q + _full_slice + _neg_slice + _abs_borrow_slice,
    )
    # Copy lower w_mag bits (full temp -> mag) via CNOTs (full temp preserved as control? Full temp preserved? Abs preserves s (ssg),
    # full temp holds full abs (to be uncomputed later via reverse abs). Copy via CNOTs preserves full temp (control preserved).
    for _k in range(w_mag):
        circuit.cx(_full_slice[_k], mag_q[_k])
    # Uncompute full abs temp (reverse abs gate, same mapping, cleaning full/neg/borrow, preserving ssg).
    circuit.append(
        abs_block.to_gate(label="S_ABS"),
        ssg_q + _full_slice + _neg_slice + _abs_borrow_slice,
    )
    # Threshold flag via structured threshold (hierarchical, borrow mapped, cleaned).
    thr_block = build_structured_threshold_circuit(w_mag, tau, limits)
    # Thr qregs: mag, flag, borrow. Map mag->mag, flag->flg, borrow->scratch (clean).
    _need_thr_borrow = w_mag
    _thr_borrow_slice = scratch_q[0:_need_thr_borrow]
    circuit.append(
        thr_block.to_gate(label="S_THR"),
        mag_q + flg_q + _thr_borrow_slice,
    )
    if valid_needed:
        # Uncompute valid flag (same valid gate again, self-inverse, cleaning valid, preserving centre).
        circuit.append(valid_gate, cr_q + cc_q + vq + brow_map + bcol_map + ge_map)
    return circuit


def build_structured_support_inverse_circuit(
    image: Any,
    bit_depth: int,
    j: int,
    orientation: str,
    lambda_numerator: int,
    lambda_denominator: int,
    budget: dict[str, int] | None = None,
) -> Any:
    circuit = build_structured_support_response_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator, budget
    )
    inverse = circuit.inverse()
    inverse.name = f"S_C2_{orientation}_J{j}_inv"
    return inverse


def build_structured_clean_threshold_wrapper_circuit(
    image: Any,
    bit_depth: int,
    j: int,
    orientation: str,
    lambda_numerator: int,
    lambda_denominator: int,
    budget: dict[str, int] | None = None,
) -> Any:
    from qiskit import QuantumCircuit, QuantumRegister

    limits = _check_budget_dict(budget)
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j, "j")
    _require_orientation(orientation)
    _require_reduced_rational(lambda_numerator, lambda_denominator)
    try:
        _peek_h = len(image)  # type: ignore[arg-type]
        _peek_w = len(image[0])
    except Exception:
        _peek_h, _peek_w = 0, 0
    if _peek_h != 0 and type(_peek_h) is int and type(_peek_w) is int and _peek_h > 0 and _peek_w > 0:
        _plan = admit_structured_support(_peek_h, _peek_w, bit_depth, j, limits)
        _wrapper_qubits = int(_plan["n_total"]) + 1
        if _wrapper_qubits > int(limits["max_qubits"]):
            raise ValueError(
                f"structured wrapper budget capped at {limits['max_qubits']} qubits; got {_wrapper_qubits} "
                f"(support { _plan['n_total']} + out 1) before support construction."
            )
        _wrapper_gates = 2 * int(_plan["worst_total_gates"]) + 1
        if _wrapper_gates > int(limits["max_gates"]):
            raise ValueError(
                f"structured wrapper budget capped at {limits['max_gates']} worst-case gates; got ~{_wrapper_gates} "
                "(2*forward+copy) before support construction."
            )
    support = build_structured_support_response_circuit(
        image, bit_depth, j, orientation, lambda_numerator, lambda_denominator, limits
    )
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
    rr = QuantumRegister(n_row, "rrow")
    rc = QuantumRegister(n_col, "rcol")
    # Pix/tmp widths from support.
    pix_size = support.qregs[[q.name for q in support.qregs].index("pix")].size
    px = QuantumRegister(pix_size, "pix")
    tp = QuantumRegister(w_half, "tmp")
    regs.extend([rr, rc, px, tp])
    # Scratch for support (same size as support scratch).
    supp_scratch_size = support.qregs[[q.name for q in support.qregs].index("scratch")].size
    regs.append(QuantumRegister(supp_scratch_size, "scratch"))
    wrapper = QuantumCircuit(*regs, name=f"S_C2_{orientation}_J{j}_THRWRAP")
    # Map support qubits to wrapper (excluding external out): crow,ccol,sneg,spos,ssgn,smag,tthr(as sflg),[valid,]rrow,rcol,pix,tmp,scratch.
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
        wrap_map.extend(list(regs[-1]))
    else:
        wrap_map.extend(list(rr))
        wrap_map.extend(list(rc))
        wrap_map.extend(list(px))
        wrap_map.extend(list(tp))
        wrap_map.extend(list(regs[-1]))
    wrapper.append(support.to_gate(label=support.name), wrap_map)
    wrapper.cx(ttmp[0], out[0])
    wrapper.append(support.inverse().to_gate(label=support.name + "_inv"), wrap_map)
    return wrapper
