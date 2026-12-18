"""Bounded C3 workload, admission, and reversible three-policy circuits."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from collections import Counter
from math import gcd
from typing import Any

from scripts import b1_bit_exact_response as b1
from scripts import c1_image_oracle as c1
from scripts import c2_structured_arithmetic as c2


POLICIES = ("RECOMPUTE", "CACHE_INTENSITIES", "REUSE_PARTIAL_SUMS")
DEFAULT_C3_BUDGET = {
    "max_qubits": 1024,
    "max_sample_occurrences": 600,
    "max_unique_offsets": 128,
    "max_atoms": 128,
    "max_gate_count": 20_000_000,
    "max_storage_bits": 8192,
    "cache_tile_slots": 16,
}
_BUDGET_KEYS = tuple(DEFAULT_C3_BUDGET)
_C3_HARD_CAPS = {
    "max_qubits": 1024,
    "max_sample_occurrences": 600,
    "max_unique_offsets": 128,
    "max_atoms": 128,
    "max_gate_count": 20_000_000,
    "max_storage_bits": 8192,
    "cache_tile_slots": 128,
}
_PROBES = (
    ("H", "CENTER", (0, 0)),
    ("H", "NEGATIVE", (0, -1)),
    ("H", "POSITIVE", (0, 1)),
    ("V", "CENTER", (0, 0)),
    ("V", "NEGATIVE", (-1, 0)),
    ("V", "POSITIVE", (1, 0)),
)
MAX_C3_TRANSPILATION_PRIMITIVES = 20_000


def _positive_int(value: Any, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be a strict integer")
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


def validate_policy(policy: Any) -> str:
    if type(policy) is not str:
        raise TypeError("policy must be a strict string")
    if policy not in POLICIES:
        raise ValueError(f"policy must be one of {POLICIES!r}")
    return policy


def validate_rational(value: Any) -> tuple[int, int]:
    """Validate an exact reduced positive rational pair; floats are rejected."""
    if type(value) not in (tuple, list) or len(value) != 2:
        raise TypeError("rational must be a two-item tuple/list of strict integers")
    numerator, denominator = value
    if type(numerator) is not int or type(denominator) is not int:
        raise TypeError("rational numerator and denominator must be strict integers")
    if numerator <= 0 or denominator <= 0 or numerator > denominator:
        raise ValueError("rational must satisfy 0 < numerator <= denominator")
    if gcd(numerator, denominator) != 1:
        raise ValueError("rational pair must be reduced")
    return numerator, denominator


def validate_budget(budget: Any = None) -> dict[str, int]:
    if budget is None:
        return dict(DEFAULT_C3_BUDGET)
    if type(budget) is not dict or set(budget) != set(_BUDGET_KEYS):
        raise ValueError(f"budget must have exactly these keys: {_BUDGET_KEYS!r}")
    checked: dict[str, int] = {}
    for key in _BUDGET_KEYS:
        value = budget[key]
        if type(value) is not int or value < 1:
            raise ValueError(f"budget[{key!r}] must be a positive strict integer")
        if value > _C3_HARD_CAPS[key]:
            raise ValueError(f"budget[{key!r}] exceeds the declared C3 hard cap")
        checked[key] = value
    if checked["cache_tile_slots"] > checked["max_unique_offsets"]:
        raise ValueError("cache_tile_slots cannot exceed max_unique_offsets")
    return checked


def _axis_width(length: int) -> int:
    return max(1, (length - 1).bit_length())


def _sample_upper_bound(j_max: int) -> int:
    # Six probes, two halves, and 2**(2j-1) samples in each half.
    return sum(12 * (1 << (2 * j - 1)) for j in range(1, j_max + 1))


def _half_offsets(j: int, orientation: str, half: str) -> list[tuple[int, int]]:
    h = 1 << (j - 1)
    rows = range(-h, h)
    cols = range(-h, 0) if half == "NEGATIVE" else range(0, h)
    if orientation == "H":
        return [(dr, dc) for dr in rows for dc in cols]
    rows = range(-h, 0) if half == "NEGATIVE" else range(0, h)
    cols = range(-h, h)
    return [(dr, dc) for dr in rows for dc in cols]


def build_workload_schedule(j_max: Any, budget: Any = None) -> dict[str, Any]:
    """Return ordered response endpoints, raw samples, offset union and atoms.

    Atoms group unique *raw displacements* with identical endpoint
    multiplicity vectors.  This preserves duplicate support samples while
    permitting a future coherent partial sum to be distributed exactly.
    Neighbor displacement is added to each support offset before reflection.
    """
    limits = validate_budget(budget)
    _positive_int(j_max, "j_max")
    if j_max > 3:
        raise ValueError("C3 admission currently supports scales 1 through 3")
    predicted = _sample_upper_bound(j_max)
    if predicted > limits["max_sample_occurrences"]:
        raise ValueError("sample-occurrence budget exceeded before schedule enumeration")

    endpoints: list[dict[str, Any]] = []
    occurrences: list[dict[str, Any]] = []
    offset_to_index: dict[tuple[int, int], int] = {}
    offset_counts: list[list[int]] = []
    for j in range(1, j_max + 1):
        for orientation, probe, delta in _PROBES:
            response_id = f"{orientation}_{probe}_J{j}"
            for half in ("NEGATIVE", "POSITIVE"):
                endpoint_id = f"{response_id}_{half}"
                endpoint_index = len(endpoints)
                endpoints.append({
                    "endpoint_id": endpoint_id,
                    "response_id": response_id,
                    "orientation": orientation,
                    "probe": probe,
                    "probe_delta": list(delta),
                    "scale": j,
                    "half": half,
                    "sample_count": 1 << (2 * j - 1),
                })
                for sample_index, support in enumerate(_half_offsets(j, orientation, half)):
                    displacement = (delta[0] + support[0], delta[1] + support[1])
                    offset_index = offset_to_index.get(displacement)
                    if offset_index is None:
                        offset_index = len(offset_to_index)
                        if offset_index >= limits["max_unique_offsets"]:
                            raise ValueError("unique raw-offset budget exceeded during bounded enumeration")
                        offset_to_index[displacement] = offset_index
                        offset_counts.append([0] * (12 * j_max))
                    offset_counts[offset_index][endpoint_index] += 1
                    occurrences.append({
                        "occurrence_id": f"S{len(occurrences):04d}",
                        "endpoint_id": endpoint_id,
                        "orientation": orientation,
                        "probe": probe,
                        "probe_delta": list(delta),
                        "scale": j,
                        "half": half,
                        "sample_index": sample_index,
                        "support_offset": list(support),
                        "raw_displacement": list(displacement),
                        "raw_offset_index": offset_index,
                    })
    unique_offsets = [None] * len(offset_to_index)
    for offset, index in offset_to_index.items():
        unique_offsets[index] = list(offset)
    if len(unique_offsets) > limits["max_unique_offsets"]:
        raise ValueError("unique raw-offset budget exceeded")

    signature_to_atom: dict[tuple[int, ...], int] = {}
    atoms: list[dict[str, Any]] = []
    offset_atom: list[int] = []
    for offset_index, vector_list in enumerate(offset_counts):
        signature = tuple(vector_list)
        atom_index = signature_to_atom.get(signature)
        if atom_index is None:
            atom_index = len(atoms)
            if atom_index >= limits["max_atoms"]:
                raise ValueError("partial-sum atom budget exceeded before completion")
            signature_to_atom[signature] = atom_index
            atoms.append({
                "atom_id": f"A{atom_index:03d}",
                "offset_indices": [],
                "offset_count": 0,
                "multiplicity_vector": list(signature),
                "endpoint_multiplicities": {
                    endpoints[i]["endpoint_id"]: count
                    for i, count in enumerate(signature) if count
                },
            })
        atoms[atom_index]["offset_indices"].append(offset_index)
        atoms[atom_index]["offset_count"] += 1
        offset_atom.append(atom_index)
    endpoint_sample_counts = [endpoint["sample_count"] for endpoint in endpoints]
    for atom in atoms:
        size = atom["offset_count"]
        max_sum = size * ((1 << 8) - 1)
        atom["max_contribution_samples_by_endpoint"] = {
            endpoints[i]["endpoint_id"]: size * multiplicity
            for i, multiplicity in enumerate(atom["multiplicity_vector"])
            if multiplicity
        }
        for endpoint_index, multiplicity in enumerate(atom["multiplicity_vector"]):
            contribution_samples = size * multiplicity
            if contribution_samples > endpoint_sample_counts[endpoint_index]:
                raise AssertionError("atom incidence exceeds its endpoint support size")
        # This is an explicit upper bound for every supported C3 study depth
        # b<=8; preflight_layout supplies the exact requested-depth width.
        atom["max_partial_width_at_c3_depth_8"] = max_sum.bit_length()
    for occurrence in occurrences:
        occurrence["atom_id"] = atoms[offset_atom[occurrence["raw_offset_index"]]]["atom_id"]
    if len(atoms) > limits["max_atoms"]:
        raise ValueError("partial-sum atom budget exceeded")
    return {
        "j_max": j_max,
        "probes_per_scale": [
            {"orientation": o, "probe": p, "delta": list(d)} for o, p, d in _PROBES
        ],
        "endpoints": endpoints,
        "occurrences": occurrences,
        "unique_raw_offsets": unique_offsets,
        "atoms": atoms,
        "counts": {
            "raw_sample_occurrences": len(occurrences),
            "unique_raw_offsets": len(unique_offsets),
            "membership_atoms": len(atoms),
            "atom_size_histogram": dict(sorted(Counter(len(a["offset_indices"]) for a in atoms).items())),
        },
        "budget": limits,
    }


def _atom_width(atom_size: int, bit_depth: int) -> int:
    """Minimum exact width for atom_size samples in [0, 2**bit_depth)."""
    _positive_int(atom_size, "atom_size")
    _positive_int(bit_depth, "bit_depth")
    return (atom_size * ((1 << bit_depth) - 1)).bit_length()


def _reflection_pair_gate_bound(height: int, width: int, rows: int, cols: int,
                                raw_offset: tuple[int, int]) -> int:
    """Sum C2's exact offset-specific row/column fused-reflector bounds."""
    return (
        c2._fused_gate_bound(height, rows, raw_offset[0])
        + c2._fused_gate_bound(width, cols, raw_offset[1])
    )


def preflight_layout(
    height: Any, width: Any, bit_depth: Any, j_max: Any,
    policy: Any, budget: Any = None,
) -> dict[str, Any]:
    """Admit finite shape/work budgets before image or circuit allocation."""
    limits = validate_budget(budget)
    policy = validate_policy(policy)
    height = _positive_int(height, "height")
    width = _positive_int(width, "width")
    bit_depth = _positive_int(bit_depth, "bit_depth")
    j_max = _positive_int(j_max, "j_max")
    if bit_depth > 8:
        raise ValueError("C3 bounded study cap is bit_depth <= 8")
    if j_max > 3:
        raise ValueError("C3 admission currently supports scales 1 through 3")
    if height * width > c1.MAX_BUDGETED_PIXELS:
        raise ValueError("C1 pixel cap exceeded before image allocation")
    sample_bound = _sample_upper_bound(j_max)
    if sample_bound > limits["max_sample_occurrences"]:
        raise ValueError("sample-occurrence budget exceeded before schedule enumeration")
    rows, cols = _axis_width(height), _axis_width(width)
    # Exact bounded incidence enumeration gives strict unique-offset and atom
    # caps before any QROM gate-bound work; j<=3 and the admitted sample cap
    # limit this schedule to at most 504 occurrences.
    schedule = build_workload_schedule(j_max, limits)
    unique_offsets = len(schedule["unique_raw_offsets"])
    atom_widths = [
        {"atom_id": atom["atom_id"], "offset_count": atom["offset_count"],
         "partial_sum_width": _atom_width(atom["offset_count"], bit_depth),
         "max_contribution_samples_by_endpoint": atom["max_contribution_samples_by_endpoint"]}
        for atom in schedule["atoms"]
    ]
    partial_width = max((item["partial_sum_width"] for item in atom_widths), default=0)
    partial_storage_bits = partial_width  # Stream one atom at a time.
    endpoints = []
    output_qubits = 0
    max_half = max_signed = 0
    for j in range(1, j_max + 1):
        half = b1.half_sum_width(j, bit_depth)
        signed = b1.signed_response_width(j, bit_depth)
        max_half, max_signed = max(max_half, half), max(max_signed, signed)
        for orientation, probe, _ in _PROBES:
            output_qubits += 2 * half + signed
            endpoints.append({
                "response_id": f"{orientation}_{probe}_J{j}",
                "orientation": orientation,
                "probe": probe,
                "scale": j,
                "negative_half_width": half,
                "positive_half_width": half,
                "signed_response_width": signed,
            })
    cache_slots = min(limits["cache_tile_slots"], unique_offsets) if policy == "CACHE_INTENSITIES" else 0
    partial_width = partial_width if policy == "REUSE_PARTIAL_SUMS" else 0
    partial_storage_bits = partial_storage_bits if policy == "REUSE_PARTIAL_SUMS" else 0
    valid = c2._needs_valid_flag(height, width)
    valid_work = rows + cols + 2 if valid else 0
    # C2's concrete pure scratch helpers define the largest sequential live
    # requirement for fused reflection, validity, accumulation, or subtraction.
    reflector_work = max(
        c2._fused_workspace_size(height, rows),
        c2._fused_workspace_size(width, cols),
    )
    cache_bits = cache_slots * bit_depth
    table_bits = height * width * bit_depth
    storage = table_bits + cache_bits + partial_storage_bits
    # Registers: preserved base, six-probe outputs, reflected coordinates,
    # valid flag/work, pixel or tiled cache, shared adder and signed subtract.
    shared_scratch = max(
        reflector_work, valid_work, max(0, max_half - 1), max(0, max_signed - 1)
    )
    # C1 loads directly into the bounded cache slots, so cache construction
    # needs no duplicate pixel target.  Other policies retain one query target.
    value_slots = cache_bits if policy == "CACHE_INTENSITIES" else bit_depth
    accumulator_temp = max_half
    workspace = (
        rows + cols  # reflected row/column destinations
        + (1 if valid else 0)
        + value_slots + accumulator_temp + partial_width + shared_scratch
    )
    qubit_upper = rows + cols + output_qubits + workspace
    if qubit_upper > limits["max_qubits"]:
        raise ValueError(f"C3 qubit admission bound {qubit_upper} exceeds budget")
    if storage > limits["max_storage_bits"]:
        raise ValueError(f"C3 storage admission bound {storage} exceeds budget")
    qrom_bound = c2._qrom_shape_gate_bound(height, width, bit_depth)
    occurrences = len(schedule["occurrences"])
    offsets = unique_offsets
    query_calls = {
        "RECOMPUTE": 2 * occurrences,
        "CACHE_INTENSITIES": 2 * offsets,
        "REUSE_PARTIAL_SUMS": 4 * offsets,
    }[policy]
    # Use C2's offset-specific reflector bound and its actual accumulator
    # count helper. Reflection is computed/uncomputed once per raw sample (or
    # unique offset for reuse), independent of the two QROM load/unload calls.
    occurrence_reflection = sum(
        _reflection_pair_gate_bound(
            height, width, rows, cols, tuple(sample["raw_displacement"])
        )
        for sample in schedule["occurrences"]
    )
    unique_reflection = sum(
        _reflection_pair_gate_bound(height, width, rows, cols, tuple(offset))
        for offset in schedule["unique_raw_offsets"]
    )
    reflection_gate_bound = {
        "RECOMPUTE": 2 * occurrence_reflection,
        # A bounded tile retains values, not a reflected address per slot;
        # recompute/uncompute each address pair for the later tile unload.
        "CACHE_INTENSITIES": 4 * unique_reflection,
        "REUSE_PARTIAL_SUMS": 4 * unique_reflection,
    }[policy]
    partial_atom_endpoint_adds = sum(
        multiplicity
        for atom in schedule["atoms"]
        for multiplicity in atom["multiplicity_vector"]
    )
    accumulator_steps = (
        occurrences if policy != "REUSE_PARTIAL_SUMS"
        else 2 * offsets + partial_atom_endpoint_adds
    )
    value_widths = [bit_depth]
    if policy == "REUSE_PARTIAL_SUMS":
        value_widths.extend(item["partial_sum_width"] for item in atom_widths)
    accumulator_bound = max(
        c2._accumulator_gate_bound(max_half, value_width)
        for value_width in value_widths
    )
    accumulator_gate_bound = accumulator_steps * accumulator_bound
    # C2's admitted support arithmetic uses the explicit subtraction bound
    # <=32*ws; retain that conservative contract for each signed response.
    subtraction_bound = 32 * max(max_half, max_signed)
    subtraction_gate_bound = 6 * j_max * subtraction_bound
    validity_gate_bound = 2 * ((rows + cols) * 16 + 16) if valid else 0
    construction_bound = (
        qrom_bound * query_calls + reflection_gate_bound
        + accumulator_gate_bound + subtraction_gate_bound + validity_gate_bound
    )
    if construction_bound > limits["max_gate_count"]:
        raise ValueError(f"C3 conservative gate admission bound {construction_bound} exceeds budget")
    return {
        "shape": {"height": height, "width": width, "bit_depth": bit_depth},
        "j_max": j_max,
        "policy": policy,
        "base_register_widths": {"row": rows, "column": cols},
        "response_layout": endpoints,
        "register_roles": {
            "input": ["base_row", "base_column"],
            "outputs": ["negative_half_sum", "positive_half_sum", "signed_response"],
            "reusable_work": ["reflected_row", "reflected_column", "pixel_or_cache", "adder", "subtractor", "partial_sum"],
            "validity": "one flag allocated" if valid else "not allocated; all encoded centres are valid",
        },
        "validity_required": valid,
        "admission_upper_bounds": {
            "raw_sample_occurrences": sample_bound,
            "unique_raw_offsets": unique_offsets,
            "membership_atoms": len(schedule["atoms"]),
            "cache_tile_slots": cache_slots,
            "cache_bits": cache_bits,
            "partial_sum_width": partial_width,
            "partial_sum_storage_bits": partial_storage_bits,
            "partial_sum_streaming": policy == "REUSE_PARTIAL_SUMS",
            "atom_widths": atom_widths,
            "table_storage_bits": table_bits,
            "combined_storage_bits": storage,
            "output_qubits": output_qubits,
            "reusable_workspace_qubits": workspace,
            "shared_scratch_qubits": shared_scratch,
            "total_qubits": qubit_upper,
            "labelled_query_calls_forward": query_calls,
            "c1_query_gate_upper_bound": qrom_bound,
            "reflection_gate_upper_bound": reflection_gate_bound,
            "accumulator_gate_upper_bound": accumulator_gate_bound,
            "subtraction_gate_upper_bound": subtraction_gate_bound,
            "validity_gate_upper_bound": validity_gate_bound,
            "conservative_forward_gate_bound": construction_bound,
            "analytic_not_measured": True,
        },
        "schedule_counts": schedule["counts"],
        "budget": limits,
    }


