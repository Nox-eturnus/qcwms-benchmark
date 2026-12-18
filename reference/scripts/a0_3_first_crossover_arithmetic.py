"""Deterministic A0.3 first-crossover arithmetic.

This module is deliberately a bounded arithmetic ledger, not an exact BBHT or
reversible-oracle implementation.  It imports the completed A0.2 module for
the registered ``Q_P`` policy values and combines those values with exact
integer/rational retrieval comparisons and validity-qualified C-RAM terms.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from enum import Enum
from fractions import Fraction
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = Path(__file__).resolve()
DEFAULT_CSV = ROOT / "artifacts" / "a0_3_first_crossover_arithmetic.csv"
DEFAULT_JSON = ROOT / "artifacts" / "a0_3_first_crossover_arithmetic.json"
DEFAULT_MARKDOWN = ROOT / "a0_3_first_crossover_arithmetic.md"


def _load_a02_module() -> Any:
    """Load A0.2 by filename so scripts remains usable without a package."""

    path = MODULE_PATH.with_name("a0_2_asymptotic_family_derivation.py")
    spec = importlib.util.spec_from_file_location("_a0_3_a02_dependency", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load A0.2 dependency from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_A02 = _load_a02_module()
CachePolicy = _A02.CachePolicy
POLICY_FORMULAS = dict(_A02.POLICY_FORMULAS)


class ConnectivityClass(str, Enum):
    """Registered marked-set structures used to qualify C-RAM contour claims."""

    ISOLATED_UNSTRUCTURED = "ISOLATED_UNSTRUCTURED"
    MULTI_COMPONENT = "MULTI_COMPONENT"
    SINGLE_CONNECTED_COMPONENT = "SINGLE_CONNECTED_COMPONENT"


REGISTERED_N = (256, 1024, 4096, 16384)
REGISTERED_RHO = (
    Fraction(1, 256),
    Fraction(1, 64),
    Fraction(1, 16),
    Fraction(1, 4),
)
REGISTERED_J = (1, 2, 3, 4)
REGISTERED_POLICIES = tuple(CachePolicy)
REGISTERED_CONNECTIVITY = tuple(ConnectivityClass)

QUANTUM_MODEL_LABEL = (
    "unit-constant amplitude-amplification order proxy; explicitly not exact "
    "BBHT/Grover calls and not a success-probability guarantee"
)
SEQUENTIAL_EXCLUSION_ASSUMPTION = (
    "Sequential exclusion/update is an optimistic accounting assumption; actual "
    "reversible membership/update cost is deferred to D2."
)
QUANTUM_STRESS_BEHAVIOR = (
    "K=M stress test has Theta(sqrt(N*M)) sequential-exclusion predicate-call "
    "behavior under this order proxy and an Omega(K) output lower bound; it is "
    "not presented as a quantum speedup or the primary task."
)


def _require_positive_int(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


def _require_grid_j(value: Any) -> None:
    _require_positive_int(value, "J")
    if value not in REGISTERED_J:
        raise ValueError(f"J must be one of {REGISTERED_J}")


def _require_policy(policy: Any) -> CachePolicy:
    if not isinstance(policy, CachePolicy):
        raise ValueError("policy must be a CachePolicy")
    return policy


def _require_connectivity(connectivity: Any) -> ConnectivityClass:
    if not isinstance(connectivity, ConnectivityClass):
        raise ValueError("connectivity must be a ConnectivityClass")
    return connectivity


def _validate_marked_domain(N: Any, M: Any) -> None:
    _require_positive_int(N, "N")
    _require_positive_int(M, "M")
    if M > N:
        raise ValueError("M must be less than or equal to N")


def _validate_k(M: int, K: Any) -> None:
    _require_positive_int(K, "K")
    if K > M:
        raise ValueError("K must satisfy 1 <= K <= M")


def _fraction_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def marked_count_from_rho(N: int, rho: Fraction | int) -> int:
    """Return an exact integral ``M=N*rho`` for a positive rational fraction."""

    _require_positive_int(N, "N")
    if isinstance(rho, bool) or not isinstance(rho, (Fraction, int)):
        raise ValueError("rho must be an exact Fraction or integer")
    rational = Fraction(rho)
    if rational <= 0 or rational > 1:
        raise ValueError("rho must satisfy 0 < rho <= 1")
    numerator = N * rational.numerator
    if numerator % rational.denominator:
        raise ValueError("rho must produce an integral M for N")
    M = numerator // rational.denominator
    _validate_marked_domain(N, M)
    return M


@dataclass(frozen=True)
class CrossoverCase:
    """One validated arithmetic instance from the registered A0.3 grid."""

    N: int
    M: int
    J: int
    K: int
    policy: CachePolicy
    connectivity: ConnectivityClass

    def __post_init__(self) -> None:
        _validate_marked_domain(self.N, self.M)
        _require_grid_j(self.J)
        _validate_k(self.M, self.K)
        _require_policy(self.policy)
        _require_connectivity(self.connectivity)

    @property
    def rho(self) -> Fraction:
        return Fraction(self.M, self.N)


def ceil_sqrt_ratio(numerator: int, denominator: int) -> int:
    """Return ``ceil(sqrt(numerator / denominator))`` without floats."""

    _require_positive_int(numerator, "numerator")
    _require_positive_int(denominator, "denominator")
    floor_candidate = math.isqrt(numerator // denominator)
    if floor_candidate * floor_candidate * denominator == numerator:
        return floor_candidate
    return floor_candidate + 1


def t_find_predicate_calls(N: int, M: int) -> int:
    """A0 order proxy ``ceil(sqrt(N/M))`` for one marked location."""

    _validate_marked_domain(N, M)
    return ceil_sqrt_ratio(N, M)


def t_k_predicate_calls(N: int, M: int, K: int) -> int:
    """Sequential-exclusion order proxy with exact integer square-root ceilings."""

    _validate_marked_domain(N, M)
    _validate_k(M, K)
    return sum(ceil_sqrt_ratio(N, M - r) for r in range(K))


def quantum_image_queries(predicate_calls: int, q_p: int) -> int:
    """Multiply predicate calls by an inherited integer A0.2 ``Q_P`` value."""

    _require_positive_int(predicate_calls, "predicate_calls")
    _require_positive_int(q_p, "q_p")
    return predicate_calls * q_p


def q_p_for_policy(J: int, policy: CachePolicy) -> int:
    """Use A0.2's policy implementation as the sole ``Q_P`` source."""

    _require_grid_j(J)
    _require_policy(policy)
    return int(_A02.q_p_cached(J, policy))


