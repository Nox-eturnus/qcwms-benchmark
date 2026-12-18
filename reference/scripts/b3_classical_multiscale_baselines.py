"""Phase B3 closest classical multiscale baselines (CLASSICAL-BENCH).

The frozen A2 contract in ``algorithm_spec.md`` is the sole mathematical
authority. This module is the reusable, deterministic,
standard-library-only panel of the closest classical multiscale
mechanisms, all evaluated from the same accepted B1/B2 response and
maxima semantics. It is the direct correctness/reference panel: it is
not the B4 cached or prefix-sum implementation, not a dataset
benchmark, and not a confirmatory analysis.

Let ``A_(j,o)`` be the accepted B1 magnitude for orientation
``o in {H,V}``, ``d_j = n_half(j) * (2**bit_depth - 1)``,
``a_(j,o) = A_(j,o) / d_j``, and ``lambda = p / q``. H and V are
preserved separately through every method and combined only by
pointwise maximum for scores and Boolean OR for final marks:

1. ``SINGLE_SCALE_HV_RESPONSE``: orientation score ``a_(1,o)``;
   orientation mark ``a_(1,o) >= lambda`` by exact
   cross-multiplication.
2. ``MULTISCALE_ENERGY``: orientation score
   ``sum_(j=1..J) a_(j,o)^2``; orientation mark at ``J*lambda^2`` by
   exact rational comparison.
3. ``SCALE_MULTIPLICATION``: orientation score
   ``product_(j=1..J) a_(j,o)``; orientation mark at ``lambda^J`` by
   exact rational comparison. This reproduces the registered
   adjacent-scale product mechanism used by A7 at ``J=3``; it never
   uses signs and never mixes H/V terms.
4. ``CROSS_SCALE_CORRELATION``: orientation score
   ``sum_(j=1..J-1) a_(j,o)*a_(j+1,o)``; orientation mark at
   ``(J-1)*lambda^2`` by exact rational comparison. It requires
   ``J>=2``; no all-marked empty-sum ``J=1`` behaviour exists.
5. ``WTMM_MAXIMA_LINE``: the accepted B2 thresholded asymmetric local
   maxima with true reflected-support neighbours at every scale.
   Orientation score ``sum_(j=1..J) m_(j,o)`` and the full-line
   orientation mark requires score ``>=J``. No sign, coverage,
   weights, fine floor, nearest-scale coordinate drift, or stronger
   literature claim is added. This is honestly labelled as the
   project's faithful simplified Mallat-style fixed-location
   maxima-line reference, consistent with A7.
6. ``MATCHED_DISCRETE_MAXIMA_CHAIN``: the public B2
   ``exact_maxima_chain`` called with the caller's complete matched
   policies. Its orientation score is the native B2 ``L_o`` integer
   score and its Boolean marks retain the exact B2 coverage/floor
   behaviour.

All six methods use scales ``1..J`` except the single-scale method,
which intentionally uses only scale 1. The complete multiscale panel
requires ``J>=2``.

Every score is exact and inspectable. No floating-point arithmetic is
used anywhere in this module. Each rational score and threshold is
represented canonically as a reduced ``(numerator, denominator)``
integer pair with positive denominator, including integer-valued
methods as denominator one. All flag/mark maps use exact Python
integer ``0``/``1``.

Public API::

    METHOD_IDS
    NEAREST_MECHANISM_PRECEDENCE
    b3_metadata()
    classical_multiscale_baselines(image, bit_depth, j_max,
        lambda_numerator, lambda_denominator, weight_family,
        coverage_numerator, coverage_denominator, sign_policy,
        fine_floor)

``classical_multiscale_baselines`` evaluates scales ``1..j_max``,
consumes B1 for the accepted response authority and B2 for the
accepted maxima-chain authority, and returns a mapping with exactly
these top-level keys in this order:

* ``configuration``: normalized integer and string configuration with
  ``bit_depth``, ``j_max``, ``lambda_numerator``,
  ``lambda_denominator``, ``lambda`` (``"p/q"`` text),
  ``weight_family``, ``weights`` (list), ``coverage_numerator``,
  ``coverage_denominator``, ``coverage`` (``"p/q"`` text),
  ``sign_policy``, ``fine_floor``, ``method_ids`` (list), and
  ``nearest_mechanism_precedence`` (list).
* ``responses``: the complete B1 response mapping
  ``{j: {"H": {...}, "V": {...}}}`` for scales ``1..J``. Each
  orientation mapping holds full undecimated ``H x W`` integer maps
  ``negative_sum``, ``positive_sum``, ``signed_response``, and
  ``magnitude``.
* ``local_maxima``: ``{j: {"H": {...}, "V": {...}}}`` for scales
  ``1..J``. Each orientation mapping holds full ``H x W`` maps named
  ``threshold_pass``, ``negative_neighbour_magnitude``,
  ``positive_neighbour_magnitude``, and ``local_maximum``. These are
  the accepted B2 thresholded asymmetric local maxima with true
  reflected-support neighbours used by ``WTMM_MAXIMA_LINE``; they are
  independent of the matched weight, coverage, sign, and floor
  policies.
* ``methods``: one node per identifier in ``METHOD_IDS`` order. Each
  node holds ``metadata`` (method definition, scales, score
  definition, canonical ``threshold`` pair, threshold text,
  provenance identities, and reference note), ``scores`` with
  distinct ``H``, ``V``, and pointwise-maximum ``combined`` maps of
  canonical ``(numerator, denominator)`` pairs, ``orientation_marks``
  with distinct ``H`` and ``V`` maps of integer ``0``/``1``, and
  ``final_mark`` with the full ``H x W`` Boolean OR map.
* ``matched_b2``: the complete matched B2 result included as a
  documented debugging node. Any duplicated public score/mark role
  is a non-aliased copy that agrees exactly.

Returned semantic maps and metadata containers never alias one
another across methods or roles. Sobel, Canny, and LoG are preserved
as explicit traditional context descriptors only; they are not
numerically implemented and never appear in the quantitative result
mapping or the A5 nearest-mechanism precedence.

This module imports and calls ``scripts.b1_bit_exact_response`` for
the accepted response authority and ``scripts.b2_exact_maxima_chain``
for the accepted maxima-chain authority. It never copies their
engines and never imports private A7 helpers. Only the Python
standard library is used.
"""