# C3 composes substantially larger bundles than one C2 support.  This is a
# named, C3-local envelope passed explicitly to the unchanged C2 constructors
# and compiler; none of the inherited C2 defaults are widened.
C3_TO_C2_BUDGET = {
    "max_qubits": 1024,
    "max_gates": 20_000_000,
    "max_samples": 600,
    "max_table_entries": 512,
    "max_storage_bits": 8192,
    "max_width": 32,
    "max_pixels": 512,
}


def _c2_budget_for(limits: dict[str, int]) -> dict[str, int]:
    """Return strict explicit limits for C2 helpers used by this C3 bundle."""
    return {
        "max_qubits": min(limits["max_qubits"], C3_TO_C2_BUDGET["max_qubits"]),
        "max_gates": min(limits["max_gate_count"], C3_TO_C2_BUDGET["max_gates"]),
        "max_samples": min(limits["max_sample_occurrences"], C3_TO_C2_BUDGET["max_samples"]),
        "max_table_entries": C3_TO_C2_BUDGET["max_table_entries"],
        "max_storage_bits": min(limits["max_storage_bits"], C3_TO_C2_BUDGET["max_storage_bits"]),
        "max_width": C3_TO_C2_BUDGET["max_width"],
        "max_pixels": c1.MAX_BUDGETED_PIXELS,
    }


def _query_gates(image: Any, bit_depth: int, valid_needed: bool,
                 limits: dict[str, int], c2_budget: dict[str, int]) -> tuple[Any, Any]:
    """Build accepted C1 XOR queries, controlled by C2 validity if needed."""
    from qiskit import QuantumCircuit, QuantumRegister
    from scripts import c2_support_arithmetic as legacy

    c1_budget = {
        "max_pixels": c1.MAX_BUDGETED_PIXELS,
        "max_qubits": c1.MAX_BUDGETED_QUBITS,
        "max_bit_depth": 8,
        "max_storage_bits": c1.MAX_BUDGETED_STORAGE_BITS,
        # C1 accepts an explicit per-construction budget.  C3 declares this
        # larger bundle allowance separately and does not alter C1 defaults.
        "max_gates": min(c2_budget["max_gates"], C3_TO_C2_BUDGET["max_gates"]),
    }
    base = c1.build_budgeted_image_oracle(image, bit_depth, c1_budget)
    # Run the accepted executable/phase/control admission on the real C1 gate
    # before adding the C3 validity control.  The adapter below only maps its
    # already-admitted native definition; it cannot erase unsafe metadata.
    c2.compile_permutation_program_with_spans(base, c2_budget)
    n_row, n_col = _axis_width(len(image)), _axis_width(len(image[0]))

    def make_query_gate(role: str) -> Any:
        name = f"O_I_C3_{role}"
        if not valid_needed:
            gate = base.to_gate(label=name)
            gate.name = name
            return gate
        row = QuantumRegister(n_row, "row")
        col = QuantumRegister(n_col, "col")
        valid = QuantumRegister(1, "valid")
        target = QuantumRegister(bit_depth, "value")
        query = QuantumCircuit(row, col, valid, target, name=name)
        base_row, base_col, base_target = map(list, base.qregs)
        index = {q: i for i, q in enumerate(base.qubits)}
        row_q, col_q, valid_q, target_q = list(row), list(col), list(valid), list(target)

        def mapped(q: Any) -> Any:
            i = index[q]
            if i < n_row:
                return row_q[i]
            if i < n_row + n_col:
                return col_q[i - n_row]
            return target_q[i - n_row - n_col]

        for item in base.data:
            op, qubits = item.operation, list(item.qubits)
            if legacy._is_native_x(op):
                if len(qubits) != 1:
                    raise ValueError("C1 query X must target one qubit")
                query.x(mapped(qubits[0]))
            elif legacy._is_native_controlled_x(op):
                raw_n = getattr(op, "num_ctrl_qubits", None)
                raw_state = getattr(op, "ctrl_state", None)
                if type(raw_n) is not int or raw_n < 1 or len(qubits) != raw_n + 1:
                    raise ValueError("C1 query has malformed controlled-X metadata")
                if type(raw_state) is not int or raw_state != (1 << raw_n) - 1:
                    raise ValueError("C1 query uses an unsupported nonclosed control state")
                controls = [mapped(q) for q in qubits[:-1]] + [valid_q[0]]
                c2._append_mcx(query, controls, mapped(qubits[-1]))
            elif legacy._is_genuine_idle(op):
                continue
            else:
                raise ValueError(f"unsupported C1 query instruction {op.name!r}")
        gate = query.to_gate(label=name)
        gate.name = name
        return gate

    # These wrappers preserve the accepted C1 definition.  The C2 compiler
    # expands and counts their real primitive definitions at every use.
    return make_query_gate("LOAD"), make_query_gate("UNLOAD")


def _append_query(circuit: Any, gate: Any, query_qubits: list[Any],
                  events: list[dict[str, Any]], *, kind: str, offset_index: int,
                  raw_offset: list[int], consumers: list[dict[str, Any]],
                  stage: str, pair_id: str) -> None:
    event_id = f"Q{len(events):06d}-{kind[0]}"
    circuit.append(gate, query_qubits)
    events.append({
        "event_id": event_id,
        "pair_id": pair_id,
        "kind": kind,
        "stage": stage,
        "instruction_index": len(circuit.data) - 1,
        "raw_offset_index": offset_index,
        "raw_displacement": list(raw_offset),
        "endpoint_consumers": [dict(item) for item in consumers],
        "consumer_class": _consumer_class(consumers),
    })


def _consumer_class(consumers: list[dict[str, Any]]) -> str:
    axes = {item["orientation"] for item in consumers}
    if axes == {"H", "V"}:
        return "shared_H_V"
    if axes == {"H"}:
        return "H_only"
    if axes == {"V"}:
        return "V_only"
    return "no_endpoint_consumer"


def _consumer_map(schedule: dict[str, Any]) -> list[list[dict[str, Any]]]:
    uses: list[list[dict[str, Any]]] = [[] for _ in schedule["unique_raw_offsets"]]
    counts: list[Counter[str]] = [Counter() for _ in uses]
    endpoint_by_id = {item["endpoint_id"]: item for item in schedule["endpoints"]}
    for sample in schedule["occurrences"]:
        counts[sample["raw_offset_index"]][sample["endpoint_id"]] += 1
    for offset_index, endpoint_counts in enumerate(counts):
        for endpoint_id, multiplicity in endpoint_counts.items():
            endpoint = endpoint_by_id[endpoint_id]
            uses[offset_index].append({
                "endpoint_id": endpoint_id,
                "orientation": endpoint["orientation"],
                "probe": endpoint["probe"],
                "scale": endpoint["scale"],
                "half": endpoint["half"],
                "multiplicity": multiplicity,
            })
    return uses


def _expected_query_events(
    schedule: dict[str, Any], policy: str, tile_slots: int,
) -> list[dict[str, Any]]:
    """Regenerate the complete ordered query ledger from the exact schedule."""
    uses = _consumer_map(schedule)
    expected: list[dict[str, Any]] = []
    pair_number = 0

    def add_pair(offset_index: int, stage: str,
                 consumers: list[dict[str, Any]], pair_id: str | None = None) -> str:
        nonlocal pair_number
        if pair_id is None:
            pair_id = f"P{pair_number:06d}"
            pair_number += 1
        for kind in ("load", "unload"):
            expected.append({
                "event_id": f"Q{len(expected):06d}-{kind[0]}",
                "pair_id": pair_id,
                "kind": kind,
                "stage": stage,
                "raw_offset_index": offset_index,
                "raw_displacement": list(schedule["unique_raw_offsets"][offset_index]),
                "endpoint_consumers": [dict(item) for item in consumers],
                "consumer_class": _consumer_class(consumers),
            })
        return pair_id

    def add_event(kind: str, offset_index: int, stage: str,
                  consumers: list[dict[str, Any]], pair_id: str) -> None:
        expected.append({
            "event_id": f"Q{len(expected):06d}-{kind[0]}",
            "pair_id": pair_id,
            "kind": kind,
            "stage": stage,
            "raw_offset_index": offset_index,
            "raw_displacement": list(schedule["unique_raw_offsets"][offset_index]),
            "endpoint_consumers": [dict(item) for item in consumers],
            "consumer_class": _consumer_class(consumers),
        })

    if policy == "RECOMPUTE":
        for sample in schedule["occurrences"]:
            consumer = [{
                "endpoint_id": sample["endpoint_id"],
                "orientation": sample["orientation"],
                "probe": sample["probe"],
                "scale": sample["scale"],
                "half": sample["half"],
                "multiplicity": 1,
            }]
            add_pair(sample["raw_offset_index"], "sample", consumer)
    elif policy == "CACHE_INTENSITIES":
        offsets = schedule["unique_raw_offsets"]
        for start in range(0, len(offsets), tile_slots):
            tile = list(range(start, min(start + tile_slots, len(offsets))))
            pair_ids: dict[int, str] = {}
            # Builder loads the whole tile before distributing any value.
            for offset_index in tile:
                pair = f"P{pair_number:06d}"
                pair_number += 1
                pair_ids[offset_index] = pair
                add_event("load", offset_index, "tile_load", uses[offset_index], pair)
            for offset_index in tile:
                add_event("unload", offset_index, "tile_unload",
                          uses[offset_index], pair_ids[offset_index])
    elif policy == "REUSE_PARTIAL_SUMS":
        for atom in schedule["atoms"]:
            atom_offsets = atom["offset_indices"]
            for offset_index in atom_offsets:
                add_pair(offset_index, "atom_build", uses[offset_index])
            for offset_index in reversed(atom_offsets):
                add_pair(offset_index, "atom_erase", uses[offset_index])
    else:
        raise ValueError("unsupported C3 policy while regenerating query ledger")
    return expected


def _map_fused_block(circuit: Any, block: Any, centre: list[Any], output: list[Any],
                     scratch: list[Any], axis_label: str) -> None:
    qregs = list(block.qregs)
    if len(centre) != qregs[0].size or len(output) != qregs[1].size:
        raise ValueError("fused reflection axis register mismatch")
    work_count = sum(reg.size for reg in qregs[2:])
    if work_count > len(scratch):
        raise ValueError(f"C3 shared scratch exhausted for {axis_label} reflection")
    circuit.append(block.to_gate(label=block.name), centre + output + scratch[:work_count])


def _append_reflection(circuit: Any, *, height: int, width: int,
                       base_row: list[Any], base_col: list[Any],
                       refl_row: list[Any], refl_col: list[Any], scratch: list[Any],
                       offset: tuple[int, int], cache: dict[tuple[str, int, int], Any],
                       c2_budget: dict[str, int]) -> None:
    for axis, length, centre, output, displacement in (
        ("row", height, base_row, refl_row, offset[0]),
        ("col", width, base_col, refl_col, offset[1]),
    ):
        key = (axis, length, displacement)
        block = cache.get(key)
        if block is None:
            block = c2.build_structured_centre_to_reflected_circuit(
                length, len(centre), displacement, c2_budget
            )
            cache[key] = block
        _map_fused_block(circuit, block, centre, output, scratch, axis)


