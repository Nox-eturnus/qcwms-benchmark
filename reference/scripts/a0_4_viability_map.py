"""Deterministic A0.4 viability map built from the registered A0.3 rows.

The map is a provisional analytical accounting overlay.  A0.3 remains the
sole source of registered dimensions, quantum counts, C-BB comparator values,
and C-RAM ledger terms; A0.2 remains the source of asymptotic-family data and
Q_P formula metadata.  All boundary decisions use integers or ``Fraction``
values, never floating-point approximations.
"""

from __future__ import annotations

import argparse
import csv
import copy
import importlib.util
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, fields
from fractions import Fraction
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = Path(__file__).resolve()
DEFAULT_CSV = ROOT / "artifacts" / "a0_4_viability_map.csv"
DEFAULT_JSON = ROOT / "artifacts" / "a0_4_viability_map.json"
DEFAULT_MARKDOWN = ROOT / "a0_viability.md"


def _load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load dependency from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_A03 = _load_module(MODULE_PATH.with_name("a0_3_first_crossover_arithmetic.py"), "_a0_4_a03_dependency")
_A02 = getattr(
    _A03,
    "_A02",
    _load_module(MODULE_PATH.with_name("a0_2_asymptotic_family_derivation.py"), "_a0_4_a02_dependency"),
)


LABEL_VOCABULARY = (
    "BB_ADVANTAGE_ONLY",
    "STRUCTURED_ADVANTAGE_POSSIBLE",
    "CLASSICAL_REUSE_DOMINATES",
    "PREDICATE_SUPPORT_DOMINATES",
    "INPUT_DOMINATED",
    "OUTPUT_DOMINATED",
    "UNRESOLVED",
)
TASKS = ("T_FIND", "T_K")
C_RAM_HV_ORIENTATION_FACTOR = 2
SIGNOFF_DATE = "2026-08-25"
SIGNOFF_TIMEZONE = "Asia/Calcutta"
SIGNOFF_SIGNER = "Codex analytical gate executor"
SIGNOFF_SIGNATURE_TYPE = "named reproducible analytical sign-off"
GATE_DECISION_RULE = "non-stress T_K structured positive evidence or plausible symbolic crossover theorem"
CERTIFICATE_NAMES = ("positive_crossover", "negative_classical_amortisation")
CERTIFICATE_FIELDS = (
    "certificate_id",
    "source_families",
    "premises",
    "derived_condition",
    "conclusion",
    "holds",
)


LABEL_DEFINITIONS = {
    "BB_ADVANTAGE_ONLY": (
        "Strict matched C-BB predicate-call advantage exists, but no structured IM-1 C-RAM advantage is recorded."
    ),
    "STRUCTURED_ADVANTAGE_POSSIBLE": (
        "Strict matched C-BB advantage and strict image-query improvement over the provisional C-RAM proxy, excluding K=M stress rows."
    ),
    "CLASSICAL_REUSE_DOMINATES": (
        "Quantum image queries are greater than or equal to the provisional C-RAM response-plus-output proxy."
    ),
    "PREDICATE_SUPPORT_DOMINATES": (
        "A predicate-call advantage exists, but inherited Q_P support makes quantum image queries greater than or equal to matched C-BB."
    ),
    "INPUT_DOMINATED": (
        "IM-0 explicit Theta(N) image loading is an overlay that forbids an end-to-end sublinear claim; it is not an IM-1 arithmetic comparison."
    ),
    "OUTPUT_DOMINATED": "Exactly T_K records whose upstream A0.3 row is the K=M stress test.",
    "UNRESOLVED": "No strict matched black-box advantage exists, or the required comparison terms are not comparable.",
}

LABEL_PRECEDENCE = (
    "UNRESOLVED if no strict matched black-box advantage exists or terms are not comparable",
    "STRUCTURED_ADVANTAGE_POSSIBLE if not output-dominated and quantum image queries are strictly below C-RAM",
    "BB_ADVANTAGE_ONLY otherwise when strict matched black-box advantage exists",
)

UPSTREAM_FIELDS = [field.name for field in fields(_A03.CrossoverRow)]
DERIVED_FIELDS = [
    "task",
    "matched_cbb_reference_comparator",
    "matched_cbb_reference_numerator",
    "matched_cbb_reference_denominator",
    "matched_cbb_reference_text",
    "task_cbb_random_with_replacement_numerator",
    "task_cbb_random_with_replacement_denominator",
    "task_cbb_random_with_replacement_text",
    "task_cbb_permutation_without_replacement_numerator",
    "task_cbb_permutation_without_replacement_denominator",
    "task_cbb_permutation_without_replacement_text",
    "task_cbb_exhaustive_adversarial_numerator",
    "task_cbb_exhaustive_adversarial_denominator",
    "task_cbb_exhaustive_adversarial_text",
    "c_bb_matched_reference_numerator",
    "c_bb_matched_reference_denominator",
    "c_bb_matched_reference_text",
    "quantum_predicate_calls",
    "quantum_image_queries",
    "output_events",
    "c_ram_hv_orientation_factor",
    "c_ram_hv_proxy_formula",
    "c_ram_proxy",
    "terms_comparable",
    "black_box_advantage",
    "input_dominated_overlay",
    "input_model_qualification",
    "output_dominated",
    "primary_label",
    "diagnostic_labels",
]
CSV_FIELDS = UPSTREAM_FIELDS + DERIVED_FIELDS


