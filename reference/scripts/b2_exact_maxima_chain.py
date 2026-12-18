"""Phase B2 exact maxima-chain reference (CLASSICAL-EXACT).

The frozen A2 contract in ``algorithm_spec.md`` is the sole mathematical
authority. This module layers the exact maxima-chain predicate on the
accepted B1 response implementation and computes the full predicate on
every valid image location.

Pipeline implemented exactly as frozen::

    B1 signed responses and magnitudes
      -> exact rational threshold flags
      -> asymmetric normal-direction local maxima
      -> optional fine-anchored sign consistency
      -> separate weighted H/V cross-scale scores
      -> optional fine-scale floor
      -> separate orientation marks
      -> Boolean OR final g_T map

Frozen definitions used here (see ``algorithm_spec.md``):

* Support: scale ``j >= 1``, ``h = 2**(j-1)``, ``row_all = col_all =
  [-h, h)``, ``negative_half = [-h, 0)``, ``positive_half = [0, h)``.
  Each half holds exactly ``n_half(j) = 2**(2*j-1)`` samples counted
  with multiplicity after reflection. Signed and magnitude responses
  are ``C_H = left - right``, ``C_V = top - bottom``, ``A = abs(C)``.
* Reflection is edge-inclusive symmetric reflection with period ``2L``
  applied independently per axis, exactly as A2. Wraparound, zero
  padding, clipping, support truncation, decimation, subpixel shifts,
  and diagonal channels are forbidden.
* Threshold comparison is the division-free predicate ``q*A >=
  p*n_half(j)*(2**b-1)``. ``threshold_value`` is its exact ceiling
  projection. No floating-point arithmetic, per-image statistic,
  clipping, quantile, or normalization is used anywhere in this module.
* Normal displacements are ``Delta_H = (0, 1)`` and ``Delta_V = (1,
  0)``. A local maximum is threshold-passing with ``A(x) >=
  A(x-Delta)`` (weak, negative direction) and ``A(x) > A(x+Delta)``
  (strict, positive direction). An eligible plateau selects its
  positive-direction endpoint.
* Neighbour magnitudes at out-of-domain centres are evaluated from the
  same raw support and A2 edge-inclusive reflection rule. Valid
  neighbours reuse the B1 maps; only out-of-domain neighbours invoke
  the small exact boundary helper built from the public B1 reflection
  rule. Clamping, zero fill, wraparound, truncation, and valid-map
  indexing of an outside centre are forbidden.
* Sign consistency: ``OFF`` makes every indicator one (including zero
  responses). ``ANCHOR_FINE`` makes it one if and only if both the
  scale-``j`` and scale-1 signed responses are nonzero and share sign.
* Scores remain separate: ``L_o = sum_j w_j*m_(j,o)*s_(j,o)`` with
  ``UNIFORM`` weights all one and ``COARSE_LINEAR`` weights ``1..J``.
  ``L_min = ceil(kappa*sum_j(w_j))`` by exact cross-multiplication.
  An orientation mark requires its score to meet ``L_min`` and, only
  for ``fine_floor = ON_AT_PRIMARY_THRESHOLD``, its scale-1 magnitude
  to meet the primary threshold. ``OFF`` adds no condition.
* ``g_T = orientation_mark_H OR orientation_mark_V`` at every valid
  image address. The returned map covers only valid ``Omega``
  locations.

Image domain (A2, enforced through the B1 contract): a nonempty
rectangular two-dimensional image of Python integers (booleans
rejected) with bit depth ``b >= 1`` and every sample in ``[0,
2**b - 1]``. Malformed shapes, floats, booleans, negatives, and
values above the declared bit depth raise explicit exceptions and are
never coerced or clipped.

Arithmetic is mathematically exact over Python integers. Results
remain correct beyond the signed 64-bit accumulator range.
Performance is secondary; this is the direct correctness reference,
not the B4 cached or integral implementation.

Public API::

    threshold_value(j, bit_depth, numerator, denominator)
    weights_for(weight_family, j_max)
    score_threshold(j_max, weight_family, coverage_numerator,
                    coverage_denominator)
    exact_maxima_chain(image, bit_depth, j_max, lambda_numerator,
                       lambda_denominator, weight_family,
                       coverage_numerator, coverage_denominator,
                       sign_policy, fine_floor)

``exact_maxima_chain`` evaluates scales ``1..j_max``, consumes B1 for
the accepted response authority, and returns a mapping with exactly
these top-level keys in this order:

* ``configuration``: normalized integer and string configuration with
  ``bit_depth``, ``j_max``, ``lambda_numerator``,
  ``lambda_denominator``, ``lambda`` (``"p/q"`` text),
  ``weight_family``, ``weights`` (list), ``coverage_numerator``,
  ``coverage_denominator``, ``coverage`` (``"p/q"`` text),
  ``sign_policy``, ``fine_floor``, ``thresholds`` (``{j: tau_j}`` in
  ascending scale order), and ``l_min``.
* ``responses``: the complete B1 response mapping ``{j: {"H": {...},
  "V": {...}}}`` for scales ``1..J``. Each orientation mapping holds
  full undecimated ``H x W`` integer maps ``negative_sum``,
  ``positive_sum``, ``signed_response``, and ``magnitude``.
* ``per_scale``: ``{j: {"H": {...}, "V": {...}}}`` for scales
  ``1..J``. Each orientation mapping holds full ``H x W`` maps named
  ``threshold_pass``, ``negative_neighbour_magnitude``,
  ``positive_neighbour_magnitude``, ``local_maximum``,
  ``sign_consistent``, and ``score_contribution``. Predicate, flag,
  and contribution maps use integer ``0``/``1`` except the two
  neighbour-magnitude maps and ``score_contribution`` maps which hold
  nonnegative Python integers.
* ``scores``: ``{"H": HxW ints, "V": HxW ints}`` with distinct
  orientation score maps ``L_H`` and ``L_V``.
* ``fine_floor_pass``: ``{"H": HxW 0/1, "V": HxW 0/1}``. All ones
  when the floor is ``OFF``; primary-threshold flags on the scale-1
  magnitude of the same orientation when enabled.
* ``orientation_marks``: ``{"H": HxW 0/1, "V": HxW 0/1}`` with
  distinct orientation marks.
* ``g_t``: the full final ``HxW`` Boolean mark map with integer
  ``0``/``1`` entries.

All predicate, flag, and mark maps use integer ``0``/``1`` with type
exactly ``int``. Returned maps never alias one another across
semantic roles: mutating one map cannot silently change another role.

This module imports and calls ``scripts.b1_bit_exact_response`` for
the accepted response authority and its public reflection rule. It
does not copy the central response engine and never imports private
A7 pilot helpers. Only the Python standard library is used.
"""

