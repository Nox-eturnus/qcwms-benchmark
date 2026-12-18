"""Phase C1 image-oracle interface (QUANTUM-EXACT).

Two distinct interfaces are provided and must not be conflated.

1. Explicit small-image QROM (build_image_oracle and helpers).  A
   reusable Qiskit circuit implements the coherent XOR load

       O_I applied to |r, c, y> gives |r, c, y XOR I(r, c)> for valid (r, c)
       O_I applied to invalid codes acts as identity on address and target

   for every computational-basis target y.  Invalid binary address
   encodings load zero, preserve address and target, and are never
   reflected or wrapped into valid locations.  The construction uses only
   X and multi-controlled X gates, no work qubits, no reset,
   no measurement, and no opaque classical lookup.  It is an explicit
   circuit for exact tiny tests, not universal QRAM and not hardware.

2. Abstract counted oracle (CountedImageOracle).  A shape-only
   query counter requires no image table and allocates no statevector.
   Every forward and inverse application is charged explicitly, including
   all-zero conceptual images.  It is the interface for theorem and
   resource analysis at dimensions where explicit circuits are infeasible.

Mathematical authority is algorithm_spec.md input models IM-0 and IM-1
plus the B1 input domain.  Accounting conventions follow
quantum_baseline_specifications.md: classical table construction,
quantum state preparation, oracle applications, logical gates, decomposed
resources, and inverse costs are reported separately, and unknown hardware
costs stay UNKNOWN, never zero.  Phases C2 through C7 are out of scope
and are not implemented here.

Register layout (explicit interface):

- row register R with n_row = addr_width(H) qubits.
- col register C with n_col = addr_width(W) qubits.
- target register Y with n_target = bit_depth qubits.
- Total n_row + n_col + bit_depth qubits in that order.
- Every register is little-endian: qubit index 0 in the register is
  the least-significant bit.  Qiskit statevector bit j is circuit
  qubit j.  Basis index s = r_code + c_code * 2**n_row
  + y * 2**(n_row + n_col).
- Singleton axes use one address qubit.  For H == 1 the only valid
  row code is 0 and code 1 is invalid (identity); likewise for W == 1.
State preparation from zero:

- build_image_state_preparation prepares the normalized
  amplitude-encoded address state sum of I(r, c) times |r, c> over valid
  locations divided by norm, with norm = sqrt(sum of I squared) computed
  by max-scaled stable summation.  Invalid binary encodings have
  amplitude zero (padding).  Valid locations with intensity zero also
  have amplitude zero.  An all-zero image has no normalized state and
  raises ValueError (preparation unavailable, never free).
- The logical circuit holds one unitary state_preparation instruction
  (Isometry synthesis, decomposing to u/cx); it contains no initialize,
  reset, measurement, or opaque lookup, and inverse() cleans up exactly.
  Classical precomputation of amplitudes from the validated table is
  classical table-construction cost, never an oracle query.
- build_inverse_state_preparation_circuit returns that unitary inverse.
  build_uniform_address_preparation applies H to every address
  qubit (uniform over valid and invalid encodings).  One subsequent
  oracle application creates address-intensity entanglement; see the
  runnable examples in c1_image_oracle.md.

Explicit-construction cap:

- MAX_EXPLICIT_PIXELS = 16, MAX_EXPLICIT_QUBITS = 14, and
  MAX_EXPLICIT_BIT_DEPTH = 32 bound explicit circuit and
  amplitude-vector construction only.  Shape, qubit, and bit-depth
  totals are preflighted before any pixel is copied or any 1 << b
  range bound is formed; any exceeded bound triggers ValueError naming
  CountedImageOracle.  The cap keeps tiny truth-table and statevector
  tests feasible.  The abstract CountedImageOracle has no cap on shape
  or bit depth and remains usable for large dimensions (for example
  1024 x 1024, or bit depth 601) without allocation.
- No B6 evidence is consumed here, so no phase_b_readiness
  restriction applies.  No hardware, universal-QRAM, or end-to-end
  speedup claim is made.
Public API:

    addr_width(length)
    register_layout(height, width, bit_depth)
    build_classical_table(image, bit_depth)
    oracle_classical_value(image, bit_depth, r_code, c_code)
    build_image_oracle(image, bit_depth)
    image_oracle_gate(image, bit_depth)
    build_inverse_oracle_circuit(image, bit_depth)
    build_image_state_preparation(image, bit_depth)
    build_inverse_state_preparation_circuit(image, bit_depth)
    image_state_preparation_info(image, bit_depth)
    build_uniform_address_preparation(height, width)
    logical_gate_counts(circuit)
    transpiled_resources(circuit)
    oracle_resource_summary(image, bit_depth)
    CountedImageOracle
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "MAX_EXPLICIT_PIXELS",
    "MAX_EXPLICIT_QUBITS",
    "MAX_EXPLICIT_BIT_DEPTH",
    "MAX_BUDGETED_PIXELS",
    "MAX_BUDGETED_QUBITS",
    "MAX_BUDGETED_BIT_DEPTH",
    "MAX_BUDGETED_STORAGE_BITS",
    "MAX_BUDGETED_GATES",
    "CountedImageOracle",
    "addr_width",
    "register_layout",
    "build_classical_table",
    "oracle_classical_value",
    "build_image_oracle",
    "image_oracle_gate",
    "build_inverse_oracle_circuit",
    "build_budgeted_image_oracle",
    "budgeted_image_oracle_gate",
    "build_budgeted_inverse_oracle_circuit",
    "budgeted_oracle_resource_summary",
    "default_budgeted_limits",
    "build_image_state_preparation",
    "build_inverse_state_preparation_circuit",
    "image_state_preparation_info",
    "build_uniform_address_preparation",
    "logical_gate_counts",
    "transpiled_resources",
    "oracle_resource_summary",
]


MAX_EXPLICIT_PIXELS = 16
MAX_EXPLICIT_QUBITS = 14
MAX_EXPLICIT_BIT_DEPTH = 32
MAX_BUDGETED_PIXELS = 512
MAX_BUDGETED_QUBITS = 32
MAX_BUDGETED_BIT_DEPTH = 32
MAX_BUDGETED_STORAGE_BITS = 8192
MAX_BUDGETED_GATES = 8192

_UNKNOWN = "UNKNOWN"
_UNAVAILABLE = "UNAVAILABLE"


def _require_strict_int(value: Any, label: str) -> int:
    """Return value if it is exactly int (booleans rejected)."""
    if type(value) is not int:
        raise TypeError(
            f"{label} must be an integer (booleans and non-integers rejected); "
            f"got {type(value).__name__}"
        )
    return value


def _require_bit_depth(value: Any) -> int:
    _require_strict_int(value, "bit_depth")
    if value < 1:
        raise ValueError(f"bit_depth must be a positive integer; got {value}")
    return value


def _require_axis_length(value: Any, label: str) -> int:
    _require_strict_int(value, label)
    if value < 1:
        raise ValueError(f"{label} must be a positive integer; got {value}")
    return value


def _check_explicit_bit_depth(bit_depth: int) -> int:
    """Require bit_depth within the explicit-construction bound.

    The explicit helpers copy pixel tables, form ``1 << b`` range bounds,
    and convert intensity sums to floats, so an explicit bit-depth bound
    ``MAX_EXPLICIT_BIT_DEPTH`` is enforced before any large integer
    allocation.  The abstract ``CountedImageOracle`` never calls this
    helper and remains usable for arbitrarily large bit depths.
    """
    _require_bit_depth(bit_depth)
    if bit_depth > MAX_EXPLICIT_BIT_DEPTH:
        raise ValueError(
            f"explicit C1 construction capped at bit depth "
            f"{MAX_EXPLICIT_BIT_DEPTH}; got b={bit_depth}. "
            "Use CountedImageOracle for large-dimension analysis."
        )
    return bit_depth


def _preflight_explicit_shape(image: Any, bit_depth: int, address_only: bool) -> None:
    """Reject oversized explicit construction before copying any pixels.

    Peeks at ``len(image)`` and ``len(image[0])`` only, computes the
    address widths and qubit totals with ``addr_width``, and raises
    ``ValueError`` when the pixel or qubit cap is exceeded.  Malformed
    inputs that cannot be peeked at are left for the full ``_validate_image``
    domain check, which raises the precise ``TypeError``/``ValueError``.
    """
    try:
        height = len(image)  # type: ignore[arg-type]
        first_row = image[0]
        width = len(first_row)
    except Exception:
        return
    if type(height) is not int or type(width) is not int:
        return
    if height < 1 or width < 1:
        return
    try:
        n_row = addr_width(height)
        n_col = addr_width(width)
    except (TypeError, ValueError):
        return
    if height * width > MAX_EXPLICIT_PIXELS:
        raise ValueError(
            f"explicit C1 construction capped at {MAX_EXPLICIT_PIXELS} pixels; "
            f"got {height}x{width}={height * width}. "
            "Use CountedImageOracle for large-dimension analysis."
        )
    n_total = n_row + n_col if address_only else n_row + n_col + bit_depth
    if n_total > MAX_EXPLICIT_QUBITS:
        raise ValueError(
            f"explicit C1 construction capped at {MAX_EXPLICIT_QUBITS} qubits; "
            f"got {n_total}. Use CountedImageOracle for large-dimension analysis."
        )


def _stable_norm(rows: list[list[int]]) -> tuple[int, float]:
    """Return exact integer sum-of-squares and stably computed norm.

    The norm is computed by scaling with the maximum absolute intensity
    so that no intermediate float conversion can overflow, even for
    intensities near the explicit bit-depth bound.  The exact integer
    ``sum_sq`` is preserved for reporting alongside the float ``norm``.
    """
    from math import fsum, sqrt

    total_sq = 0
    peak = 0
    for row in rows:
        for value in row:
            total_sq += value * value
            if value > peak:
                peak = value
    if total_sq == 0:
        return 0, 0.0
    scaled = fsum((float(value) / float(peak)) ** 2 for row in rows for value in row)
    return total_sq, float(peak) * sqrt(scaled)


def addr_width(length: int) -> int:
    """Return max(1, ceil(log2(length))) for axis length length.

    Args:
        length: Axis length L >= 1 as a strict integer.

    Returns:
        Number of address qubits (at least one, so singleton axes keep
        one qubit with exactly one valid code 0).

    Raises:
        TypeError: If length is not exactly int.
        ValueError: If length is less than one.
    """
    _require_axis_length(length, "length")
    if length == 1:
        return 1
    return (length - 1).bit_length()


def register_layout(height: int, width: int, bit_depth: int) -> dict[str, Any]:
    """Describe the explicit C1 register layout.

    Args:
        height: Image height H >= 1 (strict integer).
        width: Image width W >= 1 (strict integer).
        bit_depth: Bit depth b >= 1 (strict integer).

    Returns:
        Mapping with n_row, n_col, n_target, n_total, order
        ((row, col, target)), endianness
        (little-endian per register, qubit 0 is LSB), and the
        numbers of valid and invalid binary address encodings.
    """
    _require_axis_length(height, "height")
    _require_axis_length(width, "width")
    _require_bit_depth(bit_depth)
    n_row = addr_width(height)
    n_col = addr_width(width)
    n_target = bit_depth
    encodings = (1 << n_row) * (1 << n_col)
    valid = height * width
    return {
        "n_row": n_row,
        "n_col": n_col,
        "n_target": n_target,
        "n_total": n_row + n_col + n_target,
        "order": ("row", "col", "target"),
        "endianness": "little-endian per register, qubit 0 is LSB",
        "height": height,
        "width": width,
        "bit_depth": bit_depth,
        "num_valid_addresses": valid,
        "num_address_encodings": encodings,
        "num_invalid_encodings": encodings - valid,
    }


def _validate_image(image: Any, bit_depth: int) -> tuple[list[list[int]], int, int]:
    """Validate the B1 image domain and return a normalised copy plus shape.

    The domain is a nonempty rectangular nested list or tuple of strict
    Python integers (booleans rejected), each in [0, 2**b - 1].
    Malformed shapes, floats, booleans, negatives, and values above the
    declared bit depth raise; invalid input is never coerced, clipped,
    or wrapped.  Bit depths above MAX_EXPLICIT_BIT_DEPTH are rejected
    before the ``1 << b`` range bound is formed, so no huge integer is
    allocated on any explicit path.
    """
    _check_explicit_bit_depth(bit_depth)
    if isinstance(image, (str, bytes, bytearray)):
        raise TypeError("image must be a nonempty rectangular sequence of rows")
    if not isinstance(image, (list, tuple)):
        raise TypeError("image must be a nonempty rectangular sequence of rows")
    if len(image) == 0:
        raise ValueError("image must contain at least one row")
    normalised: list[list[int]] = []
    width: int | None = None
    maximum = (1 << bit_depth) - 1
    for row_index, row in enumerate(image):
        if isinstance(row, (str, bytes, bytearray)):
            raise TypeError(f"image row {row_index} must be a sequence of integers")
        if not isinstance(row, (list, tuple)):
            raise TypeError(f"image row {row_index} must be a sequence of integers")
        if len(row) == 0:
            raise ValueError(f"image row {row_index} must contain at least one sample")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                "image must be rectangular; "
                f"row 0 has width {width} but row {row_index} has width {len(row)}"
            )
        clean_row: list[int] = []
        for column_index, sample in enumerate(row):
            if type(sample) is not int:
                raise TypeError(
                    f"image sample at ({row_index},{column_index}) must be an "
                    f"integer (booleans and floats rejected); got {type(sample).__name__}"
                )
            if sample < 0 or sample > maximum:
                raise ValueError(
                    f"image sample at ({row_index},{column_index})={sample} "
                    f"outside declared bit-depth range [0, {maximum}] for b={bit_depth}"
                )
            clean_row.append(sample)
        normalised.append(clean_row)
    assert width is not None
    return normalised, len(normalised), width


def _check_explicit_cap(height: int, width: int, n_total: int) -> None:
    """Raise before large allocation when the explicit cap is exceeded."""
    if height * width > MAX_EXPLICIT_PIXELS:
        raise ValueError(
            f"explicit C1 construction capped at {MAX_EXPLICIT_PIXELS} pixels; "
            f"got {height}x{width}={height * width}. "
            "Use CountedImageOracle for large-dimension analysis." 
        )
    if n_total > MAX_EXPLICIT_QUBITS:
        raise ValueError(
            f"explicit C1 construction capped at {MAX_EXPLICIT_QUBITS} qubits; "
            f"got {n_total}. Use CountedImageOracle for large-dimension analysis." 
        )


def build_classical_table(image: Any, bit_depth: int) -> dict[str, Any]:
    """Build the validated classical image table (classical cost only).

    Args:
        image: Nonempty rectangular nested list or tuple of strict integers.
        bit_depth: Positive strict integer bit depth.

    Returns:
        Mapping with a deep list-of-lists pixels copy, height,
        width, bit_depth, and num_pixels.  Table construction
        is classical preprocessing; it is never an oracle query.
    """
    _require_bit_depth(bit_depth)
    rows, height, width = _validate_image(image, bit_depth)
    return {
        "pixels": rows,
        "height": height,
        "width": width,
        "bit_depth": bit_depth,
        "num_pixels": height * width,
    }


def oracle_classical_value(image: Any, bit_depth: int, r_code: int, c_code: int) -> int:
    """Return the classical oracle value for a binary address encoding.

    Valid encodings return the stored intensity; invalid encodings
    return zero.  This is the classical truth function of the explicit
    oracle, used by callers that need a reference value.  Tests compute
    expectations independently from raw image lists.

    Raises:
        TypeError: For non-strict-integer codes or invalid image domain.
        ValueError: For negative codes or out-of-domain images.
    """
    _require_bit_depth(bit_depth)
    _require_strict_int(r_code, "r_code")
    _require_strict_int(c_code, "c_code")
    if r_code < 0 or c_code < 0:
        raise ValueError("address codes must be nonnegative integers")
    rows, height, width = _validate_image(image, bit_depth)
    if r_code >= height or c_code >= width:
        return 0
    return rows[r_code][c_code]


def build_image_oracle(image: Any, bit_depth: int):
    """Build the explicit coherent XOR-load oracle circuit.

    The returned QuantumCircuit has row (n_row), col
    (n_col), and target (bit_depth) registers in that order,
    all little-endian.  For each valid address with nonzero intensity,
    one multi-controlled X per set target bit loads
    y to y XOR I(r, c).  Valid zero-intensity addresses and invalid
    encodings carry no gates and act as identity.  The circuit holds no
    work qubits, no reset, no measurement, and no opaque lookup.

    Raises:
        TypeError: For B1-domain violations.
        ValueError: For B1-domain violations or when the explicit cap
            (MAX_EXPLICIT_PIXELS pixels, MAX_EXPLICIT_QUBITS qubits,
            or MAX_EXPLICIT_BIT_DEPTH bit depth) is exceeded.  Shape and
            qubit totals are preflighted before any pixel is copied.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _check_explicit_bit_depth(bit_depth)
    _preflight_explicit_shape(image, bit_depth, address_only=False)
    rows, height, width = _validate_image(image, bit_depth)
    layout = register_layout(height, width, bit_depth)
    n_row = layout["n_row"]
    n_col = layout["n_col"]
    n_target = layout["n_target"]
    _check_explicit_cap(height, width, layout["n_total"])
    row_reg = QuantumRegister(n_row, "row")
    col_reg = QuantumRegister(n_col, "col")
    tgt_reg = QuantumRegister(n_target, "tgt")
    circuit = QuantumCircuit(row_reg, col_reg, tgt_reg, name="O_I")
    controls = list(row_reg) + list(col_reg)
    for r in range(height):
        row_bits = [(r >> j) & 1 for j in range(n_row)]
        for c in range(width):
            value = rows[r][c]
            if value == 0:
                continue
            col_bits = [(c >> j) & 1 for j in range(n_col)]
            pattern = row_bits + col_bits
            zeros = [q for q, bit in zip(controls, pattern) if bit == 0]
            for qubit in zeros:
                circuit.x(qubit)
            for k in range(n_target):
                if (value >> k) & 1:
                    if len(controls) == 1:
                        circuit.cx(controls[0], tgt_reg[k])
                    elif len(controls) == 2:
                        circuit.ccx(controls[0], controls[1], tgt_reg[k])
                    else:
                        circuit.mcx(controls, tgt_reg[k])
            for qubit in zeros:
                circuit.x(qubit)
    return circuit