def random_expected_t_find(N: int, M: int) -> Fraction:
    """C-BB expected random queries with replacement for the first hit."""

    _validate_marked_domain(N, M)
    return Fraction(N, M)


def random_expected_t_k_distinct(N: int, M: int, K: int) -> Fraction:
    """C-BB expected random-with-replacement queries for K distinct marks."""

    _validate_marked_domain(N, M)
    _validate_k(M, K)
    return sum((Fraction(N, M - r) for r in range(K)), Fraction(0, 1))


def permutation_expected_probes(N: int, M: int, K: int) -> Fraction:
    """Expected probes to the K-th mark in a random permutation."""

    _validate_marked_domain(N, M)
    _validate_k(M, K)
    return Fraction(K * (N + 1), M + 1)


def exhaustive_worst_case_probes(N: int, M: int, K: int) -> int:
    """Guaranteed/adversarial probes needed to expose K marked locations."""

    _validate_marked_domain(N, M)
    _validate_k(M, K)
    return N - M + K


def k_variants(M: int) -> tuple[int, ...]:
    """Return deduplicated ``1``, ``min(4,M)``, and ``M`` variants."""

    _require_positive_int(M, "M")
    return tuple(dict.fromkeys((1, min(4, M), M)))


def c_ram_ledger(
    N: int,
    J: int,
    K: int,
    connectivity: ConnectivityClass,
) -> dict[str, Any]:
    """Return primitive C-RAM event counts plus qualified symbolic bounds."""

    _require_positive_int(N, "N")
    _require_grid_j(J)
    _require_positive_int(K, "K")
    if K > N:
        raise ValueError("K must be less than or equal to N")
    _require_connectivity(connectivity)

    if connectivity is ConnectivityClass.SINGLE_CONNECTED_COMPONENT:
        contour_eligible = True
        contour_bound = (
            "conditional O(K) traversal after a valid seed when requested outputs "
            "lie in that single component"
        )
        contour_assumption = "A valid seed and same-component requested outputs are required."
    elif connectivity is ConnectivityClass.MULTI_COMPONENT:
        contour_eligible = False
        contour_bound = (
            "requires component/seed accounting; do not collapse fragmented components "
            "to O(K)"
        )
        contour_assumption = "Each component/seed and any inter-component accounting must be charged."
    else:
        contour_eligible = False
        contour_bound = "no contour shortcut for isolated/unstructured marks"
        contour_assumption = "No connected-curve assumption is available."

    return {
        "image_load_reads": N,
        "one_pass_image_loading_bound": "Theta(N)",
        "integral_prefix_validity": "valid where rectangular box sums are valid",
        "integral_build_work_bound": "O(N)",
        "integral_memory_bound": "O(N)",
        "integral_location_scale_response_events": 2 * N * J,
        "integral_location_scale_response_bound": "O(N*J)",
        "recursive_location_scale_response_events": 2 * N * J,
        "recursive_upper_bound": (
            "O(N*J) conservative upper bound unless a stronger frozen recurrence is later proved"
        ),
        "output_emission_events": K,
        "output_lower_bound": "Omega(K)",
        "output_emission_bound": "O(K) emission once known",
        "orientation_assumption": (
            "2 orientations, H and V: one H/V location-scale response event per "
            "orientation, with factor 2 explicit; Q_P separately inherits clean compute/uncompute"
        ),
        "contour_shortcut_eligible": contour_eligible,
        "contour_bound": contour_bound,
        "contour_assumption": contour_assumption,
        "universal_shortcut_warning": (
            "No universal shortcut is valid without connectivity and component assumptions."
        ),
    }


