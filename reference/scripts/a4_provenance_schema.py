"""Deterministic A4 QCWMS provenance schema generator, validator, and checker.

The script is the generation implementation for Phase A4. The generated
JSON Schema is the machine-readable row contract, ``provenance_spec.md``
is the synchronized human-readable projection, and the artifact manifest
binds the three projections to the frozen A2 mathematics and the accepted
A3 environment boundary. Checking is read-only and never rewrites files.

The emitted JSON Schema is binding-aware: it embeds the validated A2/A3
digests, identifiers, and toolkit statuses as ``const`` values and encodes
the discriminator-based measurement applicability rules with Draft 2020-12
``const``/``if``/``then``/``else``/``allOf``/``not``. A dependency-free
semantic validator enforces the arithmetic and calendar invariants that
JSON Schema cannot express (threshold rationals, weight families, RFC 3339
calendar validity). Upstream A3 bindings are validated through the existing
public A3 canonical validator and hash rather than duplicated or trusted.

Standard library plus project-local A3 validators only. No network,
install, auth, commit, push, delegation, or access outside the supplied
repository root. No new pip dependency.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path


SCHEMA_ID = "A4_RESULT_ROW_V1"
MANIFEST_SCHEMA_ID = "A4_ARTIFACT_MANIFEST_V1"
JSON_SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"

ALGORITHM_SPEC_REL = "algorithm_spec.md"
A3_RECORD_REL = "artifacts/a3_environment_record.json"
A3_PROFILE_REL = "artifacts/a3_transpilation_profile.json"
A3_CEILING_REL = "artifacts/a3_simulator_ceiling.json"
A3_MANIFEST_REL = "artifacts/a3_artifact_manifest.json"

SCHEMA_REL = "artifacts/a4_result_row.schema.json"
EXAMPLE_REL = "artifacts/a4_result_row_example.json"
SPEC_REL = "provenance_spec.md"
MANIFEST_REL = "artifacts/a4_artifact_manifest.json"

A3_RECORD_SCHEMA_ID = "A3_ENVIRONMENT_RECORD_V1"
A3_CANONICALIZATION_ID = "A3_CANONICAL_JSON_LF_V1"
A3_CEILING_SCHEMA_ID = "A3_SIMULATOR_CEILING_V1"
A3_CEILING_PROTOCOL_ID = "A3_CEILING_4GIB_CAP_2GIB_RESERVE_V1"

CORE_FIELDS_IN_PLAN_ORDER: tuple[str, ...] = (
    "study_version",
    "git_commit",
    "run_id",
    "timestamp_utc",
    "image_id",
    "dataset",
    "split",
    "image_sha256",
    "height",
    "width",
    "bit_depth",
    "noise_family",
    "noise_level",
    "noise_seed",
    "blur_level",
    "connectivity_class",
    "input_model",
    "asymptotic_family",
    "classical_model",
    "scale_set",
    "J",
    "threshold_policy",
    "threshold_values",
    "L_min",
    "scale_weights",
    "sign_consistency",
    "boundary_policy",
    "predicate_spec_hash",
    "method_id",
    "backend",
    "shots",
    "noise_model_id",
    "N_pixels",
    "M_marked",
    "K_requested",
    "Q_P_raw",
    "Q_P_cache",
    "image_oracle_calls",
    "predicate_oracle_calls",
    "classical_preprocess_queries",
    "classical_preprocess_ops",
    "classical_peak_memory",
    "logical_qubits",
    "clean_ancillas",
    "peak_ancillas",
    "toffoli_count",
    "cx_count",
    "t_depth",
    "logical_depth",
    "transpiled_depth",
    "precision",
    "recall",
    "f1_strict",
    "f1_tolerant",
    "auprc",
    "localisation_error",
    "orientation_error",
    "P_at_K",
    "R_at_K",
    "unique_hits",
    "duplicate_rate",
    "wall_time_s",
    "status",
    "notes",
)

DISCRIMINATOR_FIELDS_IN_ORDER: tuple[str, ...] = (
    "fine_floor",
    "retrieval_task",
    "coverage_policy",
    "accuracy_metrics",
    "predicate_scope",
    "oracle_scope",
    "classical_preprocess_scope",
    "retrieval_metrics",
)

BRIDGE_FIELDS_IN_ORDER: tuple[str, ...] = (
    "environment_hash",
    "transpilation_profile_id",
    "transpilation_profile_sha256",
    "simulator_ceiling_protocol_id",
    "simulator_ceiling_sha256",
    "benchmark_toolkit_statuses",
)

REQUIRED_ROW_FIELDS: tuple[str, ...] = (
    CORE_FIELDS_IN_PLAN_ORDER + DISCRIMINATOR_FIELDS_IN_ORDER + BRIDGE_FIELDS_IN_ORDER
)

INPUT_MODELS = ("IM-0", "IM-1", "IM-2", "IM-3")
ASYMPTOTIC_FAMILIES = ("AF-1", "AF-2", "AF-3")
CLASSICAL_MODELS = ("C-BB", "C-RAM", "C-STREAM", "NOT_APPLICABLE")
SIGN_POLICIES = ("OFF", "ANCHOR_FINE")
BOUNDARY_POLICIES = ("EDGE_INCLUSIVE_SYMMETRIC_REFLECTION",)
NOISE_FAMILIES = ("NONE", "GAUSSIAN", "POISSON", "SALT_AND_PEPPER", "SPECKLE")
CONNECTIVITY_CLASSES = (
    "LONG_CONTOUR",
    "MEDIUM_CONTOURS",
    "SHORT_FRAGMENTS",
    "ISOLATED_POINTS",
    "MIXED",
    "NOT_APPLICABLE",
)
THRESHOLD_POLICIES = ("LAMBDA_1_32", "LAMBDA_1_16", "LAMBDA_1_8", "LAMBDA_1_4")
THRESHOLD_RATIONALS: dict[str, tuple[int, int]] = {
    "LAMBDA_1_32": (1, 32),
    "LAMBDA_1_16": (1, 16),
    "LAMBDA_1_8": (1, 8),
    "LAMBDA_1_4": (1, 4),
}
FINE_FLOORS = ("OFF", "ON_AT_PRIMARY_THRESHOLD")
RETRIEVAL_TASKS = ("T_find", "T_sample", "T_K", "T_component", "T_dense", "NOT_APPLICABLE")
COVERAGE_POLICIES = ("1/2", "3/4", "1")
COVERAGE_RATIONALS: dict[str, tuple[int, int]] = {
    "1/2": (1, 2),
    "3/4": (3, 4),
    "1": (1, 1),
}
ACCURACY_METRIC_NAMES: tuple[str, ...] = (
    "precision",
    "recall",
    "f1_strict",
    "f1_tolerant",
    "auprc",
    "localisation_error",
    "orientation_error",
)
PREDICATE_SCOPES = ("PREDICATE_MEASURED", "PREDICATE_NOT_APPLICABLE")
ORACLE_SCOPES = ("ORACLE_MEASURED", "ORACLE_NOT_APPLICABLE")
CLASSICAL_PREPROCESS_SCOPES = (
    "CLASSICAL_PREPROCESS_MEASURED",
    "CLASSICAL_PREPROCESS_NOT_APPLICABLE",
)
RETRIEVAL_METRIC_NAMES: tuple[str, ...] = (
    "P_at_K",
    "R_at_K",
    "unique_hits",
    "duplicate_rate",
)
ROW_STATUSES = (
    "SUCCESS",
    "FAILED",
    "BLOCKED",
    "NOT_RUN",
    "NOT_APPLICABLE",
    "SCHEMA_EXAMPLE_ONLY",
)
TOOLKIT_STATUSES = (
    "PINNED_PRIMARY_GIT",
    "PINNED_OFFICIAL_ARCHIVE",
    "PINNED_BIDS_MIRROR",
    "REQUIRED_NOT_YET_CAPTURED",
    "NOT_SELECTED",
    "NOT_APPLICABLE",
    "SOURCE_UNAVAILABLE",
    "BLOCKED_BENCHMARK_PIN",
)
METHOD_PREFIXES = ("CLASSICAL_", "QUANTUM_LOGICAL_", "QUANTUM_TRANSPILED_")
MANDATORY_TOOLKIT_ID = "BSDS500"
PINNED_TOOLKIT_STATUSES = (
    "PINNED_PRIMARY_GIT",
    "PINNED_OFFICIAL_ARCHIVE",
    "PINNED_BIDS_MIRROR",
)
TIER_C_TOOLKIT_ID = "TIER_C_CRISP_EDGE"

ACCURACY_FIELDS: tuple[str, ...] = (
    "precision",
    "recall",
    "f1_strict",
    "f1_tolerant",
    "auprc",
    "localisation_error",
    "orientation_error",
)
PREDICATE_QUERY_FIELDS: tuple[str, ...] = (
    "Q_P_raw",
    "Q_P_cache",
)
ORACLE_CALL_FIELDS: tuple[str, ...] = (
    "image_oracle_calls",
    "predicate_oracle_calls",
)
CLASSICAL_RESOURCE_FIELDS: tuple[str, ...] = (
    "classical_preprocess_queries",
    "classical_preprocess_ops",
    "classical_peak_memory",
)
LOGICAL_RESOURCE_FIELDS: tuple[str, ...] = (
    "logical_qubits",
    "clean_ancillas",
    "peak_ancillas",
    "toffoli_count",
    "t_depth",
    "logical_depth",
)
TRANSPILED_EXTRA_FIELDS: tuple[str, ...] = ("cx_count", "transpiled_depth")
QUANTUM_RESOURCE_FIELDS: tuple[str, ...] = LOGICAL_RESOURCE_FIELDS + TRANSPILED_EXTRA_FIELDS
RETRIEVAL_COMPANION_FIELDS: tuple[str, ...] = ("P_at_K", "R_at_K", "unique_hits", "duplicate_rate")

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
GIT_COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|LOCAL_NO_GIT)$")
TIMESTAMP_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?Z$")
TIMESTAMP_FORMAT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")
METHOD_ID_RE = re.compile(r"^(?:CLASSICAL_|QUANTUM_LOGICAL_|QUANTUM_TRANSPILED_)[A-Za-z0-9_.\-]+$")
NON_EMPTY_RE = re.compile(r"^.+$", re.DOTALL)

EXAMPLE_HEIGHT = 8
EXAMPLE_WIDTH = 8
EXAMPLE_BIT_DEPTH = 8
EXAMPLE_IMAGE_BYTES = bytes(range(64))
EXAMPLE_IMAGE_SHA256 = hashlib.sha256(EXAMPLE_IMAGE_BYTES).hexdigest()

EXAMPLE_STUDY_VERSION = "QCWMS_A4_V1"
EXAMPLE_RUN_ID = "A4_EXAMPLE_RUN_001"
EXAMPLE_TIMESTAMP = "2026-08-31T00:00:00Z"
EXAMPLE_IMAGE_ID = "A4_SYNTHETIC_8X8_001"
EXAMPLE_DATASET = "TIER_S_SYNTHETIC"
EXAMPLE_SPLIT = "EXAMPLE"
EXAMPLE_NOTES = (
    "SCHEMA_EXAMPLE_ONLY synthetic illustration with null measurements; "
    "not an executed result and makes no scientific claim."
)


def assert_lf_bytes(data: bytes) -> None:
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError("deterministic artifact must be bytes")
    raw = bytes(data)
    if raw[:3] == b"\xef\xbb\xbf":
        raise ValueError("deterministic artifact must be UTF-8 without BOM")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("deterministic artifact must be strict UTF-8") from exc
    if bytes([13]) in raw:
        raise ValueError("deterministic artifact must have LF-only bytes")
    if not raw.endswith(bytes([10])) or raw.endswith(bytes([10, 10])):
        raise ValueError("deterministic artifact must end with exactly one final LF")


def serialize_json_lf(value: object) -> bytes:
    try:
        text = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        data = (text + "\n").encode("utf-8")
    except (TypeError, UnicodeError, ValueError, OverflowError) as exc:
        raise ValueError(f"value cannot be serialized as deterministic JSON: {exc}") from exc
    assert_lf_bytes(data)
    return data


def write_json_lf(path: Path, value: object) -> None:
    data = serialize_json_lf(value)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        handle.write(data)


def write_text_lf(path: Path, text: str) -> None:
    if not isinstance(text, str):
        raise ValueError("deterministic text must be a string")
    if "\r" in text:
        raise ValueError("deterministic text must contain LF newlines only")
    data = (text.rstrip("\n") + "\n").encode("utf-8")
    assert_lf_bytes(data)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        handle.write(data)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(Path(path).read_bytes())


def _load_json(path: Path) -> object:
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise ValueError(f"cannot read JSON file: {path}: {exc}") from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"JSON file is not strict UTF-8: {path}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON file is malformed: {path}: {exc}") from exc


def _require_mapping(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _finite_number(value: object, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must not be a boolean")
    if isinstance(value, int):
        return float(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{label} must be finite (reject NaN/infinity)")
        return value
    raise ValueError(f"{label} must be a number")


def expected_threshold_values(threshold_policy: str, J: int, bit_depth: int) -> list[int]:
    try:
        numerator, denominator = THRESHOLD_RATIONALS[threshold_policy]
    except KeyError as exc:
        raise ValueError(f"unknown threshold_policy: {threshold_policy!r}") from exc
    if not isinstance(J, int) or isinstance(J, bool) or J < 1:
        raise ValueError("J must be a positive integer")
    if not isinstance(bit_depth, int) or isinstance(bit_depth, bool) or bit_depth < 1:
        raise ValueError("bit_depth must be a positive integer")
    peak = (1 << bit_depth) - 1
    values: list[int] = []
    for scale in range(1, J + 1):
        n_half = 1 << (2 * scale - 1)
        product = numerator * n_half * peak
        values.append((product + denominator - 1) // denominator)
    return values


def is_allowed_weight_vector(scale_weights: list[int], J: int) -> bool:
    if len(scale_weights) != J:
        return False
    if scale_weights == [1] * J:
        return True
    return scale_weights == list(range(1, J + 1))


def expected_L_min(coverage_policy: str, scale_weights: list[int]) -> int:
    try:
        numerator, denominator = COVERAGE_RATIONALS[coverage_policy]
    except KeyError as exc:
        raise ValueError(f"unknown coverage_policy: {coverage_policy!r}") from exc
    if len(scale_weights) == 0:
        raise ValueError("scale_weights must be non-empty")
    total = 0
    for weight in scale_weights:
        if not isinstance(weight, int) or isinstance(weight, bool) or weight < 1:
            raise ValueError("scale_weights elements must be positive integers")
        total += int(weight)
    return (numerator * total + denominator - 1) // denominator


def _check_string_array(value: object, label: str, allowed: tuple[str, ...]) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be an array")
    seen: set[str] = set()
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"{label} elements must be strings")
        if item not in allowed:
            raise ValueError(f"{label} contains an invalid name: {item!r}")
        if item in seen:
            raise ValueError(f"{label} must not contain duplicates")
        seen.add(item)
        result.append(item)
    return result


def validate_timestamp_utc(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("timestamp_utc must be a string")
    match = TIMESTAMP_RE.fullmatch(value)
    if match is None:
        raise ValueError(f"timestamp_utc has an invalid RFC 3339 UTC format: {value!r}")
    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3))
    hour = int(match.group(4))
    minute = int(match.group(5))
    second = int(match.group(6))
    try:
        datetime.datetime(year, month, day, hour, minute, second)
    except ValueError as exc:
        raise ValueError(f"timestamp_utc is not a valid calendar time: {value!r}: {exc}") from exc
    return value


def load_upstream_bindings(root: Path) -> dict[str, object]:
    root = Path(root)
    spec_path = root / ALGORITHM_SPEC_REL
    record_path = root / A3_RECORD_REL
    profile_path = root / A3_PROFILE_REL
    ceiling_path = root / A3_CEILING_REL
    manifest_path = root / A3_MANIFEST_REL
    for label, path in (
        ("algorithm_spec.md", spec_path),
        ("a3_environment_record.json", record_path),
        ("a3_transpilation_profile.json", profile_path),
        ("a3_simulator_ceiling.json", ceiling_path),
        ("a3_artifact_manifest.json", manifest_path),
    ):
        if not path.is_file() or path.is_dir():
            raise ValueError(f"upstream file is missing or not a file: {label}")
    try:
        spec_bytes = spec_path.read_bytes()
    except OSError as exc:
        raise ValueError(f"cannot read algorithm_spec.md: {exc}") from exc
    try:
        spec_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("algorithm_spec.md must be strict UTF-8") from exc
    predicate_spec_hash = _sha256_bytes(spec_bytes)

    repo_root = Path(root).resolve()
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    try:
        from scripts import a3_environment_capture as a3cap
        from scripts import a3_environment_spec_sync as a3sync
        from scripts import a3_simulator_ceiling as a3ceil
    except ImportError as exc:
        raise ValueError(f"cannot import A3 canonical validators: {exc}") from exc

    record_raw = _load_json(record_path)
    record_wrapper = _require_mapping(record_raw, "a3_environment_record.json")
    if set(record_wrapper.keys()) != {"schema", "record", "environment_hash"}:
        raise ValueError("a3_environment_record.json wrapper must contain schema, record, and environment_hash only")
    if record_wrapper.get("schema") != A3_RECORD_SCHEMA_ID:
        raise ValueError("a3_environment_record.json schema must be A3_ENVIRONMENT_RECORD_V1")
    env_meta = _require_mapping(record_wrapper.get("environment_hash"), "a3 environment_hash")
    if set(env_meta.keys()) != {"algorithm", "canonicalization", "value"}:
        raise ValueError("a3 environment_hash metadata must contain algorithm, canonicalization, and value only")
    if env_meta.get("algorithm") != "SHA-256":
        raise ValueError("a3 environment_hash algorithm must be SHA-256")
    if env_meta.get("canonicalization") != A3_CANONICALIZATION_ID:
        raise ValueError("a3 environment_hash canonicalization must be A3_CANONICAL_JSON_LF_V1")
    candidate_value = env_meta.get("value")
    if not isinstance(candidate_value, str) or not SHA256_RE.fullmatch(candidate_value):
        raise ValueError("a3 environment_hash value must be lowercase SHA-256")

    try:
        a3cap.validate_stable_record(record_wrapper)
    except ValueError as exc:
        raise ValueError(f"a3 stable record failed canonical validation: {exc}") from exc
    try:
        recomputed_hash = a3cap.environment_hash(record_wrapper)
    except ValueError as exc:
        raise ValueError(f"cannot recompute A3 environment hash: {exc}") from exc
    if not SHA256_RE.fullmatch(recomputed_hash):
        raise ValueError("recomputed A3 environment hash is invalid")
    if recomputed_hash != str(candidate_value):
        raise ValueError("a3 environment_hash metadata does not match the recomputed stable record")
    record_env_value = recomputed_hash
    record_inner = _require_mapping(record_wrapper.get("record"), "a3 record")

    benchmark_toolkits = record_inner.get("benchmark_toolkits")
    if not isinstance(benchmark_toolkits, list) or len(benchmark_toolkits) == 0:
        raise ValueError("a3 benchmark_toolkits must be a non-empty list")
    seen_ids: set[str] = set()
    toolkit_statuses: list[dict[str, str]] = []
    for index, entry in enumerate(benchmark_toolkits):
        if not isinstance(entry, dict):
            raise ValueError(f"a3 benchmark toolkit record {index} must be an object")
        toolkit_id = entry.get("toolkit_id")
        status = entry.get("status")
        if not isinstance(toolkit_id, str) or not toolkit_id:
            raise ValueError(f"a3 benchmark toolkit record {index} has an invalid toolkit_id")
        if not isinstance(status, str) or status not in TOOLKIT_STATUSES:
            raise ValueError(f"a3 benchmark toolkit record {index} has an invalid status")
        if toolkit_id in seen_ids:
            raise ValueError(f"duplicate toolkit_id in a3 record: {toolkit_id}")
        seen_ids.add(toolkit_id)
        toolkit_statuses.append({"toolkit_id": toolkit_id, "status": status})
    if MANDATORY_TOOLKIT_ID not in seen_ids:
        raise ValueError("a3 record is missing mandatory toolkit status: BSDS500")
    mandatory_status = next(t["status"] for t in toolkit_statuses if t["toolkit_id"] == MANDATORY_TOOLKIT_ID)
    if mandatory_status not in PINNED_TOOLKIT_STATUSES:
        raise ValueError(f"mandatory BSDS status is not pinned: {mandatory_status}")
    if TIER_C_TOOLKIT_ID not in seen_ids:
        raise ValueError("a3 record is missing Tier-C toolkit status")
    # Finding 12: bind the current Tier-C status exactly through the row-level
    # const equality rather than freezing all future A3 records to today's
    # NOT_SELECTED outcome. The validated statuses are embedded as consts, so
    # the current projections necessarily retain NOT_SELECTED and cannot claim
    # Tier-C execution while that status remains; a future legitimate upstream
    # status change binds exactly without a separate permanent A4 reject.

    profile_raw = _require_mapping(_load_json(profile_path), "a3_transpilation_profile.json")
    expected_profile_keys = set(a3sync._PROFILE_REQUIRED_KEYS) | {"environment_hash"}
    if set(profile_raw.keys()) != expected_profile_keys:
        raise ValueError("a3_transpilation_profile.json has an invalid top-level schema")
    profile_env = profile_raw.get("environment_hash")
    if not isinstance(profile_env, str) or not SHA256_RE.fullmatch(profile_env):
        raise ValueError("a3_transpilation_profile.json has an invalid environment_hash")
    if profile_env != record_env_value:
        raise ValueError("transpilation profile environment_hash disagrees with stable record")
    bare_profile = {key: value for key, value in profile_raw.items() if key != "environment_hash"}
    try:
        a3sync._validate_profile_shape(bare_profile)
    except ValueError as exc:
        raise ValueError(f"a3 transpilation profile failed frozen-shape validation: {exc}") from exc
    try:
        a3sync._validate_profile(bare_profile, record_inner)
    except ValueError as exc:
        raise ValueError(f"a3 transpilation profile does not match the stable record: {exc}") from exc
    profile_id = bare_profile.get("profile_id")
    if not isinstance(profile_id, str) or not profile_id:
        raise ValueError("a3_transpilation_profile.json has an invalid profile_id")

    ceiling_raw = _require_mapping(_load_json(ceiling_path), "a3_simulator_ceiling.json")
    if set(ceiling_raw.keys()) != {"schema", "environment_hash", "ceiling_protocol_id", "methods"}:
        raise ValueError("a3_simulator_ceiling.json has an invalid top-level schema")
    if ceiling_raw.get("schema") != A3_CEILING_SCHEMA_ID:
        raise ValueError("a3_simulator_ceiling.json schema must be A3_SIMULATOR_CEILING_V1")
    ceiling_protocol = ceiling_raw.get("ceiling_protocol_id")
    ceiling_env = ceiling_raw.get("environment_hash")
    if not isinstance(ceiling_protocol, str) or not ceiling_protocol:
        raise ValueError("a3_simulator_ceiling.json has an invalid ceiling_protocol_id")
    if ceiling_protocol != A3_CEILING_PROTOCOL_ID:
        raise ValueError("a3_simulator_ceiling.json protocol is not the frozen A3 ceiling protocol")
    if not isinstance(ceiling_env, str) or not SHA256_RE.fullmatch(ceiling_env):
        raise ValueError("a3_simulator_ceiling.json has an invalid environment_hash")
    if ceiling_env != record_env_value:
        raise ValueError("simulator ceiling environment_hash disagrees with stable record")
    methods_raw = ceiling_raw.get("methods")
    if not isinstance(methods_raw, dict) or set(methods_raw.keys()) != {"statevector", "density_matrix"}:
        raise ValueError("a3_simulator_ceiling.json methods must be exactly statevector and density_matrix")
    for method_name in ("statevector", "density_matrix"):
        aggregate = methods_raw.get(method_name)
        if not isinstance(aggregate, dict):
            raise ValueError(f"a3 ceiling aggregate {method_name} must be an object")
        try:
            a3ceil.validate_aggregate(aggregate, expected_method=method_name)
        except ValueError as exc:
            raise ValueError(f"a3 ceiling aggregate {method_name} failed validation: {exc}") from exc
    stable_simulator = record_inner.get("simulator")
    if not isinstance(stable_simulator, dict):
        raise ValueError("a3 stable simulator record must be an object")
    if stable_simulator.get("ceiling_protocol_id") != ceiling_protocol:
        raise ValueError("simulator ceiling protocol disagrees with the stable simulator record")

    manifest_raw = _require_mapping(_load_json(manifest_path), "a3_artifact_manifest.json")
    if manifest_raw.get("schema") != "A3_ARTIFACT_MANIFEST_V1":
        raise ValueError("a3_artifact_manifest.json has an invalid schema")
    manifest_members = manifest_raw.get("manifest_members")
    if not isinstance(manifest_members, list) or len(manifest_members) == 0:
        raise ValueError("a3_artifact_manifest.json has invalid manifest_members")
    manifest_digests: dict[str, str] = {}
    for index, member in enumerate(manifest_members):
        if not isinstance(member, dict) or set(member.keys()) != {"path", "sha256"}:
            raise ValueError(f"a3 manifest member {index} has an invalid schema")
        member_path = member["path"]
        member_digest = member["sha256"]
        if not isinstance(member_path, str) or not isinstance(member_digest, str):
            raise ValueError(f"a3 manifest member {index} has invalid types")
        if not SHA256_RE.fullmatch(member_digest):
            raise ValueError(f"a3 manifest member {index} has an invalid digest")
        if member_path in manifest_digests:
            raise ValueError(f"duplicate path in a3 manifest: {member_path}")
        manifest_digests[member_path] = member_digest

    for rel in (A3_RECORD_REL, A3_PROFILE_REL, A3_CEILING_REL):
        expected = manifest_digests.get(rel)
        if expected is None:
            raise ValueError(f"a3 manifest is missing member: {rel}")
        actual = _sha256_file(root / rel)
        if actual != expected:
            raise ValueError(f"a3 manifest mismatch for {rel}")

    toolkit_statuses_sorted = sorted(toolkit_statuses, key=lambda t: t["toolkit_id"])
    return {
        "predicate_spec_hash": predicate_spec_hash,
        "predicate_spec_path": ALGORITHM_SPEC_REL,
        "environment_hash": record_env_value,
        "environment_record_path": A3_RECORD_REL,
        "environment_record_sha256": _sha256_file(record_path),
        "transpilation_profile_id": profile_id,
        "transpilation_profile_path": A3_PROFILE_REL,
        "transpilation_profile_sha256": _sha256_file(profile_path),
        "simulator_ceiling_protocol_id": ceiling_protocol,
        "simulator_ceiling_path": A3_CEILING_REL,
        "simulator_ceiling_sha256": _sha256_file(ceiling_path),
        "artifact_manifest_path": A3_MANIFEST_REL,
        "artifact_manifest_sha256": _sha256_file(manifest_path),
        "benchmark_toolkit_statuses": toolkit_statuses_sorted,
    }


FIELD_DOCS: tuple[tuple[str, str, str, str], ...] = (
    ("study_version", "string, non-empty", "Study version label for the result row.", "Always required, non-null."),
    ("git_commit", "string: 40-hex or LOCAL_NO_GIT", "Repository commit or honest LOCAL_NO_GIT inherited from A3.", "Always required, non-null."),
    ("run_id", "string, non-empty", "Deterministic run identifier assigned by the runner.", "Always required, non-null."),
    ("timestamp_utc", "string: RFC 3339 UTC with terminal Z", "UTC timestamp of the run; calendar and clock values must be valid.", "Always required, non-null; impossible dates or times are rejected."),
    ("image_id", "string, non-empty", "Image identifier within the declared dataset and split.", "Always required, non-null."),
    ("dataset", "string, non-empty", "Dataset identifier (for example TIER_S_SYNTHETIC or BSDS500).", "Always required, non-null."),
    ("split", "string, non-empty", "Dataset split label (for example EXAMPLE, development, or held-out).", "Always required, non-null."),
    ("image_sha256", "string: lowercase 64-hex", "SHA-256 of the exact input image bytes.", "Always required, non-null; the example binds the canonical synthetic digest."),
    ("height", "integer >= 1", "Image height in pixels.", "Always required, non-null."),
    ("width", "integer >= 1", "Image width in pixels.", "Always required, non-null."),
    ("bit_depth", "integer >= 1", "Registered grayscale bit depth.", "Always required, non-null; enters the threshold rational with peak (2^bit_depth - 1)."),
    ("noise_family", "enum: NONE, GAUSSIAN, POISSON, SALT_AND_PEPPER, SPECKLE", "Controlled image-noise family.", "Always required, non-null."),
    ("noise_level", "number >= 0 or null; SALT_AND_PEPPER in [0, 1]", "Noise level with explicit per-family units: NONE is 0 (no noise); GAUSSIAN is sigma in grayscale intensity levels (std of additive zero-mean Gaussian); POISSON is the peak scale in grayscale levels mapping intensities to Poisson rates (larger means less relative noise); SALT_AND_PEPPER is density in [0, 1] (fraction of pixels replaced); SPECKLE is dimensionless std of the multiplicative component (0 means none).", "SUCCESS requires non-null; NONE requires 0; SALT_AND_PEPPER non-null must lie in [0, 1]."),
    ("noise_seed", "integer >= 0 or null", "Deterministic noise seed.", "NONE requires null; noisy SUCCESS requires non-null; otherwise null means not measured."),
    ("blur_level", "number >= 0 or null", "Gaussian blur sigma in pixels on a separate axis from noise; 0 means no blur.", "SUCCESS requires non-null; otherwise null means not measured."),
    ("connectivity_class", "enum: LONG_CONTOUR, MEDIUM_CONTOURS, SHORT_FRAGMENTS, ISOLATED_POINTS, MIXED, NOT_APPLICABLE", "Marked-set connectivity label; provisional registry-bound placeholder pending the A6 dataset census with no frozen quantitative thresholds.", "Always required, non-null; must not be interpreted as a measured threshold."),
    ("input_model", "enum: IM-0, IM-1, IM-2, IM-3", "Frozen A1/A2 input model label.", "Always required, non-null; records the configured model without selecting it."),
    ("asymptotic_family", "enum: AF-1, AF-2, AF-3", "Frozen asymptotic image family label.", "Always required, non-null."),
    ("classical_model", "enum: C-BB, C-RAM, C-STREAM, NOT_APPLICABLE", "Classical comparator model label.", "Always required, non-null."),
    ("scale_set", "array of integers, exact [1, ..., J]", "Ordered dyadic scale list.", "Always required, non-null; must equal [1, ..., J] with no duplicates."),
    ("J", "integer >= 1", "Largest registered scale count.", "Always required, non-null."),
    ("threshold_policy", "enum: LAMBDA_1_32, LAMBDA_1_16, LAMBDA_1_8, LAMBDA_1_4", "Registered scale-normalized threshold policy lambda=p/q.", "Always required, non-null; records configured policy without selecting an A7 point."),
    ("threshold_values", "array of integers >= 1, length J, nondecreasing, exactly ceil(p*2^(2j-1)*(2^bit_depth-1)/q)", "Integer thresholds per scale derived from the policy rational and bit depth.", "Always required, non-null; mismatched sequences are rejected."),
    ("L_min", "integer >= 1, exactly ceil(kappa * sum(scale_weights))", "Cross-scale score threshold bound to the frozen A2 coverage grid.", "Always required, non-null; must equal the coverage-policy equality."),
    ("scale_weights", "array of integers >= 1, length J, exactly UNIFORM or COARSE_LINEAR", "Positive integer scale weights; UNIFORM is [1]*J and COARSE_LINEAR is [1, ..., J].", "Always required, non-null; arbitrary positive vectors are rejected."),
    ("sign_consistency", "enum: OFF, ANCHOR_FINE", "Frozen sign-consistency policy.", "Always required, non-null."),
    ("boundary_policy", "enum: EDGE_INCLUSIVE_SYMMETRIC_REFLECTION", "Frozen reflection/boundary convention.", "Always required, non-null; exactly this value."),
    ("predicate_spec_hash", "string: lowercase 64-hex", "Byte SHA-256 of algorithm_spec.md.", "Always required, non-null; must equal the validated A2 digest."),
    ("method_id", "string: CLASSICAL_*, QUANTUM_LOGICAL_*, QUANTUM_TRANSPILED_*", "Method identity with category prefix.", "Always required, non-null; prefix drives SUCCESS resource rules with the scope discriminators."),
    ("backend", "string, non-empty", "Execution backend label (for example CLASSICAL_NUMPY or AER_STATEVECTOR).", "Always required, non-null."),
    ("shots", "integer >= 1 or null", "Finite-shot budget where applicable.", "CLASSICAL SUCCESS requires null; quantum rows allow null (exact) or positive (shot-based)."),
    ("noise_model_id", "string, non-empty", "Noise-model identity.", "CLASSICAL requires NOT_APPLICABLE on SUCCESS; quantum requires a concrete model such as IDEAL."),
    ("N_pixels", "integer >= 1 or null", "Total pixel count; must equal height * width when non-null.", "SUCCESS requires non-null."),
    ("M_marked", "integer >= 0 or null", "Number of marked locations; <= N_pixels when both non-null.", "SUCCESS requires non-null exactly when predicate_scope is MEASURED or accuracy_metrics/retrieval_metrics is non-empty; resource-only SUCCESS may leave it null."),
    ("K_requested", "integer >= 1 or null", "Requested distinct outputs; non-null exactly when retrieval_task is T_K.", "Every status: T_K exactly when K is non-null."),
    ("Q_P_raw", "integer >= 0 or null", "Predicate image-query cost without intra-predicate caching.", "Governed by predicate_scope only; raw/cache paths stay distinct (M-002)."),
    ("Q_P_cache", "integer >= 0 or null", "Predicate image-query cost with reversible reuse/caching.", "Governed by predicate_scope only; raw/cache paths stay distinct (M-002)."),
    ("image_oracle_calls", "integer >= 0 or null", "Total image-oracle call count.", "Governed by oracle_scope only; distinct from predicate-oracle calls."),
    ("predicate_oracle_calls", "integer >= 0 or null", "Total predicate-oracle call count.", "Governed by oracle_scope only; distinct from image-oracle calls."),
    ("classical_preprocess_queries", "integer >= 0 or null", "Classical preprocessing query cost.", "Governed by classical_preprocess_scope; distinct from operations."),
    ("classical_preprocess_ops", "integer >= 0 or null", "Classical preprocessing operation cost.", "Governed by classical_preprocess_scope; distinct from queries."),
    ("classical_peak_memory", "integer >= 0 or null", "Classical peak memory in bytes.", "Governed by classical_preprocess_scope."),
    ("logical_qubits", "integer >= 0 or null", "Logical qubit count.", "CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null."),
    ("clean_ancillas", "integer >= 0 or null", "Clean ancilla count.", "CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null."),
    ("peak_ancillas", "integer >= 0 or null", "Peak ancilla width.", "CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null."),
    ("toffoli_count", "integer >= 0 or null", "Toffoli count.", "CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null."),
    ("cx_count", "integer >= 0 or null", "CX count in the frozen A3 basis [rz, sx, x, cx]; two-qubit CX gates after frozen transpilation.", "CLASSICAL and LOGICAL SUCCESS require null; TRANSPILED SUCCESS requires non-null."),
    ("t_depth", "integer >= 0 or null", "T depth.", "CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null."),
    ("logical_depth", "integer >= 0 or null", "Logical depth (resource-count view, no scheduler).", "CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null."),
    ("transpiled_depth", "integer >= 0 or null", "Routed/transpiled depth.", "CLASSICAL and LOGICAL SUCCESS require null; TRANSPILED SUCCESS requires non-null."),
    ("precision", "number in [0, 1] or null", "Detection precision.", "Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null."),
    ("recall", "number in [0, 1] or null", "Detection recall.", "Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null."),
    ("f1_strict", "number in [0, 1] or null", "Strict F1.", "Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null."),
    ("f1_tolerant", "number in [0, 1] or null", "Tolerant F1.", "Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null."),
    ("auprc", "number in [0, 1] or null", "Area under the precision-recall curve.", "Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null."),
    ("localisation_error", "number >= 0 or null", "Localisation error in pixels.", "Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null."),
    ("orientation_error", "number >= 0 or null", "Orientation error in degrees.", "Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null."),
    ("P_at_K", "number in [0, 1] or null", "Precision at K.", "Governed by retrieval_metrics selection; T_K SUCCESS requires all four retrieval metrics."),
    ("R_at_K", "number in [0, 1] or null", "Recall at K.", "Governed by retrieval_metrics selection; T_K SUCCESS requires all four retrieval metrics."),
    ("unique_hits", "integer >= 0 or null", "Unique marked hits; <= M_marked and <= K_requested when applicable.", "Governed by retrieval_metrics selection; T_sample may select unique_hits/duplicate_rate with K null."),
    ("duplicate_rate", "number in [0, 1] or null", "Duplicate measurement rate.", "Governed by retrieval_metrics selection; T_sample may select unique_hits/duplicate_rate with K null."),
    ("wall_time_s", "number >= 0 or null", "Wall-clock time in seconds.", "SUCCESS requires non-null."),
    ("status", "enum: SUCCESS, FAILED, BLOCKED, NOT_RUN, NOT_APPLICABLE, SCHEMA_EXAMPLE_ONLY", "Controlled row status.", "Always required, non-null; SUCCESS enforces conditional measurement rules."),
    ("notes", "string, non-empty", "Human notes; example rows must disclaim execution and claims.", "Always required, non-empty; never the machine applicability contract."),
    ("fine_floor", "enum: OFF, ON_AT_PRIMARY_THRESHOLD", "Frozen A2 fine-scale floor policy; ON requires A_(1,o) >= tau_1.", "Always required, non-null."),
    ("retrieval_task", "enum: T_find, T_sample, T_K, T_component, T_dense, NOT_APPLICABLE", "Frozen A1/A2 retrieval task label; T_component is exploratory and T_dense admits no sublinear-output claim.", "Always required, non-null; T_K exactly when K_requested is non-null."),
    ("coverage_policy", "enum: 1/2, 3/4, 1", "Frozen A2 coverage fraction kappa; L_min must equal ceil(kappa * sum(scale_weights)).", "Always required, non-null; semantic equality is authoritative."),
    ("accuracy_metrics", "array of unique names from precision, recall, f1_strict, f1_tolerant, auprc, localisation_error, orientation_error", "Declares which accuracy metrics apply; empty selection is legitimate for resource-only rows.", "Always required; unselected metrics are null on every status, selected metrics are non-null on SUCCESS."),
    ("predicate_scope", "enum: PREDICATE_MEASURED, PREDICATE_NOT_APPLICABLE", "Declares whether QCWMS predicate-query costs Q_P_raw/Q_P_cache apply; NOT_APPLICABLE marks non-QCWMS baselines such as Sobel/Canny/LoG or QHED/quantum Sobel.", "Always required; NOT_APPLICABLE requires both Q_P fields null on every status; MEASURED requires both non-null on SUCCESS."),
    ("oracle_scope", "enum: ORACLE_MEASURED, ORACLE_NOT_APPLICABLE", "Declares whether image/predicate oracle calls apply; quantum non-QCWMS baselines may declare predicate NOT_APPLICABLE with oracle MEASURED.", "Always required; NOT_APPLICABLE requires both oracle fields null on every status; MEASURED requires both non-null on SUCCESS."),
    ("classical_preprocess_scope", "enum: CLASSICAL_PREPROCESS_MEASURED, CLASSICAL_PREPROCESS_NOT_APPLICABLE", "Declares whether classical preprocessing costs apply.", "Always required; CLASSICAL_ rows require MEASURED; MEASURED requires all three non-null on SUCCESS; NOT_APPLICABLE requires all three null."),
    ("retrieval_metrics", "array of unique names from P_at_K, R_at_K, unique_hits, duplicate_rate", "Declares which retrieval metrics apply; T_K requires all four, T_sample may select unique_hits/duplicate_rate with K null and must not select P_at_K/R_at_K, other tasks require empty.", "Always required; unselected metrics are null on every status, selected metrics are non-null on SUCCESS."),
    ("environment_hash", "string: lowercase 64-hex", "Validated stable A3 environment hash across all consumed artifacts.", "Always required, non-null; must equal the recomputed A3 hash."),
    ("transpilation_profile_id", "string, non-empty", "Frozen synthetic profile ID from the A3 profile.", "Always required, non-null."),
    ("transpilation_profile_sha256", "string: lowercase 64-hex", "Manifest-verified byte digest of the profile artifact.", "Always required, non-null."),
    ("simulator_ceiling_protocol_id", "string, non-empty", "Frozen ceiling protocol ID from the A3 ceiling artifact.", "Always required, non-null."),
    ("simulator_ceiling_sha256", "string: lowercase 64-hex", "Manifest-verified byte digest of the ceiling artifact.", "Always required, non-null."),
    ("benchmark_toolkit_statuses", "array of {toolkit_id, status}", "Every A3 toolkit ID/status without omission or invented success.", "Always required; must exactly match the validated A3 record including the pinned BSDS status; the current Tier-C NOT_SELECTED status blocks present Tier-C execution claims without freezing future upstream records."),
)


def _null_schema() -> dict[str, object]:
    return {"type": "null"}


def _nonnull_int_schema(minimum: int = 0) -> dict[str, object]:
    return {"type": "integer", "minimum": minimum}


def _nonnull_number_schema(minimum: float | None = None, maximum: float | None = None) -> dict[str, object]:
    schema: dict[str, object] = {"type": "number"}
    if minimum is not None:
        schema["minimum"] = minimum
    if maximum is not None:
        schema["maximum"] = maximum
    return schema


def build_result_row_schema(bindings: dict[str, object]) -> dict[str, object]:
    for key in (
        "predicate_spec_hash",
        "environment_hash",
        "transpilation_profile_id",
        "transpilation_profile_sha256",
        "simulator_ceiling_protocol_id",
        "simulator_ceiling_sha256",
        "benchmark_toolkit_statuses",
    ):
        if key not in bindings:
            raise ValueError(f"bindings are missing required key: {key}")
    expected_predicate = str(bindings["predicate_spec_hash"])
    expected_env = str(bindings["environment_hash"])
    expected_profile_id = str(bindings["transpilation_profile_id"])
    expected_profile_digest = str(bindings["transpilation_profile_sha256"])
    expected_protocol_id = str(bindings["simulator_ceiling_protocol_id"])
    expected_ceiling_digest = str(bindings["simulator_ceiling_sha256"])
    expected_toolkits = copy.deepcopy(bindings["benchmark_toolkit_statuses"])
    for digest_value in (expected_predicate, expected_env, expected_profile_digest, expected_ceiling_digest):
        if not SHA256_RE.fullmatch(digest_value):
            raise ValueError("bindings contain an invalid SHA-256 digest")
    if not isinstance(expected_toolkits, list):
        raise ValueError("bindings benchmark_toolkit_statuses must be a list")

    hex64 = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    non_empty = {"type": "string", "minLength": 1}
    nullable_int_nonneg = {"type": ["integer", "null"], "minimum": 0}
    nullable_number_nonneg = {"type": ["number", "null"], "minimum": 0}
    nullable_unit = {"type": ["number", "null"], "minimum": 0, "maximum": 1}
    properties: dict[str, object] = {
        "study_version": {"type": "string", "minLength": 1},
        "git_commit": {"type": "string", "pattern": "^(?:[0-9a-f]{40}|LOCAL_NO_GIT)$"},
        "run_id": {"type": "string", "minLength": 1},
        "timestamp_utc": {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}(?:\\.\\d+)?Z$", "format": "date-time"},
        "image_id": {"type": "string", "minLength": 1},
        "dataset": {"type": "string", "minLength": 1},
        "split": {"type": "string", "minLength": 1},
        "image_sha256": dict(hex64),
        "height": {"type": "integer", "minimum": 1},
        "width": {"type": "integer", "minimum": 1},
        "bit_depth": {"type": "integer", "minimum": 1},
        "noise_family": {"type": "string", "enum": list(NOISE_FAMILIES)},
        "noise_level": dict(nullable_number_nonneg),
        "noise_seed": {"type": ["integer", "null"], "minimum": 0},
        "blur_level": dict(nullable_number_nonneg),
        "connectivity_class": {"type": "string", "enum": list(CONNECTIVITY_CLASSES)},
        "input_model": {"type": "string", "enum": list(INPUT_MODELS)},
        "asymptotic_family": {"type": "string", "enum": list(ASYMPTOTIC_FAMILIES)},
        "classical_model": {"type": "string", "enum": list(CLASSICAL_MODELS)},
        "scale_set": {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 1, "uniqueItems": True},
        "J": {"type": "integer", "minimum": 1},
        "threshold_policy": {"type": "string", "enum": list(THRESHOLD_POLICIES)},
        "threshold_values": {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 1},
        "L_min": {"type": "integer", "minimum": 1},
        "scale_weights": {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 1},
        "sign_consistency": {"type": "string", "enum": list(SIGN_POLICIES)},
        "boundary_policy": {"type": "string", "enum": list(BOUNDARY_POLICIES)},
        "predicate_spec_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$", "const": expected_predicate},
        "method_id": {"type": "string", "pattern": "^(?:CLASSICAL_|QUANTUM_LOGICAL_|QUANTUM_TRANSPILED_)[A-Za-z0-9_.\\-]+$"},
        "backend": dict(non_empty),
        "shots": {"type": ["integer", "null"], "minimum": 1},
        "noise_model_id": dict(non_empty),
        "N_pixels": {"type": ["integer", "null"], "minimum": 1},
        "M_marked": dict(nullable_int_nonneg),
        "K_requested": {"type": ["integer", "null"], "minimum": 1},
        "Q_P_raw": dict(nullable_int_nonneg),
        "Q_P_cache": dict(nullable_int_nonneg),
        "image_oracle_calls": dict(nullable_int_nonneg),
        "predicate_oracle_calls": dict(nullable_int_nonneg),
        "classical_preprocess_queries": dict(nullable_int_nonneg),
        "classical_preprocess_ops": dict(nullable_int_nonneg),
        "classical_peak_memory": dict(nullable_int_nonneg),
        "logical_qubits": dict(nullable_int_nonneg),
        "clean_ancillas": dict(nullable_int_nonneg),
        "peak_ancillas": dict(nullable_int_nonneg),
        "toffoli_count": dict(nullable_int_nonneg),
        "cx_count": dict(nullable_int_nonneg),
        "t_depth": dict(nullable_int_nonneg),
        "logical_depth": dict(nullable_int_nonneg),
        "transpiled_depth": dict(nullable_int_nonneg),
        "precision": dict(nullable_unit),
        "recall": dict(nullable_unit),
        "f1_strict": dict(nullable_unit),
        "f1_tolerant": dict(nullable_unit),
        "auprc": dict(nullable_unit),
        "localisation_error": dict(nullable_number_nonneg),
        "orientation_error": dict(nullable_number_nonneg),
        "P_at_K": dict(nullable_unit),
        "R_at_K": dict(nullable_unit),
        "unique_hits": dict(nullable_int_nonneg),
        "duplicate_rate": dict(nullable_unit),
        "wall_time_s": dict(nullable_number_nonneg),
        "status": {"type": "string", "enum": list(ROW_STATUSES)},
        "notes": {"type": "string", "minLength": 1},
        "fine_floor": {"type": "string", "enum": list(FINE_FLOORS)},
        "retrieval_task": {"type": "string", "enum": list(RETRIEVAL_TASKS)},
        "coverage_policy": {"type": "string", "enum": list(COVERAGE_POLICIES)},
        "accuracy_metrics": {
            "type": "array",
            "items": {"type": "string", "enum": list(ACCURACY_METRIC_NAMES)},
            "uniqueItems": True,
        },
        "predicate_scope": {"type": "string", "enum": list(PREDICATE_SCOPES)},
        "oracle_scope": {"type": "string", "enum": list(ORACLE_SCOPES)},
        "classical_preprocess_scope": {"type": "string", "enum": list(CLASSICAL_PREPROCESS_SCOPES)},
        "retrieval_metrics": {
            "type": "array",
            "items": {"type": "string", "enum": list(RETRIEVAL_METRIC_NAMES)},
            "uniqueItems": True,
        },
        "environment_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$", "const": expected_env},
        "transpilation_profile_id": {"type": "string", "minLength": 1, "const": expected_profile_id},
        "transpilation_profile_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$", "const": expected_profile_digest},
        "simulator_ceiling_protocol_id": {"type": "string", "minLength": 1, "const": expected_protocol_id},
        "simulator_ceiling_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$", "const": expected_ceiling_digest},
        "benchmark_toolkit_statuses": {
            "type": "array",
            "minItems": 1,
            "const": expected_toolkits,
            "items": {
                "type": "object",
                "required": ["toolkit_id", "status"],
                "properties": {
                    "toolkit_id": {"type": "string", "minLength": 1},
                    "status": {"type": "string", "enum": list(TOOLKIT_STATUSES)},
                },
                "additionalProperties": False,
            },
        },
        "extensions": {"type": "object"},
    }

    def _props(names: tuple[str, ...], schema: dict[str, object]) -> dict[str, object]:
        return {"properties": {name: copy.deepcopy(schema) for name in names}}

    def _if_props(mapping: dict[str, object]) -> dict[str, object]:
        return {"properties": mapping, "required": sorted(mapping.keys())}

    predicate_null = _props(PREDICATE_QUERY_FIELDS, _null_schema())
    predicate_measured = _props(PREDICATE_QUERY_FIELDS, _nonnull_int_schema(0))
    oracle_null = _props(ORACLE_CALL_FIELDS, _null_schema())
    oracle_measured = _props(ORACLE_CALL_FIELDS, _nonnull_int_schema(0))
    classical_null = _props(CLASSICAL_RESOURCE_FIELDS, _null_schema())
    classical_measured = _props(CLASSICAL_RESOURCE_FIELDS, _nonnull_int_schema(0))
    quantum_null = _props(QUANTUM_RESOURCE_FIELDS + ("shots",), _null_schema())
    logical_measured = _props(LOGICAL_RESOURCE_FIELDS, _nonnull_int_schema(0))
    transpiled_extra_null = _props(TRANSPILED_EXTRA_FIELDS, _null_schema())
    accuracy_nonnull: dict[str, dict[str, object]] = {
        "precision": _nonnull_number_schema(0, 1),
        "recall": _nonnull_number_schema(0, 1),
        "f1_strict": _nonnull_number_schema(0, 1),
        "f1_tolerant": _nonnull_number_schema(0, 1),
        "auprc": _nonnull_number_schema(0, 1),
        "localisation_error": _nonnull_number_schema(0, None),
        "orientation_error": _nonnull_number_schema(0, None),
    }
    retrieval_nonnull: dict[str, dict[str, object]] = {
        "P_at_K": _nonnull_number_schema(0, 1),
        "R_at_K": _nonnull_number_schema(0, 1),
        "unique_hits": _nonnull_int_schema(0),
        "duplicate_rate": _nonnull_number_schema(0, 1),
    }

    all_of: list[dict[str, object]] = [
        {
            "if": _if_props({"predicate_scope": {"const": "PREDICATE_NOT_APPLICABLE"}}),
            "then": predicate_null,
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "predicate_scope": {"const": "PREDICATE_MEASURED"}}),
            "then": predicate_measured,
        },
        {
            "if": _if_props({"oracle_scope": {"const": "ORACLE_NOT_APPLICABLE"}}),
            "then": oracle_null,
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "oracle_scope": {"const": "ORACLE_MEASURED"}}),
            "then": oracle_measured,
        },
        {
            "if": _if_props({"classical_preprocess_scope": {"const": "CLASSICAL_PREPROCESS_NOT_APPLICABLE"}}),
            "then": classical_null,
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "classical_preprocess_scope": {"const": "CLASSICAL_PREPROCESS_MEASURED"}}),
            "then": classical_measured,
        },
        {
            "if": _if_props({"method_id": {"pattern": "^CLASSICAL_"}}),
            "then": {"properties": {"classical_preprocess_scope": {"const": "CLASSICAL_PREPROCESS_MEASURED"}}},
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "method_id": {"pattern": "^QUANTUM_"}}),
            "then": {"properties": {"oracle_scope": {"const": "ORACLE_MEASURED"}}},
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "method_id": {"pattern": "^CLASSICAL_"}}),
            "then": {
                "properties": {
                    **{name: {"type": "null"} for name in QUANTUM_RESOURCE_FIELDS},
                    "shots": {"type": "null"},
                    "noise_model_id": {"const": "NOT_APPLICABLE"},
                    "classical_preprocess_scope": {"const": "CLASSICAL_PREPROCESS_MEASURED"},
                }
            },
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "method_id": {"pattern": "^QUANTUM_LOGICAL_"}}),
            "then": {
                "properties": {
                    **{name: {"type": "integer", "minimum": 0} for name in LOGICAL_RESOURCE_FIELDS},
                    "cx_count": {"type": "null"},
                    "transpiled_depth": {"type": "null"},
                    "noise_model_id": {"type": "string", "minLength": 1, "not": {"const": "NOT_APPLICABLE"}},
                    "oracle_scope": {"const": "ORACLE_MEASURED"},
                }
            },
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "method_id": {"pattern": "^QUANTUM_TRANSPILED_"}}),
            "then": {
                "properties": {
                    **{name: {"type": "integer", "minimum": 0} for name in QUANTUM_RESOURCE_FIELDS},
                    "noise_model_id": {"type": "string", "minLength": 1, "not": {"const": "NOT_APPLICABLE"}},
                    "oracle_scope": {"const": "ORACLE_MEASURED"},
                }
            },
        },
        {
            "if": _if_props({"retrieval_task": {"const": "T_K"}}),
            "then": {"properties": {"K_requested": {"type": "integer", "minimum": 1}}},
            "else": {"properties": {"K_requested": {"type": "null"}}},
        },
        {
            "if": _if_props({"retrieval_task": {"const": "T_K"}}),
            "then": {
                "properties": {
                    "retrieval_metrics": {
                        "type": "array",
                        "minItems": 4,
                        "maxItems": 4,
                        "contains": {"const": "P_at_K"},
                    }
                }
            },
        },
        {
            "if": _if_props({"retrieval_task": {"const": "T_K"}}),
            "then": {
                "properties": {
                    "retrieval_metrics": {
                        "contains": {"const": "R_at_K"},
                    }
                }
            },
        },
        {
            "if": _if_props({"retrieval_task": {"const": "T_K"}}),
            "then": {
                "properties": {
                    "retrieval_metrics": {
                        "contains": {"const": "unique_hits"},
                    }
                }
            },
        },
        {
            "if": _if_props({"retrieval_task": {"const": "T_K"}}),
            "then": {
                "properties": {
                    "retrieval_metrics": {
                        "contains": {"const": "duplicate_rate"},
                    }
                }
            },
        },
        {
            "if": _if_props({"retrieval_task": {"const": "T_sample"}}),
            "then": {
                "properties": {
                    "retrieval_metrics": {"not": {"contains": {"const": "P_at_K"}}},
                }
            },
        },
        {
            "if": _if_props({"retrieval_task": {"const": "T_sample"}}),
            "then": {
                "properties": {
                    "retrieval_metrics": {"not": {"contains": {"const": "R_at_K"}}},
                }
            },
        },
        {
            "if": {
                "properties": {"retrieval_task": {"enum": ["T_find", "T_component", "T_dense", "NOT_APPLICABLE"]}},
                "required": ["retrieval_task"],
            },
            "then": {"properties": {"retrieval_metrics": {"maxItems": 0}}},
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}}),
            "then": {
                "properties": {
                    "N_pixels": {"type": "integer", "minimum": 1},
                    "wall_time_s": {"type": "number", "minimum": 0},
                    "blur_level": {"type": "number", "minimum": 0},
                }
            },
        },
        {
            "if": {
                "properties": {"status": {"const": "SUCCESS"}},
                "required": ["status"],
                "anyOf": [
                    {"properties": {"predicate_scope": {"const": "PREDICATE_MEASURED"}}, "required": ["predicate_scope"]},
                    {"properties": {"accuracy_metrics": {"minItems": 1}}, "required": ["accuracy_metrics"]},
                    {"properties": {"retrieval_metrics": {"minItems": 1}}, "required": ["retrieval_metrics"]},
                ],
            },
            "then": {"properties": {"M_marked": {"type": "integer", "minimum": 0}}},
        },
        {
            "if": _if_props({"status": {"const": "SUCCESS"}, "noise_family": {"const": "NONE"}}),
            "then": {"properties": {"noise_level": {"const": 0}, "noise_seed": {"type": "null"}}},
        },
    ]
    for _metric_name, _metric_schema in accuracy_nonnull.items():
        all_of.append(
            {
                "if": {
                    "properties": {"accuracy_metrics": {"not": {"contains": {"const": _metric_name}}}},
                    "required": ["accuracy_metrics"],
                },
                "then": {"properties": {_metric_name: {"type": "null"}}},
            }
        )
    for _metric_name, _metric_schema in accuracy_nonnull.items():
        all_of.append(
            {
                "if": {
                    "properties": {
                        "status": {"const": "SUCCESS"},
                        "accuracy_metrics": {"contains": {"const": _metric_name}},
                    },
                    "required": ["status", "accuracy_metrics"],
                },
                "then": {"properties": {_metric_name: copy.deepcopy(_metric_schema)}},
            }
        )
    for _metric_name, _metric_schema in retrieval_nonnull.items():
        all_of.append(
            {
                "if": {
                    "properties": {"retrieval_metrics": {"not": {"contains": {"const": _metric_name}}}},
                    "required": ["retrieval_metrics"],
                },
                "then": {"properties": {_metric_name: {"type": "null"}}},
            }
        )
    for _metric_name, _metric_schema in retrieval_nonnull.items():
        all_of.append(
            {
                "if": {
                    "properties": {
                        "status": {"const": "SUCCESS"},
                        "retrieval_metrics": {"contains": {"const": _metric_name}},
                    },
                    "required": ["status", "retrieval_metrics"],
                },
                "then": {"properties": {_metric_name: copy.deepcopy(_metric_schema)}},
            }
        )

    schema: dict[str, object] = {
        "$id": SCHEMA_ID,
        "$schema": JSON_SCHEMA_DRAFT,
        "title": SCHEMA_ID,
        "type": "object",
        "required": list(REQUIRED_ROW_FIELDS),
        "properties": properties,
        "additionalProperties": False,
        "allOf": all_of,
    }
    return schema


def build_example_row(bindings: dict[str, object]) -> dict[str, object]:
    benchmark_statuses = copy.deepcopy(bindings["benchmark_toolkit_statuses"])
    if not isinstance(benchmark_statuses, list):
        raise ValueError("bindings benchmark_toolkit_statuses must be a list")
    row: dict[str, object] = {
        "study_version": EXAMPLE_STUDY_VERSION,
        "git_commit": "LOCAL_NO_GIT",
        "run_id": EXAMPLE_RUN_ID,
        "timestamp_utc": EXAMPLE_TIMESTAMP,
        "image_id": EXAMPLE_IMAGE_ID,
        "dataset": EXAMPLE_DATASET,
        "split": EXAMPLE_SPLIT,
        "image_sha256": EXAMPLE_IMAGE_SHA256,
        "height": EXAMPLE_HEIGHT,
        "width": EXAMPLE_WIDTH,
        "bit_depth": EXAMPLE_BIT_DEPTH,
        "noise_family": "NONE",
        "noise_level": 0,
        "noise_seed": None,
        "blur_level": 0,
        "connectivity_class": "NOT_APPLICABLE",
        "input_model": "IM-1",
        "asymptotic_family": "AF-1",
        "classical_model": "C-RAM",
        "scale_set": [1, 2],
        "J": 2,
        "threshold_policy": "LAMBDA_1_8",
        "threshold_values": [64, 255],
        "L_min": 2,
        "scale_weights": [1, 1],
        "sign_consistency": "ANCHOR_FINE",
        "boundary_policy": "EDGE_INCLUSIVE_SYMMETRIC_REFLECTION",
        "predicate_spec_hash": bindings["predicate_spec_hash"],
        "method_id": "CLASSICAL_SYNTHETIC_EXAMPLE",
        "backend": "CLASSICAL_NUMPY",
        "shots": None,
        "noise_model_id": "NOT_APPLICABLE",
        "N_pixels": 64,
        "M_marked": None,
        "K_requested": None,
        "Q_P_raw": None,
        "Q_P_cache": None,
        "image_oracle_calls": None,
        "predicate_oracle_calls": None,
        "classical_preprocess_queries": None,
        "classical_preprocess_ops": None,
        "classical_peak_memory": None,
        "logical_qubits": None,
        "clean_ancillas": None,
        "peak_ancillas": None,
        "toffoli_count": None,
        "cx_count": None,
        "t_depth": None,
        "logical_depth": None,
        "transpiled_depth": None,
        "precision": None,
        "recall": None,
        "f1_strict": None,
        "f1_tolerant": None,
        "auprc": None,
        "localisation_error": None,
        "orientation_error": None,
        "P_at_K": None,
        "R_at_K": None,
        "unique_hits": None,
        "duplicate_rate": None,
        "wall_time_s": None,
        "status": "SCHEMA_EXAMPLE_ONLY",
        "notes": EXAMPLE_NOTES,
        "fine_floor": "OFF",
        "retrieval_task": "NOT_APPLICABLE",
        "coverage_policy": "1",
        "accuracy_metrics": [],
        "predicate_scope": "PREDICATE_MEASURED",
        "oracle_scope": "ORACLE_MEASURED",
        "classical_preprocess_scope": "CLASSICAL_PREPROCESS_MEASURED",
        "retrieval_metrics": [],
        "environment_hash": bindings["environment_hash"],
        "transpilation_profile_id": bindings["transpilation_profile_id"],
        "transpilation_profile_sha256": bindings["transpilation_profile_sha256"],
        "simulator_ceiling_protocol_id": bindings["simulator_ceiling_protocol_id"],
        "simulator_ceiling_sha256": bindings["simulator_ceiling_sha256"],
        "benchmark_toolkit_statuses": benchmark_statuses,
    }
    missing = [key for key in REQUIRED_ROW_FIELDS if key not in row]
    if missing:
        raise ValueError(f"example row is missing required fields: {missing}")
    return row


def build_provenance_spec(bindings: dict[str, object]) -> str:
    toolkit_lines = []
    statuses = bindings["benchmark_toolkit_statuses"]
    if not isinstance(statuses, list):
        raise ValueError("benchmark_toolkit_statuses must be a list")
    for entry in statuses:
        if not isinstance(entry, dict):
            raise ValueError("benchmark toolkit status must be an object")
        toolkit_lines.append(f"- `{entry.get('toolkit_id')}`: status `{entry.get('status')}`")
    toolkit_block = "\n".join(toolkit_lines)
    field_rows = []
    for name, json_type, meaning, applicability in FIELD_DOCS:
        field_rows.append(f"| `{name}` | {json_type} | {meaning} | {applicability} |")
    field_table = "\n".join(field_rows)
    lines = [
        "# A4 QCWMS Provenance Specification",
        "",
        "This projection is generated from the validated A2/A3 bindings by",
        "`scripts/a4_provenance_schema.py`. It is deterministic UTF-8 with LF line endings.",
        "Do not edit it by hand; regeneration must be byte-identical (M-001).",
        "",
        "## Authority and version",
        "",
        f"- Schema ID: `{SCHEMA_ID}`",
        f"- JSON Schema draft: `2020-12` (`{JSON_SCHEMA_DRAFT}`)",
        f"- Manifest schema: `{MANIFEST_SCHEMA_ID}`",
        f"- Phase: `A4 — Provenance schema (THEORY)`",
        f"- Required row fields: `78` (`64` plan-listed core + `8` A2/task/applicability discriminators + `6` A3 bridge).",
        f"- Predicate binding path: `{ALGORITHM_SPEC_REL}`",
        f"- Predicate SHA-256: `{bindings['predicate_spec_hash']}`",
        f"- Environment hash: `{bindings['environment_hash']}`",
        f"- Transpilation profile: `{bindings['transpilation_profile_id']}`",
        f"- Transpilation profile SHA-256: `{bindings['transpilation_profile_sha256']}`",
        f"- Simulator ceiling protocol: `{bindings['simulator_ceiling_protocol_id']}`",
        f"- Simulator ceiling SHA-256: `{bindings['simulator_ceiling_sha256']}`",
        f"- Environment record: `{bindings['environment_record_path']}` (`{bindings['environment_record_sha256']}`)",
        f"- A3 manifest: `{bindings['artifact_manifest_path']}` (`{bindings['artifact_manifest_sha256']}`)",
        "- Upstream `algorithm_spec.md`, all A0-A3 files, the research plan, governance files,",
        "  hooks, and existing tests are immutable inputs. This phase is THEORY/schema only.",
        "",
        "## Purpose and non-claims",
        "",
        "- Every later empirical or resource result row uses this contract without changing",
        "  the frozen A2 mathematics or the accepted A3 environment boundary.",
        "- The script is the generation implementation; the generated JSON Schema is the",
        "  machine-readable row contract; this document is the synchronized human-readable",
        "  projection. The checker detects drift among them.",
        "- This is a THEORY/schema phase. It does not run an experiment, select a dataset",
        "  split or A7 operating point, choose a new threshold, report benchmark performance,",
        "  or make a publication or scientific claim.",
        "- The example row uses an A2-registered legal predicate configuration (J=2,",
        "  LAMBDA_1_8 with thresholds [64, 255], UNIFORM weights [1, 1], coverage `1` with L_min=2,",
        "  ANCHOR_FINE, fine floor OFF) only as a schema illustration. It does not claim A7 selection.",
        "- A schema-valid row is not evidence that an experiment ran or that a scientific",
        "  claim is true. Validity means the row is well-formed and provenance-bound, not",
        "  that the measurement is correct or the claim is supported.",
        "",
        "## Canonical synthetic example image",
        "",
        "- The deterministic example binds `image_sha256` to canonical synthetic bytes",
        "  `bytes(range(64))` interpreted as an 8x8 row-major grayscale image with",
        "  height 8, width 8, and bit depth 8.",
        f"- Canonical digest: `{EXAMPLE_IMAGE_SHA256}`.",
        "- No fictional image hash is invented; the script generates and validates these bytes.",
        "- Fixed synthetic identifiers and timestamp are used for the example only and",
        "  must not be mistaken for an executed run.",
        "",
        "## Core, discriminator, and bridge fields",
        "",
        "All 64 plan-listed core fields use the exact spellings below. Eight required",
        "A2/task/applicability discriminator fields (`fine_floor`, `retrieval_task`,",
        "`coverage_policy`, `accuracy_metrics`, `predicate_scope`, `oracle_scope`,",
        "`classical_preprocess_scope`, `retrieval_metrics`) make rows",
        "scientifically unambiguous and null rules deterministic; the plan says at least",
        "these core fields, so these necessary additions are valid. Six A3 bridge fields",
        "are required. Only the explicit `extensions` namespace permits additions.",
        "",
        "| field | type | meaning | applicability |",
        "| --- | --- | --- | --- |",
        field_table,
        "",
        "The optional `extensions` object is the only forward-extension point. All other",
        "unknown top-level fields are rejected. When present, `extensions` must be a JSON",
        "object; its contents do not alter the interpretation of the 78 required fields.",
        "",
        "## Controlled enums and statuses",
        "",
        f"- `input_model`: `{', '.join(INPUT_MODELS)}`.",
        f"- `asymptotic_family`: `{', '.join(ASYMPTOTIC_FAMILIES)}`.",
        f"- `classical_model`: `{', '.join(CLASSICAL_MODELS)}`.",
        f"- `sign_consistency`: `{', '.join(SIGN_POLICIES)}`.",
        f"- `fine_floor`: `{', '.join(FINE_FLOORS)}` (frozen A2 floor policy).",
        f"- `retrieval_task`: `{', '.join(RETRIEVAL_TASKS)}` (frozen A1/A2 tasks plus `NOT_APPLICABLE`).",
        f"- `coverage_policy`: `{', '.join(COVERAGE_POLICIES)}` (frozen A2 kappa grid; `L_min == ceil(kappa * sum(scale_weights))`).",
        "- `accuracy_metrics`: array of unique names from `precision`, `recall`, `f1_strict`,",
        "  `f1_tolerant`, `auprc`, `localisation_error`, `orientation_error`; empty selection",
        "  is legitimate for resource-only rows.",
        f"- `predicate_scope`: `{', '.join(PREDICATE_SCOPES)}` (QCWMS `Q_P_raw`/`Q_P_cache` only).",
        f"- `oracle_scope`: `{', '.join(ORACLE_SCOPES)}` (`image_oracle_calls`/`predicate_oracle_calls`).",
        f"- `classical_preprocess_scope`: `{', '.join(CLASSICAL_PREPROCESS_SCOPES)}`.",
        "- `retrieval_metrics`: array of unique names from `P_at_K`, `R_at_K`, `unique_hits`,",
        "  `duplicate_rate`; `T_K` requires all four, `T_sample` may select `unique_hits`/`duplicate_rate`",
        "  with `K_requested` null and must not select `P_at_K`/`R_at_K`, other tasks require empty.",
        f"- `boundary_policy`: exactly `{BOUNDARY_POLICIES[0]}`.",
        f"- `noise_family`: `{', '.join(NOISE_FAMILIES)}`.",
        f"- `connectivity_class`: `{', '.join(CONNECTIVITY_CLASSES)}` (provisional, see below).",
        f"- `threshold_policy`: `{', '.join(THRESHOLD_POLICIES)}` with rationals `1/32`, `1/16`, `1/8`, `1/4`.",
        f"- `status`: `{', '.join(ROW_STATUSES)}`.",
        "- `SCHEMA_EXAMPLE_ONLY` is non-claiming and carries null measurements with fixed",
        "  synthetic identifiers. `SUCCESS` means a completed row subject to conditional",
        "  measurement rules. `FAILED`, `BLOCKED`, `NOT_RUN`, and `NOT_APPLICABLE` allow",
        "  nulls for unmeasured fields but still enforce types, ranges, bindings, valid",
        "  timestamps, threshold rationals, weight families, coverage equality, and unselected-metric",
        "  nulls when fields are non-null.",
        f"- `method_id` must match `{METHOD_ID_RE.pattern}` with prefix `CLASSICAL_`,",
        "  `QUANTUM_LOGICAL_`, or `QUANTUM_TRANSPILED_`. The prefix drives SUCCESS",
        "  resource rules together with the scope discriminators; `notes` is never the",
        "  machine applicability contract. Retrieval applicability is driven by `retrieval_task`,",
        "  `K_requested`, and the `accuracy_metrics`/`retrieval_metrics` selections. QCWMS predicate",
        "  applicability is never inferred from the method being quantum: a quantum non-QCWMS",
        "  baseline (for example QHED or quantum Sobel) declares `predicate_scope` not applicable",
        "  while declaring `oracle_scope` measured.",
        "- `benchmark_toolkit_statuses` entries use statuses",
        f"  `{', '.join(TOOLKIT_STATUSES)}`.",
        "",
        "## Null and extension policy",
        "",
        "- All 78 core/discriminator/bridge keys remain present in every row. Numeric fields that are",
        "  genuinely not measured or not applicable are JSON `null`, never magic numbers",
        "  or strings such as `UNKNOWN`.",
        "- Booleans are rejected where an integer or number is required. NaN and infinity",
        "  are rejected.",
        "- `image_sha256`, hashes, identifiers, configuration arrays, discriminator fields, and",
        "  bridge fields are always non-null, except the `accuracy_metrics`/`retrieval_metrics`",
        "  selections which are arrays (possibly empty). Measurement nullability is governed by `status`,",
        "  `method_id`, `retrieval_task`, `coverage_policy`, the predicate/oracle/classical scopes,",
        "  and the accuracy/retrieval selections.",
        "- Unselected measurements must be null on every status: `PREDICATE_NOT_APPLICABLE`",
        "  requires both `Q_P` costs null; `ORACLE_NOT_APPLICABLE` requires both oracle calls null;",
        "  `CLASSICAL_PREPROCESS_NOT_APPLICABLE` requires all three classical preprocessing",
        "  fields null; any accuracy metric absent from `accuracy_metrics` must be null; any",
        "  retrieval metric absent from `retrieval_metrics` must be null; `K_requested` is non-null",
        "  exactly when `retrieval_task` is `T_K`. Selected measurements must be complete and non-null",
        "  on `SUCCESS`; on other statuses selected groups may be partially null but any",
        "  non-null value must still satisfy types, ranges, and bindings.",
        "- `retrieval_metrics` task rules apply on every status: `T_K` requires all four names,",
        "  `T_sample` must not contain `P_at_K`/`R_at_K` and may contain `unique_hits`/`duplicate_rate`,",
        "  and `T_find`/`T_component`/`T_dense`/`NOT_APPLICABLE` require an empty selection.",
        "- `extensions`, when present, must be an object. It is the sole location for",
        "  forward-compatible additions.",
        "",
        "## Cross-field invariants",
        "",
        "- `N_pixels == height * width` whenever `N_pixels` is non-null.",
        "- `M_marked <= N_pixels` whenever both are non-null.",
        "- `unique_hits <= M_marked` whenever both are non-null.",
        "- `retrieval_task == T_K` exactly when `K_requested` is non-null (every status);",
        "  non-null `K_requested` is positive; `unique_hits <= K_requested` when both are non-null.",
        "- `scale_set` is exactly `[1, ..., J]` with no duplicates.",
        "- `threshold_values` has length `J` and must equal the exact rational sequence",
        "  `ceil(p * 2^(2j-1) * (2^bit_depth - 1) / q)` for the declared `threshold_policy`",
        "  (`LAMBDA_1_32=1/32`, `LAMBDA_1_16=1/16`, `LAMBDA_1_8=1/8`, `LAMBDA_1_4=1/4`);",
        "  thresholds are therefore positive and nondecreasing by construction.",
        "- `scale_weights` has length `J` and must be exactly `UNIFORM=[1]*J` or",
        "  `COARSE_LINEAR=[1, ..., J]`; arbitrary positive vectors are rejected.",
        "- `coverage_policy` is exactly `1/2`, `3/4`, or `1` from `algorithm_spec.md`; `L_min`",
        "  must equal `ceil(kappa * sum(scale_weights))` for the selected policy (semantic equality",
        "  is authoritative; the JSON Schema carries feasible enum/range conditions). For example",
        "  `UNIFORM [1, 1]` with `1` gives `2`, and `UNIFORM [1, 1, 1]` with `1/2` gives `2`.",
        "- Precision, recall, F scores, AUPRC, P@K, R@K, and duplicate rate lie in `[0, 1]`",
        "  when non-null. Time and error metrics are nonnegative finite numbers when non-null.",
        "- Counts and resources are nonnegative integers when measured.",
        "- `Q_P_raw` and `Q_P_cache` are distinct accounted quantities; image-oracle calls",
        "  and predicate-oracle calls are distinct; classical preprocessing queries and",
        "  operations are distinct. Their A0/A2 semantics are not redefined (M-002: H/V and",
        "  compute/uncompute multiplicity behind later counts is preserved, not collapsed).",
        "- `noise_family == NONE` requires `noise_level == 0` (when non-null) and",
        "  `noise_seed is null`; noisy families require a non-null level and, for SUCCESS,",
        "  a non-null seed. `SALT_AND_PEPPER` levels must lie in `[0, 1]` when non-null.",
        "- SUCCESS retrieval rule: `retrieval_task == T_K` requires `K_requested` and all four",
        "  selected retrieval metrics non-null with a full four-name `retrieval_metrics` selection;",
        "  `T_sample` SUCCESS requires selected `unique_hits`/`duplicate_rate` non-null with `K_requested`",
        "  null and no `P_at_K`/`R_at_K` selection; other tasks require `K_requested` and all retrieval",
        "  companions null with an empty `retrieval_metrics` selection.",
        "- SUCCESS `M_marked` rule: `M_marked` is required non-null exactly when `predicate_scope` is",
        "  measured or `accuracy_metrics`/`retrieval_metrics` is non-empty; a resource-only SUCCESS row",
        "  (predicate not applicable with both selections empty) may leave `M_marked` null. Bounds apply",
        "  whenever `M_marked` is non-null.",
        "- `timestamp_utc` must be RFC 3339 UTC with terminal `Z` and valid calendar/clock",
        "  values; impossible dates or times such as month 99 or hour 99 are rejected.",
        "",
        "## SUCCESS applicability with scope discriminators",
        "",
        "- Scope discriminators and the `accuracy_metrics`/`retrieval_metrics` selections are the",
        "  machine contract; `notes` is human commentary only.",
        "- `CLASSICAL_*` SUCCESS requires `classical_preprocess_scope == CLASSICAL_PREPROCESS_MEASURED`",
        "  with all three classical fields non-null; all quantum resource fields and `shots`",
        "  must be null; `noise_model_id` must be `NOT_APPLICABLE`. Predicate, oracle, accuracy, and",
        "  retrieval groups follow their scopes/selections: `PREDICATE_MEASURED` requires both `Q_P`",
        "  costs non-null while `PREDICATE_NOT_APPLICABLE` (for example Sobel/Canny/LoG) requires both",
        "  null; `ORACLE_MEASURED` requires both oracle calls non-null while `ORACLE_NOT_APPLICABLE`",
        "  requires both null; each accuracy metric in `accuracy_metrics` must be non-null on SUCCESS",
        "  while unselected metrics must be null (empty selection is legitimate for resource-only rows);",
        "  each retrieval metric in `retrieval_metrics` must be non-null on SUCCESS while unselected",
        "  metrics must be null.",
        "- `QUANTUM_LOGICAL_*` SUCCESS requires `oracle_scope == ORACLE_MEASURED` with both oracle",
        "  calls non-null; logical qubits, clean ancillas, peak ancillas, Toffoli count, T depth, and",
        "  logical depth non-null; `cx_count` and `transpiled_depth` must be null; `noise_model_id` must",
        "  be concrete (not `NOT_APPLICABLE`); predicate costs follow `predicate_scope` (both non-null",
        "  when measured, both null for a quantum non-QCWMS baseline such as QHED or quantum Sobel);",
        "  classical preprocessing follows its scope; accuracy follows the `accuracy_metrics` selection",
        "  (empty selection gives a pure resource row, non-empty requires all selected non-null).",
        "- `QUANTUM_TRANSPILED_*` SUCCESS requires all logical fields plus `cx_count` and",
        "  `transpiled_depth` non-null, with the same oracle-measured, predicate-scope, classical-scope,",
        "  shots-optional, noise-model, accuracy-selection, and retrieval-selection rules as logical rows.",
        "- Common SUCCESS requirements: `N_pixels`, `wall_time_s`,",
        "  `noise_level`, and `blur_level` non-null, plus the conditional `M_marked` rule, the",
        "  `T_K`/`T_sample`/other retrieval rules above, and a valid `noise_seed` for noisy families.",
        "- These rules accept legitimate nulls (for example empty-accuracy resource-only rows,",
        "  non-predicate baseline `Q_P` nulls, quantum non-QCWMS `Q_P` nulls with oracle measured,",
        "  quantum classical-preprocessing nulls when not applicable, or empty-retrieval nulls when",
        "  the task has no retrieval selection) while rejecting hidden missing measurements in",
        "  successful rows.",
        "",
        "## Scientific value semantics",
        "",
        "- `noise_level` units are explicit per family and reproducible: `NONE` is exactly `0`;",
        "  `GAUSSIAN` is sigma in grayscale intensity levels (standard deviation of additive",
        "  zero-mean Gaussian noise); `POISSON` is the peak scale in grayscale levels used to map",
        "  intensities to Poisson rates (larger means less relative noise); `SALT_AND_PEPPER` is",
        "  density in `[0, 1]` (fraction of pixels replaced); `SPECKLE` is the dimensionless",
        "  standard deviation of the multiplicative component (`0` means none). No other units",
        "  are permitted.",
        "- `blur_level` is the Gaussian blur sigma in pixels on a separate axis from noise;",
        "  `0` means no blur. Rows must not record blur in any other unit.",
        "- `connectivity_class` labels (`LONG_CONTOUR`, `MEDIUM_CONTOURS`, `SHORT_FRAGMENTS`,",
        "  `ISOLATED_POINTS`, `MIXED`, `NOT_APPLICABLE`) are provisional registry-bound placeholders",
        "  pending the A6 dataset census. No quantitative connectivity thresholds are frozen in A4;",
        "  rows must not interpret these labels as measured thresholds.",
        "- `cx_count` is the CX count in the frozen A3 basis `[rz, sx, x, cx]` (two-qubit CX gates",
        "  after frozen transpilation). The accepted A3 basis contains only CX as its",
        "  two-qubit gate.",
        "- `retrieval_task` values are the frozen A1/A2 tasks: `T_find` (one marked location),",
        "  `T_sample` (samples from the search distribution), `T_K` (`K` distinct marked locations,",
        "  only with full duplicate/update cost), `T_component` (one connected component, exploratory",
        "  unless the connected-structure theorem is completed), `T_dense` (`N`-bit edge map, admits",
        "  no sublinear-output claim), or `NOT_APPLICABLE` (no retrieval task). Every speed or",
        "  resource sentence naming a task must also name its input model, asymptotic family, and",
        "  classical comparator.",
        "- `threshold_policy` rationals are exactly `LAMBDA_1_32=1/32`, `LAMBDA_1_16=1/16`,",
        "  `LAMBDA_1_8=1/8`, `LAMBDA_1_4=1/4`; integer thresholds follow the frozen A2 ceiling",
        "  formula above. `scale_weights` families are exactly `UNIFORM` and `COARSE_LINEAR`.",
        "  `coverage_policy` values are exactly `1/2`, `3/4`, and `1` with",
        "  `L_min == ceil(kappa * sum(scale_weights))` by exact integer arithmetic.",
        "  A4 records configured values but does not select an A7 operating point.",
        "",
        "## Exact A2/A3 bindings",
        "",
        f"- `predicate_spec_hash` must equal the byte SHA-256 of `{ALGORITHM_SPEC_REL}`:",
        f"  `{bindings['predicate_spec_hash']}`.",
        "- The script reads and validates the A3 record, transpilation profile, simulator",
        "  ceiling, and A3 manifest rather than hard-coding their hashes or statuses (M-003:",
        "  prose and example provenance resolve to these structured inputs). The stable record",
        "  is validated through the public A3 canonical validator and its environment hash is",
        "  recomputed rather than trusted; the profile is validated against the stable record;",
        "  the final ceiling top-level schema, method set, protocol, and environment bindings are",
        "  validated; all consumed bytes are verified through the A3 manifest.",
        f"- `environment_hash` must equal the recomputed stable A3 hash `{bindings['environment_hash']}`",
        "  shared by the record, profile, and ceiling artifacts.",
        f"- `transpilation_profile_id` comes from the A3 profile (`{bindings['transpilation_profile_id']}`);",
        f"  `transpilation_profile_sha256` is the manifest-verified byte digest `{bindings['transpilation_profile_sha256']}`.",
        f"- `simulator_ceiling_protocol_id` is `{bindings['simulator_ceiling_protocol_id']}`;",
        f"  `simulator_ceiling_sha256` is the manifest-verified byte digest `{bindings['simulator_ceiling_sha256']}`.",
        "- `benchmark_toolkit_statuses` must retain every A3 toolkit ID/status without omission",
        "  or invented success:",
        toolkit_block,
        "- In particular the mandatory BSDS status remains pinned. The current Tier-C",
        "  `NOT_SELECTED` status is retained honestly, so the current projections cannot present",
        "  Tier-C as executed while that status remains; the exact row-to-record equality binds",
        "  whatever the validated upstream statuses are, without a separate permanent A4 rule",
        "  freezing all future A3 records to today's Tier-C outcome.",
        "- Fail closed on malformed upstream schemas, hash disagreement, manifest mismatch,",
        "  duplicate toolkit IDs, missing mandatory toolkit status, a non-pinned",
        "  mandatory BSDS status, a wrapper schema or",
        "  hash-metadata mismatch, a stable-record validation failure, a profile/stable",
        "  mismatch, or a ceiling schema/method/protocol/environment mismatch.",
        "",
        "## Canonical serialization",
        "",
        "- JSON output is canonical: sorted keys, compact separators, UTF-8 without BOM,",
        "  LF-only bytes, exactly one final LF (M-001). Markdown follows the same byte contract.",
        "- Regeneration is byte-identical across repeated runs.",
        "- The manifest avoids a self-hash cycle: it hashes the three projections but never itself.",
        "- The JSON Schema embeds the validated A2/A3 digests, identifiers, and toolkit statuses",
        "  as `const` values and the scope/resource/retrieval applicability rules as Draft 2020-12",
        "  `if`/`then`/`else`/`allOf`/`not`, so a real `Draft202012Validator` rejects drifted",
        "  bindings and hidden missing measurements without relying on prose.",
        "",
        "## Validation and regeneration commands",
        "",
        "```text",
        "python -B -m unittest -v tests.test_a4_provenance_schema",
        "python -B scripts/a4_provenance_schema.py --root . --check",
        ".venv-a3\\Scripts\\python.exe -B -m unittest -v tests.test_a4_provenance_schema",
        "python -B -m unittest discover -s tests -p \"test_*.py\" -v",
        "python -B -m unittest -v tools.test_agent_workflow",
        "python -B tools/agent_workflow.py status",
        "```",
        "",
        "Regenerate with:",
        "",
        "```text",
        "python -B scripts/a4_provenance_schema.py --root .",
        "```",
        "",
        "Check read-only with:",
        "",
        "```text",
        "python -B scripts/a4_provenance_schema.py --root . --check",
        "```",
        "",
        "Checking never rewrites artifacts; any byte drift fails closed.",
        "",
        "## Downstream A5-A7/B/C/D obligations",
        "",
        "- Later runners verify drift before execution and refuse comparability on",
        "  `DRIFT_DETECTED`, missing bindings, or manifest mismatch.",
        "- Every result row carries the frozen predicate hash, stable environment hash,",
        "  profile/protocol identities and digests, honest toolkit statuses, frozen",
        "  `fine_floor`/`retrieval_task`/`coverage_policy` identity, and explicit measurement",
        "  scopes/selections.",
        "- A2 fixture trace evidence is preserved and never reinterpreted by A4 (M-004);",
        "  A4 records identity and provenance rather than re-deriving fixtures.",
        "- Threshold and weight values are recorded as configured; A4 does not select an",
        "  A7 operating point. `T_component` rows remain exploratory and `T_dense` rows admit",
        "  no sublinear-output claim.",
        "",
        "## Failure behavior",
        "",
        "- The generator fails closed with a non-zero exit and a precise message on any",
        "  upstream validation, binding, digest, status, schema, semantic, timestamp, threshold,",
        "  weight, coverage, scope, selection, or byte error.",
        "- The checker reports the first drift or validation failure without rewriting files.",
        "- Downstream code must treat a schema-valid row as well-formed provenance-bound data,",
        "  never as proof that the experiment ran or that any P1/P2/S1/S2 claim holds.",
        "",
    ]
    return "\n".join(lines) + "\n"


def generate_a4_manifest(
    schema_bytes: bytes,
    example_bytes: bytes,
    spec_bytes: bytes,
    bindings: dict[str, object],
) -> dict[str, object]:
    members = [
        {"path": SCHEMA_REL, "sha256": _sha256_bytes(schema_bytes)},
        {"path": EXAMPLE_REL, "sha256": _sha256_bytes(example_bytes)},
        {"path": SPEC_REL, "sha256": _sha256_bytes(spec_bytes)},
    ]
    members_sorted = sorted(members, key=lambda m: str(m["path"]))
    expected_order = [SCHEMA_REL, EXAMPLE_REL, SPEC_REL]
    if [m["path"] for m in members_sorted] != expected_order:
        raise ValueError("manifest members are not in sorted order")
    upstream = {
        "predicate_spec_path": bindings["predicate_spec_path"],
        "predicate_spec_hash": bindings["predicate_spec_hash"],
        "environment_hash": bindings["environment_hash"],
        "environment_record_path": bindings["environment_record_path"],
        "environment_record_sha256": bindings["environment_record_sha256"],
        "transpilation_profile_path": bindings["transpilation_profile_path"],
        "transpilation_profile_id": bindings["transpilation_profile_id"],
        "transpilation_profile_sha256": bindings["transpilation_profile_sha256"],
        "simulator_ceiling_path": bindings["simulator_ceiling_path"],
        "simulator_ceiling_protocol_id": bindings["simulator_ceiling_protocol_id"],
        "simulator_ceiling_sha256": bindings["simulator_ceiling_sha256"],
        "artifact_manifest_path": bindings["artifact_manifest_path"],
        "artifact_manifest_sha256": bindings["artifact_manifest_sha256"],
        "benchmark_toolkit_statuses": copy.deepcopy(bindings["benchmark_toolkit_statuses"]),
    }
    return {"schema": MANIFEST_SCHEMA_ID, "manifest_members": members_sorted, "upstream_bindings": upstream}


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_string(value: object, label: str, min_length: int = 1, pattern: re.Pattern[str] | None = None, enum: tuple[str, ...] | None = None) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if len(value) < min_length:
        raise ValueError(f"{label} must be non-empty")
    if pattern is not None and not pattern.fullmatch(value):
        raise ValueError(f"{label} has an invalid format: {value!r}")
    if enum is not None and value not in enum:
        raise ValueError(f"{label} has an invalid value: {value!r}")
    return value


def _check_nullable_int(value: object, label: str, minimum: int | None = None, maximum: int | None = None, allow_null: bool = True) -> int | None:
    if value is None:
        if not allow_null:
            raise ValueError(f"{label} must not be null")
        return None
    if not _is_int(value):
        raise ValueError(f"{label} must be an integer or null")
    assert isinstance(value, int)
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} is below minimum {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label} is above maximum {maximum}")
    return value


def _check_required_int(value: object, label: str, minimum: int | None = None, maximum: int | None = None) -> int:
    if value is None:
        raise ValueError(f"{label} must not be null")
    if not _is_int(value):
        raise ValueError(f"{label} must be an integer")
    assert isinstance(value, int)
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} is below minimum {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label} is above maximum {maximum}")
    return value


def _check_nullable_number(value: object, label: str, minimum: float | None = None, maximum: float | None = None, allow_null: bool = True) -> float | None:
    if value is None:
        if not allow_null:
            raise ValueError(f"{label} must not be null")
        return None
    number = _finite_number(value, label)
    if minimum is not None and number < minimum - 1e-12:
        raise ValueError(f"{label} is below minimum {minimum}")
    if maximum is not None and number > maximum + 1e-12:
        raise ValueError(f"{label} is above maximum {maximum}")
    return number


def _check_int_array(value: object, label: str, minimum: int = 1) -> list[int]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be an array")
    if len(value) == 0:
        raise ValueError(f"{label} must be non-empty")
    result: list[int] = []
    for item in value:
        if not _is_int(item):
            raise ValueError(f"{label} elements must be integers")
        assert isinstance(item, int)
        if item < minimum:
            raise ValueError(f"{label} elements must be >= {minimum}")
        result.append(item)
    return result


def validate_row_semantic(row: object, bindings: dict[str, object]) -> dict[str, object]:
    if not isinstance(row, dict):
        raise ValueError("row must be an object")
    row_map = row
    allowed = set(REQUIRED_ROW_FIELDS) | {"extensions"}
    unknown = [key for key in row_map if key not in allowed]
    if unknown:
        raise ValueError(f"unknown top-level fields are rejected: {sorted(unknown)}")
    missing = [key for key in REQUIRED_ROW_FIELDS if key not in row_map]
    if missing:
        raise ValueError(f"row is missing required fields: {missing}")
    extensions = row_map.get("extensions")
    if "extensions" in row_map and extensions is not None:
        if not isinstance(extensions, dict):
            raise ValueError("extensions must be an object when present")

    _check_string(row_map["study_version"], "study_version")
    _check_string(row_map["git_commit"], "git_commit", pattern=GIT_COMMIT_RE)
    _check_string(row_map["run_id"], "run_id")
    validate_timestamp_utc(row_map["timestamp_utc"])
    _check_string(row_map["image_id"], "image_id")
    _check_string(row_map["dataset"], "dataset")
    _check_string(row_map["split"], "split")
    _check_string(row_map["image_sha256"], "image_sha256", pattern=SHA256_RE)
    height = _check_required_int(row_map["height"], "height", minimum=1)
    width = _check_required_int(row_map["width"], "width", minimum=1)
    bit_depth = _check_required_int(row_map["bit_depth"], "bit_depth", minimum=1)
    noise_family = _check_string(row_map["noise_family"], "noise_family", enum=NOISE_FAMILIES)
    noise_level = _check_nullable_number(row_map["noise_level"], "noise_level", minimum=0)
    noise_seed = _check_nullable_int(row_map["noise_seed"], "noise_seed", minimum=0)
    blur_level = _check_nullable_number(row_map["blur_level"], "blur_level", minimum=0)
    _check_string(row_map["connectivity_class"], "connectivity_class", enum=CONNECTIVITY_CLASSES)
    _check_string(row_map["input_model"], "input_model", enum=INPUT_MODELS)
    _check_string(row_map["asymptotic_family"], "asymptotic_family", enum=ASYMPTOTIC_FAMILIES)
    _check_string(row_map["classical_model"], "classical_model", enum=CLASSICAL_MODELS)
    scale_set = _check_int_array(row_map["scale_set"], "scale_set", minimum=1)
    J = _check_required_int(row_map["J"], "J", minimum=1)
    threshold_policy = _check_string(row_map["threshold_policy"], "threshold_policy", enum=THRESHOLD_POLICIES)
    threshold_values = _check_int_array(row_map["threshold_values"], "threshold_values", minimum=1)
    L_min = _check_required_int(row_map["L_min"], "L_min", minimum=1)
    scale_weights = _check_int_array(row_map["scale_weights"], "scale_weights", minimum=1)
    _check_string(row_map["sign_consistency"], "sign_consistency", enum=SIGN_POLICIES)
    _check_string(row_map["boundary_policy"], "boundary_policy", enum=BOUNDARY_POLICIES)
    _check_string(row_map["predicate_spec_hash"], "predicate_spec_hash", pattern=SHA256_RE)
    method_id = _check_string(row_map["method_id"], "method_id", pattern=METHOD_ID_RE)
    _check_string(row_map["backend"], "backend")
    _check_string(row_map["noise_model_id"], "noise_model_id")
    shots = _check_nullable_int(row_map["shots"], "shots", minimum=1)
    N_pixels = _check_nullable_int(row_map["N_pixels"], "N_pixels", minimum=1)
    M_marked = _check_nullable_int(row_map["M_marked"], "M_marked", minimum=0)
    K_requested = _check_nullable_int(row_map["K_requested"], "K_requested", minimum=1)
    Q_P_raw = _check_nullable_int(row_map["Q_P_raw"], "Q_P_raw", minimum=0)
    Q_P_cache = _check_nullable_int(row_map["Q_P_cache"], "Q_P_cache", minimum=0)
    image_oracle_calls = _check_nullable_int(row_map["image_oracle_calls"], "image_oracle_calls", minimum=0)
    predicate_oracle_calls = _check_nullable_int(row_map["predicate_oracle_calls"], "predicate_oracle_calls", minimum=0)
    classical_preprocess_queries = _check_nullable_int(row_map["classical_preprocess_queries"], "classical_preprocess_queries", minimum=0)
    classical_preprocess_ops = _check_nullable_int(row_map["classical_preprocess_ops"], "classical_preprocess_ops", minimum=0)
    classical_peak_memory = _check_nullable_int(row_map["classical_peak_memory"], "classical_peak_memory", minimum=0)
    logical_qubits = _check_nullable_int(row_map["logical_qubits"], "logical_qubits", minimum=0)
    clean_ancillas = _check_nullable_int(row_map["clean_ancillas"], "clean_ancillas", minimum=0)
    peak_ancillas = _check_nullable_int(row_map["peak_ancillas"], "peak_ancillas", minimum=0)
    toffoli_count = _check_nullable_int(row_map["toffoli_count"], "toffoli_count", minimum=0)
    cx_count = _check_nullable_int(row_map["cx_count"], "cx_count", minimum=0)
    t_depth = _check_nullable_int(row_map["t_depth"], "t_depth", minimum=0)
    logical_depth = _check_nullable_int(row_map["logical_depth"], "logical_depth", minimum=0)
    transpiled_depth = _check_nullable_int(row_map["transpiled_depth"], "transpiled_depth", minimum=0)
    precision = _check_nullable_number(row_map["precision"], "precision", minimum=0, maximum=1)
    recall = _check_nullable_number(row_map["recall"], "recall", minimum=0, maximum=1)
    f1_strict = _check_nullable_number(row_map["f1_strict"], "f1_strict", minimum=0, maximum=1)
    f1_tolerant = _check_nullable_number(row_map["f1_tolerant"], "f1_tolerant", minimum=0, maximum=1)
    auprc = _check_nullable_number(row_map["auprc"], "auprc", minimum=0, maximum=1)
    localisation_error = _check_nullable_number(row_map["localisation_error"], "localisation_error", minimum=0)
    orientation_error = _check_nullable_number(row_map["orientation_error"], "orientation_error", minimum=0)
    P_at_K = _check_nullable_number(row_map["P_at_K"], "P_at_K", minimum=0, maximum=1)
    R_at_K = _check_nullable_number(row_map["R_at_K"], "R_at_K", minimum=0, maximum=1)
    unique_hits = _check_nullable_int(row_map["unique_hits"], "unique_hits", minimum=0)
    duplicate_rate = _check_nullable_number(row_map["duplicate_rate"], "duplicate_rate", minimum=0, maximum=1)
    wall_time_s = _check_nullable_number(row_map["wall_time_s"], "wall_time_s", minimum=0)
    status = _check_string(row_map["status"], "status", enum=ROW_STATUSES)
    _check_string(row_map["notes"], "notes")
    fine_floor = _check_string(row_map["fine_floor"], "fine_floor", enum=FINE_FLOORS)
    retrieval_task = _check_string(row_map["retrieval_task"], "retrieval_task", enum=RETRIEVAL_TASKS)
    coverage_policy = _check_string(row_map["coverage_policy"], "coverage_policy", enum=COVERAGE_POLICIES)
    accuracy_metrics = _check_string_array(row_map["accuracy_metrics"], "accuracy_metrics", ACCURACY_METRIC_NAMES)
    predicate_scope = _check_string(row_map["predicate_scope"], "predicate_scope", enum=PREDICATE_SCOPES)
    oracle_scope = _check_string(row_map["oracle_scope"], "oracle_scope", enum=ORACLE_SCOPES)
    classical_preprocess_scope = _check_string(
        row_map["classical_preprocess_scope"], "classical_preprocess_scope", enum=CLASSICAL_PREPROCESS_SCOPES
    )
    retrieval_metrics = _check_string_array(row_map["retrieval_metrics"], "retrieval_metrics", RETRIEVAL_METRIC_NAMES)
    _check_string(row_map["environment_hash"], "environment_hash", pattern=SHA256_RE)
    _check_string(row_map["transpilation_profile_id"], "transpilation_profile_id")
    _check_string(row_map["transpilation_profile_sha256"], "transpilation_profile_sha256", pattern=SHA256_RE)
    _check_string(row_map["simulator_ceiling_protocol_id"], "simulator_ceiling_protocol_id")
    _check_string(row_map["simulator_ceiling_sha256"], "simulator_ceiling_sha256", pattern=SHA256_RE)
    toolkit_statuses = row_map["benchmark_toolkit_statuses"]
    if not isinstance(toolkit_statuses, list) or len(toolkit_statuses) == 0:
        raise ValueError("benchmark_toolkit_statuses must be a non-empty array")
    seen_toolkit: set[str] = set()
    for index, entry in enumerate(toolkit_statuses):
        if not isinstance(entry, dict) or set(entry.keys()) != {"toolkit_id", "status"}:
            raise ValueError(f"benchmark_toolkit_statuses[{index}] must contain toolkit_id and status only")
        toolkit_id = entry.get("toolkit_id")
        toolkit_status = entry.get("status")
        if not isinstance(toolkit_id, str) or not toolkit_id:
            raise ValueError(f"benchmark_toolkit_statuses[{index}] has an invalid toolkit_id")
        if not isinstance(toolkit_status, str) or toolkit_status not in TOOLKIT_STATUSES:
            raise ValueError(f"benchmark_toolkit_statuses[{index}] has an invalid status")
        if toolkit_id in seen_toolkit:
            raise ValueError(f"duplicate toolkit_id in row: {toolkit_id}")
        seen_toolkit.add(toolkit_id)
    if [str(t.get("toolkit_id")) for t in toolkit_statuses] != sorted(seen_toolkit):
        raise ValueError("benchmark_toolkit_statuses must be sorted by toolkit_id")

    if scale_set != list(range(1, J + 1)):
        raise ValueError("scale_set must be the exact ordered list [1, ..., J] with no duplicates")
    if len(threshold_values) != J:
        raise ValueError("threshold_values length must equal J")
    if any(threshold_values[i] > threshold_values[i + 1] for i in range(len(threshold_values) - 1)):
        raise ValueError("threshold_values must be nondecreasing")
    expected_thresholds = expected_threshold_values(threshold_policy, J, bit_depth)
    if threshold_values != expected_thresholds:
        raise ValueError(
            f"threshold_values {threshold_values} do not equal the frozen rational sequence {expected_thresholds} "
            f"for {threshold_policy} with bit_depth {bit_depth}"
        )
    if len(scale_weights) != J:
        raise ValueError("scale_weights length must equal J")
    if not is_allowed_weight_vector(scale_weights, J):
        raise ValueError("scale_weights must be exactly UNIFORM=[1]*J or COARSE_LINEAR=[1, ..., J]")
    expected_l_min = expected_L_min(coverage_policy, scale_weights)
    if L_min != expected_l_min:
        raise ValueError(
            f"L_min {L_min} does not equal ceil(kappa * sum(scale_weights))={expected_l_min} "
            f"for coverage_policy {coverage_policy!r} with weights {scale_weights}"
        )
    if N_pixels is not None and N_pixels != height * width:
        raise ValueError("N_pixels must equal height * width")
    if M_marked is not None and N_pixels is not None and M_marked > N_pixels:
        raise ValueError("M_marked must not exceed N_pixels")
    if unique_hits is not None and M_marked is not None and unique_hits > M_marked:
        raise ValueError("unique_hits must not exceed M_marked")
    if K_requested is not None and unique_hits is not None and unique_hits > K_requested:
        raise ValueError("unique_hits must not exceed K_requested")
    if noise_family == "NONE":
        if noise_seed is not None:
            raise ValueError("noise_seed must be null when noise_family is NONE")
        if noise_level is not None and float(noise_level) != 0.0:
            raise ValueError("noise_level must be 0 when noise_family is NONE")
    else:
        if noise_seed is not None and (not _is_int(noise_seed) or int(noise_seed) < 0):
            raise ValueError("noise_seed must be a nonnegative integer or null")
    if noise_family == "SALT_AND_PEPPER" and noise_level is not None:
        level_float = float(noise_level)
        if level_float < -1e-12 or level_float > 1.0 + 1e-12:
            raise ValueError("SALT_AND_PEPPER noise_level must lie in [0, 1]")
    _ = fine_floor

    expected_predicate = str(bindings["predicate_spec_hash"])
    if str(row_map["predicate_spec_hash"]) != expected_predicate:
        raise ValueError("predicate_spec_hash does not match the validated A2 digest")
    if str(row_map["environment_hash"]) != str(bindings["environment_hash"]):
        raise ValueError("environment_hash does not match the validated A3 hash")
    if str(row_map["transpilation_profile_id"]) != str(bindings["transpilation_profile_id"]):
        raise ValueError("transpilation_profile_id does not match the A3 profile")
    if str(row_map["transpilation_profile_sha256"]) != str(bindings["transpilation_profile_sha256"]):
        raise ValueError("transpilation_profile_sha256 does not match the manifest-verified digest")
    if str(row_map["simulator_ceiling_protocol_id"]) != str(bindings["simulator_ceiling_protocol_id"]):
        raise ValueError("simulator_ceiling_protocol_id does not match the A3 ceiling protocol")
    if str(row_map["simulator_ceiling_sha256"]) != str(bindings["simulator_ceiling_sha256"]):
        raise ValueError("simulator_ceiling_sha256 does not match the manifest-verified digest")
    expected_toolkits = bindings["benchmark_toolkit_statuses"]
    if not isinstance(expected_toolkits, list):
        raise ValueError("bindings benchmark_toolkit_statuses must be a list")
    expected_pairs = sorted(
        [(str(t.get("toolkit_id")), str(t.get("status"))) for t in expected_toolkits if isinstance(t, dict)]
    )
    actual_pairs = sorted(
        [(str(t.get("toolkit_id")), str(t.get("status"))) for t in toolkit_statuses if isinstance(t, dict)]
    )
    if actual_pairs != expected_pairs:
        raise ValueError("benchmark_toolkit_statuses must retain every A3 toolkit ID/status without omission or invented success")
    # Finding 12: exact equality above already binds the current Tier-C status
    # (NOT_SELECTED) so present rows cannot claim Tier-C execution; no separate
    # permanent reject is applied, allowing a future legitimate upstream status
    # change to bind exactly.

    is_classical = method_id.startswith("CLASSICAL_")
    is_logical = method_id.startswith("QUANTUM_LOGICAL_")
    is_transpiled = method_id.startswith("QUANTUM_TRANSPILED_")
    if not (is_classical or is_logical or is_transpiled):
        raise ValueError("method_id must use a registered category prefix")

    predicate_costs = (Q_P_raw, Q_P_cache)
    oracle_costs = (image_oracle_calls, predicate_oracle_calls)
    accuracy_map: dict[str, float | None] = {
        "precision": precision,
        "recall": recall,
        "f1_strict": f1_strict,
        "f1_tolerant": f1_tolerant,
        "auprc": auprc,
        "localisation_error": localisation_error,
        "orientation_error": orientation_error,
    }
    classical_values = (classical_preprocess_queries, classical_preprocess_ops, classical_peak_memory)
    retrieval_map: dict[str, object] = {
        "P_at_K": P_at_K,
        "R_at_K": R_at_K,
        "unique_hits": unique_hits,
        "duplicate_rate": duplicate_rate,
    }

    if predicate_scope == "PREDICATE_NOT_APPLICABLE":
        if any(value is not None for value in predicate_costs):
            raise ValueError("PREDICATE_NOT_APPLICABLE requires both Q_P costs null")
    if oracle_scope == "ORACLE_NOT_APPLICABLE":
        if any(value is not None for value in oracle_costs):
            raise ValueError("ORACLE_NOT_APPLICABLE requires both oracle calls null")
    if is_classical and classical_preprocess_scope != "CLASSICAL_PREPROCESS_MEASURED":
        raise ValueError("CLASSICAL_ rows require classical_preprocess_scope CLASSICAL_PREPROCESS_MEASURED")
    if classical_preprocess_scope == "CLASSICAL_PREPROCESS_NOT_APPLICABLE":
        if any(value is not None for value in classical_values):
            raise ValueError("CLASSICAL_PREPROCESS_NOT_APPLICABLE requires all classical preprocessing fields null")
    for _name, _value in accuracy_map.items():
        if _name not in accuracy_metrics and _value is not None:
            raise ValueError(f"accuracy metric {_name} must be null when absent from accuracy_metrics")
    for _name, _value in retrieval_map.items():
        if _name not in retrieval_metrics and _value is not None:
            raise ValueError(f"retrieval metric {_name} must be null when absent from retrieval_metrics")

    if retrieval_task == "T_K":
        if K_requested is None:
            raise ValueError("retrieval_task T_K requires K_requested non-null")
        if set(retrieval_metrics) != set(RETRIEVAL_METRIC_NAMES):
            raise ValueError("retrieval_task T_K requires retrieval_metrics to contain all four names")
    else:
        if K_requested is not None:
            raise ValueError("non-T_K retrieval_task requires K_requested null")
    if retrieval_task == "T_sample":
        if "P_at_K" in retrieval_metrics or "R_at_K" in retrieval_metrics:
            raise ValueError("T_sample must not select P_at_K or R_at_K")
    if retrieval_task in ("T_find", "T_component", "T_dense", "NOT_APPLICABLE"):
        if len(retrieval_metrics) != 0:
            raise ValueError(f"retrieval_task {retrieval_task} requires an empty retrieval_metrics selection")

    if status == "SUCCESS":
        if not (is_classical or is_logical or is_transpiled):
            raise ValueError("SUCCESS method_id must use a registered category prefix")
        for label, value in (
            ("N_pixels", N_pixels),
            ("wall_time_s", wall_time_s),
            ("noise_level", noise_level),
            ("blur_level", blur_level),
        ):
            if value is None:
                raise ValueError(f"SUCCESS row must not hide {label} behind null")
        marked_relevant = (
            predicate_scope == "PREDICATE_MEASURED"
            or len(accuracy_metrics) > 0
            or len(retrieval_metrics) > 0
        )
        if marked_relevant and M_marked is None:
            raise ValueError("SUCCESS row with measured predicate/accuracy/retrieval must not hide M_marked behind null")
        if noise_family != "NONE" and noise_seed is None:
            raise ValueError("SUCCESS row with a noisy family must carry a noise_seed")
        if predicate_scope == "PREDICATE_MEASURED":
            for label, value in (
                ("Q_P_raw", Q_P_raw),
                ("Q_P_cache", Q_P_cache),
            ):
                if value is None:
                    raise ValueError(f"SUCCESS row with PREDICATE_MEASURED must not hide {label} behind null")
        if oracle_scope == "ORACLE_MEASURED":
            for label, value in (
                ("image_oracle_calls", image_oracle_calls),
                ("predicate_oracle_calls", predicate_oracle_calls),
            ):
                if value is None:
                    raise ValueError(f"SUCCESS row with ORACLE_MEASURED must not hide {label} behind null")
        for _name in accuracy_metrics:
            if accuracy_map[_name] is None:
                raise ValueError(f"SUCCESS row selecting accuracy metric {_name} must not hide it behind null")
        if classical_preprocess_scope == "CLASSICAL_PREPROCESS_MEASURED":
            for label, value in (
                ("classical_preprocess_queries", classical_preprocess_queries),
                ("classical_preprocess_ops", classical_preprocess_ops),
                ("classical_peak_memory", classical_peak_memory),
            ):
                if value is None:
                    raise ValueError(f"SUCCESS row with CLASSICAL_PREPROCESS_MEASURED must not hide {label} behind null")
        for _name in retrieval_metrics:
            if retrieval_map[_name] is None:
                raise ValueError(f"SUCCESS row selecting retrieval metric {_name} must not hide it behind null")
        if retrieval_task == "T_K":
            if K_requested is None:
                raise ValueError("SUCCESS T_K row requires K_requested non-null")
        else:
            if K_requested is not None:
                raise ValueError("SUCCESS non-T_K row requires K_requested null")
        if is_classical:
            for label, value in (
                ("logical_qubits", logical_qubits),
                ("clean_ancillas", clean_ancillas),
                ("peak_ancillas", peak_ancillas),
                ("toffoli_count", toffoli_count),
                ("cx_count", cx_count),
                ("t_depth", t_depth),
                ("logical_depth", logical_depth),
                ("transpiled_depth", transpiled_depth),
                ("shots", shots),
            ):
                if value is not None:
                    raise ValueError(f"CLASSICAL SUCCESS row must not claim quantum field {label}")
            if str(row_map["noise_model_id"]) != "NOT_APPLICABLE":
                raise ValueError("CLASSICAL SUCCESS noise_model_id must be NOT_APPLICABLE")
        elif is_logical:
            if oracle_scope != "ORACLE_MEASURED":
                raise ValueError("QUANTUM_LOGICAL SUCCESS row requires oracle_scope ORACLE_MEASURED")
            for label, value in (
                ("logical_qubits", logical_qubits),
                ("clean_ancillas", clean_ancillas),
                ("peak_ancillas", peak_ancillas),
                ("toffoli_count", toffoli_count),
                ("t_depth", t_depth),
                ("logical_depth", logical_depth),
            ):
                if value is None:
                    raise ValueError(f"QUANTUM_LOGICAL SUCCESS row must not hide {label} behind null")
            for label, value in (("cx_count", cx_count), ("transpiled_depth", transpiled_depth)):
                if value is not None:
                    raise ValueError(f"QUANTUM_LOGICAL SUCCESS row must not claim transpiled field {label}")
            if str(row_map["noise_model_id"]) == "NOT_APPLICABLE":
                raise ValueError("quantum SUCCESS noise_model_id must be concrete, not NOT_APPLICABLE")
        else:
            if oracle_scope != "ORACLE_MEASURED":
                raise ValueError("QUANTUM_TRANSPILED SUCCESS row requires oracle_scope ORACLE_MEASURED")
            for label, value in (
                ("logical_qubits", logical_qubits),
                ("clean_ancillas", clean_ancillas),
                ("peak_ancillas", peak_ancillas),
                ("toffoli_count", toffoli_count),
                ("cx_count", cx_count),
                ("t_depth", t_depth),
                ("logical_depth", logical_depth),
                ("transpiled_depth", transpiled_depth),
            ):
                if value is None:
                    raise ValueError(f"QUANTUM_TRANSPILED SUCCESS row must not hide {label} behind null")
            if str(row_map["noise_model_id"]) == "NOT_APPLICABLE":
                raise ValueError("quantum SUCCESS noise_model_id must be concrete, not NOT_APPLICABLE")
    return row_map


def _schema_type_matches(value: object, declared: object) -> bool:
    if isinstance(declared, str):
        declared_list = [declared]
    else:
        declared_list = list(declared)  # type: ignore[arg-type]
    for kind in declared_list:
        if kind == "null" and value is None:
            return True
        if kind == "string" and isinstance(value, str):
            return True
        if kind == "integer" and _is_int(value):
            return True
        if kind == "number" and (isinstance(value, float) or _is_int(value)):
            if isinstance(value, float) and not math.isfinite(value):
                continue
            return True
        if kind == "array" and isinstance(value, list):
            return True
        if kind == "object" and isinstance(value, dict):
            return True
    return False


def validate_against_json_schema(row: object, schema: object) -> None:
    schema_map = _require_mapping(schema, "JSON Schema")
    if schema_map.get("$id") != SCHEMA_ID:
        raise ValueError("JSON Schema $id must be A4_RESULT_ROW_V1")
    if schema_map.get("$schema") != JSON_SCHEMA_DRAFT:
        raise ValueError("JSON Schema draft must be 2020-12")
    required = schema_map.get("required")
    properties = schema_map.get("properties")
    if not isinstance(required, list) or not isinstance(properties, dict):
        raise ValueError("JSON Schema must declare required and properties")
    if sorted(str(v) for v in required) != sorted(REQUIRED_ROW_FIELDS):
        raise ValueError("JSON Schema required fields must be exactly the 78 core/discriminator/bridge fields")
    if schema_map.get("additionalProperties") is not False:
        raise ValueError("JSON Schema must reject additional properties")
    if "allOf" not in schema_map or not isinstance(schema_map.get("allOf"), list) or len(schema_map["allOf"]) == 0:  # type: ignore[union-attr]
        raise ValueError("JSON Schema must carry binding-aware allOf applicability rules")
    if not isinstance(row, dict):
        raise ValueError("row must be an object")
    for key in row:
        if key != "extensions" and key not in properties:
            raise ValueError(f"row has an unknown field: {key}")
    for key in REQUIRED_ROW_FIELDS:
        if key not in row:
            raise ValueError(f"row is missing required field: {key}")
    for key, declaration in properties.items():
        if not isinstance(declaration, dict):
            raise ValueError(f"schema property {key} must be an object")
        if key not in row and key == "extensions":
            continue
        if key not in row:
            continue
        value = row[key]
        declared_type = declaration.get("type")
        if not _schema_type_matches(value, declared_type):
            raise ValueError(f"field {key} has an invalid JSON type")
        if value is None:
            continue
        if declaration.get("const") is not None and value != declaration.get("const"):
            raise ValueError(f"field {key} violates its const binding")
        if declaration.get("enum") is not None:
            allowed_enum = declaration.get("enum")
            if not isinstance(allowed_enum, list) or value not in allowed_enum:
                raise ValueError(f"field {key} violates its enum")
        if isinstance(value, str) and declaration.get("pattern") is not None:
            pattern_text = str(declaration.get("pattern"))
            if not re.fullmatch(pattern_text, value):
                raise ValueError(f"field {key} violates its pattern")
        if isinstance(value, str) and declaration.get("minLength") is not None:
            minimum_length = int(str(declaration.get("minLength")) if not isinstance(declaration.get("minLength"), int) else declaration.get("minLength"))  # type: ignore[arg-type]
            if len(value) < minimum_length:
                raise ValueError(f"field {key} violates minLength")
        if (_is_int(value) or isinstance(value, float)) and declaration.get("minimum") is not None:
            minimum_value = float(str(declaration.get("minimum")))
            actual = float(value)  # type: ignore[arg-type]
            if actual < minimum_value - 1e-12:
                raise ValueError(f"field {key} is below minimum")
        if (_is_int(value) or isinstance(value, float)) and declaration.get("maximum") is not None:
            maximum_value = float(str(declaration.get("maximum")))
            actual = float(value)  # type: ignore[arg-type]
            if actual > maximum_value + 1e-12:
                raise ValueError(f"field {key} is above maximum")
        if isinstance(value, list) and declaration.get("minItems") is not None:
            if len(value) < int(declaration.get("minItems")):  # type: ignore[arg-type]
                raise ValueError(f"field {key} violates minItems")
        if isinstance(value, list) and declaration.get("uniqueItems") is True:
            if len(set(json.dumps(v, sort_keys=True) for v in value)) != len(value):
                raise ValueError(f"field {key} violates uniqueItems")
        if isinstance(value, list) and isinstance(declaration.get("items"), dict):
            item_decl = declaration.get("items")
            assert isinstance(item_decl, dict)
            for item in value:
                if not _schema_type_matches(item, item_decl.get("type")):
                    raise ValueError(f"field {key} has an invalid item type")
                if _is_int(item) and item_decl.get("minimum") is not None:
                    if int(item) < int(item_decl.get("minimum")):  # type: ignore[arg-type]
                        raise ValueError(f"field {key} has an item below minimum")
        if key == "benchmark_toolkit_statuses" and isinstance(value, list):
            seen: set[str] = set()
            for entry in value:
                if not isinstance(entry, dict) or set(entry.keys()) != {"toolkit_id", "status"}:
                    raise ValueError("benchmark_toolkit_statuses entries must contain toolkit_id and status only")
                toolkit_id = entry.get("toolkit_id")
                if toolkit_id in seen:
                    raise ValueError("duplicate toolkit_id in benchmark_toolkit_statuses")
                seen.add(str(toolkit_id))
            if declaration.get("const") is not None and value != declaration.get("const"):
                raise ValueError("benchmark_toolkit_statuses violate the A3 const binding")


def generate_all_bytes(root: Path) -> dict[str, bytes]:
    bindings = load_upstream_bindings(root)
    schema = build_result_row_schema(bindings)
    example = build_example_row(bindings)
    validate_against_json_schema(example, schema)
    validate_row_semantic(example, bindings)
    spec_text = build_provenance_spec(bindings)
    schema_bytes = serialize_json_lf(schema)
    example_bytes = serialize_json_lf(example)
    if spec_text.count("\r") > 0:
        raise ValueError("generated spec contains a carriage return")
    spec_bytes = (spec_text.rstrip("\n") + "\n").encode("utf-8")
    assert_lf_bytes(spec_bytes)
    manifest = generate_a4_manifest(schema_bytes, example_bytes, spec_bytes, bindings)
    manifest_bytes = serialize_json_lf(manifest)
    return {
        SCHEMA_REL: schema_bytes,
        EXAMPLE_REL: example_bytes,
        SPEC_REL: spec_bytes,
        MANIFEST_REL: manifest_bytes,
    }


def write_all(root: Path) -> dict[str, str]:
    payloads = generate_all_bytes(root)
    digests: dict[str, str] = {}
    for rel, data in payloads.items():
        target = Path(root) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as handle:
            handle.write(data)
        digests[rel] = _sha256_bytes(data)
    return digests


def check_all(root: Path) -> None:
    root = Path(root)
    expected = generate_all_bytes(root)
    for rel, wanted in expected.items():
        actual_path = root / rel
        if not actual_path.is_file() or actual_path.is_dir():
            raise ValueError(f"generated file is missing: {rel}")
        actual = actual_path.read_bytes()
        assert_lf_bytes(actual)
        if actual != wanted:
            raise ValueError(f"drift detected in {rel}: file bytes differ from deterministic generation")
    bindings = load_upstream_bindings(root)
    schema = _load_json(root / SCHEMA_REL)
    example = _load_json(root / EXAMPLE_REL)
    manifest_raw = _require_mapping(_load_json(root / MANIFEST_REL), "a4 manifest")
    if manifest_raw.get("schema") != MANIFEST_SCHEMA_ID:
        raise ValueError("a4 manifest schema must be A4_ARTIFACT_MANIFEST_V1")
    members = manifest_raw.get("manifest_members")
    if not isinstance(members, list) or len(members) != 3:
        raise ValueError("a4 manifest must contain exactly the three projections")
    if [str(m.get("path")) for m in members if isinstance(m, dict)] != [SCHEMA_REL, EXAMPLE_REL, SPEC_REL]:
        raise ValueError("a4 manifest members must be sorted and exactly the three projections")
    for member in members:
        if not isinstance(member, dict) or set(member.keys()) != {"path", "sha256"}:
            raise ValueError("a4 manifest member must contain path and sha256 only")
        rel = str(member["path"])
        digest = str(member["sha256"])
        if not SHA256_RE.fullmatch(digest):
            raise ValueError(f"a4 manifest digest for {rel} is invalid")
        if _sha256_file(root / rel) != digest:
            raise ValueError(f"a4 manifest digest mismatch for {rel}")
    upstream = manifest_raw.get("upstream_bindings")
    if not isinstance(upstream, dict):
        raise ValueError("a4 manifest must record upstream_bindings")
    for key in (
        "predicate_spec_hash",
        "environment_hash",
        "transpilation_profile_sha256",
        "simulator_ceiling_sha256",
    ):
        if str(upstream.get(key)) != str(bindings[key]):
            raise ValueError(f"a4 manifest upstream binding drift in {key}")
    validate_against_json_schema(example, schema)
    validate_row_semantic(example, bindings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic A4 provenance schema generator and checker.")
    parser.add_argument("--root", default=".", help="Repository root (default: .).")
    parser.add_argument("--check", action="store_true", help="Read-only drift check; never rewrites artifacts.")
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        if args.check:
            check_all(root)
            print("A4_CHECK_PASS")
        else:
            digests = write_all(root)
            for rel in (SCHEMA_REL, EXAMPLE_REL, SPEC_REL, MANIFEST_REL):
                print(f"WROTE {rel} sha256={digests[rel]}")
            print("A4_GENERATE_PASS")
    except ValueError as exc:
        print(f"A4_FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