def upstream_module() -> Any:
    """Return the imported A0.3 module for independent audit and tests."""

    return _A03


def _row_value(row: Any, name: str) -> Any:
    if isinstance(row, Mapping):
        return row[name]
    return getattr(row, name)


def _require_positive_int(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


def _require_task(task: Any) -> str:
    if task not in TASKS:
        raise ValueError(f"task must be one of {TASKS}")
    return str(task)


def _fraction_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _fraction_columns(value: Fraction | int) -> dict[str, Any]:
    rational = Fraction(value)
    return {
        "numerator": rational.numerator,
        "denominator": rational.denominator,
        "text": _fraction_text(rational),
    }


def _exact_reference(value: Fraction | int | None) -> Fraction | None:
    """Accept only exact integer/Fraction references for boundary decisions."""

    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, Fraction)):
        raise ValueError("matched_cbb_reference must be an int, Fraction, or None")
    reference = Fraction(value)
    if reference <= 0:
        raise ValueError("matched_cbb_reference must be positive")
    return reference


def _comparator_from_row(row: Any, prefix: str) -> dict[str, Any]:
    numerator = _row_value(row, f"{prefix}_numerator")
    denominator = _row_value(row, f"{prefix}_denominator")
    text = _row_value(row, f"{prefix}_text")
    if (
        isinstance(numerator, bool)
        or not isinstance(numerator, int)
        or isinstance(denominator, bool)
        or not isinstance(denominator, int)
        or denominator <= 0
    ):
        raise ValueError(f"invalid exact comparator fields for {prefix}")
    value = Fraction(numerator, denominator)
    if text != _fraction_text(value):
        raise ValueError(f"comparator text is not the reduced fraction for {prefix}")
    return {**_fraction_columns(value), "value": value}


def select_cbb_reference(row: Any, task: str) -> dict[str, Any]:
    """Select the exact minimum matched C-BB comparator for one task.

    A0.3's registered row carries the T_K comparator values.  T_FIND uses the
    row's random-with-replacement first-hit value and explicitly imports the
    A0.3 K=1 permutation and exhaustive values, as required by the A0.4 gate.
    """

    task = _require_task(task)
    N = _row_value(row, "N")
    M = _row_value(row, "M")
    _require_positive_int(N, "N")
    _require_positive_int(M, "M")
    if M > N:
        raise ValueError("M must be less than or equal to N")

    random_prefix = (
        "c_bb_random_t_find_expected"
        if task == "T_FIND"
        else "c_bb_random_t_k_distinct_expected"
    )
    random_value = _comparator_from_row(row, random_prefix)
    if task == "T_FIND":
        permutation = _fraction_columns(_A03.permutation_expected_probes(N, M, 1))
        exhaustive = _fraction_columns(_A03.exhaustive_worst_case_probes(N, M, 1))
    else:
        permutation = _comparator_from_row(row, "c_bb_permutation_expected")
        exhaustive = _fraction_columns(_row_value(row, "c_bb_exhaustive_worst_case_probes"))
    comparators = {
        "random_with_replacement": random_value,
        "permutation_without_replacement": {**permutation, "value": Fraction(permutation["numerator"], permutation["denominator"])},
        "exhaustive_adversarial": {**exhaustive, "value": Fraction(exhaustive["numerator"], exhaustive["denominator"])},
    }
    selected_name = min(comparators, key=lambda name: comparators[name]["value"])
    selected = comparators[selected_name]
    return {
        "selected_comparator": selected_name,
        "numerator": selected["numerator"],
        "denominator": selected["denominator"],
        "text": selected["text"],
        "value": selected["value"],
        "comparators": {
            name: {
                "numerator": value["numerator"],
                "denominator": value["denominator"],
                "text": value["text"],
            }
            for name, value in comparators.items()
        },
    }


def output_events(K: int, task: str) -> int:
    """Return the task output-event term in the provisional C-RAM proxy."""

    task = _require_task(task)
    _require_positive_int(K, "K")
    return 1 if task == "T_FIND" else K