def build_reversible_circuit(
    image: Any, bit_depth: Any, j_max: Any, policy: Any, budget: Any = None,
) -> dict[str, Any]:
    """Build one bounded policy circuit with signed responses and an event ledger.

    The returned circuit maps centre coordinates to all six signed responses
    at each admitted scale.  No measured table or host-computed response is
    placed in the gate path.  ``query_events`` binds unique load/unload IDs to
    actual instruction indices and their full endpoint consumers.
    """
    from qiskit import QuantumCircuit, QuantumRegister

    limits = validate_budget(budget)
    policy = validate_policy(policy)
    try:
        height, width = len(image), len(image[0])
    except (TypeError, IndexError, KeyError) as exc:
        raise TypeError("image must be a nonempty rectangular sequence") from exc
    if type(height) is not int or type(width) is not int or height < 1 or width < 1:
        raise ValueError("image must have positive strict row and column counts")
    layout = preflight_layout(height, width, bit_depth, j_max, policy, limits)
    pixels, height, width = c1._validate_image(image, bit_depth)
    c2_budget = _c2_budget_for(limits)
    schedule = build_workload_schedule(j_max, limits)
    consumers = _consumer_map(schedule)
    n_row, n_col = layout["base_register_widths"]["row"], layout["base_register_widths"]["column"]
    bounds = layout["admission_upper_bounds"]
    row = QuantumRegister(n_row, "base_row")
    col = QuantumRegister(n_col, "base_column")
    registers: list[Any] = [row, col]
    endpoint_registers: dict[str, dict[str, Any]] = {}
    for endpoint in schedule["endpoints"]:
        endpoint_id = endpoint["endpoint_id"]
        width_half = next(
            item["negative_half_width"] for item in layout["response_layout"]
            if item["response_id"] == endpoint["response_id"]
        )
        total = QuantumRegister(width_half, endpoint_id)
        registers.append(total)
        endpoint_registers[endpoint_id] = {"sum": total, "half_width": width_half}
    response_registers: dict[str, Any] = {}
    for response in layout["response_layout"]:
        reg = QuantumRegister(response["signed_response_width"], response["response_id"])
        registers.append(reg)
        response_registers[response["response_id"]] = reg
    valid_needed = bool(layout["validity_required"])
    valid_reg = QuantumRegister(1, "valid") if valid_needed else None
    if valid_reg is not None:
        registers.append(valid_reg)
    refl_row = QuantumRegister(n_row, "reflected_row")
    refl_col = QuantumRegister(n_col, "reflected_column")
    registers.extend([refl_row, refl_col])
    slot_count = bounds["cache_tile_slots"] if policy == "CACHE_INTENSITIES" else 0
    cache_reg = QuantumRegister(slot_count * bit_depth, "cache_tile") if slot_count else None
    partial_width = bounds["partial_sum_width"] if policy == "REUSE_PARTIAL_SUMS" else 0
    partial_reg = QuantumRegister(partial_width, "partial_sum") if partial_width else None
    if cache_reg is not None:
        registers.append(cache_reg)
    if partial_reg is not None:
        registers.append(partial_reg)
    pixel_reg = QuantumRegister(bit_depth, "pixel") if policy != "CACHE_INTENSITIES" else None
    accumulator_tmp = QuantumRegister(max(
        item["negative_half_width"] for item in layout["response_layout"]
    ), "accumulator_tmp")
    scratch = QuantumRegister(bounds["shared_scratch_qubits"], "scratch")
    if pixel_reg is not None:
        registers.append(pixel_reg)
    registers.extend([accumulator_tmp, scratch])
    circuit = QuantumCircuit(*registers, name=f"C3_{policy}_J{j_max}")
    base_row, base_col = list(row), list(col)
    rr, rc = list(refl_row), list(refl_col)
    pix = list(pixel_reg) if pixel_reg is not None else []
    tmp, scratch_q = list(accumulator_tmp), list(scratch)
    cache_q = list(cache_reg) if cache_reg is not None else []
    partial_q = list(partial_reg) if partial_reg is not None else []
    valid_q = list(valid_reg) if valid_reg is not None else []

    if valid_needed:
        valid_block = c2.build_structured_valid_flag_circuit(height, width, c2_budget)
        work_regs = list(valid_block.qregs)
        work = sum(qr.size for qr in work_regs[3:])
        if work > len(scratch_q):
            raise ValueError("C3 shared scratch exhausted for valid flag")
        circuit.append(
            valid_block.to_gate(label="S_C3_VALID"),
            base_row + base_col + valid_q + scratch_q[:work],
        )

    load_gate, unload_gate = _query_gates(image, bit_depth, valid_needed, limits, c2_budget)
    qargs = rr + rc + (valid_q if valid_needed else [])
    reflect_cache: dict[tuple[str, int, int], Any] = {}
    events: list[dict[str, Any]] = []
    endpoint_sums = {name: list(value["sum"]) for name, value in endpoint_registers.items()}
    widths = {name: value["half_width"] for name, value in endpoint_registers.items()}
    accumulator_gates: dict[tuple[int, int], Any] = {}
    subtract_gates: dict[tuple[int, int, int], Any] = {}

    def accumulator_gate(sum_width: int, value_width: int, inverse: bool = False) -> Any:
        key = (sum_width, value_width, int(inverse))
        if key not in accumulator_gates:
            block = (c2.build_structured_accumulator_inverse_circuit if inverse
                     else c2.build_structured_accumulator_circuit)(sum_width, value_width, c2_budget)
            accumulator_gates[key] = block.to_gate(label="S_C3_ACC_INV" if inverse else "S_C3_ACC")
        return accumulator_gates[key]

    def add_value(endpoint_id: str, value: list[Any], value_width: int) -> None:
        sum_width = widths[endpoint_id]
        if value_width > sum_width:
            raise ValueError("partial sum does not fit the endpoint accumulator width")
        carry_count = max(0, sum_width - 1)
        circuit.append(
            accumulator_gate(sum_width, value_width),
            endpoint_sums[endpoint_id] + value + tmp[:sum_width] + scratch_q[:carry_count],
        )

    pair_sequence = 0

    def new_pair_id() -> str:
        nonlocal pair_sequence
        value = f"P{pair_sequence:06d}"
        pair_sequence += 1
        return value

    def query_call(kind: str, gate: Any, target: list[Any], offset_index: int,
                   stage: str, consumer_list: list[dict[str, Any]], pair_id: str) -> None:
        _append_query(
            circuit, gate, qargs + target, events, kind=kind,
            offset_index=offset_index,
            raw_offset=schedule["unique_raw_offsets"][offset_index],
            consumers=consumer_list, stage=stage, pair_id=pair_id,
        )

    def reflect(offset: list[int]) -> None:
        _append_reflection(
            circuit, height=height, width=width, base_row=base_row, base_col=base_col,
            refl_row=rr, refl_col=rc, scratch=scratch_q,
            offset=(offset[0], offset[1]), cache=reflect_cache, c2_budget=c2_budget,
        )

    def one_consumer(sample: dict[str, Any]) -> list[dict[str, Any]]:
        return [{
            "endpoint_id": sample["endpoint_id"],
            "orientation": sample["orientation"],
            "probe": sample["probe"],
            "scale": sample["scale"],
            "half": sample["half"],
            "multiplicity": 1,
        }]

    if policy == "RECOMPUTE":
        for sample in schedule["occurrences"]:
            offset_index = sample["raw_offset_index"]
            endpoint_id = sample["endpoint_id"]
            offset = sample["raw_displacement"]
            pair_id = new_pair_id()
            reflect(offset)
            query_call("load", load_gate, pix, offset_index, "sample", one_consumer(sample), pair_id)
            add_value(endpoint_id, pix, bit_depth)
            query_call("unload", unload_gate, pix, offset_index, "sample", one_consumer(sample), pair_id)
            reflect(offset)

    elif policy == "CACHE_INTENSITIES":
        if not cache_q:
            raise ValueError("cache policy requires a nonempty admitted tile")
        slot_width = bit_depth
        tile_slots = len(cache_q) // slot_width
        for tile_start in range(0, len(schedule["unique_raw_offsets"]), tile_slots):
            tile = list(range(tile_start, min(tile_start + tile_slots, len(schedule["unique_raw_offsets"]))))
            pairs: dict[int, str] = {}
            for slot, offset_index in enumerate(tile):
                slot_value = cache_q[slot * slot_width:(slot + 1) * slot_width]
                offset = schedule["unique_raw_offsets"][offset_index]
                pair_id = new_pair_id()
                pairs[offset_index] = pair_id
                reflect(offset)
                query_call("load", load_gate, slot_value, offset_index, "tile_load", consumers[offset_index], pair_id)
                reflect(offset)
            for slot, offset_index in enumerate(tile):
                slot_value = cache_q[slot * slot_width:(slot + 1) * slot_width]
                for consumer in consumers[offset_index]:
                    for _ in range(consumer["multiplicity"]):
                        add_value(consumer["endpoint_id"], slot_value, bit_depth)
                offset = schedule["unique_raw_offsets"][offset_index]
                reflect(offset)
                query_call("unload", unload_gate, slot_value, offset_index, "tile_unload", consumers[offset_index], pairs[offset_index])
                reflect(offset)

    elif policy == "REUSE_PARTIAL_SUMS":
        if not partial_q:
            raise ValueError("partial-sum policy requires an admitted accumulator register")
        for atom in schedule["atoms"]:
            atom_offsets = atom["offset_indices"]
            atom_width = _atom_width(len(atom_offsets), bit_depth)
            if atom_width > len(partial_q) or atom_width > len(tmp):
                raise ValueError("partial-sum register width exceeds admitted live workspace")
            atom_sum = partial_q[:atom_width]
            atom_pairs: dict[int, str] = {}
            for offset_index in atom_offsets:
                offset = schedule["unique_raw_offsets"][offset_index]
                pair_id = new_pair_id()
                atom_pairs[offset_index] = pair_id
                reflect(offset)
                query_call("load", load_gate, pix, offset_index, "atom_build", consumers[offset_index], pair_id)
                carry_count = max(0, atom_width - 1)
                circuit.append(
                    accumulator_gate(atom_width, bit_depth),
                    atom_sum + pix + tmp[:atom_width] + scratch_q[:carry_count],
                )
                query_call("unload", unload_gate, pix, offset_index, "atom_build", consumers[offset_index], pair_id)
                reflect(offset)
            for endpoint_id, multiplicity in atom["endpoint_multiplicities"].items():
                for _ in range(multiplicity):
                    add_value(endpoint_id, atom_sum, atom_width)
            for offset_index in reversed(atom_offsets):
                offset = schedule["unique_raw_offsets"][offset_index]
                pair_id = new_pair_id()
                reflect(offset)
                query_call("load", load_gate, pix, offset_index, "atom_erase", consumers[offset_index], pair_id)
                carry_count = max(0, atom_width - 1)
                circuit.append(
                    accumulator_gate(atom_width, bit_depth, inverse=True),
                    atom_sum + pix + tmp[:atom_width] + scratch_q[:carry_count],
                )
                query_call("unload", unload_gate, pix, offset_index, "atom_erase", consumers[offset_index], pair_id)
                reflect(offset)

    # Convert complete unsigned half sums into the signed difference outputs.
    response_by_id = {item["response_id"]: item for item in layout["response_layout"]}
    for response_id, response in response_by_id.items():
        negative = endpoint_sums[f"{response_id}_NEGATIVE"]
        positive = endpoint_sums[f"{response_id}_POSITIVE"]
        signed = list(response_registers[response_id])
        block = c2.build_structured_sub_circuit(
            len(negative), len(positive), len(signed), c2_budget
        )
        carry_count = max(0, len(signed) - 1)
        circuit.append(block.to_gate(label="S_C3_SUB"), negative + positive + signed + scratch_q[:carry_count])
    if valid_needed:
        circuit.append(
            valid_block.to_gate(label="S_C3_VALID"),
            base_row + base_col + valid_q + scratch_q[:work],
        )

    if circuit.num_qubits > bounds["total_qubits"]:
        raise AssertionError("actual C3 register layout exceeds its preflight qubit bound")
    program, spans = c2.compile_permutation_program_with_spans(circuit, c2_budget)
    expected_queries = bounds["labelled_query_calls_forward"]
    if len(spans) != expected_queries or len(events) != expected_queries:
        raise AssertionError("actual C3 query spans differ from the admitted policy count")
    for event, span in zip(events, spans):
        start, end, identity, role = span
        wanted_role = "loads" if event["kind"] == "load" else "unloads"
        if role != wanted_role:
            raise AssertionError("C2 executable query span role does not match the C3 event")
        event["compiled_span"] = [start, end]
        event["compiled_identity"] = identity
    if len(program) > bounds["conservative_forward_gate_bound"]:
        raise AssertionError("compiled C3 primitive gates exceed the preflight gate bound")
    if len(program) > limits["max_gate_count"]:
        raise ValueError("actual C3 compiled gate count exceeds the explicit C3 budget")
    live_valid = 1 if valid_needed else 0
    reflection_workspace_reserved = max(
        (sum(reg.size for reg in block.qregs[2:]) for block in reflect_cache.values()),
        default=0,
    )
    validity_workspace_reserved = work if valid_needed else 0
    max_half_width = max(widths.values(), default=0)
    max_signed_width = max((len(reg) for reg in response_registers.values()), default=0)
    reflection_live = live_valid + n_row + n_col + reflection_workspace_reserved
    subtraction_live = live_valid + max(0, max_signed_width - 1)
    if policy == "RECOMPUTE":
        peak_live_workspace_upper_bound = max(
            reflection_live,
            live_valid + n_row + n_col + bit_depth + max_half_width + max(0, max_half_width - 1),
            subtraction_live,
        )
        peak_live_cache_capacity_bits = 0
        peak_live_partial_capacity_qubits = 0
    elif policy == "CACHE_INTENSITIES":
        cache_resident_bits = min(slot_count, len(schedule["unique_raw_offsets"])) * bit_depth
        peak_live_workspace_upper_bound = max(
            live_valid + cache_resident_bits + n_row + n_col + reflection_workspace_reserved,
            live_valid + cache_resident_bits + max_half_width + max(0, max_half_width - 1),
            subtraction_live,
        )
        peak_live_cache_capacity_bits = cache_resident_bits
        peak_live_partial_capacity_qubits = 0
    else:
        max_atom_width = max((_atom_width(atom["offset_count"], bit_depth) for atom in schedule["atoms"]), default=0)
        peak_live_workspace_upper_bound = max(
            live_valid + max_atom_width + n_row + n_col + reflection_workspace_reserved,
            live_valid + max_atom_width + n_row + n_col + bit_depth + max_atom_width + max(0, max_atom_width - 1),
            live_valid + max_atom_width + max_half_width + max(0, max_half_width - 1),
            subtraction_live,
        )
        peak_live_cache_capacity_bits = 0
        peak_live_partial_capacity_qubits = max_atom_width
    register_indices = {
        "base_row": [circuit.find_bit(q).index for q in base_row],
        "base_column": [circuit.find_bit(q).index for q in base_col],
        "validity": [circuit.find_bit(q).index for q in valid_q],
        "reflected_row": [circuit.find_bit(q).index for q in rr],
        "reflected_column": [circuit.find_bit(q).index for q in rc],
        "pixel": [circuit.find_bit(q).index for q in pix],
        "cache_tile": [circuit.find_bit(q).index for q in cache_q],
        "partial_sum": [circuit.find_bit(q).index for q in partial_q],
        "scratch": [circuit.find_bit(q).index for q in scratch_q],
        "accumulator_tmp": [circuit.find_bit(q).index for q in tmp],
        "endpoint_sums": {
            key: [circuit.find_bit(q).index for q in qubits]
            for key, qubits in endpoint_sums.items()
        },
        "signed_responses": {
            key: [circuit.find_bit(q).index for q in qubits]
            for key, qubits in response_registers.items()
        },
    }
    return {
        "circuit": circuit,
        "inverse_circuit": circuit.inverse(),
        "image": [list(row_values) for row_values in pixels],
        "layout": layout,
        "schedule": schedule,
        "register_indices": register_indices,
        "query_events": events,
        "query_spans": spans,
        "primitive_program": program,
        "resources": {
            "primitive_gate_count": len(program),
            "num_qubits": circuit.num_qubits,
            "query_count_forward": len(spans),
            "allocated_workspace_qubits": circuit.num_qubits - n_row - n_col - bounds["output_qubits"],
            "peak_live_workspace_upper_bound_qubits": peak_live_workspace_upper_bound,
            "peak_live_cache_capacity_bits": peak_live_cache_capacity_bits,
            "peak_live_partial_capacity_qubits": peak_live_partial_capacity_qubits,
            "workspace_live_range_measured": False,
            "workspace_peak_is_upper_bound": True,
            "workspace_peak_bound_method": (
                "maximum across reflection, query/accumulation, cache distribution/unload, "
                "partial-atom build/distribution/erase, and signed-subtraction stage reservations"
            ),
            "reflection_workspace_reserved_qubits": reflection_workspace_reserved,
            "validity_workspace_reserved_qubits": validity_workspace_reserved,
            "classical_table_storage_bits": height * width * bit_depth,
            "shared_scratch_reserved_qubits": bounds["shared_scratch_qubits"],
            "analytic_gate_bound": bounds["conservative_forward_gate_bound"],
            "primitive_resources_measured": True,
            "transpiled": None,
        },
        "c2_budget": c2_budget,
        "policy": policy,
        "bit_depth": bit_depth,
        "height": height,
        "width": width,
        "j_max": j_max,
    }


