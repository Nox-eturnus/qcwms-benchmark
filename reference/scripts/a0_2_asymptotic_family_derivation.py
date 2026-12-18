"""Deterministic A0.2 asymptotic-family derivation.

The module keeps the mathematically exact closed forms of the A0.1
conservative sensitivity/accounting model in one place and adds structured
derivations for the three registered asymptotic image families.  The cached
forms are model estimates, not frozen actual circuit costs.  Image queries
and queried-bit volume remain separate from arithmetic or gate costs.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
from collections.abc import Sequence
from enum import Enum
from fractions import Fraction
from numbers import Real
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = Path(__file__).resolve()
DEFAULT_JSON = ROOT / "artifacts" / "a0_2_asymptotic_family_derivation.json"
DEFAULT_MARKDOWN = ROOT / "a0_2_asymptotic_family_derivation.md"

REGISTERED_J = (1, 2, 3, 4)
REGISTERED_BIT_DEPTHS = (8, 12, 16)


class CachePolicy(str, Enum):
    """A0.1 raw or cached displacement policy."""

    RAW = "RAW"
    UNIT = "UNIT"
    HALF_SUPPORT = "HALF_SUPPORT"
    DISJOINT_LIMIT = "DISJOINT_LIMIT"


# A0.1 used this name for the three displacement sensitivities.  Keeping the
# alias makes the A0.2 extension easy to use beside the completed A0.1 module.
DisplacementCase = CachePolicy

CACHED_POLICIES = (
    CachePolicy.UNIT,
    CachePolicy.HALF_SUPPORT,
    CachePolicy.DISJOINT_LIMIT,
)

POLICY_FORMULAS = {
    "RAW": "Q_P_raw(J) = 16(4^J - 1)",
    "UNIT": "Q_P_unit(J) = (8/3)(4^J - 1) + 16(2^J - 1)",
    "HALF_SUPPORT": "Q_P_half(J) = 8(4^J - 1)",
    "DISJOINT_LIMIT": "Q_P_disjoint(J) = (40/3)(4^J - 1)",
}

POLICY_LEADING_CONSTANTS = {
    CachePolicy.RAW: Fraction(16),
    CachePolicy.UNIT: Fraction(8, 3),
    CachePolicy.HALF_SUPPORT: Fraction(8),
    CachePolicy.DISJOINT_LIMIT: Fraction(40, 3),
}

THETA_CERTIFICATE_CONSTANTS = {
    CachePolicy.RAW: (Fraction(12), Fraction(16), Fraction(16)),
    CachePolicy.UNIT: (Fraction(2), Fraction(32, 3), Fraction(8, 3)),
    CachePolicy.HALF_SUPPORT: (Fraction(6), Fraction(8), Fraction(8)),
    CachePolicy.DISJOINT_LIMIT: (Fraction(10), Fraction(40, 3), Fraction(40, 3)),
}

ACCOUNTING_MODEL_STATUS = {
    "name": "A0.1 conservative sensitivity/accounting model",
    "closed_forms_exact_within_model": True,
    "frozen_actual_oracle_costs": False,
    "actual_cost_status": "not frozen actual oracle costs",
    "manuscript_grade": False,
    "quality_status": "not manuscript-grade",
    "a2_geometry_and_schedule_frozen": False,
    "cached_constant_warning": (
        "Cached constants are sensitivity/model estimates, not frozen actual cached-circuit costs. "
        "A2 must prove support geometry, displacement, and a realizable reversible scheduling "
        "before actual cached-circuit constants can be established."
    ),
    "scope_note": (
        "Raw and cached Theta exponents are valid within this model; no A2 geometry or reversible "
        "schedule is frozen by A0.2."
    ),
}


def _require_j(J: Any) -> None:
    if isinstance(J, bool) or not isinstance(J, int) or J < 1:
        raise ValueError("J must be in the positive integers")


def _require_b(b: Any) -> None:
    if isinstance(b, bool) or not isinstance(b, int) or b < 1:
        raise ValueError("b must be positive")


def _require_dimension(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 2:
        raise ValueError(f"{name} must be an integer at least 2")


def _require_n(N: Any) -> None:
    if isinstance(N, bool) or not isinstance(N, int) or N < 1:
        raise ValueError("N must be a positive integer")


def _require_alpha(alpha: Any) -> None:
    if isinstance(alpha, bool) or not isinstance(alpha, Real):
        raise ValueError("alpha must satisfy 0 < alpha < 1")
    if not math.isfinite(float(alpha)) or not 0 < float(alpha) < 1:
        raise ValueError("alpha must satisfy 0 < alpha < 1")


def _require_policy(policy: Any) -> CachePolicy:
    if not isinstance(policy, CachePolicy):
        raise ValueError("policy must be a CachePolicy")
    return policy


def support_side(J: int) -> int:
    """Return the largest dyadic support side ``s_max = 2**J``."""

    _require_j(J)
    return 1 << J


def q_p_raw(J: int) -> int:
    """A0.1 raw closed form within the conservative accounting model."""

    _require_j(J)
    return 16 * (4**J - 1)


def q_p_unit(J: int) -> int:
    """A0.1 UNIT cached closed form within the conservative accounting model."""

    _require_j(J)
    value = Fraction(8, 3) * (4**J - 1) + 16 * (2**J - 1)
    if value.denominator != 1:
        raise ArithmeticError("UNIT closed form was not integral")
    return value.numerator


def q_p_half(J: int) -> int:
    """A0.1 HALF_SUPPORT cached closed form within the conservative accounting model."""

    _require_j(J)
    return 8 * (4**J - 1)


def q_p_disjoint(J: int) -> int:
    """A0.1 DISJOINT_LIMIT cached closed form within the conservative accounting model."""

    _require_j(J)
    value = Fraction(40, 3) * (4**J - 1)
    if value.denominator != 1:
        raise ArithmeticError("DISJOINT_LIMIT closed form was not integral")
    return value.numerator


def q_p_cached(J: int, policy: CachePolicy) -> int:
    """Return an A0.1 model closed form for one of the four policies."""

    _require_j(J)
    policy = _require_policy(policy)
    if policy is CachePolicy.RAW:
        return q_p_raw(J)
    if policy is CachePolicy.UNIT:
        return q_p_unit(J)
    if policy is CachePolicy.HALF_SUPPORT:
        return q_p_half(J)
    return q_p_disjoint(J)


def raw_cumulative(J: int) -> int:
    """Compatibility spelling matching the A0.1 helper."""

    return q_p_raw(J)


def cache_cumulative(J: int, policy: CachePolicy) -> int:
    """Compatibility spelling matching the A0.1 helper."""

    return q_p_cached(J, policy)


def queried_data_bits(J: int, b: int, policy: CachePolicy) -> int:
    """Return queried-bit volume, distinct from image-query count."""

    _require_j(J)
    _require_b(b)
    return b * q_p_cached(J, policy)


def leading_constant(policy: CachePolicy) -> Fraction:
    """Coefficient of ``4**J`` in each A0.1 model closed form."""

    policy = _require_policy(policy)
    return POLICY_LEADING_CONSTANTS[policy]


def unit_lower_order_term(J: int) -> int:
    """The explicit lower-order ``16(2**J - 1)`` term in UNIT."""

    _require_j(J)
    return 16 * (2**J - 1)


def normalized_query_ratio(J: int, policy: CachePolicy) -> Fraction:
    """Return the exact model ratio ``Q_P(J) / 4**J``."""

    _require_j(J)
    _require_policy(policy)
    return Fraction(q_p_cached(J, policy), 4**J)


def unit_lower_order_ratio(J: int) -> Fraction:
    """Return the exact normalized UNIT lower-order contribution."""

    _require_j(J)
    return Fraction(unit_lower_order_term(J), 4**J)


def unit_lower_order_limit() -> Fraction:
    """Return the limit of the normalized UNIT lower-order contribution."""

    return Fraction(0)


def theta_certificate(policy: CachePolicy) -> dict[str, Fraction]:
    """Return exact positive bounds certifying ``Theta(4**J)`` for all J>=1."""

    policy = _require_policy(policy)
    lower, upper, limit = THETA_CERTIFICATE_CONSTANTS[policy]
    return {
        "lower_constant": lower,
        "upper_constant": upper,
        "limit": limit,
    }


def verify_theta_certificate(J: int, policy: CachePolicy) -> bool:
    """Check the certificate inequality using exact rational arithmetic."""

    _require_j(J)
    certificate = theta_certificate(policy)
    q_p = Fraction(q_p_cached(J, policy))
    normalized = q_p / 4**J
    return certificate["lower_constant"] <= normalized <= certificate["upper_constant"]


def _fraction_text(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def _theorem_data() -> tuple[dict[str, Any], ...]:
    """Return immutable-in-practice metadata for AF-1, AF-2, and AF-3."""

    inheritance = (
        "A0.1 model accounting preserves both H and V orientation paths and exact clean compute/uncompute, "
        "and no cross-scale nesting; cached policies change constants, not exponents. "
        "The clean-compute/uncompute factor two remains in every policy."
    )
    return (
        {
            "family": "AF-1",
            "name": "fixed-pixel-scale family",
            "limit": {
                "N": "N -> infinity by enlarging the image domain",
                "J": "J0 = O(1) held fixed",
                "s_max": "2^J0 = O(1) held fixed",
            },
            "held_fixed": [
                "bit depth b",
                "cache/displacement policy",
                "finite registered scale set and H/V predicate definition",
            ],
            "derivation": {
                "q_p": "Q_P(N) = Q_P(J0; policy)",
                "dominance": "4^J0 is a fixed constant independent of N",
                "queried_bits": "b * Q_P(J0; policy) for fixed b",
            },
            "scaling": {
                "Q_P": "Theta(1)",
                "queried_data_bits": "Theta(1) for fixed b",
                "arithmetic_and_gate_costs": "separate from image-query scaling",
            },
            "interpretation": {
                "finite_filter_bank_multiscale": True,
                "scene_relative_scale_space": False,
                "description": (
                    "AF-1 remains multiscale over a finite set of pixel-scale supports, "
                    "but is not a scene-relative scale-space limit."
                ),
            },
            "caveats": {
                "cross_scale_nesting": "not assumed",
                "growing_bit_depth": "would multiply queried-bit volume by b(N)",
            },
            "inheritance": {"A0.1": inheritance},
        },
        {
            "family": "AF-2",
            "name": "scene-relative-scale family",
            "limit": {
                "image_dimensions": "image dimensions grow with s_max = Theta(min(H,W))",
                "J": "Theta(log2(min(H,W)))",
                "s_max": "Theta(min(H,W))",
            },
            "held_fixed": [
                "bit depth b",
                "cache/displacement policy",
                "explicit-support A0.1 query accounting and no cross-scale nesting",
            ],
            "derivation": {
                "q_p": "Q_P = Theta(4^J) = Theta(s_max^2) = Theta(min(H,W)^2)",
                "square_family": "Theta(min(H,W)^2) = Theta(HW) = Theta(N)",
                "rectangular_family": "Theta(min(H,W)^2) may be o(N)",
                "queried_bits": "b * Q_P for fixed b",
            },
            "scaling": {
                "Q_P": "Theta(min(H,W)^2)",
                "J": "Theta(log2(min(H,W)))",
                "Q_P_square_or_bounded_aspect_ratio": "Theta(N)",
                "queried_data_bits": "Theta(b * min(H,W)^2)",
                "arithmetic_and_gate_costs": "separate from image-query scaling",
            },
            "caveats": {
                "bounded_aspect_ratio_only_for_Theta_N": True,
                "unbounded_aspect_ratio": (
                    "For an unbounded aspect-ratio family, min(H,W)^2 = o(HW) = o(N); "
                    "do not overclaim Theta(N)."
                ),
                "cross_scale_nesting": "not assumed",
            },
            "inheritance": {"A0.1": inheritance},
        },
        {
            "family": "AF-3",
            "name": "intermediate-growth sensitivity family",
            "limit": {
                "N": "N -> infinity",
                "alpha": "fixed 0 < alpha < 1",
                "s_max": "Theta(N^(alpha/2))",
                "J": "(alpha/2) log2 N + O(1)",
            },
            "held_fixed": [
                "alpha in (0,1)",
                "bit depth b",
                "cache/displacement policy",
                "A0.1 H/V multiplicity, clean uncomputation, and no cross-scale nesting",
            ],
            "derivation": {
                "q_p": "Q_P(N) = Theta(s_max^2) = Theta(N^alpha)",
                "queried_bits": "b * Q_P(N) for fixed b",
                "growing_bit_depth": "If b = b(N), queried bits acquire a multiplicative b(N)",
            },
            "scaling": {
                "Q_P": "Theta(N^alpha)",
                "queried_data_bits": "Theta(N^alpha) for fixed b",
                "arithmetic_and_gate_costs": "separate from image-query scaling",
            },
            "caveats": {
                "policy_constants": "cached policies change constants, not alpha",
                "cross_scale_nesting": "not assumed",
                "alpha_validation": "strictly 0 < alpha < 1",
            },
            "inheritance": {"A0.1": inheritance},
        },
    )


_THEOREM_BY_FAMILY = {item["family"]: item for item in _theorem_data()}


def theorem(family: str) -> dict[str, Any]:
    """Return a copy of one structured AF theorem record."""

    if family not in _THEOREM_BY_FAMILY:
        raise ValueError("family must be one of AF-1, AF-2, AF-3")
    return copy.deepcopy(_THEOREM_BY_FAMILY[family])


def theorems() -> list[dict[str, Any]]:
    """Return AF records in their deterministic registration order."""

    return [theorem(family) for family in ("AF-1", "AF-2", "AF-3")]


def af1_derivation(
    J0: int,
    policy: CachePolicy = CachePolicy.UNIT,
    b: int = 8,
) -> dict[str, Any]:
    """Evaluate the finite fixed-scale AF-1 instance at ``J0``."""

    _require_j(J0)
    _require_b(b)
    policy = _require_policy(policy)
    q_p = q_p_cached(J0, policy)
    return {
        "family": "AF-1",
        "J": J0,
        "J0": J0,
        "s_max": support_side(J0),
        "policy": policy.value,
        "b": b,
        "q_p": q_p,
        "queried_data_bits": b * q_p,
        "q_p_scaling": "Theta(1) as N -> infinity with J0, b, and policy fixed",
        "scene_relative_scale_space": False,
    }


def _scene_relative_j(min_side: int) -> int:
    # Largest dyadic support not exceeding the smaller image side.  This is a
    # representative sequence for the Theta(min(H,W)) AF-2 family.
    return max(1, min_side.bit_length() - 1)


def af2_derivation(
    H: int,
    W: int,
    b: int = 8,
    policy: CachePolicy = CachePolicy.UNIT,
) -> dict[str, Any]:
    """Evaluate a representative finite AF-2 shape and its scaling labels."""

    _require_dimension(H, "H")
    _require_dimension(W, "W")
    _require_b(b)
    policy = _require_policy(policy)
    min_side = min(H, W)
    max_side = max(H, W)
    J = _scene_relative_j(min_side)
    q_p = q_p_cached(J, policy)
    aspect_ratio = max_side / min_side
    N = H * W
    return {
        "family": "AF-2",
        "H": H,
        "W": W,
        "N": N,
        "min_side": min_side,
        "max_side": max_side,
        "aspect_ratio": aspect_ratio,
        "J": J,
        "s_max": support_side(J),
        "policy": policy.value,
        "b": b,
        "q_p": q_p,
        "queried_data_bits": b * q_p,
        "min_side_squared": min_side**2,
        "sample_is_square": H == W,
        "bounded_aspect_ratio_family_status": "not_inferred_from_single_sample",
        "theta_n_requires_bounded_aspect_ratio_family": True,
        "theta_n_condition": (
            "Theta(N) requires an externally stated bounded-aspect-ratio image family; "
            "a single finite sample cannot establish that family assumption."
        ),
        "q_p_scaling": "Theta(min(H,W)^2)",
        "unbounded_aspect_ratio_warning": "For an unbounded aspect-ratio family, min(H,W)^2 can be o(N); no Theta(N) claim is made.",
    }


def af3_derivation(
    alpha: Real,
    N: int | None = None,
    b: int = 8,
    policy: CachePolicy = CachePolicy.UNIT,
) -> dict[str, Any]:
    """Evaluate a representative dyadic AF-3 instance when ``N`` is supplied."""

    _require_alpha(alpha)
    _require_b(b)
    policy = _require_policy(policy)
    alpha_float = float(alpha)
    result: dict[str, Any] = {
        "family": "AF-3",
        "alpha": alpha_float,
        "policy": policy.value,
        "b": b,
        "s_max_asymptotic": "Theta(N^(alpha/2))",
        "J_asymptotic": "(alpha/2) log2 N + O(1)",
        "q_p_exponent": alpha_float,
        "q_p_scaling": "Theta(N^alpha)",
        "queried_data_bits_scaling": "Theta(N^alpha) for fixed b",
    }
    if N is None:
        result.update({"N": None, "J": None, "s_max": None, "q_p": None, "queried_data_bits": None})
        return result
    _require_n(N)
    J = max(1, math.floor((alpha_float / 2) * math.log2(N)))
    q_p = q_p_cached(J, policy)
    result.update(
        {
            "N": N,
            "J": J,
            "s_max": support_side(J),
            "q_p": q_p,
            "queried_data_bits": b * q_p,
        }
    )
    return result


def _fraction_payload(value: Fraction) -> dict[str, int | str]:
    return {
        "numerator": value.numerator,
        "denominator": value.denominator,
        "text": _fraction_text(value),
    }


def theta_proof_certificates() -> dict[str, dict[str, Any]]:
    """Return JSON-safe proof certificates for every registered policy."""

    certificates: dict[str, dict[str, Any]] = {}
    ratio_formula = {
        CachePolicy.RAW: "16(1 - 4^-J)",
        CachePolicy.UNIT: "(8/3)(1 - 4^-J) + 16(2^-J - 4^-J)",
        CachePolicy.HALF_SUPPORT: "8(1 - 4^-J)",
        CachePolicy.DISJOINT_LIMIT: "(40/3)(1 - 4^-J)",
    }
    for policy in CachePolicy:
        certificate = theta_certificate(policy)
        lower = certificate["lower_constant"]
        upper = certificate["upper_constant"]
        certificates[policy.value] = {
            "valid_for": {"J_min": 1, "domain": "all integers J >= 1"},
            "lower_constant": _fraction_payload(lower),
            "upper_constant": _fraction_payload(upper),
            "limit": _fraction_payload(certificate["limit"]),
            "lower_bound": f"{_fraction_text(lower)} * 4^J <= Q_P(J)",
            "upper_bound": f"Q_P(J) <= {_fraction_text(upper)} * 4^J",
            "normalized_ratio": ratio_formula[policy],
            "certificate_helper": "verify_theta_certificate(J, policy)",
        }
    certificates[CachePolicy.UNIT.value]["lower_order_decay"] = {
        "term": "16(2^J - 1)",
        "normalized_term": "16(2^-J - 4^-J)",
        "decay_fact": "2^J / 4^J = 2^-J -> 0",
        "limit": _fraction_payload(unit_lower_order_limit()),
    }
    return certificates


def build_payload() -> dict[str, Any]:
    """Build the complete machine-readable A0.2 artifact."""

    totals = {
        policy.value: [q_p_cached(J, policy) for J in REGISTERED_J]
        for policy in CachePolicy
    }
    formulas = {
        **POLICY_FORMULAS,
        "s_max": "2^J",
        "queried_data_bits": "b * Q_P",
        "AF-1": "J = J0 = O(1), N -> infinity",
        "AF-2": "s_max = Theta(min(H,W)), J = Theta(log2(min(H,W)))",
        "AF-3": "s_max = Theta(N^(alpha/2)), J = (alpha/2) log2 N + O(1)",
    }
    return {
        "schema_version": 1,
        "phase": "A0.2",
        "scope": "Asymptotic-family derivation extending A0.1 support/query arithmetic",
        "accounting_model_status": copy.deepcopy(ACCOUNTING_MODEL_STATUS),
        "registered": {
            "J": list(REGISTERED_J),
            "bit_depths": list(REGISTERED_BIT_DEPTHS),
            "policies": [policy.value for policy in CachePolicy],
            "cached_policies": [policy.value for policy in CACHED_POLICIES],
            "totals": totals,
        },
        "formulas": formulas,
        "policy_constants": {
            policy.value: {
                "leading_constant_of_4_to_J": _fraction_text(leading_constant(policy)),
                "lower_order_term": (
                    "16(2^J - 1)" if policy is CachePolicy.UNIT else "constant term only"
                ),
                "exponent": "Theta(4^J) for fixed policy",
                "theta_proof_certificate": theta_proof_certificates()[policy.value],
            }
            for policy in CachePolicy
        },
        "theta_proof_certificates": theta_proof_certificates(),
        "assumptions": [
            "Fixed b means queried data bits equal b * Q_P and have the same N exponent as Q_P.",
            "Fixed cache/displacement policy changes constants, not the Q_P exponent.",
            "Raw and cached A0.1 model closed forms include exact clean compute/uncompute within the model.",
            "H and V orientation multiplicity is preserved; the factor two for clean uncomputation is retained.",
            "No cross-scale nesting is assumed.",
            "Arithmetic and gate costs remain separate from image-query counts.",
        ],
        "resource_separation": {
            "image_queries": "Q_P(N)",
            "queried_data_bits": "b(N) * Q_P(N)",
            "fixed_b_effect": "same N exponent as Q_P(N)",
            "growing_b_effect": "multiplicative b(N) factor",
            "arithmetic_and_gate_costs": "not folded into Q_P or queried-bit volume",
        },
        "theorems": theorems(),
    }


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---:" if index else "---" for index in range(len(headers))) + " |",
    ]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def render_markdown(payload: dict[str, Any] | None = None) -> str:
    """Render a human-readable deterministic report from structured payload."""

    if payload is None:
        payload = build_payload()
    totals = payload["registered"]["totals"]
    total_rows = [
        (J, totals["RAW"][J - 1], totals["UNIT"][J - 1], totals["HALF_SUPPORT"][J - 1], totals["DISJOINT_LIMIT"][J - 1])
        for J in payload["registered"]["J"]
    ]
    proof_rows = [
        (
            policy,
            payload["theta_proof_certificates"][policy]["lower_bound"],
            payload["theta_proof_certificates"][policy]["upper_bound"],
            payload["theta_proof_certificates"][policy]["normalized_ratio"],
            payload["theta_proof_certificates"][policy]["limit"]["text"],
        )
        for policy in payload["registered"]["policies"]
    ]
    sections = [
        "# A0.2 Asymptotic-Family Derivation",
        "",
        "## Scope and preserved A0.1 arithmetic",
        "",
        "This deterministic report derives the three mandatory asymptotic image families from the completed A0.1 support/query model.",
        "All raw and cached model totals include clean compute/uncompute; H and V orientation multiplicity is preserved, and the factor two for clean uncomputation is retained.",
        "No cross-scale nesting is assumed. Arithmetic and gate costs remain separate from image-oracle queries.",
        "",
        "## A0.1 model status and limitations",
        "",
        "The closed forms below are mathematically exact within the A0.1 conservative sensitivity/accounting model.",
        "They are not frozen actual oracle costs and are not manuscript-grade.",
        "Cached constants remain sensitivity/model estimates: A2 must prove support geometry and displacement plus a realizable reversible scheduling before actual cached-circuit constants can be established.",
        "The raw/cached Theta exponents remain valid within this model; A0.2 does not freeze A2 geometry or a reversible schedule.",
        "",
        "The closed forms within this model are:",
        "",
        "- `Q_P_raw(J) = 16(4^J - 1)`.",
        "- `Q_P_unit(J) = (8/3)(4^J - 1) + 16(2^J - 1)`.",
        "- `Q_P_half(J) = 8(4^J - 1)`.",
        "- `Q_P_disjoint(J) = (40/3)(4^J - 1)`.",
        "",
        "Each is `Theta(4^J) = Theta(s_max^2)` for fixed policy. Cached policies change constants, not these exponents; the UNIT policy explicitly retains its lower-order `16(2^J - 1)` term.",
        "",
        "## Theta proof certificates within the A0.1 model",
        "",
        "Let `R_P(J) = Q_P(J) / 4^J`. For every integer `J >= 1`, the table gives positive lower and upper constants proving `lower * 4^J <= Q_P(J) <= upper * 4^J`, together with the exact normalized ratio and its limit.",
        "",
        _markdown_table(
            ("policy", "lower bound", "upper bound", "normalized ratio", "limit"),
            proof_rows,
        ),
        "",
        "For UNIT, `16(2^J - 1) / 4^J = 16(2^-J - 4^-J)` and `2^J / 4^J = 2^-J -> 0`, so the lower-order term cannot change the exponent.",
        "",
        "## Registered A0.1 totals",
        "",
        _markdown_table(
            ("J", "Q_P_raw(J)", "Q_P_unit(J)", "Q_P_half(J)", "Q_P_disjoint(J)"),
            total_rows,
        ),
        "",
        "A queried-bit volume is a separate resource: `queried_data_bits = b * Q_P`. Fixed bit depth changes the multiplicative constant, not the N exponent; growing `b(N)` contributes a multiplicative `b(N)` factor.",
        "",
        "## AF-1 — fixed-pixel-scale family",
        "",
        "Held fixed: bit depth `b`, cache/displacement policy, and `J = J0 = O(1)` while `N -> infinity` by enlarging the image domain.",
        "",
        "With `s_max = 2^J0 = O(1)`, `Q_P(N) = Q_P(J0; policy) = Theta(1)` and queried-bit volume is also `Theta(1)` for fixed `b`.",
        "This remains finite/filter-bank multiscale, but it is not a scene-relative scale-space limit.",
        "",
        "## AF-2 — scene-relative-scale family",
        "",
        "Held fixed: bit depth `b`, cache/displacement policy, explicit A0.1 support accounting, and no cross-scale nesting. Let `s_max = Theta(min(H,W))` and `J = Theta(log2(min(H,W)))`.",
        "",
        "Then `Q_P = Theta(4^J) = Theta(s_max^2) = Theta(min(H,W)^2)`.",
        "For square or bounded aspect ratio image families, `min(H,W)^2 = Theta(HW) = Theta(N)`, so and only so does this simplify to `Theta(N)`.",
        "For an unbounded aspect-ratio family, `min(H,W)^2` may be `o(N)`; no universal `Theta(N)` claim is made.",
        "",
        "## AF-3 — intermediate-growth sensitivity family",
        "",
        "Held fixed: `0 < alpha < 1`, bit depth `b`, cache/displacement policy, H/V multiplicity, clean uncomputation, and no cross-scale nesting. Let `s_max = Theta(N^(alpha/2))` and `J = (alpha/2) log2 N + O(1)`.",
        "",
        "Therefore `Q_P(N) = Theta(s_max^2) = Theta(N^alpha)`. For fixed `b`, queried-bit volume has the same `N^alpha` exponent; if `b = b(N)`, it is multiplied by `b(N)`.",
        "",
        "## Structured theorem assumptions",
        "",
    ]
    for item in payload["theorems"]:
        sections.extend(
            [
                f"### {item['family']} — {item['name']}",
                "",
                "Held fixed: " + "; ".join(item["held_fixed"]) + ".",
                "",
                "- Limit: " + "; ".join(f"{key} = {value}" for key, value in item["limit"].items()) + ".",
                "- Query scaling: `" + item["scaling"]["Q_P"] + "`.",
                "- A0.1 inheritance: " + item["inheritance"]["A0.1"],
                "",
            ]
        )
    sections.extend(
        [
            "## Reproduction",
            "",
            "From the workspace root, run:",
            "",
            "```text",
            "python scripts/a0_2_asymptotic_family_derivation.py",
            "```",
            "",
        ]
    )
    return "\n".join(sections)


def write_json(path: str | Path, payload: dict[str, Any] | None = None) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if payload is None:
        payload = build_payload()
    data = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        handle.write(data)
        handle.write("\n")


def write_markdown(path: str | Path, payload: dict[str, Any] | None = None) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        handle.write(render_markdown(payload).rstrip("\n"))
        handle.write("\n")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate deterministic A0.2 asymptotic-family artifacts")
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parse_args(argv)
    payload = build_payload()
    write_json(arguments.json, payload)
    write_markdown(arguments.markdown, payload)
    print("A0.2: generated 4 policies and 3 asymptotic families")
    print(f"JSON: {arguments.json.resolve()}")
    print(f"Markdown: {arguments.markdown.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