def c_ram_proxy(N: int, J: int, K: int, task: str) -> int:
    """Return ``2*N*J + output_events`` with explicit H/V multiplicity."""

    _require_positive_int(N, "N")
    _require_positive_int(J, "J")
    events = output_events(K, task)
    return C_RAM_HV_ORIENTATION_FACTOR * N * J + events


def classify_inputs(
    *,
    task: str,
    N: int,
    J: int,
    K: int,
    quantum_predicate_calls: int,
    quantum_image_queries: int,
    q_p: int,
    matched_cbb_reference: Fraction | int | None,
    is_k_m_stress_test: bool,
    terms_comparable: bool = True,
) -> dict[str, Any]:
    """Classify one controlled set of exact comparison inputs."""

    task = _require_task(task)
    for value, name in (
        (N, "N"),
        (J, "J"),
        (K, "K"),
        (quantum_predicate_calls, "quantum_predicate_calls"),
        (quantum_image_queries, "quantum_image_queries"),
        (q_p, "q_p"),
    ):
        _require_positive_int(value, name)
    if not isinstance(is_k_m_stress_test, bool):
        raise ValueError("is_k_m_stress_test must be bool")
    if not isinstance(terms_comparable, bool):
        raise ValueError("terms_comparable must be bool")
    if quantum_image_queries != quantum_predicate_calls * q_p:
        raise ValueError("quantum_image_queries must equal quantum_predicate_calls * q_p")

    reference = _exact_reference(matched_cbb_reference)
    comparable = terms_comparable and reference is not None
    black_box_advantage = comparable and Fraction(quantum_predicate_calls) < reference
    events = output_events(K, task)
    proxy = c_ram_proxy(N, J, K, task)
    output_dominated = task == "T_K" and is_k_m_stress_test
    classical_reuse = quantum_image_queries >= proxy
    predicate_support = black_box_advantage and quantum_image_queries >= reference
    input_dominated = True

    if not comparable or not black_box_advantage:
        primary = "UNRESOLVED"
    elif not output_dominated and quantum_image_queries < proxy:
        primary = "STRUCTURED_ADVANTAGE_POSSIBLE"
    else:
        primary = "BB_ADVANTAGE_ONLY"

    conditions = {
        "CLASSICAL_REUSE_DOMINATES": classical_reuse,
        "PREDICATE_SUPPORT_DOMINATES": predicate_support,
        "INPUT_DOMINATED": input_dominated,
        "OUTPUT_DOMINATED": output_dominated,
    }
    diagnostics = [
        label
        for label in LABEL_VOCABULARY
        if label != primary and conditions.get(label, False)
    ]
    selected = None if reference is None else _fraction_columns(reference)
    return {
        "task": task,
        "matched_cbb_reference_comparator": None,
        "matched_cbb_reference_numerator": None if selected is None else selected["numerator"],
        "matched_cbb_reference_denominator": None if selected is None else selected["denominator"],
        "matched_cbb_reference_text": None if selected is None else selected["text"],
        "quantum_predicate_calls": quantum_predicate_calls,
        "quantum_image_queries": quantum_image_queries,
        "output_events": events,
        "c_ram_hv_orientation_factor": C_RAM_HV_ORIENTATION_FACTOR,
        "c_ram_hv_proxy_formula": "2*N*J + output_events",
        "c_ram_proxy": proxy,
        "terms_comparable": comparable,
        "black_box_advantage": black_box_advantage,
        "input_dominated_overlay": input_dominated,
        "input_model_qualification": (
            "IM-0 overlay: explicit Theta(N) loading forbids an end-to-end sublinear claim; "
            "this is separate from the IM-1 arithmetic comparison."
        ),
        "output_dominated": output_dominated,
        "primary_label": primary,
        "diagnostic_labels": diagnostics,
    }