def _primitive_program_resources(program: list[tuple[int, int, int]], num_qubits: int) -> dict[str, Any]:
    """Count the accepted X/CX/CCX/MCX program and compute its ASAP depth."""
    depth_at = [0] * num_qubits
    histogram: Counter[str] = Counter()
    for mask, _desired, target in program:
        controls = []
        remaining_controls = mask
        while remaining_controls:
            low_bit = remaining_controls & -remaining_controls
            control = low_bit.bit_length() - 1
            if control >= num_qubits:
                raise ValueError("accepted primitive control exceeds the circuit width")
            controls.append(control)
            remaining_controls ^= low_bit
        target_index = target.bit_length() - 1
        if target_index >= num_qubits:
            raise ValueError("accepted primitive target exceeds the circuit width")
        participants = controls + [target_index]
        layer = 1 + max((depth_at[q] for q in participants), default=0)
        for q in participants:
            depth_at[q] = layer
        count = len(controls)
        histogram["X" if count == 0 else "CX" if count == 1 else "CCX" if count == 2 else "MCX"] += 1
    return {
        "primitive_gate_count": len(program),
        "primitive_depth": max(depth_at, default=0),
        "primitive_histogram": dict(sorted(histogram.items())),
    }


def _validate_bundle_ledger(
    bundle: dict[str, Any], schedule: dict[str, Any], expected_events: list[dict[str, Any]],
) -> None:
    """Bind every ledger row to its exact schedule and executable query instruction."""
    circuit = bundle["circuit"]
    indices = bundle.get("register_indices")
    if type(indices) is not dict:
        raise ValueError("C3 register index map is missing")

    def qreg_indices(name: str) -> list[int]:
        matches = [reg for reg in circuit.qregs if reg.name == name]
        if len(matches) != 1:
            raise ValueError(f"C3 circuit must contain exactly one {name!r} register")
        return [circuit.find_bit(qubit).index for qubit in matches[0]]

    expected_indices = {
        "base_row": qreg_indices("base_row"),
        "base_column": qreg_indices("base_column"),
        "validity": qreg_indices("valid") if bundle["layout"]["validity_required"] else [],
        "reflected_row": qreg_indices("reflected_row"),
        "reflected_column": qreg_indices("reflected_column"),
        "pixel": qreg_indices("pixel") if bundle["policy"] != "CACHE_INTENSITIES" else [],
        "cache_tile": qreg_indices("cache_tile") if bundle["policy"] == "CACHE_INTENSITIES" else [],
        "partial_sum": qreg_indices("partial_sum") if bundle["policy"] == "REUSE_PARTIAL_SUMS" else [],
        "scratch": qreg_indices("scratch"),
        "accumulator_tmp": qreg_indices("accumulator_tmp"),
        "endpoint_sums": {
            endpoint["endpoint_id"]: qreg_indices(endpoint["endpoint_id"])
            for endpoint in schedule["endpoints"]
        },
        "signed_responses": {
            response["response_id"]: qreg_indices(response["response_id"])
            for response in bundle["layout"]["response_layout"]
        },
    }
    if indices != expected_indices:
        raise ValueError("C3 register index map differs from the executable circuit")

    events = bundle.get("query_events")
    if type(events) is not list or len(events) != len(expected_events):
        raise ValueError("C3 event ledger does not match the regenerated policy schedule")
    actual_query_instructions = [
        i for i, instruction in enumerate(circuit.data)
        if "O_I" in (str(getattr(instruction.operation, "name", ""))
                      + " " + str(getattr(instruction.operation, "label", ""))).upper()
    ]
    recorded_indices: list[int] = []
    for event, expected in zip(events, expected_events):
        if type(event) is not dict:
            raise ValueError("C3 query event must be an object")
        for key, value in expected.items():
            if event.get(key) != value:
                raise ValueError(f"C3 query event {key} differs from the exact policy schedule")
        instruction_index = event.get("instruction_index")
        if type(instruction_index) is not int:
            raise ValueError("C3 query instruction index must be a strict integer")
        recorded_indices.append(instruction_index)
        if not 0 <= instruction_index < len(circuit.data):
            raise ValueError("C3 query instruction index is outside the circuit")
        instruction = circuit.data[instruction_index]
        operation = instruction.operation
        identity = (str(getattr(operation, "name", "")) + " "
                    + str(getattr(operation, "label", ""))).lower()
        role = "unloads" if "unload" in identity else ("loads" if "load" in identity else None)
        wanted_role = "loads" if expected["kind"] == "load" else "unloads"
        if "o_i" not in identity or role != wanted_role:
            raise ValueError("C3 event index does not identify its labelled C1 query instruction")
        target = indices["pixel"]
        if bundle["policy"] == "CACHE_INTENSITIES":
            bit_depth = bundle["bit_depth"]
            slots = bundle["layout"]["admission_upper_bounds"]["cache_tile_slots"]
            slot = expected["raw_offset_index"] % slots
            target = indices["cache_tile"][slot * bit_depth:(slot + 1) * bit_depth]
        expected_qargs = (
            indices["reflected_row"] + indices["reflected_column"]
            + indices["validity"] + target
        )
        actual_qargs = [circuit.find_bit(qubit).index for qubit in instruction.qubits]
        if actual_qargs != expected_qargs:
            raise ValueError("C3 event query operands differ from its admitted address/target layout")
    if recorded_indices != actual_query_instructions:
        raise ValueError("C3 event instruction indices do not cover actual C1 queries in order")


def _expected_circuit_registers(
    layout: dict[str, Any], schedule: dict[str, Any], policy: str,
) -> list[tuple[str, int]]:
    """Derive the complete ordered quantum-register layout from fresh admission."""
    widths = {item["response_id"]: item for item in layout["response_layout"]}
    row_width = layout["base_register_widths"]["row"]
    column_width = layout["base_register_widths"]["column"]
    bounds = layout["admission_upper_bounds"]
    result = [("base_row", row_width), ("base_column", column_width)]
    result.extend(
        (endpoint["endpoint_id"], widths[endpoint["response_id"]]["negative_half_width"])
        for endpoint in schedule["endpoints"]
    )
    result.extend((item["response_id"], item["signed_response_width"])
                  for item in layout["response_layout"])
    if layout["validity_required"]:
        result.append(("valid", 1))
    result.append(("reflected_row", row_width))
    result.append(("reflected_column", column_width))
    if policy == "CACHE_INTENSITIES":
        result.append(("cache_tile", bounds["cache_tile_slots"] * layout["shape"]["bit_depth"]))
    if policy == "REUSE_PARTIAL_SUMS":
        result.append(("partial_sum", bounds["partial_sum_width"]))
    if policy != "CACHE_INTENSITIES":
        result.append(("pixel", layout["shape"]["bit_depth"]))
    result.append(("accumulator_tmp", max(item["negative_half_width"] for item in layout["response_layout"])))
    result.append(("scratch", bounds["shared_scratch_qubits"]))
    return result


def _derive_workspace_contract(
    circuit: Any, layout: dict[str, Any], schedule: dict[str, Any], policy: str,
    c2_budget: dict[str, int],
) -> dict[str, Any]:
    """Compute actual allocation and a conservative live-stage bound without cached metadata."""
    expected_registers = _expected_circuit_registers(layout, schedule, policy)
    actual_registers = [(register.name, register.size) for register in circuit.qregs]
    if actual_registers != expected_registers:
        raise ValueError("C3 executable quantum-register layout differs from fresh admission")

    shape = layout["shape"]
    height, width, bit_depth = shape["height"], shape["width"], shape["bit_depth"]
    bounds = layout["admission_upper_bounds"]
    row_width = layout["base_register_widths"]["row"]
    column_width = layout["base_register_widths"]["column"]
    output_qubits = bounds["output_qubits"]
    allocated_qubits = circuit.num_qubits - row_width - column_width - output_qubits
    if allocated_qubits < 0 or sum(size for _, size in actual_registers) != circuit.num_qubits:
        raise ValueError("C3 executable register allocation is inconsistent")

    reflection_reserved = max(
        c2._fused_workspace_size(height, row_width),
        c2._fused_workspace_size(width, column_width),
    )
    validity_reserved = 0
    if layout["validity_required"]:
        valid_block = c2.build_structured_valid_flag_circuit(height, width, c2_budget)
        validity_reserved = sum(register.size for register in valid_block.qregs[3:])

    live_valid = int(layout["validity_required"])
    half_width = max(item["negative_half_width"] for item in layout["response_layout"])
    signed_width = max(item["signed_response_width"] for item in layout["response_layout"])
    subtraction_live = live_valid + max(0, signed_width - 1)
    if policy == "RECOMPUTE":
        peak_live = max(
            live_valid + row_width + column_width + reflection_reserved,
            live_valid + row_width + column_width + bit_depth + half_width + max(0, half_width - 1),
            subtraction_live,
        )
        cache_capacity = partial_capacity = 0
    elif policy == "CACHE_INTENSITIES":
        cache_capacity = min(bounds["cache_tile_slots"], len(schedule["unique_raw_offsets"])) * bit_depth
        peak_live = max(
            live_valid + cache_capacity + row_width + column_width + reflection_reserved,
            live_valid + cache_capacity + half_width + max(0, half_width - 1),
            subtraction_live,
        )
        partial_capacity = 0
    else:
        partial_capacity = max(
            (_atom_width(atom["offset_count"], bit_depth) for atom in schedule["atoms"]),
            default=0,
        )
        peak_live = max(
            live_valid + partial_capacity + row_width + column_width + reflection_reserved,
            live_valid + partial_capacity + row_width + column_width + bit_depth
            + partial_capacity + max(0, partial_capacity - 1),
            live_valid + partial_capacity + half_width + max(0, half_width - 1),
            subtraction_live,
        )
        cache_capacity = 0

    return {
        "allocated_qubits": allocated_qubits,
        "peak_live_upper_bound_qubits": peak_live,
        "peak_cache_capacity_bits": cache_capacity,
        "peak_partial_capacity_qubits": partial_capacity,
        "reserved_shared_scratch_qubits": bounds["shared_scratch_qubits"],
        "reflection_workspace_reserved_qubits": reflection_reserved,
        "validity_workspace_reserved_qubits": validity_reserved,
        "classical_table_storage_bits": height * width * bit_depth,
        "live_range_measured": False,
        "workspace_peak_is_upper_bound": True,
        "bound_method": (
            "maximum across reflection, query/accumulation, cache distribution/unload, "
            "partial-atom build/distribution/erase, and signed-subtraction stage reservations"
        ),
    }


def _query_executable_program(operation: Any, budget: dict[str, int]) -> list[tuple[int, int, int]]:
    """Compile one query definition under C2's strict executable admission."""
    from qiskit import QuantumCircuit

    qubit_count = getattr(operation, "num_qubits", None)
    if type(qubit_count) is not int or qubit_count < 1 or qubit_count > budget["max_qubits"]:
        raise ValueError("C3 image query has invalid executable width")
    isolated = QuantumCircuit(qubit_count)
    isolated.append(operation, list(isolated.qubits))
    return c2.compile_permutation_program(isolated, budget)


def _validate_bundle_c1_queries(
    bundle: dict[str, Any], image_height: int, image_width: int,
    limits: dict[str, int], c2_budget: dict[str, int], inverse_circuit: Any,
) -> None:
    """Bind forward and Qiskit-inverse O_I operations to fresh C1 oracles.

    The check compares accepted C2 primitive programs, not operation labels,
    names, gate classes, cached digests or caller-supplied base-gate metadata.
    C1 is reconstructed from the bundle's validated image and strict explicit
    budgets. The source C1 oracle is itself compiled before any validity
    adaptation by ``_query_gates``.
    """
    raw_image = bundle.get("image")
    if type(raw_image) not in (list, tuple) or len(raw_image) != image_height:
        raise ValueError("C3 image data row count differs from the admitted shape")
    if any(type(row) not in (list, tuple) or len(row) != image_width for row in raw_image):
        raise ValueError("C3 image data row width differs from the admitted shape")
    image, height, width = c1._validate_image(raw_image, bundle["bit_depth"])
    if (height, width) != (image_height, image_width):
        raise ValueError("C3 image data shape differs from the declared oracle shape")
    expected_load, expected_unload = _query_gates(
        image,
        bundle["bit_depth"],
        bundle["layout"]["validity_required"],
        limits,
        c2_budget,
    )
    expected_programs = {
        "load": _query_executable_program(expected_load, c2_budget),
        "unload": _query_executable_program(expected_unload, c2_budget),
    }
    expected_inverse_programs = {
        "load": _query_executable_program(expected_load.inverse(), c2_budget),
        "unload": _query_executable_program(expected_unload.inverse(), c2_budget),
    }
    if expected_programs["load"] != expected_programs["unload"]:
        raise ValueError("fresh C1 load and unload executable programs do not match")
    if expected_inverse_programs["load"] != expected_inverse_programs["unload"]:
        raise ValueError("fresh inverse C1 load and unload programs do not match")

    circuit = bundle["circuit"]
    events = bundle["query_events"]
    actual_programs: dict[int, list[tuple[int, int, int]]] = {}
    actual_inverse_programs: dict[int, list[tuple[int, int, int]]] = {}
    for event in events:
        instruction = circuit.data[event["instruction_index"]]
        operation = instruction.operation
        identity = id(operation)
        if identity not in actual_programs:
            actual_programs[identity] = _query_executable_program(operation, c2_budget)
        if actual_programs[identity] != expected_programs[event["kind"]]:
            raise ValueError(
                "C3 O_I executable differs from a freshly rebuilt C1 image oracle"
            )
        inverse_index = len(inverse_circuit.data) - 1 - event["instruction_index"]
        if not 0 <= inverse_index < len(inverse_circuit.data):
            raise ValueError("C3 inverse query instruction index is outside the actual circuit")
        inverse_operation = inverse_circuit.data[inverse_index].operation
        inverse_identity = id(inverse_operation)
        if inverse_identity not in actual_inverse_programs:
            actual_inverse_programs[inverse_identity] = _query_executable_program(
                inverse_operation, c2_budget
            )
        if actual_inverse_programs[inverse_identity] != expected_inverse_programs[event["kind"]]:
            raise ValueError(
                "C3 inverse O_I executable differs from the inverse of a freshly rebuilt C1 image oracle"
            )