from __future__ import annotations

import math
from typing import Any

from scripts import b1_bit_exact_response as b1
from scripts import b2_exact_maxima_chain as b2

__all__ = [
    "METHOD_IDS",
    "NEAREST_MECHANISM_PRECEDENCE",
    "b3_metadata",
    "classical_multiscale_baselines",
]

METHOD_IDS: tuple[str, ...] = (
    "SINGLE_SCALE_HV_RESPONSE",
    "MULTISCALE_ENERGY",
    "SCALE_MULTIPLICATION",
    "CROSS_SCALE_CORRELATION",
    "WTMM_MAXIMA_LINE",
    "MATCHED_DISCRETE_MAXIMA_CHAIN",
)

NEAREST_MECHANISM_PRECEDENCE: tuple[str, ...] = (
    "SCALE_MULTIPLICATION",
    "CROSS_SCALE_CORRELATION",
    "WTMM_MAXIMA_LINE",
    "MULTISCALE_ENERGY",
)

_PRECEDENCE_PRINCIPLE = (
    "NEAREST_REGISTERED_MECHANISM_BY_PRECEDENCE_NOT_EASIEST_PERFORMANCE"
)

# Immutable method-definition table. Each row holds the method id, the
# scales label used when the panel maximum is J, the score definition,
# the provenance source ids, the provenance citation keys, and an
# honest reference note. Fresh containers are built from this table on
# every metadata call so caller mutation cannot alter module state.
_METHOD_TABLE: tuple[tuple[str, str, str, tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        "SINGLE_SCALE_HV_RESPONSE",
        "1",
        "a_(1,o) with a_(j,o) = A_(j,o) / d_j",
        (),
        (),
        "Single-scale accepted B1 H/V magnitude reference; no cross-scale combination.",
    ),
    (
        "MULTISCALE_ENERGY",
        "1..J",
        "sum_(j=1..J) a_(j,o)^2",
        (),
        (),
        "Multiscale energy without maxima chaining; threshold J*lambda^2.",
    ),
    (
        "SCALE_MULTIPLICATION",
        "1..J",
        "product_(j=1..J) a_(j,o)",
        ("zhang_bao_2002", "bao_zhang_wu_2005"),
        ("ZhangBao2002", "BaoZhangWu2005"),
        "Adjacent-scale product mechanism reproduced from the registered A7 "
        "formulation; uses magnitudes only, never signs, never mixes H/V terms.",
    ),
    (
        "CROSS_SCALE_CORRELATION",
        "1..J",
        "sum_(j=1..J-1) a_(j,o)*a_(j+1,o)",
        ("xu_weaver_healy_lu_1994",),
        ("XuWeaverHealyLu1994",),
        "Adjacent-scale correlation reproduced from the registered A7 "
        "formulation; threshold (J-1)*lambda^2; requires J>=2.",
    ),
    (
        "WTMM_MAXIMA_LINE",
        "1..J",
        "sum_(j=1..J) m_(j,o) with accepted B2 thresholded asymmetric local maxima",
        (
            "mallat_hwang_1992",
            "mallat_zhong_1992",
            "ducottet_fournel_barat_2004",
        ),
        (
            "MallatHwang1992",
            "MallatZhong1992",
            "DucottetFournelBarat2004",
        ),
        "Faithful simplified Mallat-style fixed-location maxima-line "
        "reference, consistent with A7. Full-line mark requires score >= J. "
        "No contour following, no scale-adaptive selection, no coordinate "
        "drift; it does not reproduce every source detail.",
    ),
    (
        "MATCHED_DISCRETE_MAXIMA_CHAIN",
        "1..J",
        "native B2 L_o integer score from exact_maxima_chain with caller policies",
        (),
        (),
        "Project matched discrete maxima-chain predicate; marks retain the "
        "exact B2 coverage and floor behaviour.",
    ),
)