def image_oracle_gate(image: Any, bit_depth: int):
    """Return the explicit oracle as a reusable Gate.

    The gate has n_row + n_col + bit_depth qubits with the same
    little-endian row, col, and target ordering as build_image_oracle and
    may be appended to any compatible circuit.  Inverse cost equals
    forward cost because every constituent X and controlled X is
    self-inverse.
    """
    return build_image_oracle(image, bit_depth).to_gate(label="O_I")


def build_inverse_oracle_circuit(image: Any, bit_depth: int):
    """Return the explicit inverse oracle circuit.

    The XOR load is self-inverse, so the inverse applies the same
    permutation.  The returned circuit is
    build_image_oracle(...).inverse() with an explicit O_I_inv
    name.  Forward and inverse applications are counted as distinct
    query events even though their gate counts agree.
    """
    circuit = build_image_oracle(image, bit_depth)
    inverse = circuit.inverse()
    inverse.name = "O_I_inv"
    return inverse


def default_budgeted_limits() -> dict[str, int]:
    """Return the default explicit budgeted limits for larger software tables.

    Defaults admit registered 8-bit 8x8/16x16 tables and the 17x19
    demonstration shape (323 pixels, 18 oracle qubits, 2584 storage
    bits, worst-case 2584 value-bit gates plus 3948 decoder X gates)
    while remaining bounded.
    Exceeding any limit raises a clear error; finite resources are
    never pretended to be unlimited.
    """
    return {
        "max_pixels": MAX_BUDGETED_PIXELS,
        "max_qubits": MAX_BUDGETED_QUBITS,
        "max_bit_depth": MAX_BUDGETED_BIT_DEPTH,
        "max_storage_bits": MAX_BUDGETED_STORAGE_BITS,
        "max_gates": MAX_BUDGETED_GATES,
    }