def compile_executable_resources(bundle: Any, *, transpile: bool = False) -> dict[str, Any]:
    """Strictly compile forward and Qiskit-inverse C3 circuits and report spans.

    Primitive counts/depth come from C2's accepted X/CX/CCX/MCX compiler,
    never from analytic fallback. Optional bounded u/cx transpilation is a
    separate lower-level report and has its own fixed admission cap.
    """
    if type(bundle) is not dict or "circuit" not in bundle or "query_events" not in bundle:
        raise TypeError("bundle must be a C3 builder result")
    if type(transpile) is not bool:
        raise TypeError("transpile must be a strict bool")
    policy = validate_policy(bundle.get("policy"))
    height = _positive_int(bundle.get("height"), "height")
    width = _positive_int(bundle.get("width"), "width")
    bit_depth = _positive_int(bundle.get("bit_depth"), "bit_depth")
    j_max = _positive_int(bundle.get("j_max"), "j_max")
    circuit = bundle["circuit"]
    c2_budget = bundle.get("c2_budget")
    if type(c2_budget) is not dict:
        raise ValueError("C3 bundle is missing its explicit C2 budget")
    layout = bundle.get("layout")
    limits = layout.get("budget") if type(layout) is dict else None
    if type(limits) is not dict:
        raise ValueError("C3 bundle is missing its declared C3 budget")
    limits = validate_budget(limits)
    if c2_budget != _c2_budget_for(limits):
        raise ValueError("C3 bundle C2 budget differs from its derived hard-envelope")
    schedule = build_workload_schedule(j_max, limits)
    if bundle.get("schedule") != schedule:
        raise ValueError("C3 bundle workload schedule differs from fresh exact enumeration")
    admitted_layout = preflight_layout(height, width, bit_depth, j_max, policy, limits)
    if layout != admitted_layout:
        raise ValueError("C3 bundle layout differs from fresh finite admission")
    if circuit.num_qubits > admitted_layout["admission_upper_bounds"]["total_qubits"]:
        raise ValueError("C3 circuit qubit count exceeds freshly regenerated admission")
    tile_slots = admitted_layout["admission_upper_bounds"]["cache_tile_slots"]
    expected_events = _expected_query_events(schedule, policy, tile_slots)
    _validate_bundle_ledger(bundle, schedule, expected_events)
    workspace = _derive_workspace_contract(circuit, admitted_layout, schedule, policy, c2_budget)
    resource_metadata = bundle.get("resources")
    if type(resource_metadata) is not dict:
        raise ValueError("C3 bundle workspace resource metadata is missing")
    metadata_fields = {
        "allocated_workspace_qubits": workspace["allocated_qubits"],
        "peak_live_workspace_upper_bound_qubits": workspace["peak_live_upper_bound_qubits"],
        "peak_live_cache_capacity_bits": workspace["peak_cache_capacity_bits"],
        "peak_live_partial_capacity_qubits": workspace["peak_partial_capacity_qubits"],
        "shared_scratch_reserved_qubits": workspace["reserved_shared_scratch_qubits"],
        "reflection_workspace_reserved_qubits": workspace["reflection_workspace_reserved_qubits"],
        "validity_workspace_reserved_qubits": workspace["validity_workspace_reserved_qubits"],
        "classical_table_storage_bits": workspace["classical_table_storage_bits"],
        "workspace_live_range_measured": False,
        "workspace_peak_is_upper_bound": True,
        "workspace_peak_bound_method": workspace["bound_method"],
        "num_qubits": circuit.num_qubits,
    }
    for field, expected_value in metadata_fields.items():
        if resource_metadata.get(field) != expected_value:
            raise ValueError(f"C3 cached workspace/resource metadata field {field} differs from the executable layout")
    inverse = circuit.inverse()
    _validate_bundle_c1_queries(bundle, height, width, limits, c2_budget, inverse)
    occurrences = schedule["counts"]["raw_sample_occurrences"]
    offsets = schedule["counts"]["unique_raw_offsets"]
    expected_queries = {
        "RECOMPUTE": 2 * occurrences,
        "CACHE_INTENSITIES": 2 * offsets,
        "REUSE_PARTIAL_SUMS": 4 * offsets,
    }[bundle["policy"]]
    if resource_metadata.get("query_count_forward") != expected_queries:
        raise ValueError("C3 cached forward query count differs from the exact policy schedule")
    if admitted_layout["admission_upper_bounds"]["labelled_query_calls_forward"] != expected_queries:
        raise ValueError("C3 preflight query count differs from the exact policy schedule")
    forward_program, forward_spans = c2.compile_permutation_program_with_spans(circuit, c2_budget)
    events = bundle["query_events"]
    if len(forward_spans) != expected_queries or len(events) != expected_queries:
        raise ValueError("actual forward query spans do not match the event ledger")
    if len({event.get("event_id") for event in events}) != len(events):
        raise ValueError("forward query event identifiers are not unique")
    pairs: dict[str, list[str]] = {}
    for event in events:
        if event.get("kind") not in ("load", "unload") or type(event.get("pair_id")) is not str:
            raise ValueError("forward query event is malformed")
        pairs.setdefault(event["pair_id"], []).append(event["kind"])
    if not pairs or any(sorted(kinds) != ["load", "unload"] for kinds in pairs.values()):
        raise ValueError("each forward query pair must have one load and one unload")
    forward_loads = forward_unloads = 0
    for event, span in zip(events, forward_spans):
        start, end, identity, role = span
        expected = "loads" if event["kind"] == "load" else "unloads"
        if role != expected or not 0 <= start <= end <= len(forward_program):
            raise ValueError("forward query span failed strict event/role validation")
        event["compiled_span"] = [start, end]
        event["compiled_identity"] = identity
        forward_loads += role == "loads"
        forward_unloads += role == "unloads"
    if forward_loads != forward_unloads:
        raise ValueError("forward C3 query loads and unloads are not balanced")
    gate_bound = admitted_layout["admission_upper_bounds"]["conservative_forward_gate_bound"]
    if len(forward_program) > gate_bound:
        raise ValueError("fresh forward compilation exceeds the C3 preflight gate bound")

    inverse_program, inverse_spans = c2.compile_permutation_program_with_spans(inverse, c2_budget)
    if len(inverse_spans) != expected_queries:
        raise ValueError("actual inverse query spans do not match the forward event ledger")
    inverse_events: list[dict[str, Any]] = []
    inverse_loads = inverse_unloads = 0
    for original, span in zip(reversed(events), inverse_spans):
        start, end, identity, role = span
        # Qiskit inverse reverses instructions and inverts each gate. Its
        # inherited name still identifies the forward-definition role, while
        # physical load/unload meaning reverses in the inverse execution.
        if role != ("loads" if original["kind"] == "load" else "unloads"):
            raise ValueError("inverse query span lost its strict C1 event label")
        physical_kind = "load" if original["kind"] == "unload" else "unload"
        inverse_event = {
            "event_id": f"INV-{original['event_id']}",
            "inverse_of": original["event_id"],
            "pair_id": f"INV-{original['pair_id']}",
            "kind": physical_kind,
            "definition_role": original["kind"],
            "instruction_index": len(inverse.data) - 1 - original["instruction_index"],
            "compiled_span": [start, end],
            "compiled_identity": identity,
            "raw_offset_index": original["raw_offset_index"],
            "raw_displacement": list(original["raw_displacement"]),
            "endpoint_consumers": [dict(item) for item in original["endpoint_consumers"]],
            "consumer_class": original["consumer_class"],
        }
        inverse_events.append(inverse_event)
        inverse_loads += physical_kind == "load"
        inverse_unloads += physical_kind == "unload"
    if inverse_loads != inverse_unloads:
        raise ValueError("inverse C3 query loads and unloads are not balanced")
    inverse_bound = gate_bound
    if len(inverse_program) > inverse_bound:
        raise ValueError("fresh inverse compilation exceeds the C3 preflight gate bound")

    forward_program_resources = _primitive_program_resources(forward_program, circuit.num_qubits)
    inverse_program_resources = _primitive_program_resources(inverse_program, inverse.num_qubits)
    forward_transpiled = inverse_transpiled = None
    if transpile:
        if max(len(forward_program), len(inverse_program)) > MAX_C3_TRANSPILATION_PRIMITIVES:
            raise ValueError(
                "u/cx transpilation exceeds the fixed C3 primitive-work cap; "
                f"limit={MAX_C3_TRANSPILATION_PRIMITIVES}"
            )
        forward_transpiled = c2.structured_transpiled_resources(
            circuit, basis_gates=("u", "cx"), optimization_level=1, seed_transpiler=0
        )
        inverse_transpiled = c2.structured_transpiled_resources(
            inverse, basis_gates=("u", "cx"), optimization_level=1, seed_transpiler=0
        )
    result = {
        "policy": bundle["policy"],
        "forward": {
            **forward_program_resources,
            "num_qubits": circuit.num_qubits,
            "query_count": len(forward_spans),
            "query_loads": forward_loads,
            "query_unloads": forward_unloads,
            "query_spans": [list(span) for span in forward_spans],
            "u_cx_transpiled_resources": forward_transpiled,
        },
        "inverse": {
            **inverse_program_resources,
            "num_qubits": inverse.num_qubits,
            "query_count": len(inverse_spans),
            "query_loads": inverse_loads,
            "query_unloads": inverse_unloads,
            "query_spans": [list(span) for span in inverse_spans],
            "query_events": inverse_events,
            "u_cx_transpiled_resources": inverse_transpiled,
        },
        "workspace": {
            "allocated_qubits": workspace["allocated_qubits"],
            "peak_live_upper_bound_qubits": workspace["peak_live_upper_bound_qubits"],
            "live_range_measured": workspace["live_range_measured"],
            "bound_method": workspace["bound_method"],
            "peak_cache_capacity_bits": workspace["peak_cache_capacity_bits"],
            "peak_partial_capacity_qubits": workspace["peak_partial_capacity_qubits"],
            "reserved_shared_scratch_qubits": workspace["reserved_shared_scratch_qubits"],
            "reflection_workspace_reserved_qubits": workspace["reflection_workspace_reserved_qubits"],
            "validity_workspace_reserved_qubits": workspace["validity_workspace_reserved_qubits"],
            "classical_table_storage_bits": workspace["classical_table_storage_bits"],
        },
    }
    bundle["resources"]["transpiled"] = {
        "forward": forward_transpiled,
        "inverse": inverse_transpiled,
    }
    bundle["inverse_circuit"] = inverse
    bundle["primitive_program"] = forward_program
    bundle["query_spans"] = forward_spans
    bundle["inverse_program"] = inverse_program
    bundle["inverse_query_spans"] = inverse_spans
    return result


def _bits_value(basis: int, positions: list[int]) -> int:
    return sum(((basis >> position) & 1) << index for index, position in enumerate(positions))


def _basis_with_registers(register_indices: dict[str, Any], values: dict[str, int]) -> int:
    basis = 0
    for name in ("base_row", "base_column"):
        positions = register_indices[name]
        value = values[name]
        if type(value) is not int or value < 0 or value >= (1 << len(positions)):
            raise ValueError(f"initial {name} is outside its admitted register")
        for bit, position in enumerate(positions):
            basis |= ((value >> bit) & 1) << position
    return basis


def _direct_c3_samples(
    image: list[list[int]], bit_depth: int, j_max: int, row: int, column: int,
) -> tuple[dict[tuple[str, int], dict[str, Any]], dict[str, int], dict[str, Any]]:
    """Independent nested support enumeration for a single encoded centre."""
    height, width = len(image), len(image[0])
    valid = 0 <= row < height and 0 <= column < width
    direct: dict[tuple[str, int], dict[str, Any]] = {}
    endpoint_sums: dict[str, int] = {}
    endpoint_identity: dict[tuple[str, str, int, str], str] = {}
    for orientation, probe, (probe_row, probe_column) in _PROBES:
        for scale in range(1, j_max + 1):
            half = 1 << (scale - 1)
            for half_name in ("NEGATIVE", "POSITIVE"):
                if orientation == "H":
                    row_offsets = range(-half, half)
                    column_offsets = range(-half, 0) if half_name == "NEGATIVE" else range(0, half)
                else:
                    row_offsets = range(-half, 0) if half_name == "NEGATIVE" else range(0, half)
                    column_offsets = range(-half, half)
                endpoint_id = f"{orientation}_{probe}_J{scale}_{half_name}"
                endpoint_identity[(orientation, probe, scale, half_name)] = endpoint_id
                endpoint_total = 0
                sample_index = 0
                for support_row in row_offsets:
                    for support_column in column_offsets:
                        raw_row = row + probe_row + support_row
                        raw_column = column + probe_column + support_column
                        if valid:
                            reflected = [
                                b1.reflect_index(raw_row, height),
                                b1.reflect_index(raw_column, width),
                            ]
                            value = image[reflected[0]][reflected[1]]
                        else:
                            # An invalid base is not reflected into the image.
                            reflected = None
                            value = 0
                        direct[(endpoint_id, sample_index)] = {
                            "endpoint_id": endpoint_id,
                            "orientation": orientation,
                            "probe": probe,
                            "scale": scale,
                            "half": half_name,
                            "sample_index": sample_index,
                            "support_offset": [support_row, support_column],
                            "raw_displacement": [probe_row + support_row, probe_column + support_column],
                            "raw_coordinate": [raw_row, raw_column],
                            "reflected_coordinate": reflected,
                            "value": value,
                            "valid_base": valid,
                        }
                        endpoint_total += value
                        sample_index += 1
                endpoint_sums[endpoint_id] = endpoint_total
    response_values: dict[str, Any] = {}
    for orientation, probe, _delta in _PROBES:
        for scale in range(1, j_max + 1):
            negative_id = endpoint_identity[(orientation, probe, scale, "NEGATIVE")]
            positive_id = endpoint_identity[(orientation, probe, scale, "POSITIVE")]
            signed = endpoint_sums[negative_id] - endpoint_sums[positive_id]
            signed_width = b1.signed_response_width(scale, bit_depth)
            response_values[f"{orientation}_{probe}_J{scale}"] = {
                "negative_sum": endpoint_sums[negative_id],
                "positive_sum": endpoint_sums[positive_id],
                "signed_mathematical": signed,
                "signed_encoded": signed % (1 << signed_width),
                "signed_width": signed_width,
            }
    return direct, endpoint_sums, response_values


def _query_trace_for_basis(
    bundle: dict[str, Any], resources: dict[str, Any], direction: str, initial_basis: int,
) -> tuple[int, list[dict[str, Any]]]:
    """Trace actual flattened C1 query spans and their physical address/target bits."""
    if direction not in ("forward", "inverse"):
        raise ValueError("direction must be forward or inverse")
    program = bundle["primitive_program"] if direction == "forward" else bundle["inverse_program"]
    section = resources[direction]
    spans = [tuple(span) for span in section["query_spans"]]
    events = bundle["query_events"] if direction == "forward" else section["query_events"]
    circuit = bundle["circuit"] if direction == "forward" else bundle["inverse_circuit"]
    if len(events) != len(spans):
        raise ValueError("query trace ledger and executable span count differ")
    final_basis, observed_spans = c2.traced_sparse_execution(
        program, spans, initial_basis, circuit.num_qubits,
    )
    if len(observed_spans) != len(events):
        raise ValueError("C2 traced executor omitted an admitted query span")
    register_indices = bundle["register_indices"]
    address_count = (
        len(register_indices["reflected_row"])
        + len(register_indices["reflected_column"])
        + len(register_indices["validity"])
    )
    records: list[dict[str, Any]] = []
    for event, span, observed in zip(events, spans, observed_spans):
        start, end, identity, role = span
        observed_identity, observed_role, before, after = observed
        if (observed_identity, observed_role) != (identity, role):
            raise ValueError("C2 observed query span differs from its admitted event")
        index = event["instruction_index"]
        instruction = circuit.data[index]
        qargs = [circuit.find_bit(qubit).index for qubit in instruction.qubits]
        if len(qargs) <= address_count:
            raise ValueError("actual C1 query has no target register")
        address_positions, target_positions = qargs[:address_count], qargs[address_count:]
        n_row = len(register_indices["reflected_row"])
        n_col = len(register_indices["reflected_column"])
        before_address = {
            "row": _bits_value(before, address_positions[:n_row]),
            "column": _bits_value(before, address_positions[n_row:n_row + n_col]),
            "validity": _bits_value(before, address_positions[n_row + n_col:]) if len(register_indices["validity"]) else None,
        }
        after_address = {
            "row": _bits_value(after, address_positions[:n_row]),
            "column": _bits_value(after, address_positions[n_row:n_row + n_col]),
            "validity": _bits_value(after, address_positions[n_row + n_col:]) if len(register_indices["validity"]) else None,
        }
        target_before = _bits_value(before, target_positions)
        target_after = _bits_value(after, target_positions)
        row = _bits_value(initial_basis, register_indices["base_row"])
        column = _bits_value(initial_basis, register_indices["base_column"])
        displacement = event["raw_displacement"]
        valid_base = 0 <= row < bundle["height"] and 0 <= column < bundle["width"]
        expected_address = {
            "row": b1.reflect_index(row + displacement[0], bundle["height"]),
            "column": b1.reflect_index(column + displacement[1], bundle["width"]),
            "validity": int(valid_base) if len(register_indices["validity"]) else None,
        }
        expected_intensity = (
            bundle["image"][expected_address["row"]][expected_address["column"]]
            if valid_base else 0
        )
        if before_address != expected_address or after_address != expected_address:
            raise ValueError("actual C1 query address differs from the raw-support reflection")
        if target_after != (target_before ^ expected_intensity):
            raise ValueError("actual C1 query target transition differs from the image XOR value")
        records.append({
            "event_id": event["event_id"],
            "inverse_of": event.get("inverse_of"),
            "span": [start, end],
            "kind": event["kind"],
            "raw_offset_index": event["raw_offset_index"],
            "raw_displacement": list(displacement),
            "address_before": before_address,
            "address_after": after_address,
            "target_before": target_before,
            "target_after": target_after,
            "expected_xor": expected_intensity,
        })
    return final_basis, records