_TRADITIONAL_CONTEXT: tuple[tuple[str, str], ...] = (
    (
        "SOBEL",
        "Traditional local gradient context; not numerically implemented in B3.",
    ),
    (
        "CANNY",
        "Traditional multistage edge context; not numerically implemented in B3.",
    ),
    (
        "LOG",
        "Traditional Laplacian-of-Gaussian context; not numerically implemented in B3.",
    ),
)

_CONTEXT_STATUS = "CONTEXT_ONLY_NOT_IMPLEMENTED_IN_B3"

_WEIGHT_FAMILIES = ("UNIFORM", "COARSE_LINEAR")
_SIGN_POLICIES = ("OFF", "ANCHOR_FINE")
_FINE_FLOORS = ("OFF", "ON_AT_PRIMARY_THRESHOLD")


def _require_strict_int(value: Any, label: str) -> int:
    """Return ``value`` if it is exactly ``int`` (booleans rejected)."""
    if type(value) is not int:
        raise TypeError(
            str(label) + " must be an integer (booleans and non-integers "
            "rejected); got " + type(value).__name__
        )
    return value


def _require_positive_int(value: Any, label: str) -> int:
    """Return ``value`` if it is exactly ``int`` and at least one."""
    _require_strict_int(value, label)
    if value < 1:
        raise ValueError(str(label) + " must be a positive integer; got " + str(value))
    return value


def _require_panel_j_max(value: Any) -> int:
    """Return ``value`` if it is a valid B3 panel maximum scale ``J>=2``."""
    _require_positive_int(value, "j_max")
    if value < 2:
        raise ValueError(
            "j_max must be at least two for the complete B3 multiscale panel; "
            "got " + str(value)
        )
    return value