@dataclass(frozen=True)
class CrossoverRow:
    N: int
    rho_numerator: int
    rho_denominator: int
    rho: str
    M: int
    J: int
    K: int
    q_p_policy: str
    Q_P: int
    connectivity_class: str
    is_k_m_stress_test: bool
    quantum_task_status: str
    quantum_model_label: str
    sequential_exclusion_assumption: str
    quantum_t_find_predicate_calls: int
    quantum_t_k_predicate_calls: int
    quantum_t_find_image_queries: int
    quantum_t_k_image_queries: int
    quantum_output_lower_bound: str
    quantum_stress_behavior: str
    c_bb_random_t_find_expected_numerator: int
    c_bb_random_t_find_expected_denominator: int
    c_bb_random_t_find_expected_text: str
    c_bb_random_t_k_distinct_expected_numerator: int
    c_bb_random_t_k_distinct_expected_denominator: int
    c_bb_random_t_k_distinct_expected_text: str
    c_bb_permutation_expected_numerator: int
    c_bb_permutation_expected_denominator: int
    c_bb_permutation_expected_text: str
    c_bb_exhaustive_worst_case_probes: int
    c_bb_random_semantics: str
    c_bb_permutation_semantics: str
    c_bb_exhaustive_semantics: str
    input_model: str
    input_loading_bound: str
    input_loading_forbids_end_to_end_sublinear_claim: bool
    c_ram_image_load_reads: int
    c_ram_integral_location_scale_response_events: int
    c_ram_recursive_location_scale_response_events: int
    c_ram_output_emission_events: int
    c_ram_contour_shortcut_eligible: bool
    c_ram_contour_bound: str
    c_ram_contour_assumption: str
    c_ram_orientation_assumption: str
    c_ram_one_pass_bound: str
    c_ram_integral_build_bound: str
    c_ram_integral_memory_bound: str
    c_ram_integral_response_bound: str
    c_ram_recursive_bound: str
    c_ram_output_lower_bound: str
    c_ram_output_emission_bound: str
    c_ram_universal_shortcut_warning: str


def _fraction_columns(value: Fraction) -> tuple[int, int, str]:
    return value.numerator, value.denominator, _fraction_text(value)