from __future__ import annotations

import math
from typing import Any

from scripts import b1_bit_exact_response as b1

__all__ = [
    "threshold_value",
    "weights_for",
    "score_threshold",
    "exact_maxima_chain",
]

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


def threshold_value(j: int, bit_depth: int, numerator: int, denominator: int) -> int:
    """Return exact ``ceil(p*n_half(j)*(2**b-1)/q)`` by integer arithmetic.

    Args:
        j: Positive integer scale ``j >= 1`` with
            ``n_half(j) = 2**(2*j-1)``.
        bit_depth: Positive integer bit depth ``b >= 1``.
        numerator: Positive integer ``p`` of the reduced threshold
            rational ``0 < p <= q``.
        denominator: Positive integer ``q`` of the reduced threshold
            rational with ``gcd(p, q) == 1``.

    Returns:
        Exact integer ceiling of ``p*n_half(j)*(2**b-1)/q`` computed
        as ``(product + q - 1) // q`` with Python integers only.

    Raises:
        TypeError: If any of ``j``, ``bit_depth``, ``numerator``, or
            ``denominator`` is not exactly ``int`` (booleans rejected).
        ValueError: If ``j`` or ``bit_depth`` is less than one, or the
            rational is not reduced positive with ``0 < p <= q``.
    """
    _require_positive_int(j, "j")
    _require_positive_int(bit_depth, "bit_depth")
    _require_reduced_rational(numerator, denominator, "lambda")
    n_half = 1 << (2 * j - 1)
    maximum = (1 << bit_depth) - 1
    product = numerator * n_half * maximum
    return (product + denominator - 1) // denominator