def _require_reduced_rational(numerator: Any, denominator: Any, name: str) -> tuple[int, int]:
    """Validate a reduced positive rational ``0 < p <= q`` with ``gcd == 1``."""
    _require_strict_int(numerator, name + "_numerator")
    _require_strict_int(denominator, name + "_denominator")
    if numerator < 1:
        raise ValueError(str(name) + " numerator must be positive; got " + str(numerator))
    if denominator < 1:
        raise ValueError(str(name) + " denominator must be positive; got " + str(denominator))
    if numerator > denominator:
        raise ValueError(
            str(name) + " must be no greater than one; got "
            + str(numerator) + "/" + str(denominator)
        )
    if math.gcd(numerator, denominator) != 1:
        raise ValueError(
            str(name) + " must be reduced (gcd == 1); got "
            + str(numerator) + "/" + str(denominator)
        )
    return numerator, denominator


def _require_policy(value: Any, allowed: tuple[str, ...], label: str) -> str:
    """Return ``value`` if it is exactly one of the allowed strings."""
    if type(value) is not str:
        raise TypeError(
            str(label) + " must be a string; got " + type(value).__name__
        )
    if value not in allowed:
        raise ValueError(
            str(label) + " must be one of " + str(list(allowed)) + "; got " + repr(value)
        )
    return value