def _budgeted_qrom_shape_gate_bound(height: int, width: int, bit_depth: int) -> int:
    """Exact all-one-data decoder-X and value-bit gate count, O(log shape).

    Applied only after shape/qubit/storage admission; no image copy, circuit
    allocation or per-pixel enumeration is needed. Singleton address bits
    remain charged. Zero-valued pixels can only reduce the actual count.
    """
    def zero_bits(length: int, address_width: int) -> int:
        ones = sum((length // (1 << (k + 1))) * (1 << k) +
                   max(0, length % (1 << (k + 1)) - (1 << k))
                   for k in range(address_width))
        return length * address_width - ones

    return 2 * (width * zero_bits(height, addr_width(height)) +
                height * zero_bits(width, addr_width(width))) + height * width * bit_depth


def _preflight_budgeted_shape(image: Any, bit_depth: int, budget: dict[str, int] | None) -> tuple[int, int, dict[str, int]]:
    """Peek at shape only and admit budgeted construction before any copy.

    Computes address widths and exact worst-data totals
    (pixels, qubits, storage bits, decoder X plus value-bit gates)
    from len() only, without copying pixels or forming 1<<b bounds.
    Malformed inputs that cannot be peeked at are left for full domain
    validation.  Exceeding the explicit budget raises ValueError;
    no silent fallback to analytic-only occurs.
    """
    limits = default_budgeted_limits() if budget is None else dict(budget)
    for key in ("max_pixels", "max_qubits", "max_bit_depth", "max_storage_bits", "max_gates"):
        value = limits.get(key)
        if type(value) is not int or value < 1:
            raise ValueError(f"budget {key} must be a positive integer; got {value!r}")
    _require_bit_depth(bit_depth)
    if bit_depth > int(limits["max_bit_depth"]):
        raise ValueError(
            f"budgeted C1 construction capped at bit depth {limits['max_bit_depth']}; "
            f"got b={bit_depth}. Exceeding the budget raises; no fallback occurs."
        )
    if bit_depth > MAX_EXPLICIT_BIT_DEPTH:
        raise ValueError(
            f"explicit C1 construction capped at bit depth {MAX_EXPLICIT_BIT_DEPTH}; "
            f"got b={bit_depth}. Use CountedImageOracle for large-dimension analysis."
        )
    try:
        height = len(image)  # type: ignore[arg-type]
        first_row = image[0]
        width = len(first_row)
    except Exception:
        return (0, 0, limits)
    if type(height) is not int or type(width) is not int:
        return (0, 0, limits)
    if height < 1 or width < 1:
        return (0, 0, limits)
    try:
        n_row = addr_width(height)
        n_col = addr_width(width)
    except (TypeError, ValueError):
        return (0, 0, limits)
    n_total = n_row + n_col + bit_depth
    num_pixels = height * width
    storage_bits = num_pixels * bit_depth
    if num_pixels > int(limits["max_pixels"]):
        raise ValueError(
            f"budgeted C1 construction capped at {limits['max_pixels']} pixels; "
            f"got {height}x{width}={num_pixels}. Exceeding the budget raises; "
            "no silent fallback, truncation, or lambda change occurs."
        )
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"budgeted C1 construction capped at {limits['max_qubits']} qubits; "
            f"got {n_total}. Exceeding the budget raises; no fallback occurs."
        )
    if storage_bits > int(limits["max_storage_bits"]):
        raise ValueError(
            f"budgeted C1 construction capped at {limits['max_storage_bits']} storage bits; "
            f"got {storage_bits}. Exceeding the budget raises."
        )
    worst_gates = _budgeted_qrom_shape_gate_bound(height, width, bit_depth)
    if worst_gates > int(limits["max_gates"]):
        raise ValueError(
            f"budgeted C1 construction capped at {limits['max_gates']} worst-case gates; "
            f"got {worst_gates}. Exceeding the budget raises."
        )
    return (height, width, limits)