def row_for_case(case: CrossoverCase) -> CrossoverRow:
    """Compute one complete quantum/C-BB/C-RAM ledger row."""

    q_p = q_p_for_policy(case.J, case.policy)
    t_find = t_find_predicate_calls(case.N, case.M)
    t_k = t_k_predicate_calls(case.N, case.M, case.K)
    random_find = random_expected_t_find(case.N, case.M)
    random_k = random_expected_t_k_distinct(case.N, case.M, case.K)
    permutation = permutation_expected_probes(case.N, case.M, case.K)
    ram = c_ram_ledger(case.N, case.J, case.K, case.connectivity)
    random_find_n, random_find_d, random_find_text = _fraction_columns(random_find)
    random_k_n, random_k_d, random_k_text = _fraction_columns(random_k)
    permutation_n, permutation_d, permutation_text = _fraction_columns(permutation)
    stress = case.K == case.M
    return CrossoverRow(
        N=case.N,
        rho_numerator=case.rho.numerator,
        rho_denominator=case.rho.denominator,
        rho=_fraction_text(case.rho),
        M=case.M,
        J=case.J,
        K=case.K,
        q_p_policy=case.policy.value,
        Q_P=q_p,
        connectivity_class=case.connectivity.value,
        is_k_m_stress_test=stress,
        quantum_task_status="K_M_STRESS_TEST" if stress else "PRIMARY_K_DISTINCT_RETRIEVAL",
        quantum_model_label=QUANTUM_MODEL_LABEL,
        sequential_exclusion_assumption=SEQUENTIAL_EXCLUSION_ASSUMPTION,
        quantum_t_find_predicate_calls=t_find,
        quantum_t_k_predicate_calls=t_k,
        quantum_t_find_image_queries=quantum_image_queries(t_find, q_p),
        quantum_t_k_image_queries=quantum_image_queries(t_k, q_p),
        quantum_output_lower_bound="Omega(K)",
        quantum_stress_behavior=QUANTUM_STRESS_BEHAVIOR if stress else "Not a K=M stress-test row.",
        c_bb_random_t_find_expected_numerator=random_find_n,
        c_bb_random_t_find_expected_denominator=random_find_d,
        c_bb_random_t_find_expected_text=random_find_text,
        c_bb_random_t_k_distinct_expected_numerator=random_k_n,
        c_bb_random_t_k_distinct_expected_denominator=random_k_d,
        c_bb_random_t_k_distinct_expected_text=random_k_text,
        c_bb_permutation_expected_numerator=permutation_n,
        c_bb_permutation_expected_denominator=permutation_d,
        c_bb_permutation_expected_text=permutation_text,
        c_bb_exhaustive_worst_case_probes=exhaustive_worst_case_probes(case.N, case.M, case.K),
        c_bb_random_semantics="expected random queries with replacement",
        c_bb_permutation_semantics="expected probes without replacement in a random permutation",
        c_bb_exhaustive_semantics="guaranteed/adversarial worst-case probes",
        input_model="IM-1",
        input_loading_bound="IM-0 explicit loading is Theta(N); this row is IM-1 random-access oracle arithmetic",
        input_loading_forbids_end_to_end_sublinear_claim=True,
        c_ram_image_load_reads=ram["image_load_reads"],
        c_ram_integral_location_scale_response_events=ram["integral_location_scale_response_events"],
        c_ram_recursive_location_scale_response_events=ram["recursive_location_scale_response_events"],
        c_ram_output_emission_events=ram["output_emission_events"],
        c_ram_contour_shortcut_eligible=ram["contour_shortcut_eligible"],
        c_ram_contour_bound=ram["contour_bound"],
        c_ram_contour_assumption=ram["contour_assumption"],
        c_ram_orientation_assumption=ram["orientation_assumption"],
        c_ram_one_pass_bound=ram["one_pass_image_loading_bound"],
        c_ram_integral_build_bound=ram["integral_build_work_bound"],
        c_ram_integral_memory_bound=ram["integral_memory_bound"],
        c_ram_integral_response_bound=ram["integral_location_scale_response_bound"],
        c_ram_recursive_bound=ram["recursive_upper_bound"],
        c_ram_output_lower_bound=ram["output_lower_bound"],
        c_ram_output_emission_bound=ram["output_emission_bound"],
        c_ram_universal_shortcut_warning=ram["universal_shortcut_warning"],
    )


def registered_rows() -> list[CrossoverRow]:
    """Build the complete deterministic representative full grid."""

    rows: list[CrossoverRow] = []
    for N in REGISTERED_N:
        for rho in REGISTERED_RHO:
            M = marked_count_from_rho(N, rho)
            for J in REGISTERED_J:
                for policy in REGISTERED_POLICIES:
                    for connectivity in REGISTERED_CONNECTIVITY:
                        for K in k_variants(M):
                            rows.append(
                                row_for_case(
                                    CrossoverCase(
                                        N=N,
                                        M=M,
                                        J=J,
                                        K=K,
                                        policy=policy,
                                        connectivity=connectivity,
                                    )
                                )
                            )
    return rows