def _reduce_pair(numerator: int, denominator: int) -> tuple[int, int]:
    """Return the canonical reduced ``(numerator, denominator)`` pair.

    The denominator must be positive. A zero numerator reduces to
    ``(0, 1)``. Only exact integer arithmetic is used.
    """
    if denominator < 1:
        raise ValueError("rational denominator must stay positive")
    common = math.gcd(numerator, denominator)
    return (numerator // common, denominator // common)


def _add_pairs(first: tuple[int, int], second: tuple[int, int]) -> tuple[int, int]:
    """Return the canonical reduced sum of two rational pairs."""
    num = first[0] * second[1] + second[0] * first[1]
    den = first[1] * second[1]
    return _reduce_pair(num, den)


def _max_pair(first: tuple[int, int], second: tuple[int, int]) -> tuple[int, int]:
    """Return a fresh pair holding the pointwise maximum of two pairs.

    Ties deterministically keep the first (H) pair value.
    """
    if first[0] * second[1] >= second[0] * first[1]:
        return (first[0], first[1])
    return (second[0], second[1])


def _copy_int_grid(grid: list[list[int]]) -> list[list[int]]:
    """Return a fresh deep copy of an integer ``H x W`` map."""
    return [list(row) for row in grid]


def _copy_pair_grid(grid: list[list[tuple[int, int]]]) -> list[list[tuple[int, int]]]:
    """Return a fresh deep copy of a rational-pair ``H x W`` map."""
    return [[(pair[0], pair[1]) for pair in row] for row in grid]


def b3_metadata() -> dict[str, Any]:
    """Return fresh read-only-by-convention B3 method metadata.

    The mapping holds ``method_ids`` (ordered list copy of
    ``METHOD_IDS``), ``nearest_mechanism_precedence`` (ordered list
    copy of the frozen A5 precedence, stated without any
    performance-based selection), ``precedence_principle``,
    ``methods`` (per-method definition, scales, score definition,
    provenance identities, and reference note), ``provenance`` (one
    entry per registered source with its citation key and using
    methods), and ``traditional_context`` (Sobel/Canny/LoG
    descriptors marked ``CONTEXT_ONLY_NOT_IMPLEMENTED_IN_B3``).

    Every call returns fresh containers; mutating a returned mapping
    never alters module state or later calls.
    """
    methods: dict[str, Any] = {}
    for row in _METHOD_TABLE:
        method_id, scales, score_definition, source_ids, citation_keys, note = row
        methods[method_id] = {
            "method_id": method_id,
            "scales": scales,
            "score_definition": score_definition,
            "provenance_source_ids": list(source_ids),
            "provenance_citation_keys": list(citation_keys),
            "reference_note": note,
        }
    provenance: list[dict[str, Any]] = []
    for row in _METHOD_TABLE:
        method_id = row[0]
        for source_id, citation_key in zip(row[3], row[4]):
            entry = None
            for candidate in provenance:
                if candidate["source_id"] == source_id:
                    entry = candidate
                    break
            if entry is None:
                entry = {
                    "source_id": source_id,
                    "citation_key": citation_key,
                    "used_by": [],
                }
                provenance.append(entry)
            entry["used_by"].append(method_id)
    traditional_context: dict[str, Any] = {}
    for name, note in _TRADITIONAL_CONTEXT:
        traditional_context[name] = {
            "name": name,
            "status": _CONTEXT_STATUS,
            "note": note,
        }
    return {
        "method_ids": list(METHOD_IDS),
        "nearest_mechanism_precedence": list(NEAREST_MECHANISM_PRECEDENCE),
        "precedence_principle": _PRECEDENCE_PRINCIPLE,
        "methods": methods,
        "provenance": provenance,
        "traditional_context": traditional_context,
    }


def _method_metadata(
    method_id: str,
    j_max: int,
    threshold: tuple[int, int],
    threshold_text: str,
) -> dict[str, Any]:
    """Build the per-method metadata node for a result mapping."""
    definition = b3_metadata()["methods"][method_id]
    scales = "1" if method_id == "SINGLE_SCALE_HV_RESPONSE" else "1.." + str(j_max)
    return {
        "method_id": method_id,
        "scales": scales,
        "score_definition": definition["score_definition"],
        "threshold": (threshold[0], threshold[1]),
        "threshold_text": threshold_text,
        "provenance_source_ids": list(definition["provenance_source_ids"]),
        "provenance_citation_keys": list(definition["provenance_citation_keys"]),
        "reference_note": definition["reference_note"],
    }


def classical_multiscale_baselines(
    image: Any,
    bit_depth: int,
    j_max: int,
    lambda_numerator: int,
    lambda_denominator: int,
    weight_family: str,
    coverage_numerator: int,
    coverage_denominator: int,
    sign_policy: str,
    fine_floor: str,
) -> dict[str, Any]:
    """Compute the six B3 classical multiscale baselines on the full lattice.

    Args:
        image: Nonempty rectangular ``H x W`` nested list or tuple of
            Python integers (booleans rejected), each in ``[0,
            2**bit_depth - 1]``. Validation and rejection use the B1
            contract; invalid input is never coerced or clipped.
        bit_depth: Positive integer ``b >= 1`` declaring the domain.
        j_max: Panel maximum scale ``J >= 2``. Scales ``1..J`` are
            evaluated; the single-scale method uses only scale 1.
        lambda_numerator: Positive integer ``p`` of the reduced
            threshold rational ``0 < p <= q``.
        lambda_denominator: Positive integer ``q`` of the reduced
            threshold rational with ``gcd(p, q) == 1``.
        weight_family: Exactly ``"UNIFORM"`` or ``"COARSE_LINEAR"``
            for the matched discrete maxima chain.
        coverage_numerator: Positive integer ``p`` of the reduced
            coverage rational ``0 < p <= q`` for the matched chain.
        coverage_denominator: Positive integer ``q`` of the reduced
            coverage rational with ``gcd(p, q) == 1``.
        sign_policy: Exactly ``"OFF"`` or ``"ANCHOR_FINE"`` for the
            matched chain.
        fine_floor: Exactly ``"OFF"`` or
            ``"ON_AT_PRIMARY_THRESHOLD"`` for the matched chain.

    Returns:
        Mapping with top-level keys in order ``configuration``,
        ``responses``, ``local_maxima``, ``methods``, ``matched_b2``
        as documented in the module docstring. Every rational score
        is a canonical reduced ``(numerator, denominator)`` integer
        pair; every flag/mark map uses integer ``0``/``1`` with type
        exactly ``int``. All semantic roles own distinct list
        objects.

    Raises:
        TypeError: For booleans, floats, or other non-integer
            scale/depth/rational parts, non-string policies, or
            malformed image containers/samples (through the B1
            contract).
        ValueError: For ``J < 2``, non-positive scales/depths,
            unreduced or out-of-range rationals, unknown policy
            names, empty or ragged images, or out-of-bit-depth
            samples (through the B1 contract).
    """
    _require_positive_int(bit_depth, "bit_depth")
    _require_panel_j_max(j_max)
    _require_reduced_rational(lambda_numerator, lambda_denominator, "lambda")
    _require_policy(weight_family, _WEIGHT_FAMILIES, "weight_family")
    _require_reduced_rational(coverage_numerator, coverage_denominator, "coverage")
    _require_policy(sign_policy, _SIGN_POLICIES, "sign_policy")
    _require_policy(fine_floor, _FINE_FLOORS, "fine_floor")
    scales = tuple(range(1, j_max + 1))
    responses: dict[int, dict[str, dict[str, list[list[int]]]]] = b1.bit_exact_responses(
        image, bit_depth, scales
    )
    matched: dict[str, Any] = b2.exact_maxima_chain(
        image,
        bit_depth,
        j_max,
        lambda_numerator,
        lambda_denominator,
        weight_family,
        coverage_numerator,
        coverage_denominator,
        sign_policy,
        fine_floor,
    )
    height = len(responses[1]["H"]["magnitude"])
    width = len(responses[1]["H"]["magnitude"][0])
    peak = (1 << bit_depth) - 1
    denom_map: dict[int, int] = {}
    for j in scales:
        denom_map[j] = (1 << (2 * j - 1)) * peak
    magnitude: dict[int, dict[str, list[list[int]]]] = {}
    for j in scales:
        magnitude[j] = {
            "H": responses[j]["H"]["magnitude"],
            "V": responses[j]["V"]["magnitude"],
        }
    single_threshold = _reduce_pair(lambda_numerator, lambda_denominator)
    energy_threshold = _reduce_pair(j_max * lambda_numerator * lambda_numerator,
                                    lambda_denominator * lambda_denominator)
    mult_threshold = (lambda_numerator ** j_max, lambda_denominator ** j_max)
    corr_threshold = _reduce_pair((j_max - 1) * lambda_numerator * lambda_numerator,
                                  lambda_denominator * lambda_denominator)
    wtmm_threshold = (j_max, 1)
    matched_l_min = matched["configuration"]["l_min"]
    matched_threshold = (matched_l_min, 1)
    single_threshold_text = str(single_threshold[0]) + "/" + str(single_threshold[1])
    energy_threshold_text = str(energy_threshold[0]) + "/" + str(energy_threshold[1])
    mult_threshold_text = str(mult_threshold[0]) + "/" + str(mult_threshold[1])
    corr_threshold_text = str(corr_threshold[0]) + "/" + str(corr_threshold[1])
    methods: dict[str, Any] = {}
    single_scores: dict[str, list[list[tuple[int, int]]]] = {}
    single_marks: dict[str, list[list[int]]] = {}
    for orientation in ("H", "V"):
        score_grid = [[(0, 1)] * width for _ in range(height)]
        mark_grid = [[0] * width for _ in range(height)]
        for r in range(height):
            for c in range(width):
                pair = _reduce_pair(magnitude[1][orientation][r][c], denom_map[1])
                score_grid[r][c] = pair
                mark_grid[r][c] = (
                    1
                    if lambda_denominator * magnitude[1][orientation][r][c]
                    >= lambda_numerator * denom_map[1]
                    else 0
                )
        single_scores[orientation] = score_grid
        single_marks[orientation] = mark_grid
    methods["SINGLE_SCALE_HV_RESPONSE"] = _assemble_method(
        "SINGLE_SCALE_HV_RESPONSE",
        j_max,
        single_threshold,
        single_threshold_text,
        single_scores,
        single_marks,
        height,
        width,
    )
    energy_scores: dict[str, list[list[tuple[int, int]]]] = {}
    energy_marks: dict[str, list[list[int]]] = {}
    for orientation in ("H", "V"):
        score_grid = [[(0, 1)] * width for _ in range(height)]
        mark_grid = [[0] * width for _ in range(height)]
        for r in range(height):
            for c in range(width):
                total = (0, 1)
                for j in scales:
                    amplitude = magnitude[j][orientation][r][c]
                    total = _add_pairs(
                        total,
                        _reduce_pair(amplitude * amplitude, denom_map[j] * denom_map[j]),
                    )
                score_grid[r][c] = total
                mark_grid[r][c] = (
                    1
                    if total[0] * energy_threshold[1]
                    >= energy_threshold[0] * total[1]
                    else 0
                )
        energy_scores[orientation] = score_grid
        energy_marks[orientation] = mark_grid
    methods["MULTISCALE_ENERGY"] = _assemble_method(
        "MULTISCALE_ENERGY",
        j_max,
        energy_threshold,
        energy_threshold_text,
        energy_scores,
        energy_marks,
        height,
        width,
    )
    mult_scores: dict[str, list[list[tuple[int, int]]]] = {}
    mult_marks: dict[str, list[list[int]]] = {}
    mult_num_bound = lambda_numerator ** j_max
    mult_den_bound = lambda_denominator ** j_max
    for orientation in ("H", "V"):
        score_grid = [[(0, 1)] * width for _ in range(height)]
        mark_grid = [[0] * width for _ in range(height)]
        for r in range(height):
            for c in range(width):
                product_num = 1
                product_den = 1
                for j in scales:
                    product_num *= magnitude[j][orientation][r][c]
                    product_den *= denom_map[j]
                pair = _reduce_pair(product_num, product_den)
                score_grid[r][c] = pair
                mark_grid[r][c] = (
                    1
                    if pair[0] * mult_den_bound >= mult_num_bound * pair[1]
                    else 0
                )
        mult_scores[orientation] = score_grid
        mult_marks[orientation] = mark_grid
    methods["SCALE_MULTIPLICATION"] = _assemble_method(
        "SCALE_MULTIPLICATION",
        j_max,
        mult_threshold,
        mult_threshold_text,
        mult_scores,
        mult_marks,
        height,
        width,
    )
    corr_scores: dict[str, list[list[tuple[int, int]]]] = {}
    corr_marks: dict[str, list[list[int]]] = {}
    for orientation in ("H", "V"):
        score_grid = [[(0, 1)] * width for _ in range(height)]
        mark_grid = [[0] * width for _ in range(height)]
        for r in range(height):
            for c in range(width):
                total = (0, 1)
                for j in range(1, j_max):
                    term_num = (
                        magnitude[j][orientation][r][c]
                        * magnitude[j + 1][orientation][r][c]
                    )
                    term_den = denom_map[j] * denom_map[j + 1]
                    total = _add_pairs(total, _reduce_pair(term_num, term_den))
                score_grid[r][c] = total
                mark_grid[r][c] = (
                    1
                    if total[0] * corr_threshold[1]
                    >= corr_threshold[0] * total[1]
                    else 0
                )
        corr_scores[orientation] = score_grid
        corr_marks[orientation] = mark_grid
    methods["CROSS_SCALE_CORRELATION"] = _assemble_method(
        "CROSS_SCALE_CORRELATION",
        j_max,
        corr_threshold,
        corr_threshold_text,
        corr_scores,
        corr_marks,
        height,
        width,
    )
    wtmm_scores: dict[str, list[list[tuple[int, int]]]] = {}
    wtmm_marks: dict[str, list[list[int]]] = {}
    for orientation in ("H", "V"):
        score_grid = [[(0, 1)] * width for _ in range(height)]
        mark_grid = [[0] * width for _ in range(height)]
        for r in range(height):
            for c in range(width):
                line = 0
                for j in scales:
                    line += matched["per_scale"][j][orientation]["local_maximum"][r][c]
                score_grid[r][c] = (line, 1)
                mark_grid[r][c] = 1 if line >= j_max else 0
        wtmm_scores[orientation] = score_grid
        wtmm_marks[orientation] = mark_grid
    methods["WTMM_MAXIMA_LINE"] = _assemble_method(
        "WTMM_MAXIMA_LINE",
        j_max,
        wtmm_threshold,
        str(j_max),
        wtmm_scores,
        wtmm_marks,
        height,
        width,
    )
    matched_scores: dict[str, list[list[tuple[int, int]]]] = {}
    matched_marks: dict[str, list[list[int]]] = {}
    for orientation in ("H", "V"):
        score_grid = [[(0, 1)] * width for _ in range(height)]
        for r in range(height):
            for c in range(width):
                score_grid[r][c] = (matched["scores"][orientation][r][c], 1)
        matched_scores[orientation] = score_grid
        matched_marks[orientation] = _copy_int_grid(matched["orientation_marks"][orientation])
    methods["MATCHED_DISCRETE_MAXIMA_CHAIN"] = _assemble_method(
        "MATCHED_DISCRETE_MAXIMA_CHAIN",
        j_max,
        matched_threshold,
        str(matched_l_min),
        matched_scores,
        matched_marks,
        height,
        width,
    )
    local_maxima: dict[int, dict[str, dict[str, list[list[int]]]]] = {}
    for j in scales:
        scale_node: dict[str, dict[str, list[list[int]]]] = {}
        for orientation in ("H", "V"):
            source = matched["per_scale"][j][orientation]
            scale_node[orientation] = {
                "threshold_pass": _copy_int_grid(source["threshold_pass"]),
                "negative_neighbour_magnitude": _copy_int_grid(
                    source["negative_neighbour_magnitude"]
                ),
                "positive_neighbour_magnitude": _copy_int_grid(
                    source["positive_neighbour_magnitude"]
                ),
                "local_maximum": _copy_int_grid(source["local_maximum"]),
            }
        local_maxima[j] = scale_node
    weights = b2.weights_for(weight_family, j_max)
    configuration: dict[str, Any] = {
        "bit_depth": bit_depth,
        "j_max": j_max,
        "lambda_numerator": lambda_numerator,
        "lambda_denominator": lambda_denominator,
        "lambda": str(lambda_numerator) + "/" + str(lambda_denominator),
        "weight_family": weight_family,
        "weights": list(weights),
        "coverage_numerator": coverage_numerator,
        "coverage_denominator": coverage_denominator,
        "coverage": str(coverage_numerator) + "/" + str(coverage_denominator),
        "sign_policy": sign_policy,
        "fine_floor": fine_floor,
        "method_ids": list(METHOD_IDS),
        "nearest_mechanism_precedence": list(NEAREST_MECHANISM_PRECEDENCE),
    }
    return {
        "configuration": configuration,
        "responses": responses,
        "local_maxima": local_maxima,
        "methods": methods,
        "matched_b2": matched,
    }


def _assemble_method(
    method_id: str,
    j_max: int,
    threshold: tuple[int, int],
    threshold_text: str,
    scores: dict[str, list[list[tuple[int, int]]]],
    orientation_marks: dict[str, list[list[int]]],
    height: int,
    width: int,
) -> dict[str, Any]:
    """Assemble one per-method node with combined score and final mark.

    The H/V score and mark grids are rebuilt as fresh containers so no
    returned map aliases another method or role. The combined score is
    the pointwise maximum and the final mark is the Boolean OR.
    """
    score_h = _copy_pair_grid(scores["H"])
    score_v = _copy_pair_grid(scores["V"])
    combined = [[(0, 1)] * width for _ in range(height)]
    for r in range(height):
        for c in range(width):
            combined[r][c] = _max_pair(score_h[r][c], score_v[r][c])
    mark_h = _copy_int_grid(orientation_marks["H"])
    mark_v = _copy_int_grid(orientation_marks["V"])
    final_mark = [[0] * width for _ in range(height)]
    for r in range(height):
        for c in range(width):
            final_mark[r][c] = 1 if (mark_h[r][c] == 1 or mark_v[r][c] == 1) else 0
    return {
        "metadata": _method_metadata(method_id, j_max, threshold, threshold_text),
        "scores": {"H": score_h, "V": score_v, "combined": combined},
        "orientation_marks": {"H": mark_h, "V": mark_v},
        "final_mark": final_mark,
    }