def build_budgeted_image_oracle(image: Any, bit_depth: int, budget: dict[str, int] | None = None):
    """Build an explicitly budgeted coherent XOR-load oracle circuit.

    Reuses the accepted C1 XOR-load construction (one multi-controlled
    X per set target bit for each valid nonzero address, X flips around
    zero address controls, no work qubits, no reset/measurement/opaque
    lookup, only X/CX/CCX/MCX), not an independent C2 pixel enumerator.
    Invalid encodings load zero, preserve address/target, and are never
    reflected into validity.  Arbitrary target contents are supported
    (y -> y XOR I).  The XOR load is self-inverse; forward/inverse
    applications are distinct queries with equal gates but separately
    counted costs and no work leakage.

    Args:
        image: B1-domain image (nonempty rectangular strict ints).
        bit_depth: Positive strict integer bit depth.
        budget: Optional mapping with max_pixels/max_qubits/
            max_bit_depth/max_storage_bits/max_gates.  Defaults admit
            registered 8x8/16x16 and 17x19 at b=8.  All combined totals
            are preflighted before any pixel copy.

    Raises:
        TypeError: For B1-domain violations or non-dict budget.
        ValueError: For B1-domain violations or when the explicit
            budget is exceeded.  Huge dimensions fail fast.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    if budget is not None and not isinstance(budget, dict):
        raise TypeError(f"budget must be a dict or None; got {type(budget).__name__}")
    peek_h, peek_w, limits = _preflight_budgeted_shape(image, bit_depth, budget)
    rows, height, width = _validate_image(image, bit_depth)
    layout = register_layout(height, width, bit_depth)
    n_row = layout["n_row"]
    n_col = layout["n_col"]
    n_target = layout["n_target"]
    n_total = layout["n_total"]
    num_pixels = height * width
    if num_pixels > int(limits["max_pixels"]):
        raise ValueError(
            f"budgeted C1 construction capped at {limits['max_pixels']} pixels; got {num_pixels}."
        )
    if n_total > int(limits["max_qubits"]):
        raise ValueError(
            f"budgeted C1 construction capped at {limits['max_qubits']} qubits; got {n_total}."
        )
    if num_pixels * bit_depth > int(limits["max_storage_bits"]):
        raise ValueError("budgeted C1 storage-bit budget exceeded.")
    # Recheck the same exact all-one-data bound after domain validation.
    if _budgeted_qrom_shape_gate_bound(height, width, bit_depth) > int(limits["max_gates"]):
        raise ValueError("budgeted C1 worst-case gate budget exceeded.")
    row_reg = QuantumRegister(n_row, "row")
    col_reg = QuantumRegister(n_col, "col")
    tgt_reg = QuantumRegister(n_target, "tgt")
    circuit = QuantumCircuit(row_reg, col_reg, tgt_reg, name="O_I_BUDGET")
    controls = list(row_reg) + list(col_reg)
    for r in range(height):
        row_bits = [(r >> j) & 1 for j in range(n_row)]
        for c in range(width):
            value = rows[r][c]
            if value == 0:
                continue
            col_bits = [(c >> j) & 1 for j in range(n_col)]
            pattern = row_bits + col_bits
            zeros = [q for q, bit in zip(controls, pattern) if bit == 0]
            for qubit in zeros:
                circuit.x(qubit)
            for k in range(n_target):
                if (value >> k) & 1:
                    if len(controls) == 1:
                        circuit.cx(controls[0], tgt_reg[k])
                    elif len(controls) == 2:
                        circuit.ccx(controls[0], controls[1], tgt_reg[k])
                    else:
                        circuit.mcx(controls, tgt_reg[k])
            for qubit in zeros:
                circuit.x(qubit)
    return circuit


def budgeted_image_oracle_gate(image: Any, bit_depth: int, budget: dict[str, int] | None = None):
    """Return the budgeted oracle as a reusable Gate labelled O_I_BUDGET."""
    return build_budgeted_image_oracle(image, bit_depth, budget).to_gate(label="O_I_BUDGET")


def build_budgeted_inverse_oracle_circuit(image: Any, bit_depth: int, budget: dict[str, int] | None = None):
    """Return the budgeted inverse oracle circuit (self-inverse XOR load)."""
    circuit = build_budgeted_image_oracle(image, bit_depth, budget)
    inverse = circuit.inverse()
    inverse.name = "O_I_BUDGET_inv"
    return inverse


def budgeted_oracle_resource_summary(image: Any, bit_depth: int, budget: dict[str, int] | None = None) -> dict[str, Any]:
    """Summarize budgeted C1 costs with categories kept distinct.

    Classical table/storage/loading/construction, oracle applications
    (forward/inverse separately), logical gates, decomposed resources
    (or NOT_RUN_BUDGET when transpilation exceeds admission), and
    hardware UNKNOWN are reported separately.  Preparation is never a
    query.  No silent fallback occurs.
    """
    limits = default_budgeted_limits() if budget is None else dict(budget)
    peek_h, peek_w, _ = _preflight_budgeted_shape(image, bit_depth, limits)
    table = build_classical_table(image, bit_depth)
    height = table["height"]
    width = table["width"]
    layout = register_layout(height, width, bit_depth)
    oracle = build_budgeted_image_oracle(image, bit_depth, limits)
    inverse = build_budgeted_inverse_oracle_circuit(image, bit_depth, limits)
    logical = logical_gate_counts(oracle)
    logical_inv = logical_gate_counts(inverse)
    total_gates = int(sum(logical.values()))
    num_qubits = int(oracle.num_qubits)
    transpiled: dict[str, Any]
    transpiled_inv: dict[str, Any]
    if num_qubits > 20 or total_gates > 2000:
        transpiled = {"status": "NOT_RUN_BUDGET", "bound": f"qubits={num_qubits},gates={total_gates}"}
        transpiled_inv = {"status": "NOT_RUN_BUDGET", "bound": f"qubits={num_qubits},gates={total_gates}"}
    else:
        transpiled = transpiled_resources(oracle)
        transpiled_inv = transpiled_resources(inverse)
    return {
        "classical_table": {
            "num_pixels": table["num_pixels"],
            "height": height,
            "width": width,
            "bit_depth": bit_depth,
            "table_entries": table["num_pixels"],
            "storage_bits": table["num_pixels"] * bit_depth,
            "loading_operations": table["num_pixels"],
            "construction": "explicit budgeted XOR-load (classical copy, not a query)",
        },
        "layout": layout,
        "budget": limits,
        "logical_counts": logical,
        "logical_counts_inverse": logical_inv,
        "transpiled": transpiled,
        "transpiled_inverse": transpiled_inv,
        "forward_cost": {"oracle_applications": 1},
        "inverse_cost": {"oracle_applications": 1},
        "hardware_two_qubit_cost": _UNKNOWN,
        "hardware_depth_cost": _UNKNOWN,
        "note": (
            "Budgeted explicit QROM reuses accepted XOR-load construction; "
            "classical table/loading/storage, oracle applications, logical "
            "and decomposed resources, and inverse costs are distinct. "
            "Unknown hardware stays UNKNOWN. Budget exceedance raises."
        ),
    }


def image_state_preparation_info(image: Any, bit_depth: int) -> dict[str, Any]:
    """Describe preparation support, normalization, and padding.

    Returns:
        Mapping with height, width, n_row, n_col,
        num_address_qubits, num_address_encodings,
        num_valid_addresses, num_invalid_padding (invalid binary
        encodings with amplitude zero), support_size (valid locations
        with nonzero intensity), sum_sq, norm, and all_zero.
        An all-zero image is reported with all_zero True and
        norm 0.0 (the builder itself raises because no normalized
        state exists).  The norm uses max-scaled summation so no float
        conversion can overflow for in-cap intensities.
    """
    _require_bit_depth(bit_depth)
    rows, height, width = _validate_image(image, bit_depth)
    layout = register_layout(height, width, bit_depth)
    support = 0
    for r in range(height):
        for c in range(width):
            if rows[r][c] != 0:
                support += 1
    total_sq, norm = _stable_norm(rows)
    return {
        "height": height,
        "width": width,
        "n_row": layout["n_row"],
        "n_col": layout["n_col"],
        "num_address_qubits": layout["n_row"] + layout["n_col"],
        "num_address_encodings": layout["num_address_encodings"],
        "num_valid_addresses": height * width,
        "num_invalid_padding": layout["num_invalid_encodings"],
        "support_size": support,
        "sum_sq": total_sq,
        "norm": norm,
        "all_zero": total_sq == 0,
    }


def build_image_state_preparation(image: Any, bit_depth: int):
    """Prepare the normalized amplitude-encoded image state from zero.

    The circuit acts on n_row + n_col address qubits (row then col,
    little-endian) and prepares the sum over valid locations of
    I(r, c) times |r, c> divided by norm.  Invalid encodings carry
    amplitude zero.  Amplitudes are classically precomputed from the
    validated table (classical cost, not an oracle query).  The logical
    circuit holds a single unitary state_preparation instruction
    (Isometry synthesis); it decomposes to u/cx with no initialize,
    reset, measurement, or opaque lookup, and its inverse() cleans up
    exactly.  Shape and qubit totals are preflighted before any pixel
    is copied.

    Raises:
        TypeError: For B1-domain violations.
        ValueError: For B1-domain violations, cap violations
            (MAX_EXPLICIT_PIXELS pixels, MAX_EXPLICIT_QUBITS address
            qubits, or MAX_EXPLICIT_BIT_DEPTH bit depth), or
            all-zero images (no normalized state exists).
    """
    from qiskit import QuantumCircuit, QuantumRegister
    from qiskit.circuit.library import StatePreparation

    _check_explicit_bit_depth(bit_depth)
    _preflight_explicit_shape(image, bit_depth, address_only=True)
    rows, height, width = _validate_image(image, bit_depth)
    layout = register_layout(height, width, bit_depth)
    n_row = layout["n_row"]
    n_col = layout["n_col"]
    _check_explicit_cap(height, width, n_row + n_col)
    total_sq, norm = _stable_norm(rows)
    if total_sq == 0:
        raise ValueError(
            "all-zero image has no normalized amplitude-encoded state; "
            "norm is zero. Use the oracle (which loads zero as identity) "
            "or a uniform address preparation instead."
        )
    dim = (1 << n_row) * (1 << n_col)
    amplitudes = [0.0] * dim
    for code_r in range(1 << n_row):
        for code_c in range(1 << n_col):
            index = code_r | (code_c << n_row)
            if code_r < height and code_c < width:
                amplitudes[index] = float(rows[code_r][code_c]) / norm
            else:
                amplitudes[index] = 0.0
    row_reg = QuantumRegister(n_row, "row")
    col_reg = QuantumRegister(n_col, "col")
    circuit = QuantumCircuit(row_reg, col_reg, name="IMG_PREP")
    circuit.append(StatePreparation(amplitudes, label="IMG_PREP"), list(row_reg) + list(col_reg))
    return circuit


def build_inverse_state_preparation_circuit(image: Any, bit_depth: int):
    """Return the explicit inverse image-state-preparation circuit.

    The preparation is unitary, so the inverse un-prepares the address
    state back to zero.  Forward and inverse applications are counted
    as distinct preparation events even though their decomposed gate
    counts agree.
    """
    circuit = build_image_state_preparation(image, bit_depth)
    inverse = circuit.inverse()
    inverse.name = "IMG_PREP_INV"
    return inverse


def build_uniform_address_preparation(height: int, width: int):
    """Prepare a uniform superposition over all address encodings.

    Applies H to every address qubit from |0>.  The superposition
    covers valid and invalid binary encodings with equal amplitude;
    invalid padding is the caller responsibility.  No image table is
    required.  The explicit cap on address qubits applies before
    allocation.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    _require_axis_length(height, "height")
    _require_axis_length(width, "width")
    n_row = addr_width(height)
    n_col = addr_width(width)
    if n_row + n_col > MAX_EXPLICIT_QUBITS:
        raise ValueError(
            f"explicit uniform preparation capped at {MAX_EXPLICIT_QUBITS} "
            f"address qubits; got {n_row + n_col}."
        )
    row_reg = QuantumRegister(n_row, "row")
    col_reg = QuantumRegister(n_col, "col")
    circuit = QuantumCircuit(row_reg, col_reg, name="ADDR_UNIFORM")
    for qubit in list(row_reg) + list(col_reg):
        circuit.h(qubit)
    return circuit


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

    The circuit is transpiled with the given basis, optimization level,
    and transpiler seed for reproducibility.  Reported counts, depth, and
    qubit number are logical and decomposed estimates.  Hardware execution
    cost is not modelled and stays UNKNOWN, never zero.  The oracle
    itself uses no ancilla qubits; the transpiled form is requested
    without additional ancillas.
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