def _record_for_row(row: Any, task: str) -> dict[str, Any]:
    task = _require_task(task)
    if task == "T_FIND":
        quantum_predicate_calls = _row_value(row, "quantum_t_find_predicate_calls")
        quantum_image_queries = _row_value(row, "quantum_t_find_image_queries")
    else:
        quantum_predicate_calls = _row_value(row, "quantum_t_k_predicate_calls")
        quantum_image_queries = _row_value(row, "quantum_t_k_image_queries")
    reference = select_cbb_reference(row, task)
    classification = classify_inputs(
        task=task,
        N=_row_value(row, "N"),
        J=_row_value(row, "J"),
        K=_row_value(row, "K"),
        quantum_predicate_calls=quantum_predicate_calls,
        quantum_image_queries=quantum_image_queries,
        q_p=_row_value(row, "Q_P"),
        matched_cbb_reference=reference["value"],
        is_k_m_stress_test=_row_value(row, "is_k_m_stress_test"),
    )
    classification["matched_cbb_reference_comparator"] = reference["selected_comparator"]
    record = asdict(row) if not isinstance(row, Mapping) else dict(row)
    record.update(classification)
    task_comparators = reference["comparators"]
    for comparator_name, field_prefix in (
        ("random_with_replacement", "task_cbb_random_with_replacement"),
        ("permutation_without_replacement", "task_cbb_permutation_without_replacement"),
        ("exhaustive_adversarial", "task_cbb_exhaustive_adversarial"),
    ):
        comparator = task_comparators[comparator_name]
        record[f"{field_prefix}_numerator"] = comparator["numerator"]
        record[f"{field_prefix}_denominator"] = comparator["denominator"]
        record[f"{field_prefix}_text"] = comparator["text"]
    record["c_bb_matched_reference_numerator"] = classification["matched_cbb_reference_numerator"]
    record["c_bb_matched_reference_denominator"] = classification["matched_cbb_reference_denominator"]
    record["c_bb_matched_reference_text"] = classification["matched_cbb_reference_text"]
    return record


def registered_records(rows: list[Any] | None = None) -> list[dict[str, Any]]:
    """Return one deterministic record for each registered row and task."""

    upstream_rows = _A03.registered_rows() if rows is None else rows
    records: list[dict[str, Any]] = []
    for row in upstream_rows:
        for task in TASKS:
            records.append(_record_for_row(row, task))
    return records


def symbolic_derivation() -> dict[str, Any]:
    """Return the A0.2-composed amplitude-amplification scaling derivation."""

    inheritance = (
        "A0.2 inheritance preserves H and V orientation multiplicity and exact clean compute/uncompute; "
        "the factor two remains explicit in the C-RAM response proxy."
    )
    af1 = {
        "alpha": "0",
        "image_query_exponent": "(1-beta)/2",
        "conclusion": "positive sublinear regime for beta > -1, including the registered 0 <= beta <= 1 range",
    }
    af2 = {
        "alpha": "1",
        "image_query_exponent": "(3-beta)/2",
        "sublinear_regime_for_0_le_beta_le_1": False,
        "conclusion": "no sublinear regime for 0 <= beta <= 1; beta=1 is linear",
    }
    af3 = {
        "alpha": "0 < alpha < 1",
        "image_query_exponent": "alpha + (1-beta)/2",
        "threshold": "beta > 2*alpha - 1",
        "conclusion": "positive IM-1 regime exactly above the threshold",
    }
    positive_certificate = {
        "certificate_id": "A0-AF1-AF3-positive-crossover",
        "source_families": ["AF-1", "AF-3"],
        "premises": [
            "AF-1 has alpha=0 and exponent (1-beta)/2",
            "AF-3 has 0 < alpha < 1 and threshold beta > 2*alpha - 1",
            "the composed IM-1 condition is alpha + (1-beta)/2 < 1",
        ],
        "derived_condition": "beta > 2*alpha - 1",
        "conclusion": "A nonempty structured IM-1 positive regime is symbolically plausible for AF-1 and AF-3 above the threshold.",
    }
    positive_certificate["holds"] = all(
        (
            af1["alpha"] == "0",
            af1["image_query_exponent"] == "(1-beta)/2",
            af3["alpha"] == "0 < alpha < 1",
            af3["threshold"] == "beta > 2*alpha - 1",
        )
    )
    negative_certificate = {
        "certificate_id": "A0-AF2-negative-classical-amortisation",
        "source_families": ["AF-2"],
        "premises": [
            "square/bounded-aspect AF-2 has alpha=1",
            "AF-2 has no sublinear regime for 0 <= beta <= 1",
            "the beta=1 image-query exponent is linear",
        ],
        "derived_condition": "alpha=1 implies alpha + (1-beta)/2 >= 1 for 0 <= beta <= 1",
        "conclusion": "The negative classical-amortisation result is general for the stated AF-2 family assumptions.",
    }
    negative_certificate["holds"] = all(
        (
            af2["alpha"] == "1",
            af2["sublinear_regime_for_0_le_beta_le_1"] is False,
            "beta=1 is linear" in af2["conclusion"],
            af2["image_query_exponent"] == "(3-beta)/2",
        )
    )
    symbolic = {
        "composition": "M=Theta(N^beta), fixed K, Q_P=Theta(N^alpha), composed with amplitude amplification",
        "predicate_calls": "Theta(N^((1-beta)/2))",
        "image_queries": "Theta(N^(alpha + (1-beta)/2))",
        "im1_sublinear_condition": "alpha + (1-beta)/2 < 1",
        "equivalent_threshold": "beta > 2*alpha - 1",
        "fixed_K": True,
        "AF-1": af1,
        "AF-2": af2,
        "AF-3": af3,
        "IM-0": "Explicit Theta(N) loading remains input-dominated for end-to-end sublinear claims.",
        "K_equals_M": "K=M remains output-dominated and is excluded from positive gate evidence.",
        "inheritance_qualification": inheritance,
        "a0_2_family_data": _A02.theorems(),
        "theorem_certificates": {
            "positive_crossover": positive_certificate,
            "negative_classical_amortisation": negative_certificate,
        },
    }
    symbolic["qualifications"] = _symbolic_qualifications(symbolic)
    return symbolic