def weights_for(weight_family: str, j_max: int) -> list[int]:
    """Return exact per-scale weights ``[w_1, ..., w_J]``.

    Args:
        weight_family: Exactly ``"UNIFORM"`` (all-one weights) or
            ``"COARSE_LINEAR"`` (weights ``1..J``).
        j_max: Positive integer maximum scale ``J >= 1``.

    Returns:
        Fresh list of ``J`` positive Python integers in scale order.

    Raises:
        TypeError: If ``weight_family`` is not exactly ``str`` or
            ``j_max`` is not exactly ``int`` (booleans rejected).
        ValueError: If ``weight_family`` is unknown or ``j_max`` is
            less than one.
    """
    _require_policy(weight_family, _WEIGHT_FAMILIES, "weight_family")
    _require_positive_int(j_max, "j_max")
    if weight_family == "UNIFORM":
        return [1] * j_max
    return list(range(1, j_max + 1))


def score_threshold(
    j_max: int,
    weight_family: str,
    coverage_numerator: int,
    coverage_denominator: int,
) -> int:
    """Return exact ``ceil(kappa*sum_j(w_j))`` by integer arithmetic.

    Args:
        j_max: Positive integer maximum scale ``J >= 1``.
        weight_family: Exactly ``"UNIFORM"`` or ``"COARSE_LINEAR"``.
        coverage_numerator: Positive integer ``p`` of the reduced
            coverage rational ``0 < p <= q``.
        coverage_denominator: Positive integer ``q`` of the reduced
            coverage rational with ``gcd(p, q) == 1``.

    Returns:
        Exact integer ceiling ``(p*total + q - 1) // q`` where
        ``total = sum_j(w_j)``, computed with Python integers only.

    Raises:
        TypeError: For non-integer scales or coverage parts
            (booleans rejected) or a non-string weight family.
        ValueError: For non-positive scales, unknown families, or
            unreduced, non-positive, or above-one coverage rationals.
    """
    _require_positive_int(j_max, "j_max")
    _require_policy(weight_family, _WEIGHT_FAMILIES, "weight_family")
    _require_reduced_rational(coverage_numerator, coverage_denominator, "coverage")
    weights = weights_for(weight_family, j_max)
    total = sum(weights)
    return (coverage_numerator * total + coverage_denominator - 1) // coverage_denominator


def _exact_outside_magnitude(
    clean: list[list[int]],
    height: int,
    width: int,
    r_out: int,
    c_out: int,
    j: int,
    orientation: str,
) -> int:
    """Compute the exact magnitude at a possibly out-of-domain centre.

    This is the small exact boundary helper. It evaluates the same raw
    support and A2 edge-inclusive reflection rule through the public
    B1 reflection rule. It is invoked only when a unit normal
    neighbour lies outside ``Omega``; every valid centre reuses the B1
    maps and never reaches this helper.

    Args:
        clean: Normalized ``H x W`` list-of-lists image copy.
        height: Image height ``H >= 1``.
        width: Image width ``W >= 1``.
        r_out: Integer row centre (may lie outside ``[0, H)``).
        c_out: Integer column centre (may lie outside ``[0, W)``).
        j: Positive integer scale.
        orientation: Exactly ``"H"`` or ``"V"``.

    Returns:
        Exact nonnegative integer magnitude ``abs(negative - positive)``.
    """
    h = 1 << (j - 1)
    if orientation == "H":
        negative_sum = 0
        positive_sum = 0
        for dr in range(-h, h):
            reflected_row = b1.reflect_index(r_out + dr, height)
            source_row = clean[reflected_row]
            for dc in range(-h, 0):
                negative_sum += source_row[b1.reflect_index(c_out + dc, width)]
            for dc in range(0, h):
                positive_sum += source_row[b1.reflect_index(c_out + dc, width)]
        difference = negative_sum - positive_sum
        return difference if difference >= 0 else -difference
    negative_sum = 0
    positive_sum = 0
    for dr in range(-h, 0):
        reflected_row = b1.reflect_index(r_out + dr, height)
        source_row = clean[reflected_row]
        for dc in range(-h, h):
            negative_sum += source_row[b1.reflect_index(c_out + dc, width)]
    for dr in range(0, h):
        reflected_row = b1.reflect_index(r_out + dr, height)
        source_row = clean[reflected_row]
        for dc in range(-h, h):
            positive_sum += source_row[b1.reflect_index(c_out + dc, width)]
    difference = negative_sum - positive_sum
    return difference if difference >= 0 else -difference