def oracle_resource_summary(image: Any, bit_depth: int) -> dict[str, Any]:
    """Summarize C1 costs with classical and quantum categories kept distinct.

    Returns:
        Mapping with classical_table (pixels plus table loading/storage
        units), layout (qubits and encodings), logical_counts
        (explicit oracle gates), transpiled (decomposed estimate),
        forward_cost and inverse_cost (each one oracle application;
        inverse equals forward), preparation_available plus separately
        labelled preparation forward/inverse logical counts, decomposed
        preparation costs, and preparation application costs, state_preparation
        support/norm/padding info, and hardware fields set to UNKNOWN.
        Preparation is never counted as an oracle query.  For an
        all-zero image no normalized preparation exists: preparation is
        reported unavailable (never zero cost) while the oracle, which
        loads zero as identity, keeps its one-application costs.  Shape,
        qubit, and bit-depth totals are preflighted before any pixel is
        copied.  Only the expected all-zero case reports unavailable;
        unexpected preparation errors propagate instead of being masked.
    """
    _check_explicit_bit_depth(bit_depth)
    _preflight_explicit_shape(image, bit_depth, address_only=False)
    table = build_classical_table(image, bit_depth)
    layout = register_layout(table["height"], table["width"], bit_depth)
    oracle = build_image_oracle(image, bit_depth)
    inverse = build_inverse_oracle_circuit(image, bit_depth)
    prep_info = image_state_preparation_info(image, bit_depth)
    if prep_info["all_zero"]:
        preparation_report: dict[str, Any] = {
            "preparation_available": False,
            "preparation_logical_counts": {"unavailable": True},
            "preparation_logical_counts_inverse": {"unavailable": True},
            "preparation_transpiled": {"unavailable": True},
            "preparation_transpiled_inverse": {"unavailable": True},
            "preparation_forward_cost": {
                "available": False,
                "preparation_applications": _UNAVAILABLE,
            },
            "preparation_inverse_cost": {
                "available": False,
                "preparation_applications": _UNAVAILABLE,
            },
        }
    else:
        prep = build_image_state_preparation(image, bit_depth)
        prep_inv = build_inverse_state_preparation_circuit(image, bit_depth)
        preparation_report = {
            "preparation_available": True,
            "preparation_logical_counts": logical_gate_counts(prep),
            "preparation_logical_counts_inverse": logical_gate_counts(prep_inv),
            "preparation_transpiled": transpiled_resources(prep),
            "preparation_transpiled_inverse": transpiled_resources(prep_inv),
            "preparation_forward_cost": {"preparation_applications": 1},
            "preparation_inverse_cost": {"preparation_applications": 1},
        }
    return {
        "classical_table": {
            "num_pixels": table["num_pixels"],
            "height": table["height"],
            "width": table["width"],
            "bit_depth": table["bit_depth"],
            "table_entries": table["num_pixels"],
            "storage_bits": table["num_pixels"] * table["bit_depth"],
            "loading_operations": table["num_pixels"],
        },
        "layout": layout,
        "logical_counts": logical_gate_counts(oracle),
        "logical_counts_inverse": logical_gate_counts(inverse),
        "transpiled": transpiled_resources(oracle),
        "transpiled_inverse": transpiled_resources(inverse),
        "forward_cost": {"oracle_applications": 1},
        "inverse_cost": {"oracle_applications": 1},
        "state_preparation": prep_info,
        **preparation_report,
        "hardware_two_qubit_cost": _UNKNOWN,
        "hardware_depth_cost": _UNKNOWN,
        "note": (
            "Classical table construction/loading/storage, state "
            "preparation support and cost, oracle applications, logical "
            "gates, decomposed resources, and inverse costs are distinct. "
            "Unknown hardware costs stay UNKNOWN. Unavailable preparation "
            "is reported unavailable, never zero."
        ),
    }