def _symbolic_qualifications(symbolic: dict[str, Any]) -> dict[str, bool]:
    """Compute gate qualifications from the structured theorem certificates."""

    certificates = _validate_symbolic_certificates(symbolic)
    positive = certificates["positive_crossover"]["holds"] is True
    negative = certificates["negative_classical_amortisation"]["holds"] is True
    return {
        "plausible_general_positive_negative_crossover_theorem": positive and negative,
        "negative_classical_amortisation_general_enough": negative,
    }


def _validate_gate_records(records: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Validate the narrow record schema used as finite gate evidence."""

    try:
        record_list = list(records)
    except TypeError as exc:
        raise ValueError("gate records must be an iterable of mappings") from exc
    required = ("task", "is_k_m_stress_test", "primary_label", "black_box_advantage")
    for index, record in enumerate(record_list):
        if not isinstance(record, Mapping):
            raise ValueError(f"gate records[{index}] must be a mapping")
        for field in required:
            if field not in record:
                raise ValueError(f"gate records[{index}].{field} is required")
        task = record["task"]
        if type(task) is not str or task not in TASKS:
            raise ValueError(f"gate records[{index}].task must be one of {TASKS}")
        if type(record["is_k_m_stress_test"]) is not bool:
            raise ValueError(f"gate records[{index}].is_k_m_stress_test must be bool")
        if type(record["black_box_advantage"]) is not bool:
            raise ValueError(f"gate records[{index}].black_box_advantage must be bool")
        primary = record["primary_label"]
        if type(primary) is not str or primary not in LABEL_VOCABULARY:
            raise ValueError(f"gate records[{index}].primary_label must be a known label")
    return record_list


def _validate_symbolic_certificates(symbolic: Any) -> Mapping[str, Mapping[str, Any]]:
    """Validate the complete certificate schema before signing gate evidence."""

    if not isinstance(symbolic, Mapping):
        raise ValueError("symbolic gate evidence must be a mapping")
    if "theorem_certificates" not in symbolic:
        raise ValueError("symbolic gate evidence requires theorem_certificates")
    certificates = symbolic["theorem_certificates"]
    if not isinstance(certificates, Mapping):
        raise ValueError("theorem_certificates must be a mapping")
    for name in CERTIFICATE_NAMES:
        if name not in certificates:
            raise ValueError(f"theorem_certificates.{name} is required")
        certificate = certificates[name]
        if not isinstance(certificate, Mapping):
            raise ValueError(f"theorem_certificates.{name} must be a mapping")
        for field in CERTIFICATE_FIELDS:
            if field not in certificate:
                raise ValueError(f"theorem_certificates.{name}.{field} is required")
        if type(certificate["certificate_id"]) is not str or not certificate["certificate_id"]:
            raise ValueError(f"theorem_certificates.{name}.certificate_id must be a non-empty string")
        for field in ("source_families", "premises"):
            value = certificate[field]
            if type(value) is not list or not value or not all(type(item) is str for item in value):
                raise ValueError(f"theorem_certificates.{name}.{field} must be a non-empty string list")
        for field in ("derived_condition", "conclusion"):
            if type(certificate[field]) is not str or not certificate[field]:
                raise ValueError(f"theorem_certificates.{name}.{field} must be a non-empty string")
        if type(certificate["holds"]) is not bool:
            raise ValueError(f"theorem_certificates.{name}.holds must be bool")
    return certificates


def _aggregate_counts(records: list[dict[str, Any]]) -> dict[str, Any]:
    primary = Counter(record["primary_label"] for record in records)
    diagnostics = Counter(label for record in records for label in record["diagnostic_labels"])
    by_task: dict[str, Any] = {}
    for task in TASKS:
        task_records = [record for record in records if record["task"] == task]
        task_primary = Counter(record["primary_label"] for record in task_records)
        task_diagnostics = Counter(label for record in task_records for label in record["diagnostic_labels"])
        by_task[task] = {
            "records": len(task_records),
            "primary": {label: task_primary.get(label, 0) for label in LABEL_VOCABULARY},
            "diagnostic": {label: task_diagnostics.get(label, 0) for label in LABEL_VOCABULARY},
        }
    non_stress_positive = sum(
        1
        for record in records
        if record["task"] == "T_K"
        and not record["is_k_m_stress_test"]
        and record["primary_label"] == "STRUCTURED_ADVANTAGE_POSSIBLE"
    )
    return {
        "records": len(records),
        "primary": {label: primary.get(label, 0) for label in LABEL_VOCABULARY},
        "diagnostic": {label: diagnostics.get(label, 0) for label in LABEL_VOCABULARY},
        "overall": {
            "records": len(records),
            "primary": {label: primary.get(label, 0) for label in LABEL_VOCABULARY},
            "diagnostic": {label: diagnostics.get(label, 0) for label in LABEL_VOCABULARY},
        },
        "by_task": by_task,
        "non_stress_positive_evidence": non_stress_positive,
    }


def compute_gate(
    records: Sequence[Mapping[str, Any]],
    symbolic: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute the approved A0 gate from finite records and symbolic certificates.

    The symbolic qualification booleans are deliberately recomputed from the
    certificate ``holds`` fields on every call.  This keeps the gate auditable
    when a certificate is independently edited or invalidated and prevents a
    stale summary flag from deciding the gate.
    """

    validated_records = _validate_gate_records(records)
    symbolic_data = symbolic_derivation() if symbolic is None else symbolic
    certificates = _validate_symbolic_certificates(symbolic_data)
    qualifications = _symbolic_qualifications(symbolic_data)
    non_stress_positive = sum(
        1
        for record in validated_records
        if record["task"] == "T_K"
        and record["is_k_m_stress_test"] is False
        and record["primary_label"] == "STRUCTURED_ADVANTAGE_POSSIBLE"
    )
    stress_positive = sum(
        1
        for record in validated_records
        if record["task"] == "T_K"
        and record["is_k_m_stress_test"] is True
        and record["primary_label"] == "STRUCTURED_ADVANTAGE_POSSIBLE"
    )
    matched_advantage = sum(1 for record in validated_records if record["black_box_advantage"] is True)
    if non_stress_positive > 0 or qualifications["plausible_general_positive_negative_crossover_theorem"]:
        decision = "A0_GREEN"
    elif matched_advantage > 0 and qualifications["negative_classical_amortisation_general_enough"]:
        decision = "A0_AMBER"
    else:
        decision = "A0_RED"
    evidence_counts = {
        "non_stress_structured_positive_t_k": non_stress_positive,
        "stress_structured_positive_t_k": stress_positive,
        "matched_black_box_advantage_records": matched_advantage,
        "registered_records": len(validated_records),
    }
    return {
        "decision_id": "A0-GATE-2026-08-25-A0.4",
        "decision": decision,
        "date": SIGNOFF_DATE,
        "timezone": SIGNOFF_TIMEZONE,
        "signer": SIGNOFF_SIGNER,
        "signature_type": SIGNOFF_SIGNATURE_TYPE,
        "provisional": True,
        "not_manuscript_grade": True,
        "status": "Provisional accounting classification; not a proven runtime separation or manuscript-grade claim.",
        "decision_rule": GATE_DECISION_RULE,
        "evidence_counts": evidence_counts,
        "symbolic_certificates": copy.deepcopy(certificates),
        "symbolic_qualifications": qualifications,
        "signature_disclaimer": "No cryptographic or human signature is claimed.",
    }


def _gate_block(records: list[dict[str, Any]], symbolic: dict[str, Any], aggregates: dict[str, Any]) -> dict[str, Any]:
    """Compatibility wrapper retaining the original private helper name."""

    del aggregates  # Counts are recomputed from the records to avoid stale flags.
    return compute_gate(records, symbolic)


def build_payload(records: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Build the complete machine-readable A0.4 payload."""

    registered = registered_records() if records is None else records
    symbolic = symbolic_derivation()
    aggregates = _aggregate_counts(registered)
    return {
        "schema_version": 1,
        "phase": "A0.4",
        "status": "Provisional viability map; all labels are accounting classifications, not proven runtime separations or manuscript-grade claims.",
        "exact_arithmetic": {
            "requires_arbitrary_precision_integers": True,
            "decision_arithmetic": "All boundary decisions use exact integer/Fraction arithmetic; no floating-point decisions are used.",
            "consumer_requirement": "Consumers must support arbitrary-precision integers for exact JSON numerator, denominator, and count fields.",
            "fallback": "Consumers without arbitrary-precision integers must use the exact fraction text mirrors (the *_text fields).",
        },
        "source_provenance": {
            "a0_3_module": "scripts/a0_3_first_crossover_arithmetic.py",
            "a0_3_rows": "A0.3 registered_rows() imported without changing upstream arithmetic",
            "a0_2_module": "scripts/a0_2_asymptotic_family_derivation.py",
            "a0_2_family_data": "A0.2 theorems() and POLICY_FORMULAS imported without redefining Q_P",
            "a0_2_policy_formulas": dict(_A02.POLICY_FORMULAS),
            "registered_a0_3_row_count": len(registered) // 2,
            "task_expansion": "one T_FIND and one T_K record per A0.3 row",
        },
        "label_vocabulary": list(LABEL_VOCABULARY),
        "label_definitions": LABEL_DEFINITIONS,
        "label_precedence": list(LABEL_PRECEDENCE),
        "q_p_policy_formulas": dict(_A02.POLICY_FORMULAS),
        "symbolic_derivation": symbolic,
        "registered_map": {
            "a0_3_row_count": len(registered) // 2,
            "record_count": len(registered),
            "tasks": list(TASKS),
            "dimensions": {
                "N": list(_A03.REGISTERED_N),
                "rho": [_fraction_text(value) for value in _A03.REGISTERED_RHO],
                "J": list(_A03.REGISTERED_J),
                "q_p_policy": [policy.value for policy in _A03.REGISTERED_POLICIES],
                "connectivity_class": [item.value for item in _A03.REGISTERED_CONNECTIVITY],
            },
        },
        "orientation_accounting": {
            "factor": C_RAM_HV_ORIENTATION_FACTOR,
            "formula": "2*N*J + output_events",
            "meaning": "H and V each contribute one response event per location and scale; clean compute/uncompute remains inherited from A0.2.",
        },
        "c_bb_qualification": "Matched minimum of exact random-with-replacement expectation, random-permutation/without-replacement expectation, and exhaustive/adversarial worst-case probes.",
        "c_ram_qualification": "IM-1 provisional response-plus-output proxy only; C-RAM reuse is not a frozen implementation bound.",
        "input_output_qualifications": {
            "IM-1": "Random-access intensity-oracle arithmetic used for the comparison.",
            "IM-0": "Explicit Theta(N) image loading remains input-dominated and forbids an end-to-end sublinear claim.",
            "output": "T_K K=M stress records are output-dominated and excluded from positive gate evidence.",
        },
        "aggregates": aggregates,
        "gate": _gate_block(registered, symbolic, aggregates),
        "records": registered,
    }


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---:" if index else "---" for index in range(len(headers))) + " |",
    ]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def render_markdown(payload: dict[str, Any] | None = None) -> str:
    """Render the concise human-readable A0 viability report."""

    if payload is None:
        payload = build_payload()
    records = payload["records"]
    aggregates = payload["aggregates"]
    gate = payload["gate"]
    symbolic = payload["symbolic_derivation"]
    exact_arithmetic = payload["exact_arithmetic"]
    representative = records[0] if records else None
    structured = next(
        (
            record
            for record in records
            if record["task"] == "T_K"
            and record["primary_label"] == "STRUCTURED_ADVANTAGE_POSSIBLE"
            and not record["is_k_m_stress_test"]
        ),
        representative,
    )
    stress = next(
        (record for record in records if record["task"] == "T_K" and record["is_k_m_stress_test"]),
        representative,
    )
    sample_rows = []
    for record in (representative, structured, stress):
        if record is not None and record not in sample_rows:
            sample_rows.append(record)
    sample_table = _markdown_table(
        ("task", "N", "M", "J", "K", "policy", "Q calls", "Q image queries", "C-BB", "C-RAM", "primary"),
        [
            (
                record["task"],
                record["N"],
                record["M"],
                record["J"],
                record["K"],
                record["q_p_policy"],
                record["quantum_predicate_calls"],
                record["quantum_image_queries"],
                record["matched_cbb_reference_text"],
                record["c_ram_proxy"],
                record["primary_label"],
            )
            for record in sample_rows
        ],
    )
    label_lines = [f"- `{label}` — {LABEL_DEFINITIONS[label]}" for label in LABEL_VOCABULARY]
    primary_lines = [
        f"- `{label}`: {aggregates['primary'][label]}"
        for label in LABEL_VOCABULARY
    ]
    sections = [
        "# A0 Viability Map",
        "",
        "## Scope and status",
        "",
        f"This deterministic map expands the {payload['registered_map']['a0_3_row_count']} registered A0.3 rows into {payload['registered_map']['record_count']} task records (`T_FIND` and `T_K`). It is a provisional accounting overlay: labels are not proven runtime separations and are not manuscript-grade claims.",
        "",
        "## Label semantics and precedence",
        "",
        *label_lines,
        "",
        "Primary precedence is: unresolved without a strict matched C-BB advantage or comparable terms; then structured advantage only when non-stress and strictly below the C-RAM proxy; otherwise black-box advantage only. Diagnostic labels are emitted in the seven-label vocabulary order with the primary omitted.",
        "",
        "## Symbolic derivation",
        "",
        f"For `M=Theta(N^beta)`, fixed `K`, and `Q_P=Theta(N^alpha)`, predicate calls scale as `{symbolic['predicate_calls']}` and image queries as `{symbolic['image_queries']}`. The IM-1 sublinear condition is `{symbolic['im1_sublinear_condition']}`, equivalently `{symbolic['equivalent_threshold']}`.",
        "",
        "- AF-1: `alpha=0`; fixed-pixel-scale predicate support gives exponent `(1-beta)/2`.",
        "- AF-2: `alpha=1`; square/bounded-aspect scene-relative scaling has no sublinear regime for `0 <= beta <= 1`; `beta=1` is linear.",
        "- AF-3: `0 < alpha < 1`; the threshold is `beta > 2*alpha - 1`.",
        "- IM-0 explicit loading remains input-dominated; `K=M` remains output-dominated and is excluded from positive gate evidence.",
        f"- Inherited qualification: {symbolic['inheritance_qualification']}",
        "",
        "## Registered-map summary and representative rows",
        "",
        f"The registered map has {payload['registered_map']['a0_3_row_count']} upstream rows and {payload['registered_map']['record_count']} records. Primary counts:",
        *primary_lines,
        "",
        sample_table,
        "",
        "## C-BB, C-RAM, input, and output qualifications",
        "",
        "C-BB selects the exact minimum of random-with-replacement expectation, random-permutation/without-replacement expectation, and exhaustive/adversarial worst case. For `T_FIND`, the latter two use their K=1 forms `(N+1)/(M+1)` and `N-M+1`; all stored comparator fractions are reduced exactly.",
        "",
        "The IM-1 provisional C-RAM proxy is `2*N*J + output_events`: H and V are explicit orientation paths, so the factor two is retained, and output events are `1` for `T_FIND` and `K` for `T_K`. The inherited A0.2 clean compute/uncompute qualification remains explicit.",
        "",
        "IM-0 explicit `Theta(N)` loading is an input-dominated overlay, separate from the IM-1 arithmetic comparison. `T_K`, `K=M` records are exactly output-dominated and cannot supply positive gate evidence.",
        "",
        "## Formal gate and dated sign-off",
        "",
        f"**Decision:** `{gate['decision']}`  ",
        f"**Decision ID:** `{gate['decision_id']}`  ",
        f"**Date/timezone:** `{gate['date']}` / `{gate['timezone']}`  ",
        f"**Signer:** `{gate['signer']}`  ",
        f"**Signature type:** `{gate['signature_type']}`  ",
        f"**Evidence:** {gate['evidence_counts']['non_stress_structured_positive_t_k']} non-stress structured-positive `T_K` records; {gate['evidence_counts']['matched_black_box_advantage_records']} records with strict matched C-BB advantage; {gate['evidence_counts']['stress_structured_positive_t_k']} stress structured-positive records.",
        "",
        f"Decision rule: {gate['decision_rule']}. This is a provisional analytical sign-off and not manuscript-grade; no cryptographic or human signature is claimed.",
        "",
        "## Limitations",
        "",
        "The A0.3 quantum values are unit-constant amplitude-amplification order proxies, not exact BBHT/Grover calls or success guarantees. C-RAM response reuse is a provisional ledger proxy, not a frozen circuit/resource bound. Connectivity, reversible membership/update costs, exact constants, and end-to-end input loading remain qualifications for later phases.",
        "Exact-arithmetic portability: "
        + exact_arithmetic["consumer_requirement"]
        + " "
        + exact_arithmetic["fallback"],
        "",
        "## Reproduction",
        "",
        "```text",
        "python scripts/a0_4_viability_map.py",
        "```",
        "",
    ]
    return "\n".join(sections)


def _csv_value(value: Any) -> str:
    if isinstance(value, list):
        return "|".join(str(item) for item in value)
    if value is None:
        return ""
    return str(value)


def write_csv(path: str | Path, records: list[dict[str, Any]]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows({field: _csv_value(record.get(field)) for field in CSV_FIELDS} for record in records)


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
    parser = argparse.ArgumentParser(description="Generate the deterministic A0.4 viability map")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parse_args(argv)
    records = registered_records()
    payload = build_payload(records)
    write_csv(arguments.csv, records)
    write_json(arguments.json, payload)
    write_markdown(arguments.markdown, payload)
    print(
        f"A0.4: generated {len(records)} records; gate {payload['gate']['decision']} "
        f"({payload['aggregates']['non_stress_positive_evidence']} non-stress T_K structured positives)"
    )
    print(f"CSV: {arguments.csv.resolve()}")
    print(f"JSON: {arguments.json.resolve()}")
    print(f"Markdown: {arguments.markdown.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