def exact_maxima_chain(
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
    """Compute the exact B2 maxima-chain predicate on the full lattice.

    Args:
        image: Nonempty rectangular ``H x W`` nested list or tuple of
            Python integers (booleans rejected), each in ``[0,
            2**bit_depth - 1]``. Validation and rejection use the B1
            contract; invalid input is never coerced or clipped.
        bit_depth: Positive integer ``b >= 1`` declaring the domain.
        j_max: Positive integer maximum scale ``J >= 1``. Scales
            ``1..J`` are evaluated.
        lambda_numerator: Positive integer ``p`` of the reduced
            threshold rational ``0 < p <= q``.
        lambda_denominator: Positive integer ``q`` of the reduced
            threshold rational with ``gcd(p, q) == 1``.
        weight_family: Exactly ``"UNIFORM"`` or ``"COARSE_LINEAR"``.
        coverage_numerator: Positive integer ``p`` of the reduced
            coverage rational ``0 < p <= q``.
        coverage_denominator: Positive integer ``q`` of the reduced
            coverage rational with ``gcd(p, q) == 1``.
        sign_policy: Exactly ``"OFF"`` or ``"ANCHOR_FINE"``.
        fine_floor: Exactly ``"OFF"`` or
            ``"ON_AT_PRIMARY_THRESHOLD"``.

    Returns:
        Mapping with top-level keys in order ``configuration``,
        ``responses``, ``per_scale``, ``scores``, ``fine_floor_pass``,
        ``orientation_marks``, ``g_t`` as documented in the module
        docstring. Every predicate, flag, and mark map uses integer
        ``0``/``1`` with type exactly ``int``. All semantic roles own
        distinct list objects.

    Raises:
        TypeError: For booleans, floats, or other non-integer
            scale/depth/rational parts, non-string policies, or
            malformed image containers/samples (through the B1
            contract).
        ValueError: For non-positive scales/depths, unreduced or
            out-of-range rationals, unknown policy names, empty or
            ragged images, or out-of-bit-depth samples (through the
            B1 contract).
    """
    _require_positive_int(bit_depth, "bit_depth")
    _require_positive_int(j_max, "j_max")
    _require_reduced_rational(lambda_numerator, lambda_denominator, "lambda")
    _require_policy(weight_family, _WEIGHT_FAMILIES, "weight_family")
    _require_reduced_rational(coverage_numerator, coverage_denominator, "coverage")
    _require_policy(sign_policy, _SIGN_POLICIES, "sign_policy")
    _require_policy(fine_floor, _FINE_FLOORS, "fine_floor")
    scales = tuple(range(1, j_max + 1))
    responses: dict[int, dict[str, dict[str, list[list[int]]]]] = b1.bit_exact_responses(
        image, bit_depth, scales
    )
    clean: list[list[int]] = [list(row) for row in image]
    height = len(clean)
    width = len(clean[0])
    weights = weights_for(weight_family, j_max)
    thresholds: dict[int, int] = {}
    for j in scales:
        thresholds[j] = threshold_value(j, bit_depth, lambda_numerator, lambda_denominator)
    l_min = score_threshold(j_max, weight_family, coverage_numerator, coverage_denominator)
    maximum_value = (1 << bit_depth) - 1
    n_half_map: dict[int, int] = {}
    for j in scales:
        n_half_map[j] = 1 << (2 * j - 1)
    n_half_one = 1 << 1
    per_scale: dict[int, dict[str, dict[str, list[list[int]]]]] = {}
    for j in scales:
        scale_node: dict[str, dict[str, list[list[int]]]] = {}
        for orientation in ("H", "V"):
            scale_node[orientation] = {
                "threshold_pass": [[0] * width for _ in range(height)],
                "negative_neighbour_magnitude": [[0] * width for _ in range(height)],
                "positive_neighbour_magnitude": [[0] * width for _ in range(height)],
                "local_maximum": [[0] * width for _ in range(height)],
                "sign_consistent": [[0] * width for _ in range(height)],
                "score_contribution": [[0] * width for _ in range(height)],
            }
        per_scale[j] = scale_node
    for r in range(height):
        for c in range(width):
            fine_signed_h = responses[1]["H"]["signed_response"][r][c]
            fine_signed_v = responses[1]["V"]["signed_response"][r][c]
            for j in scales:
                n_half = n_half_map[j]
                bound = lambda_numerator * n_half * maximum_value
                weight = weights[j - 1]
                for orientation in ("H", "V"):
                    centre_magnitude = responses[j][orientation]["magnitude"][r][c]
                    centre_signed = responses[j][orientation]["signed_response"][r][c]
                    threshold_pass = (
                        1
                        if lambda_denominator * centre_magnitude >= bound
                        else 0
                    )
                    if orientation == "H":
                        dr = 0
                        dc = 1
                    else:
                        dr = 1
                        dc = 0
                    r_neg = r - dr
                    c_neg = c - dc
                    r_pos = r + dr
                    c_pos = c + dc
                    if 0 <= r_neg < height and 0 <= c_neg < width:
                        negative_magnitude = responses[j][orientation]["magnitude"][r_neg][c_neg]
                    else:
                        negative_magnitude = _exact_outside_magnitude(
                            clean, height, width, r_neg, c_neg, j, orientation
                        )
                    if 0 <= r_pos < height and 0 <= c_pos < width:
                        positive_magnitude = responses[j][orientation]["magnitude"][r_pos][c_pos]
                    else:
                        positive_magnitude = _exact_outside_magnitude(
                            clean, height, width, r_pos, c_pos, j, orientation
                        )
                    local_maximum = (
                        1
                        if (
                            threshold_pass == 1
                            and centre_magnitude >= negative_magnitude
                            and centre_magnitude > positive_magnitude
                        )
                        else 0
                    )
                    if sign_policy == "OFF":
                        sign_consistent = 1
                    else:
                        if orientation == "H":
                            fine_signed = fine_signed_h
                        else:
                            fine_signed = fine_signed_v
                        if (
                            centre_signed != 0
                            and fine_signed != 0
                            and ((centre_signed > 0) == (fine_signed > 0))
                        ):
                            sign_consistent = 1
                        else:
                            sign_consistent = 0
                    contribution = weight * local_maximum * sign_consistent
                    node = per_scale[j][orientation]
                    node["threshold_pass"][r][c] = threshold_pass
                    node["negative_neighbour_magnitude"][r][c] = negative_magnitude
                    node["positive_neighbour_magnitude"][r][c] = positive_magnitude
                    node["local_maximum"][r][c] = local_maximum
                    node["sign_consistent"][r][c] = sign_consistent
                    node["score_contribution"][r][c] = contribution
    scores: dict[str, list[list[int]]] = {
        "H": [[0] * width for _ in range(height)],
        "V": [[0] * width for _ in range(height)],
    }
    for r in range(height):
        for c in range(width):
            total_h = 0
            total_v = 0
            for j in scales:
                total_h += per_scale[j]["H"]["score_contribution"][r][c]
                total_v += per_scale[j]["V"]["score_contribution"][r][c]
            scores["H"][r][c] = total_h
            scores["V"][r][c] = total_v
    fine_floor_pass: dict[str, list[list[int]]] = {
        "H": [[0] * width for _ in range(height)],
        "V": [[0] * width for _ in range(height)],
    }
    if fine_floor == "OFF":
        for r in range(height):
            for c in range(width):
                fine_floor_pass["H"][r][c] = 1
                fine_floor_pass["V"][r][c] = 1
    else:
        primary_bound = lambda_numerator * n_half_one * maximum_value
        for r in range(height):
            for c in range(width):
                magnitude_h = responses[1]["H"]["magnitude"][r][c]
                magnitude_v = responses[1]["V"]["magnitude"][r][c]
                fine_floor_pass["H"][r][c] = (
                    1 if lambda_denominator * magnitude_h >= primary_bound else 0
                )
                fine_floor_pass["V"][r][c] = (
                    1 if lambda_denominator * magnitude_v >= primary_bound else 0
                )
    orientation_marks: dict[str, list[list[int]]] = {
        "H": [[0] * width for _ in range(height)],
        "V": [[0] * width for _ in range(height)],
    }
    for r in range(height):
        for c in range(width):
            orientation_marks["H"][r][c] = (
                1
                if scores["H"][r][c] >= l_min and fine_floor_pass["H"][r][c] == 1
                else 0
            )
            orientation_marks["V"][r][c] = (
                1
                if scores["V"][r][c] >= l_min and fine_floor_pass["V"][r][c] == 1
                else 0
            )
    g_t: list[list[int]] = [[0] * width for _ in range(height)]
    for r in range(height):
        for c in range(width):
            g_t[r][c] = (
                1
                if orientation_marks["H"][r][c] == 1 or orientation_marks["V"][r][c] == 1
                else 0
            )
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
        "thresholds": dict(thresholds),
        "l_min": l_min,
    }
    return {
        "configuration": configuration,
        "responses": responses,
        "per_scale": per_scale,
        "scores": scores,
        "fine_floor_pass": fine_floor_pass,
        "orientation_marks": orientation_marks,
        "g_t": g_t,
    }