def _basis_register_snapshot(bundle: dict[str, Any], basis: int) -> dict[str, Any]:
    indices = bundle["register_indices"]
    return {
        "base_row": _bits_value(basis, indices["base_row"]),
        "base_column": _bits_value(basis, indices["base_column"]),
        "endpoint_sums": {
            name: _bits_value(basis, positions)
            for name, positions in indices["endpoint_sums"].items()
        },
        "signed_responses": {
            name: _bits_value(basis, positions)
            for name, positions in indices["signed_responses"].items()
        },
        "work_registers": {
            name: _bits_value(basis, positions)
            for name, positions in indices.items()
            if name not in ("base_row", "base_column", "endpoint_sums", "signed_responses")
        },
    }


def _expected_register_basis(
    bundle: dict[str, Any], row: int, column: int,
    endpoint_sums: dict[str, int], response_values: dict[str, dict[str, int]],
) -> int:
    indices = bundle["register_indices"]
    basis = _basis_with_registers(indices, {"base_row": row, "base_column": column})
    for name, positions in indices["endpoint_sums"].items():
        value = endpoint_sums[name]
        for bit, position in enumerate(positions):
            basis |= ((value >> bit) & 1) << position
    for name, positions in indices["signed_responses"].items():
        value = response_values[name]["signed_encoded"]
        for bit, position in enumerate(positions):
            basis |= ((value >> bit) & 1) << position
    return basis


def _complex_state_rows(state: dict[int, complex]) -> list[dict[str, Any]]:
    return [
        {"basis": basis, "amplitude": [amplitude.real, amplitude.imag]}
        for basis, amplitude in sorted(state.items())
    ]


def _evaluate_study_point(
    bundle: dict[str, Any], metrics: dict[str, Any], row: int, column: int,
    *, point_id: str,
) -> dict[str, Any]:
    """Run and fully record one encoded centre, including exact query spans."""
    direct, endpoint_sums, response_values = _direct_c3_samples(
        bundle["image"], bundle["bit_depth"], bundle["j_max"], row, column,
    )
    schedule = bundle["schedule"]
    samples: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for occurrence in schedule["occurrences"]:
        key = (occurrence["endpoint_id"], occurrence["sample_index"])
        expected = direct.get(key)
        if expected is None or key in seen:
            raise ValueError("independent raw support enumeration differs from the C3 schedule")
        seen.add(key)
        for field in ("orientation", "probe", "scale", "half", "sample_index"):
            if occurrence[field] != expected[field]:
                raise ValueError(f"independent C3 sample {field} differs from schedule")
        if occurrence["support_offset"] != expected["support_offset"]:
            raise ValueError("independent support offset differs from C3 schedule")
        if occurrence["raw_displacement"] != expected["raw_displacement"]:
            raise ValueError("independent normal displacement differs from C3 schedule")
        samples.append({
            "occurrence_id": occurrence["occurrence_id"],
            "endpoint_id": occurrence["endpoint_id"],
            "orientation": occurrence["orientation"],
            "probe": occurrence["probe"],
            "scale": occurrence["scale"],
            "half": occurrence["half"],
            "sample_index": occurrence["sample_index"],
            "support_offset": list(occurrence["support_offset"]),
            "raw_displacement": list(occurrence["raw_displacement"]),
            "raw_coordinate": expected["raw_coordinate"],
            "reflected_coordinate": expected["reflected_coordinate"],
            "value": expected["value"],
            "valid_base": expected["valid_base"],
            "raw_offset_index": occurrence["raw_offset_index"],
            "atom_id": occurrence["atom_id"],
        })
    if len(seen) != len(direct):
        raise ValueError("C3 schedule omitted independent raw sample occurrences")

    initial = _basis_with_registers(
        bundle["register_indices"], {"base_row": row, "base_column": column},
    )
    forward_final, forward_query_trace = _query_trace_for_basis(
        bundle, metrics, "forward", initial,
    )
    forward_state = c2.execute_sparse_state(
        bundle["primitive_program"], {initial: 1}, bundle["circuit"].num_qubits,
    )
    if forward_state != {forward_final: 1 + 0j}:
        raise ValueError("span-traced forward basis differs from C2 sparse full execution")
    observed = _basis_register_snapshot(bundle, forward_final)
    expected_registers = {
        "base_row": row,
        "base_column": column,
        "endpoint_sums": endpoint_sums,
        "signed_responses": {
            name: value["signed_encoded"] for name, value in response_values.items()
        },
        "work_registers": {name: 0 for name in observed["work_registers"]},
    }


    if observed != expected_registers:
        raise ValueError("actual forward C3 registers differ from independent expected outputs/clean work")

    inverse_initial_final, inverse_first_query_trace = _query_trace_for_basis(
        bundle, metrics, "inverse", initial,
    )
    inverse_initial_state = c2.execute_sparse_state(
        bundle["inverse_program"], {initial: 1}, bundle["inverse_circuit"].num_qubits,
    )
    if inverse_initial_state != {inverse_initial_final: 1 + 0j}:
        raise ValueError("span-traced inverse basis differs from C2 sparse full execution")
    forward_then_inverse = c2.execute_sparse_state(
        bundle["inverse_program"], {forward_final: 1}, bundle["inverse_circuit"].num_qubits,
    )
    inverse_after_forward_final, inverse_after_forward_trace = _query_trace_for_basis(
        bundle, metrics, "inverse", forward_final,
    )
    inverse_then_forward = c2.execute_sparse_state(
        bundle["primitive_program"], {inverse_initial_final: 1}, bundle["circuit"].num_qubits,
    )
    forward_after_inverse_final, forward_after_inverse_trace = _query_trace_for_basis(
        bundle, metrics, "forward", inverse_initial_final,
    )
    if (forward_then_inverse != {initial: 1 + 0j}
            or inverse_then_forward != {initial: 1 + 0j}
            or inverse_after_forward_final != initial
            or forward_after_inverse_final != initial):
        raise ValueError("C3 actual sparse circuit failed one of its two inverse orders")

    row_width = len(bundle["register_indices"]["base_row"])
    partner_row = row ^ 1
    if partner_row >= (1 << row_width):
        raise AssertionError("coherent partner does not fit the row register")
    partner_column = column
    if partner_row == row and column + 1 < (1 << len(bundle["register_indices"]["base_column"])):
        partner_column = column ^ 1
    partner_initial = _basis_with_registers(
        bundle["register_indices"],
        {"base_row": partner_row, "base_column": partner_column},
    )
    if partner_initial == initial:
        raise AssertionError("C3 coherent control must contain two distinct addresses")
    amplitude_a, amplitude_b = 0.5 + 0.5j, -0.5 + 0.5j
    coherent_input = {initial: amplitude_a, partner_initial: amplitude_b}
    norm_squared = sum(
        amplitude.real * amplitude.real + amplitude.imag * amplitude.imag
        for amplitude in coherent_input.values()
    )
    if norm_squared != 1.0:
        raise AssertionError("C3 coherent input amplitudes must be exactly normalized")
    _partner_direct, partner_sums, partner_responses = _direct_c3_samples(
        bundle["image"], bundle["bit_depth"], bundle["j_max"], partner_row, partner_column,
    )
    coherent_expected = {
        _expected_register_basis(bundle, row, column, endpoint_sums, response_values): amplitude_a,
        _expected_register_basis(bundle, partner_row, partner_column, partner_sums, partner_responses): amplitude_b,
    }
    coherent_forward = c2.execute_sparse_state(
        bundle["primitive_program"], coherent_input, bundle["circuit"].num_qubits,
    )
    if coherent_forward != coherent_expected:
        raise ValueError("actual coherent C3 output differs from independent per-address registers")
    coherent_inverse_first = c2.execute_sparse_state(
        bundle["inverse_program"], coherent_input, bundle["inverse_circuit"].num_qubits,
    )
    coherent_inverse_then_forward = c2.execute_sparse_state(
        bundle["primitive_program"], coherent_inverse_first, bundle["circuit"].num_qubits,
    )
    coherent_forward_then_inverse = c2.execute_sparse_state(
        bundle["inverse_program"], coherent_forward, bundle["inverse_circuit"].num_qubits,
    )
    if coherent_inverse_then_forward != coherent_input or coherent_forward_then_inverse != coherent_input:
        raise ValueError("C3 coherent state failed one of its two inverse orders")
    coherent_components = []
    for base_row, base_column, basis, expected_basis, amplitude in (
        (row, column, initial,
         _expected_register_basis(bundle, row, column, endpoint_sums, response_values), amplitude_a),
        (partner_row, partner_column, partner_initial,
         _expected_register_basis(bundle, partner_row, partner_column, partner_sums, partner_responses), amplitude_b),
    ):
        if coherent_forward.get(expected_basis) != amplitude:
            raise ValueError("coherent output basis/amplitude differs from the independent expected state")
        snapshot = _basis_register_snapshot(bundle, expected_basis)
        if basis not in (initial, partner_initial):
            raise AssertionError("coherent component lost its actual input address")
        coherent_components.append({
            "base": [base_row, base_column],
            "input_basis": basis,
            "expected_output_basis": expected_basis,
            "amplitude": [amplitude.real, amplitude.imag],
            "expected_registers": _basis_register_snapshot(bundle, expected_basis),
            "observed_registers": snapshot,
        })

    return {
        "point_id": point_id,
        "base": {
            "encoded": [row, column],
            "valid": 0 <= row < bundle["height"] and 0 <= column < bundle["width"],
            "register_widths": [
                len(bundle["register_indices"]["base_row"]),
                len(bundle["register_indices"]["base_column"]),
            ],
        },
        "schedule_id": f"J{bundle['j_max']}",
        "ordered_samples": samples,
        "independent_response_arithmetic": response_values,
        "expected_registers": expected_registers,
        "observed_registers": observed,
        "clean_work": all(value == 0 for value in observed["work_registers"].values()),
        "inverse_orders": {
            "forward_then_inverse": {
                "initial_basis": initial,
                "after_forward_basis": forward_final,
                "restored_basis": next(iter(forward_then_inverse)),
            },
            "inverse_then_forward": {
                "initial_basis": initial,
                "after_inverse_basis": inverse_initial_final,
                "restored_basis": next(iter(inverse_then_forward)),
            },
        },
        "query_traces": {
            "forward_then_inverse": {
                "forward": {"input_basis": initial, "output_basis": forward_final, "events": forward_query_trace},
                "inverse": {"input_basis": forward_final, "output_basis": inverse_after_forward_final,
                            "events": inverse_after_forward_trace},
            },
            "inverse_then_forward": {
                "inverse": {"input_basis": initial, "output_basis": inverse_initial_final,
                            "events": inverse_first_query_trace},
                "forward": {"input_basis": inverse_initial_final, "output_basis": forward_after_inverse_final,
                            "events": forward_after_inverse_trace},
            },
        },
        "coherent": {
            "scope": "auxiliary_two_address_coherent_control; primary centre remains the point base above",
            "input_norm_squared": norm_squared,
            "input_state": _complex_state_rows(coherent_input),
            "expected_forward_state": _complex_state_rows(coherent_expected),
            "observed_forward_state": _complex_state_rows(coherent_forward),
            "forward_then_inverse_state": _complex_state_rows(coherent_forward_then_inverse),
            "inverse_then_forward_state": _complex_state_rows(coherent_inverse_then_forward),
            "components": coherent_components,
        },
    }

_C3_SOURCE_BINDINGS = (
    "scripts/b1_bit_exact_response.py",
    "scripts/c1_image_oracle.py",
    "scripts/c2_support_arithmetic.py",
    "scripts/c2_structured_arithmetic.py",
    "scripts/c3_reversible_reuse.py",
    "scripts/a5_statistical_analysis_plan.py",
    "scripts/a3_environment_capture.py",
    "scripts/a3_environment_spec_sync.py",
    "scripts/a3_simulator_ceiling.py",
    "scripts/a3_artifact_manifest.py",
    "scripts/a3_benchmark_source.py",
    "scripts/a3_lock_builder.py",
    "scripts/a4_provenance_schema.py",
    "scripts/a7_development_pilot.py",
    "tests/test_c3_reversible_reuse.py",
    "artifacts/a2_predicate_fixtures.json",
    "artifacts/a5_statistical_analysis_plan.json",
    "artifacts/a7_development_pilot.json",
    "artifacts/a7_artifact_manifest.json",
    "artifacts/c2_software_validation.json",
    "requirements-a3.txt",
    "algorithm_spec.md",
    "phase_c_handoff.md",
    "quantum_cross_scale_wavelet_maxima_search_research_plan.md",
)
_CANONICAL_JSON_REL = Path("artifacts/c3_reversible_reuse.json")
_CANONICAL_MARKDOWN_REL = Path("c3_reversible_reuse.md")
_SCHEMA_VERSION = "c3-reversible-reuse-v1"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def _sha256_file(root: Path, relative: str) -> str:
    return hashlib.sha256((root / relative).read_bytes()).hexdigest()


def _source_hashes(root: Path) -> dict[str, str]:
    return {name: _sha256_file(root, name) for name in _C3_SOURCE_BINDINGS}


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _require_repository_root(root: Path) -> Path:
    resolved = Path(root).resolve()
    if resolved != _repository_root():
        raise ValueError("C3 production generation/check requires the repository root of the imported implementation")
    return resolved


def _encoded_centres(layout: dict[str, Any]) -> list[list[int]]:
    row_width = layout["base_register_widths"]["row"]
    column_width = layout["base_register_widths"]["column"]
    return [
        [row, column]
        for row in range(1 << row_width)
        for column in range(1 << column_width)
    ]