def _connectivity_semantics() -> dict[str, str]:
    return {
        ConnectivityClass.ISOLATED_UNSTRUCTURED.value: (
            "Marked locations have no assumed connected contour; no contour shortcut."
        ),
        ConnectivityClass.MULTI_COMPONENT.value: (
            "Marked locations may form multiple components; component/seed accounting is required."
        ),
        ConnectivityClass.SINGLE_CONNECTED_COMPONENT.value: (
            "One connected component is assumed; conditional contour traversal is allowed only after a valid seed and same-component output condition."
        ),
    }


def build_payload(rows: list[CrossoverRow] | None = None) -> dict[str, Any]:
    """Build the machine-readable A0.3 artifact payload."""

    if rows is None:
        rows = registered_rows()
    return {
        "schema_version": 1,
        "phase": "A0.3",
        "status": (
            "conservative A0 arithmetic; not exact frozen A2/C6 oracle accounting; "
            "not manuscript-grade"
        ),
        "a0_4": {
            "viability_classification_included": False,
            "gate_decision_issued": False,
            "status": "A0.4 explicitly excluded from this deliverable",
        },
        "explicit_exclusions": [
            "No A0.4 viability classification",
            "No A0 gate decision",
            "No A0.4 labels are assigned to grid rows",
            "No exact frozen A2/C6 oracle accounting",
            "No manuscript-grade claim",
        ],
        "registered": {
            "N": list(REGISTERED_N),
            "rho": [_fraction_text(value) for value in REGISTERED_RHO],
            "J": list(REGISTERED_J),
            "policies": [policy.value for policy in REGISTERED_POLICIES],
            "connectivity_classes": [item.value for item in REGISTERED_CONNECTIVITY],
            "connectivity_semantics": _connectivity_semantics(),
            "k_variants": "deduplicated (1, min(4,M), M), with K=M retained as a stress test",
            "row_count": len(rows),
        },
        "q_p_policy_formulas": dict(POLICY_FORMULAS),
        "quantum_model": {
            "label": QUANTUM_MODEL_LABEL,
            "T_find": "ceil(sqrt(N/M))",
            "T_K": "sum_{r=0}^{K-1} ceil(sqrt(N/(M-r)))",
            "image_queries": "predicate_calls * inherited A0.2 Q_P(J, policy), exactly",
            "sequential_exclusion_assumption": SEQUENTIAL_EXCLUSION_ASSUMPTION,
            "K_equals_M": QUANTUM_STRESS_BEHAVIOR,
        },
        "c_bb_model": {
            "random_with_replacement_T_find": "N/M expected",
            "random_with_replacement_T_K_distinct": "sum_{r=0}^{K-1} N/(M-r) expected",
            "random_permutation_without_replacement": "K*(N+1)/(M+1) expected probes",
            "exhaustive_adversarial": "N-M+K guaranteed/worst-case probes",
            "exact_fraction_encoding": "Each expectation stores numerator, denominator, and reduced text.",
        },
        "c_ram_model": {
            "one_pass_image_loading": "N random-access pixel reads, Theta(N)",
            "integral_prefix": "O(N) build work/memory, then O(N*J) location-scale response/predicate sweep where rectangular box sums are valid",
            "integral_hv_events": "2*N*J H/V location-scale response events; H and V are explicit",
            "recursive_separable": "O(N*J) conservative upper bound unless a stronger frozen recurrence is later proved",
            "output": "Omega(K), O(K) emission once known",
            "contour": "Single connected component is conditional O(K) after a valid seed; multi-component requires component/seed accounting; isolated/unstructured has no contour shortcut.",
            "universal_shortcut": "Never assert a universal output-sensitive shortcut without connectivity assumptions.",
        },
        "input_accounting": {
            "IM-1": "Random-access intensity oracle comparison used for query arithmetic.",
            "IM-0": "Explicit classical image loading charged Theta(N); therefore end-to-end sublinear claims are forbidden when loading is included.",
            "distinction": "IM-1 oracle-query comparison is distinct from IM-0 explicit image loading.",
        },
        "formulas": {
            "ceil_sqrt_ratio": "ceil(sqrt(a/b)) computed with integer comparisons; no floating-point boundary decisions",
            "quantum_T_find": "ceil(sqrt(N/M))",
            "quantum_T_K": "sum_{r=0}^{K-1} ceil(sqrt(N/(M-r)))",
            "quantum_image_queries": "predicate_calls * Q_P(J, policy)",
            "c_bb_random_T_find": "N/M",
            "c_bb_random_T_K_distinct": "sum_{r=0}^{K-1} N/(M-r)",
            "c_bb_permutation": "K*(N+1)/(M+1)",
            "c_bb_exhaustive": "N-M+K",
        },
        "assumptions": [
            "A0.2 Q_P policy values are imported, not re-derived here.",
            "Quantum calls are a unit-constant amplitude-amplification order proxy, not exact BBHT/Grover calls and not a success-probability guarantee.",
            "Sequential exclusion/update is optimistic; reversible membership/update cost is deferred to D2.",
            "C-BB random values are expectations; permutation values are expectations; exhaustive values are guaranteed/worst-case.",
            "C-RAM terms are upper-bound ledger entries, not invented exact operation constants.",
            "The two H/V orientation multiplicity is explicit in 2*N*J response events; Q_P clean compute/uncompute remains inherited from A0.2.",
        ],
        "rows": [asdict(row) for row in rows],
    }


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---:" if index else "---" for index in range(len(headers))) + " |",
    ]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def render_markdown(payload: dict[str, Any] | None = None) -> str:
    """Render the deterministic human-readable A0.3 report."""

    if payload is None:
        payload = build_payload()
    rows = payload["rows"]
    registered = payload["registered"]
    sample_rows = [
        row
        for row in rows
        if row["N"] == 256 and row["M"] == 4 and row["J"] == 2 and row["q_p_policy"] == "RAW"
    ]
    sample_rows = sample_rows[:3]
    sample_table = _markdown_table(
        ("N", "rho", "M", "J", "K", "policy", "connectivity", "T_find", "T_K", "Q_P", "T_K image queries"),
        [
            (
                row["N"],
                row["rho"],
                row["M"],
                row["J"],
                row["K"],
                row["q_p_policy"],
                row["connectivity_class"],
                row["quantum_t_find_predicate_calls"],
                row["quantum_t_k_predicate_calls"],
                row["Q_P"],
                row["quantum_t_k_image_queries"],
            )
            for row in sample_rows
        ],
    )
    policy_rows = [
        (policy, q_p_for_policy(2, policy), q_p_for_policy(4, policy))
        for policy in REGISTERED_POLICIES
    ]
    sections = [
        "# A0.3 First Crossover Arithmetic",
        "",
        "## Scope and status",
        "",
        "This is conservative A0 arithmetic for a representative first-crossover grid. It is not exact frozen A2/C6 oracle accounting and is not manuscript-grade.",
        "No A0.4 viability classification or A0 gate decision is issued here.",
        "",
        "## Registered grid",
        "",
        f"The deterministic grid contains **{registered['row_count']} rows** over square-image N = `{registered['N']}`, rho = `{', '.join(registered['rho'])}`, J = `{registered['J']}`, all four inherited Q_P policies, and connectivity classes `{', '.join(registered['connectivity_classes'])}`.",
        "K variants are deduplicated from `1`, `min(4,M)`, and `M`; each `K=M stress test` row is retained and explicitly labelled.",
        "",
        "| connectivity class | semantics |",
        "| --- | --- |",
        *[f"| {key} | {value} |" for key, value in registered["connectivity_semantics"].items()],
        "",
        "## Quantum order proxy",
        "",
        "The quantum arithmetic uses a **unit-constant amplitude-amplification order proxy**, explicitly **not exact BBHT/Grover calls** and with **no success-probability guarantee**.",
        "",
        "- `T_find predicate calls = ceil(sqrt(N/M))`, evaluated with exact integer arithmetic.",
        "- `T_K sequential-exclusion predicate calls = sum_{r=0}^{K-1} ceil(sqrt(N/(M-r)))`.",
        "- `image queries = predicate calls * inherited A0.2 Q_P(J, policy)`, exactly.",
        "- Inherited A0.2 Q_P values preserve H and V orientation multiplicity and exact clean compute/uncompute; A0.3 does not alter that accounting.",
        f"- {SEQUENTIAL_EXCLUSION_ASSUMPTION}",
        "- K=M is a stress test with `Theta(sqrt(N*M))` order behavior and an `Omega(K)` output lower bound; it is not presented as a speedup or as the primary task.",
        "",
        "### Inherited A0.2 Q_P values",
        "",
        "The four policy expressions below are imported from A0.2; A0.3 does not duplicate or redefine their arithmetic.",
        "",
        *[
            f"- `{policy}`: `{payload['q_p_policy_formulas'][policy]}`."
            for policy in registered["policies"]
        ],
        "",
        _markdown_table(
            ("policy", "Q_P(J=2)", "Q_P(J=4)"),
            [(policy.value, q_p_2, q_p_4) for policy, q_p_2, q_p_4 in policy_rows],
        ),
        "",
        "### Representative quantum rows",
        "",
        sample_table,
        "",
        "## C-BB matched black-box comparison",
        "",
        "C-BB receives the same Boolean predicate as a black box. Random-with-replacement values are **expected** query counts; random-permutation values are **expected** probes without replacement; exhaustive values are **guaranteed/adversarial worst-case** probes.",
        "",
        "- Random with replacement, first hit: `N/M` expected.",
        "- Random with replacement, K distinct: `sum_{r=0}^{K-1} N/(M-r)` expected, stored as exact reduced fractions.",
        "- Random permutation / without replacement to the K-th mark: `K*(N+1)/(M+1)` expected.",
        "- Exhaustive/adversarial worst case to K marks: `N-M+K`; K=M gives N.",
        "",
        "## C-RAM upper-bound ledger",
        "",
        "C-RAM has ordinary writable memory and may reuse image computations. The entries below are symbolic validity-qualified bounds plus only the frozen primitive event counts.",
        "",
        "- One-pass image loading: `N random-access pixel reads`, `Theta(N)`.",
        "- Integral/prefix preprocessing where rectangular box sums are valid: `O(N)` build work and memory, then `O(N*J)` location-scale response/predicate sweep.",
        "- The response event count is `2*N*J`: H and V are one explicit event per orientation, location, and scale. The H/V factor two is not collapsed.",
        "- Recursive/separable multiscale computation: `O(N*J)` conservative upper bound unless a stronger frozen recurrence is later proved.",
        "- Output of K distinct locations: `Omega(K)` and `O(K)` emission once known.",
        "- Single connected component: conditional `O(K)` contour traversal only after a valid seed and when requested outputs lie in that component.",
        "- Multi-component: require component/seed accounting; do not collapse fragmented components to `O(K)`.",
        "- Isolated/unstructured: no contour shortcut.",
        "",
        "A universal output-sensitive shortcut is not asserted: any formula resembling `O(N/M+K)` requires connectivity assumptions and a proved task-specific bound.",
        "",
        "## Input accounting",
        "",
        "- **IM-1:** random-access intensity-oracle arithmetic used for this query comparison.",
        "- **IM-0:** explicit classical image loading is charged `Theta(N)`; when it is included, end-to-end sublinear claims are forbidden.",
        "- IM-1 oracle-query comparison and IM-0 explicit image loading are distinct resource statements.",
        "",
        "## Explicit exclusions",
        "",
        *[f"- {item}." for item in payload["explicit_exclusions"]],
        "",
        "## Reproduction",
        "",
        "```text",
        "python scripts/a0_3_first_crossover_arithmetic.py",
        "```",
        "",
    ]
    return "\n".join(sections)


def write_csv(path: str | Path, rows: list[CrossoverRow]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [field.name for field in fields(CrossoverRow)]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


def write_json(path: str | Path, payload: dict[str, Any]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        handle.write(data.rstrip("\n"))
        handle.write("\n")


def write_markdown(path: str | Path, payload: dict[str, Any]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        handle.write(render_markdown(payload).rstrip("\n"))
        handle.write("\n")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate deterministic A0.3 crossover arithmetic artifacts")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parse_args(argv)
    rows = registered_rows()
    payload = build_payload(rows)
    write_csv(arguments.csv, rows)
    write_json(arguments.json, payload)
    write_markdown(arguments.markdown, payload)
    print(f"A0.3: generated {len(rows)} rows")
    print(f"CSV: {arguments.csv.resolve()}")
    print(f"JSON: {arguments.json.resolve()}")
    print(f"Markdown: {arguments.markdown.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