class CountedImageOracle:
    """Abstract counted image oracle for theorem and resource analysis.

    The counter is constructed from shape and bit depth only; it holds no
    image table and allocates no statevector, so it remains usable for
    large dimensions where explicit circuits are infeasible.  apply
    charges one forward image query per requested application and
    apply_inverse charges one inverse query per application.  Every
    application is charged, including conceptual all-zero images.  No
    hardware, QRAM, or execution claim is implied: this object counts
    queries, it does not execute them.
    """

    def __init__(self, height: int, width: int, bit_depth: int) -> None:
        _require_axis_length(height, "height")
        _require_axis_length(width, "width")
        _require_bit_depth(bit_depth)
        self._height = height
        self._width = width
        self._bit_depth = bit_depth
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
    def forward_applications(self) -> int:
        """Number of charged forward oracle applications."""
        return self._forward

    @property
    def inverse_applications(self) -> int:
        """Number of charged inverse oracle applications."""
        return self._inverse

    @property
    def total_applications(self) -> int:
        """Total charged applications (forward plus inverse)."""
        return self._forward + self._inverse

    def layout(self) -> dict[str, Any]:
        """Return the address and target layout for this shape."""
        return register_layout(self._height, self._width, self._bit_depth)

    def apply(self, count: int = 1) -> int:
        """Charge count forward image queries.

        Args:
            count: Positive strict integer number of applications.

        Returns:
            The updated forward total.
        """
        _require_strict_int(count, "count")
        if count < 1:
            raise ValueError(f"count must be a positive integer; got {count}")
        self._forward += count
        return self._forward

    def apply_inverse(self, count: int = 1) -> int:
        """Charge count inverse image queries.

        Args:
            count: Positive strict integer number of applications.

        Returns:
            The updated inverse total.
        """
        _require_strict_int(count, "count")
        if count < 1:
            raise ValueError(f"count must be a positive integer; got {count}")
        self._inverse += count
        return self._inverse

    def reset(self) -> None:
        """Reset forward and inverse counters to zero."""
        self._forward = 0
        self._inverse = 0

    def report(self) -> dict[str, Any]:
        """Return the explicit query-accounting report.

        Hardware execution costs are UNKNOWN, never zero.  The report
        holds no image data and no statevector.
        """
        return {
            "height": self._height,
            "width": self._width,
            "bit_depth": self._bit_depth,
            "forward_applications": self._forward,
            "inverse_applications": self._inverse,
            "total_applications": self._forward + self._inverse,
            "hardware_two_qubit_cost": _UNKNOWN,
            "hardware_depth_cost": _UNKNOWN,
            "note": (
                "Abstract query count only; no image table, no statevector, "
                "no hardware or QRAM implication. Every application is "
                "charged, including all-zero conceptual images."
            ),
        }