def _corpus_fixtures(root: Path) -> list[dict[str, Any]]:
    """Return deterministic declared fixtures and explicit encoded centres."""
    fixtures: list[dict[str, Any]] = []
    for pattern in range(16):
        image = [[(pattern >> (r * 2 + c)) & 1 for c in range(2)] for r in range(2)]
        fixtures.append({
            "fixture_id": f"BINARY_2X2_P{pattern:02d}", "image": image,
            "bit_depth": 1, "j_values": [1, 2], "centre_mode": "all_encoded",
            "scope": "all 2x2 binary patterns, all encoded centres",
        })

    fixtures.append({
        "fixture_id": "SINGLETON_1X1_MAX", "image": [[255]], "bit_depth": 8,
        "j_values": [1], "centre_mode": "all_encoded",
        "scope": "singleton axes, all encoded bases including invalid codes",
    })
    fixtures.append({
        "fixture_id": "NONPOWER_2X3_BOUNDARY", "image": [[0, 64, 127], [128, 192, 255]],
        "bit_depth": 8, "j_values": [1, 2, 3], "centre_mode": "all_encoded",
        "scope": "non-power-of-two dimensions, all encoded bases and reflected boundaries",
    })

    height, width = 3, 5
    fixtures.extend([
        {"fixture_id": "CONTROL_ZERO_3X5", "image": [[0] * width for _ in range(height)],
         "bit_depth": 8, "j_values": [2], "centre_mode": "control_centres",
         "scope": "zero-intensity control"},
        {"fixture_id": "CONTROL_CONSTANT_3X5", "image": [[37] * width for _ in range(height)],
         "bit_depth": 8, "j_values": [2], "centre_mode": "control_centres",
         "scope": "constant nonzero control"},
        {"fixture_id": "CONTROL_STEP_3X5",
         "image": [[0 if c < 2 else 255 for c in range(width)] for _ in range(height)],
         "bit_depth": 8, "j_values": [2], "centre_mode": "control_centres",
         "scope": "vertical step control"},
        {"fixture_id": "CONTROL_DIAGONAL_3X5",
         "image": [[255 if r == c else 0 for c in range(width)] for r in range(height)],
         "bit_depth": 8, "j_values": [2], "centre_mode": "control_centres",
         "scope": "diagonal control"},
        {"fixture_id": "CONTROL_MAX_INTENSITY_3X5", "image": [[255] * width for _ in range(height)],
         "bit_depth": 8, "j_values": [2], "centre_mode": "control_centres",
         "scope": "maximum-intensity control"},
    ])

    fixture_payload = json.loads((root / "artifacts/a2_predicate_fixtures.json").read_text(encoding="utf-8"))
    registered = fixture_payload["fixtures"]
    selected_ids = {"F8_REFLECT_COORDINATE_CODED", "F16_RECTANGLE_BASE"}
    selected_registered = [
        fixture
        for group in (registered["eight_by_eight"], registered["sixteen_by_sixteen"])
        for fixture in group
        if fixture["fixture_id"] in selected_ids
    ]
    if {fixture["fixture_id"] for fixture in selected_registered} != selected_ids:
        raise ValueError("required bounded F8/F16 registered fixtures are missing from A2")
    for fixture in selected_registered:
        height, width = fixture["H"], fixture["W"]
        centres = [[0, 0], [0, width - 1], [height - 1, 0],
                   [height - 1, width - 1], [height // 2, width // 2]]
        # Preserve declared order while eliminating a duplicate for tiny inputs.
        centres = [list(point) for point in dict.fromkeys(tuple(x) for x in centres)]
        fixtures.append({
            "fixture_id": fixture["fixture_id"], "image": fixture["image"],
            "bit_depth": fixture["b"], "j_values": [2, 3],
            "centre_mode": "explicit_registered_boundary_and_interior",
            "centres": centres,
            "scope": "registered A2 fixture; five named boundary/interior centres, not exhaustive",
        })
    return fixtures


def _study_corpus(root: Path) -> list[dict[str, Any]]:
    """Expose the frozen, explicitly bounded C3 fixture/case declaration."""
    return _corpus_fixtures(Path(root).resolve())


def _case_centres(fixture: dict[str, Any], layout: dict[str, Any]) -> list[list[int]]:
    if fixture["centre_mode"] == "all_encoded":
        return _encoded_centres(layout)
    if fixture["centre_mode"] == "explicit_registered_boundary_and_interior":
        return [list(point) for point in fixture["centres"]]
    if fixture["centre_mode"] == "control_centres":
        height, width = len(fixture["image"]), len(fixture["image"][0])
        candidates = [
            [0, 0], [height - 1, width - 1], [height // 2, width // 2],
            [height, 0], [0, width],
        ]
        return [point for point in candidates if point[0] < (1 << layout["base_register_widths"]["row"])
                and point[1] < (1 << layout["base_register_widths"]["column"])]
    raise ValueError("unknown C3 corpus centre mode")


def _query_attribution(bundle: dict[str, Any], metrics: dict[str, Any]) -> dict[str, Any]:
    by_class: Counter[str] = Counter()
    by_stage: Counter[str] = Counter()
    by_scale_set: Counter[str] = Counter()
    class_scale: Counter[tuple[str, str]] = Counter()
    for event in bundle["query_events"]:
        by_class[event["consumer_class"]] += 1
        by_stage[event["stage"]] += 1
        scales = sorted({consumer["scale"] for consumer in event["endpoint_consumers"]})
        scale_key = "+".join(str(scale) for scale in scales) if scales else "none"
        by_scale_set[scale_key] += 1
        class_scale[(event["consumer_class"], scale_key)] += 1
    inverse_by_class: Counter[str] = Counter()
    inverse_by_stage: Counter[str] = Counter()
    inverse_by_scale_set: Counter[str] = Counter()
    inverse_class_scale: Counter[tuple[str, str]] = Counter()
    for event in metrics["inverse"]["query_events"]:
        inverse_by_class[event["consumer_class"]] += 1
        inverse_by_stage[event.get("stage", "inverse_query")] += 1
        scales = sorted({consumer["scale"] for consumer in event["endpoint_consumers"]})
        scale_key = "+".join(str(scale) for scale in scales) if scales else "none"
        inverse_by_scale_set[scale_key] += 1
        inverse_class_scale[(event["consumer_class"], scale_key)] += 1
    return {
        "forward_event_count": len(bundle["query_events"]),
        "forward_events_by_consumer_class": dict(sorted(by_class.items())),
        "forward_events_by_stage": dict(sorted(by_stage.items())),
        "forward_events_by_consumer_scale_set": dict(sorted(by_scale_set.items())),
        "forward_events_by_consumer_class_and_scale_set": [
            {"consumer_class": key[0], "scales": key[1], "count": count}
            for key, count in sorted(class_scale.items())
        ],
        "inverse_event_count": len(metrics["inverse"]["query_events"]),
        "inverse_events_by_consumer_class": dict(sorted(inverse_by_class.items())),
        "inverse_events_by_stage": dict(sorted(inverse_by_stage.items())),
        "inverse_events_by_consumer_scale_set": dict(sorted(inverse_by_scale_set.items())),
        "inverse_events_by_consumer_class_and_scale_set": [
            {"consumer_class": key[0], "scales": key[1], "count": count}
            for key, count in sorted(inverse_class_scale.items())
        ],
        "multiscale_partition_note": "each physical query occurrence is counted once by its complete distinct consumer scale set; H/V attribution is orthogonal",
        "classification_note": "each physical query occurrence counted once; consumer multiplicity is separately in the exact incidence schedule",
    }


def _resource_pareto(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    metrics_by_policy: dict[str, dict[str, int]] = {}
    for case in cases:
        forward, inverse = case["resources"]["forward"], case["resources"]["inverse"]
        metrics_by_policy[case["policy"]] = {
            "primitive_gates_total": forward["primitive_gate_count"] + inverse["primitive_gate_count"],
            "primitive_depth_total": forward["primitive_depth"] + inverse["primitive_depth"],
            "allocated_qubits": max(forward["num_qubits"], inverse["num_qubits"]),
            "query_calls_total": forward["query_count"] + inverse["query_count"],
        }
    result = []
    for policy in POLICIES:
        own = metrics_by_policy[policy]
        equals = [other for other, candidate in metrics_by_policy.items() if other != policy and candidate == own]
        dominators = [
            other for other, candidate in metrics_by_policy.items()
            if other != policy and all(candidate[key] <= own[key] for key in own)
            and any(candidate[key] < own[key] for key in own)
        ]
        status = "DOMINATED" if dominators else "EQUAL_METRICS" if equals else "PARETO_FRONTIER"
        result.append({
            "policy": policy, "actual_compiled_metrics": own, "status": status,
            "equal_to": equals, "dominated_by": dominators,
            "basis": "measured forward+inverse primitive gates/depth, allocated qubits, and actual query calls",
        })
    return result


def _tiny_executable_proof() -> dict[str, Any]:
    """Dense proof on the actual bounded load/add/unload subdesign only."""
    import numpy as np
    from qiskit import QuantumCircuit, QuantumRegister
    from qiskit.quantum_info import Operator, Statevector

    budget = _c2_budget_for(DEFAULT_C3_BUDGET)
    oracle = c1.build_budgeted_image_oracle([[1]], 1)
    load, unload = oracle.to_gate(label="O_I_C3_load"), oracle.to_gate(label="O_I_C3_unload")
    load.name, unload.name = "O_I_C3_load", "O_I_C3_unload"
    row, column, cache = (QuantumRegister(1, name) for name in ("row", "column", "cache"))
    negative, positive = QuantumRegister(2, "negative"), QuantumRegister(2, "positive")
    temporary, carry = QuantumRegister(2, "temporary"), QuantumRegister(1, "carry")
    fragment = QuantumCircuit(row, column, cache, negative, positive, temporary, carry)
    accumulator = c2.build_structured_accumulator_circuit(2, 1, budget).to_gate()
    fragment.append(load, list(row) + list(column) + list(cache))
    fragment.append(accumulator, list(negative) + list(cache) + list(temporary) + list(carry))
    fragment.append(accumulator, list(positive) + list(cache) + list(temporary) + list(carry))
    fragment.append(unload, list(row) + list(column) + list(cache))
    if fragment.num_qubits != 10:
        raise AssertionError("bounded dense proof fragment exceeded its declared ten-qubit scope")
    program, spans = c2.compile_permutation_program_with_spans(fragment, budget)
    forward = Operator(fragment).data
    inverse = fragment.inverse()
    identity = np.eye(1 << fragment.num_qubits, dtype=complex)
    first_composition = Operator(fragment.compose(inverse)).data
    reverse_composition = Operator(inverse.compose(fragment)).data
    state = Statevector.from_instruction(fragment).data
    expected_output_basis = (1 << fragment.find_bit(negative[0]).index) | (1 << fragment.find_bit(positive[0]).index)
    if not (np.allclose(first_composition, identity, rtol=0, atol=1e-12)
            and np.allclose(reverse_composition, identity, rtol=0, atol=1e-12)
            and np.allclose(state, forward[:, 0], rtol=0, atol=1e-12)
            and abs(state[expected_output_basis] - 1) <= 1e-12):
        raise ValueError("bounded actual Operator/Statevector proof failed")
    coherent = np.zeros(1 << fragment.num_qubits, dtype=complex)
    coherent[0], coherent[expected_output_basis] = 1 / math.sqrt(2), 1j / math.sqrt(2)
    initial = Statevector(coherent)
    if not (np.allclose(initial.evolve(inverse).evolve(fragment).data, coherent, rtol=0, atol=1e-12)
            and np.allclose(initial.evolve(fragment).evolve(inverse).data, coherent, rtol=0, atol=1e-12)):
        raise ValueError("bounded coherent Operator proof failed one inverse order")
    transpiled = c2.structured_transpiled_resources(
        fragment, basis_gates=("u", "cx"), optimization_level=1, seed_transpiler=0,
    )
    return {
        "scope": "ten-qubit actual C1 load/unload plus C2 accumulation fragment; not a dense full C3 bundle",
        "num_qubits": fragment.num_qubits,
        "primitive_program_count": len(program),
        "query_roles": [span[3] for span in spans],
        "operator_dimension": int(forward.shape[0]),
        "operator_forward_then_inverse_max_abs_error": float(np.max(np.abs(first_composition - identity))),
        "operator_inverse_then_forward_max_abs_error": float(np.max(np.abs(reverse_composition - identity))),
        "statevector_matches_operator_zero_column": True,
        "expected_output_basis": expected_output_basis,
        "normalized_complex_coherent_both_inverse_orders": True,
        "u_cx_transpilation": transpiled,
        "hardware_cost": "UNKNOWN",
    }


def _frozen_context(root: Path) -> dict[str, Any]:
    from scripts.a5_statistical_analysis_plan import require_frozen_check

    blockers = require_frozen_check(root)
    if blockers:
        raise ValueError("accepted frozen authority returned blockers: " + json.dumps(blockers, sort_keys=True))
    a7 = json.loads((root / "artifacts/a7_development_pilot.json").read_text(encoding="utf-8"))
    selected = a7["selection"]["selected_config"]
    expected = {
        "J": 3, "lambda": "1/4", "weight_family": "COARSE_LINEAR",
        "coverage": "1/2", "sign_policy": "OFF", "fine_floor": "OFF",
    }
    observed = {key: selected.get(key) for key in expected}
    if observed != expected:
        raise ValueError("A7 accepted selected configuration differs from the frozen C3 context")
    return {
        "authority": "scripts.a5_statistical_analysis_plan.require_frozen_check(root)",
        "semantic_blockers": blockers,
        "selection_id": a7["selection"]["selected_candidate_id"],
        "selected_config": selected,
        "kappa_interpretation": "A7 coverage field is the accepted kappa=1/2 selection",
        "C3_use": "response-only reusable-predicate study; no threshold or new A7 selection is computed",
        "a7_json_sha256": _sha256_file(root, "artifacts/a7_development_pilot.json"),
    }


def _execution_environment(root: Path) -> dict[str, Any]:
    import importlib.metadata
    import os
    import numpy
    import qiskit

    expected_prefix = (root / ".venv-a3").resolve()
    if Path(sys.prefix).resolve() != expected_prefix:
        raise RuntimeError("C3 production generation requires the repository-pinned .venv-a3 interpreter")
    if os.environ.get("PYTHONNOUSERSITE") != "1" or sys.flags.no_user_site != 1:
        raise RuntimeError("C3 production generation requires PYTHONNOUSERSITE=1")
    if "PYTHONPATH" in os.environ or "PYTHONHOME" in os.environ:
        raise RuntimeError("C3 production generation requires PYTHONPATH and PYTHONHOME to be absent")
    thread_names = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
    thread_values = {name: os.environ.get(name) for name in thread_names}
    if any(value != "1" for value in thread_values.values()):
        raise RuntimeError("C3 production generation requires all numerical thread variables to equal 1")
    return {
        "runtime": "repository-local .venv-a3",
        "python_version": sys.version.split()[0],
        "qiskit_version": qiskit.__version__,
        "numpy_version": numpy.__version__,
        "relevant_installed_packages": {
            name: importlib.metadata.version(name)
            for name in ("qiskit", "numpy", "rustworkx", "scipy")
        },
        "requirements_a3_sha256": _sha256_file(root, "requirements-a3.txt"),
        "accepted_c2_evidence_sha256": _sha256_file(root, "artifacts/c2_software_validation.json"),
        "isolation_contract": {
            "PYTHONNOUSERSITE": os.environ["PYTHONNOUSERSITE"],
            "PYTHONPATH_absent": "PYTHONPATH" not in os.environ,
            "PYTHONHOME_absent": "PYTHONHOME" not in os.environ,
            "numerical_thread_variables": thread_values,
        },
        "hardware_cost": "UNKNOWN",
    }


def _register_index_map(value: Any) -> Any:
    if type(value) is dict:
        return {key: _register_index_map(item) for key, item in sorted(value.items())}
    if type(value) is list:
        return list(value)
    raise TypeError("C3 register index mapping contains an unsupported value")


def _build_study_record(root: Path) -> dict[str, Any]:
    root = _require_repository_root(root)
    source_hashes = _source_hashes(root)
    environment = _execution_environment(root)
    frozen = _frozen_context(root)
    fixtures = _corpus_fixtures(root)
    cases: list[dict[str, Any]] = []
    for fixture in fixtures:
        height, width = len(fixture["image"]), len(fixture["image"][0])
        for j_max in fixture["j_values"]:
            same_group: list[dict[str, Any]] = []
            for policy in POLICIES:
                bundle = build_reversible_circuit(
                    fixture["image"], fixture["bit_depth"], j_max, policy,
                )
                metrics = compile_executable_resources(bundle)
                layout = bundle["layout"]
                centres = _case_centres(fixture, layout)
                points = [
                    _evaluate_study_point(
                        bundle, metrics, row, column,
                        point_id=f"{fixture['fixture_id']}_J{j_max}_{policy}_r{row}_c{column}",
                    )
                    for row, column in centres
                ]
                schedule = bundle["schedule"]
                schedule_bytes = _canonical_json(schedule).encode("utf-8")
                case = {
                    "case_id": f"{fixture['fixture_id']}_J{j_max}_{policy}",
                    "fixture_id": fixture["fixture_id"],
                    "fixture_scope": fixture["scope"],
                    "dimensions": [height, width],
                    "bit_depth": fixture["bit_depth"],
                    "j_max": j_max,
                    "policy": policy,
                    "image": fixture["image"],
                    "declared_encoded_centres": centres,
                    "quantum_register_layout": {
                        "register_indices": _register_index_map(bundle["register_indices"]),
                        "actual_circuit_registers_in_order": [
                            {
                                "name": register.name,
                                "size": register.size,
                                "circuit_qubit_indices": [
                                    bundle["circuit"].find_bit(qubit).index for qubit in register
                                ],
                            }
                            for register in bundle["circuit"].qregs
                        ],
                        "interpretation": "base registers encode the address; endpoint_sums and signed_responses are outputs; other named registers are clean work/scratch",
                    },
                    "admission": layout,
                    "incidence_schedule": schedule,
                    "classical_schedule_table": {
                        "semantic_source": "bounded exact C3 workload schedule; not a quantum query or measured wall-clock cost",
                        "raw_sample_occurrences": schedule["counts"]["raw_sample_occurrences"],
                        "unique_raw_offsets": schedule["counts"]["unique_raw_offsets"],
                        "membership_atoms": schedule["counts"]["membership_atoms"],
                        "canonical_schedule_json_bytes": len(schedule_bytes),
                    },
                    "actual_query_event_ledger": [
                        {key: event.get(key) for key in (
                            "event_id", "inverse_of", "pair_id", "kind", "instruction_index",
                            "raw_offset_index", "raw_displacement", "stage", "endpoint_consumers",
                            "consumer_class", "compiled_span", "compiled_identity",
                        )}
                        for event in bundle["query_events"]
                    ],
                    "actual_query_attribution": _query_attribution(bundle, metrics),
                    "resources": metrics,
                    "points": points,
                }
                cases.append(case)
                same_group.append(case)
            pareto = _resource_pareto(same_group)
            for case, row in zip(same_group, pareto):
                case["pareto"] = row

    proof = _tiny_executable_proof()
    if _source_hashes(root) != source_hashes:
        raise ValueError("C3 source/test/frozen/dependency bytes changed during study generation")
    return {
        "schema_version": _SCHEMA_VERSION,
        "study_id": "C3_REVERSIBLE_INTRA_PREDICATE_REUSE_V1",
        "status": "EXECUTED_BOUNDED_CIRCUIT_STUDY_FOR_SOL_REVIEW",
        "scientific_scope": {
            "operation": "all six H/V center and normal-neighbour probes at scales 1..J; complete reflected half sums and signed responses",
            "base_rule": "preserve the encoded centre; valid bases use raw normal displacement before support reflection; invalid bases output zero and clean work",
            "thresholds": "not computed; C3 response outputs only",
            "hardware": "UNKNOWN",
            "claims": ["finite compiled QROM scope only", "no universal QRAM or speedup claim", "no C4-C7 result"],
        },
        "frozen_A7_context": frozen,
        "execution_environment": environment,
        "source_hashes": source_hashes,
        "corpus": {
            "fixture_count": len(fixtures), "case_count": len(cases),
            "point_count": sum(len(case["points"]) for case in cases),
            "fixtures": [
                {key: value for key, value in fixture.items() if key != "image"}
                | {"dimensions": [len(fixture["image"]), len(fixture["image"][0])],
                   "bit_depth": fixture["bit_depth"], "j_values": fixture["j_values"]}
                for fixture in fixtures
            ],
        },
        "executable_semantic_proof": proof,
        "pareto_method": "within each fixture/J, compare actual forward+inverse gates, depth, allocated qubits, and query calls; do not presume cache is optimal",
        "cases": cases,
    }


def render_study_markdown(record: dict[str, Any]) -> str:
    cases = record["cases"]
    lines = [
        "# Phase C3: reversible intra-predicate reuse study", "",
        "This report records executed bounded circuits for `RECOMPUTE`, `CACHE_INTENSITIES`, and `REUSE_PARTIAL_SUMS`. The machine-readable JSON is the complete evidence: it stores each declared centre's ordered raw/reflected/value samples, independent arithmetic, actual output/work registers, both inverse orders, coherent states, and forward/inverse address-target query traces.", "",
        "## Scope and frozen context", "",
        "The study computes all six horizontal/vertical centre and normal-neighbour probes over scales 1 through J, returning complete half sums and signed responses. It does not compute new thresholds. The accepted A7 selection is bound through the actual `require_frozen_check(root)` semantic validator; its selected context is J=3, lambda=1/4, coarse-linear weights, kappa=1/2, sign OFF, fine floor OFF.", "",
        "`phase_c_handoff.md` remains byte-identical because accepted C2 evidence binds its SHA-256. C3 usage and the active `sol-luna` settings source of truth are documented here. The workflow settings remain `.agent/settings.json`.", "",
        "## Corpus", "",
        f"Executed {record['corpus']['fixture_count']} fixture definitions in {record['corpus']['case_count']} image/J/policy circuits and {record['corpus']['point_count']} declared centre points.", "",
        "The corpus includes every binary 2×2 pattern at J1/J2 and all encoded centres; singleton and non-power-of-two boundary cases; zero, constant, step, diagonal, and maximum-intensity controls; and the registered A2 F8/F16 images at J2/J3 on five explicit boundary/interior centres. The large registered cases are representative, not exhaustive.", "",
        "## Actual compiled policy comparisons", "",
        "Gate and depth values below are measured from the accepted C2 primitive compiler on actual forward and Qiskit-inverse circuits. Query totals include the actual load/unload calls; workspace peak is an unmeasured conservative stage bound. The full per-case metrics, incidence schedules, event ledger, and traces are in JSON.", "",
        "| Fixture | J | Policy | Fwd/Inv gates | Fwd/Inv depth | Allocated qubits | Workspace allocated | Peak-live upper bound | Cache capacity bits | Partial capacity qubits | Fwd/Inv queries | Fwd/Inv load/unload | Pareto |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for case in cases:
        fw, inv = case["resources"]["forward"], case["resources"]["inverse"]
        lines.append(
            f"| {case['fixture_id']} | {case['j_max']} | {case['policy']} | "
            f"{fw['primitive_gate_count']} / {inv['primitive_gate_count']} | "
            f"{fw['primitive_depth']} / {inv['primitive_depth']} | {fw['num_qubits']} | "
            f"{case['resources']['workspace']['allocated_qubits']} | "
            f"{case['resources']['workspace']['peak_live_upper_bound_qubits']} | "
            f"{case['resources']['workspace']['peak_cache_capacity_bits']} | "
            f"{case['resources']['workspace']['peak_partial_capacity_qubits']} | "
            f"{fw['query_count']} / {inv['query_count']} | "
            f"{fw['query_loads']}/{fw['query_unloads']} / {inv['query_loads']}/{inv['query_unloads']} | "
            f"{case['pareto']['status']} |"
        )
    lines += [
        "", "## Executable proof and limits", "",
        f"A {record['executable_semantic_proof']['num_qubits']}-qubit actual C1-load/C2-add fragment passed dense Operator and Statevector checks in both inverse orders. Its fixed u/cx level-1, seed-0 transpilation is recorded in JSON. Dense matrices were confined to this fragment; larger C3 bundles used sparse permutation execution. The execution environment records Python {record['execution_environment']['python_version']}, Qiskit {record['execution_environment']['qiskit_version']}, NumPy {record['execution_environment']['numpy_version']}, and the exact `requirements-a3.txt` digest.", "",
        "Hardware costs remain UNKNOWN. These finite compiled QROM counts are not a universal QRAM or speedup claim and do not establish C4-C7 results. The conservative live-workspace bound is explicitly not presented as a measured live range.", "",
        "## Reproduce and check", "",
        "From a PowerShell prompt at the repository root, establish the pinned isolated runtime before generation or checking:", "",
        "```powershell",
        "$env:PYTHONNOUSERSITE = '1'",
        "Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue",
        "Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue",
        "$env:OMP_NUM_THREADS = '1'",
        "$env:OPENBLAS_NUM_THREADS = '1'",
        "$env:MKL_NUM_THREADS = '1'",
        "$env:NUMEXPR_NUM_THREADS = '1'",
        "$tempPath = Join-Path (Get-Location) 'tmp/c3_worker_temp'",
        "New-Item -ItemType Directory -Force $tempPath | Out-Null",
        "$env:TEMP = $tempPath; $env:TMP = $tempPath; $env:TMPDIR = $tempPath",
        ".\\.venv-a3\\Scripts\\python.exe -B -m scripts.c3_reversible_reuse",
        "```", "",
        "Use the same environment with `--check` for read-only semantic regeneration and exact-byte comparison. Temporary independent generations can use `--json-output tmp/c3_runN.json --markdown-output tmp/c3_runN.md`.", "",
        "Generated evidence binds the exact source, test, A2 fixture, A7/frozen authority, plan, algorithm, and preserved handoff bytes. JSON/Markdown are UTF-8 without BOM, LF-only, and have exactly one final newline.", "",
        "<!-- c3-json-sha256:" + hashlib.sha256(_canonical_json(record).encode("utf-8")).hexdigest() + " -->", "",
    ]
    return "\n".join(lines)


def _artifact_bytes(record: dict[str, Any]) -> tuple[bytes, bytes]:
    json_bytes = _canonical_json(record).encode("utf-8")
    markdown = render_study_markdown(record)
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") + "\n"
    return json_bytes, markdown.encode("utf-8")


def _validate_stored_pair(stored_json: bytes, stored_markdown: bytes, root: Path) -> dict[str, Any]:
    try:
        record = json.loads(stored_json.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("stored C3 JSON is not valid UTF-8 JSON") from exc
    if type(record) is not dict or record.get("schema_version") != _SCHEMA_VERSION:
        raise ValueError("stored C3 schema version differs")
    if stored_json != _canonical_json(record).encode("utf-8"):
        raise ValueError("stored C3 JSON is not canonical UTF-8/LF JSON")
    if record.get("source_hashes") != _source_hashes(root):
        raise ValueError("stored C3 source/test/dependency hash bindings differ")
    marker = "<!-- c3-json-sha256:" + hashlib.sha256(stored_json).hexdigest() + " -->"
    if marker.encode("utf-8") not in stored_markdown:
        raise ValueError("stored C3 Markdown is not bound to the exact stored JSON bytes")
    return record


def _safe_output(root: Path, path: str | Path, canonical: Path) -> Path:
    requested = Path(path)
    resolved = (root / requested).resolve() if not requested.is_absolute() else requested.resolve()
    try:
        relative = resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError("C3 output must remain inside the repository") from exc
    if relative != canonical and not (relative.parts[:1] == ("tmp",) and relative.name.startswith("c3_")):
        raise ValueError("C3 output must be canonical or under tmp/c3_*")
    return resolved


def write_study(
    root: Path = Path(__file__).resolve().parents[1],
    json_path: str | Path = _CANONICAL_JSON_REL,
    markdown_path: str | Path = _CANONICAL_MARKDOWN_REL,
) -> dict[str, Any]:
    root = _require_repository_root(root)
    json_target = _safe_output(root, json_path, _CANONICAL_JSON_REL)
    markdown_target = _safe_output(root, markdown_path, _CANONICAL_MARKDOWN_REL)
    if json_target == markdown_target:
        raise ValueError("C3 JSON and Markdown outputs must resolve to distinct paths")
    record = _build_study_record(root)
    if record["source_hashes"] != _source_hashes(root):
        raise ValueError("C3 source/test/dependency bytes changed before artifacts could be written")
    json_bytes, markdown_bytes = _artifact_bytes(record)
    for target, data in ((json_target, json_bytes), (markdown_target, markdown_bytes)):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {
        "record": record,
        "json_path": json_target,
        "markdown_path": markdown_target,
        "json_sha256": hashlib.sha256(json_bytes).hexdigest(),
        "markdown_sha256": hashlib.sha256(markdown_bytes).hexdigest(),
    }


def semantic_check(
    root: Path = Path(__file__).resolve().parents[1],
    json_path: str | Path = _CANONICAL_JSON_REL,
    markdown_path: str | Path = _CANONICAL_MARKDOWN_REL,
) -> dict[str, Any]:
    """Read-only check: authority, source binding, and full semantic regeneration."""
    root = _require_repository_root(root)
    json_target = _safe_output(root, json_path, _CANONICAL_JSON_REL)
    markdown_target = _safe_output(root, markdown_path, _CANONICAL_MARKDOWN_REL)
    if json_target == markdown_target:
        raise ValueError("C3 JSON and Markdown inputs must resolve to distinct paths")
    stored_json = json_target.read_bytes()
    stored_markdown = markdown_target.read_bytes()
    _validate_stored_pair(stored_json, stored_markdown, root)
    expected_record = _build_study_record(root)
    expected_json, expected_markdown = _artifact_bytes(expected_record)
    if stored_json != expected_json:
        raise ValueError("stored C3 JSON differs from freshly regenerated executed semantics")
    if stored_markdown != expected_markdown:
        raise ValueError("stored C3 Markdown differs from freshly rendered canonical semantics")
    return {
        "status": "PASS_READ_ONLY_SEMANTIC_REGENERATION",
        "json_sha256": hashlib.sha256(stored_json).hexdigest(),
        "markdown_sha256": hashlib.sha256(stored_markdown).hexdigest(),
        "point_count": expected_record["corpus"]["point_count"],
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Generate or semantically check the bounded C3 reversible reuse study.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Read-only semantic regeneration against canonical artifacts.")
    mode.add_argument("--generate", action="store_true", help="Generate canonical artifacts (default).")
    parser.add_argument("--json-output", default=str(_CANONICAL_JSON_REL), help="Canonical or tmp/c3_* JSON output path.")
    parser.add_argument("--markdown-output", default=str(_CANONICAL_MARKDOWN_REL), help="Canonical or tmp/c3_* Markdown output path.")
    args = parser.parse_args(argv)
    try:
        if args.check:
            root = _repository_root()
            json_target = _safe_output(root, args.json_output, _CANONICAL_JSON_REL)
            markdown_target = _safe_output(root, args.markdown_output, _CANONICAL_MARKDOWN_REL)
            if (json_target != (root / _CANONICAL_JSON_REL).resolve()
                    or markdown_target != (root / _CANONICAL_MARKDOWN_REL).resolve()):
                raise ValueError("--check always checks the canonical artifact pair")
            result = semantic_check(root)
            print(json.dumps(result, sort_keys=True))
        else:
            result = write_study(json_path=args.json_output, markdown_path=args.markdown_output)
            print(json.dumps({key: result[key] for key in (
                "json_path", "markdown_path", "json_sha256", "markdown_sha256",
            )}, sort_keys=True, default=str))
        return 0
    except Exception as exc:
        print(f"C3 validation failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
