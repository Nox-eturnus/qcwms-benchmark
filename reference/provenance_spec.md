# A4 QCWMS Provenance Specification

This projection is generated from the validated A2/A3 bindings by
`scripts/a4_provenance_schema.py`. It is deterministic UTF-8 with LF line endings.
Do not edit it by hand; regeneration must be byte-identical (M-001).

## Authority and version

- Schema ID: `A4_RESULT_ROW_V1`
- JSON Schema draft: `2020-12` (`https://json-schema.org/draft/2020-12/schema`)
- Manifest schema: `A4_ARTIFACT_MANIFEST_V1`
- Phase: `A4 — Provenance schema (THEORY)`
- Required row fields: `78` (`64` plan-listed core + `8` A2/task/applicability discriminators + `6` A3 bridge).
- Predicate binding path: `algorithm_spec.md`
- Predicate SHA-256: `2e9c7eb28185d9d3c109eb1faeb616bfeb228ae97dcde1417a7e4bd2ae126651`
- Environment hash: `5185a2100afe49af355d72cd6d2b25943de8ceed7279dffc09a155bae7b753b9`
- Transpilation profile: `A3_CPU_SYNTHETIC_LINE32_V1`
- Transpilation profile SHA-256: `0321e52cfdc105eb0835f990c38ad8075c5b89bb63ca705a51ac695e30e62863`
- Simulator ceiling protocol: `A3_CEILING_4GIB_CAP_2GIB_RESERVE_V1`
- Simulator ceiling SHA-256: `9dcbb7803f73a6aae4ac59636d153821f3ff686539341501f8fedf975bbd353c`
- Environment record: `artifacts/a3_environment_record.json` (`d87391f2f7d052ca786ff9bd9825a60c4d9286e2060698ed169831eb1fbf3a9c`)
- A3 manifest: `artifacts/a3_artifact_manifest.json` (`1ae3d610371a95b86b0976d88bbd6d87db2eb5394c9b786cae8fb0ed7c428eeb`)
- Upstream `algorithm_spec.md`, all A0-A3 files, the research plan, governance files,
  hooks, and existing tests are immutable inputs. This phase is THEORY/schema only.

## Purpose and non-claims

- Every later empirical or resource result row uses this contract without changing
  the frozen A2 mathematics or the accepted A3 environment boundary.
- The script is the generation implementation; the generated JSON Schema is the
  machine-readable row contract; this document is the synchronized human-readable
  projection. The checker detects drift among them.
- This is a THEORY/schema phase. It does not run an experiment, select a dataset
  split or A7 operating point, choose a new threshold, report benchmark performance,
  or make a publication or scientific claim.
- The example row uses an A2-registered legal predicate configuration (J=2,
  LAMBDA_1_8 with thresholds [64, 255], UNIFORM weights [1, 1], coverage `1` with L_min=2,
  ANCHOR_FINE, fine floor OFF) only as a schema illustration. It does not claim A7 selection.
- A schema-valid row is not evidence that an experiment ran or that a scientific
  claim is true. Validity means the row is well-formed and provenance-bound, not
  that the measurement is correct or the claim is supported.

## Canonical synthetic example image

- The deterministic example binds `image_sha256` to canonical synthetic bytes
  `bytes(range(64))` interpreted as an 8x8 row-major grayscale image with
  height 8, width 8, and bit depth 8.
- Canonical digest: `fdeab9acf3710362bd2658cdc9a29e8f9c757fcf9811603a8c447cd1d9151108`.
- No fictional image hash is invented; the script generates and validates these bytes.
- Fixed synthetic identifiers and timestamp are used for the example only and
  must not be mistaken for an executed run.

## Core, discriminator, and bridge fields

All 64 plan-listed core fields use the exact spellings below. Eight required
A2/task/applicability discriminator fields (`fine_floor`, `retrieval_task`,
`coverage_policy`, `accuracy_metrics`, `predicate_scope`, `oracle_scope`,
`classical_preprocess_scope`, `retrieval_metrics`) make rows
scientifically unambiguous and null rules deterministic; the plan says at least
these core fields, so these necessary additions are valid. Six A3 bridge fields
are required. Only the explicit `extensions` namespace permits additions.

| field | type | meaning | applicability |
| --- | --- | --- | --- |
| `study_version` | string, non-empty | Study version label for the result row. | Always required, non-null. |
| `git_commit` | string: 40-hex or LOCAL_NO_GIT | Repository commit or honest LOCAL_NO_GIT inherited from A3. | Always required, non-null. |
| `run_id` | string, non-empty | Deterministic run identifier assigned by the runner. | Always required, non-null. |
| `timestamp_utc` | string: RFC 3339 UTC with terminal Z | UTC timestamp of the run; calendar and clock values must be valid. | Always required, non-null; impossible dates or times are rejected. |
| `image_id` | string, non-empty | Image identifier within the declared dataset and split. | Always required, non-null. |
| `dataset` | string, non-empty | Dataset identifier (for example TIER_S_SYNTHETIC or BSDS500). | Always required, non-null. |
| `split` | string, non-empty | Dataset split label (for example EXAMPLE, development, or held-out). | Always required, non-null. |
| `image_sha256` | string: lowercase 64-hex | SHA-256 of the exact input image bytes. | Always required, non-null; the example binds the canonical synthetic digest. |
| `height` | integer >= 1 | Image height in pixels. | Always required, non-null. |
| `width` | integer >= 1 | Image width in pixels. | Always required, non-null. |
| `bit_depth` | integer >= 1 | Registered grayscale bit depth. | Always required, non-null; enters the threshold rational with peak (2^bit_depth - 1). |
| `noise_family` | enum: NONE, GAUSSIAN, POISSON, SALT_AND_PEPPER, SPECKLE | Controlled image-noise family. | Always required, non-null. |
| `noise_level` | number >= 0 or null; SALT_AND_PEPPER in [0, 1] | Noise level with explicit per-family units: NONE is 0 (no noise); GAUSSIAN is sigma in grayscale intensity levels (std of additive zero-mean Gaussian); POISSON is the peak scale in grayscale levels mapping intensities to Poisson rates (larger means less relative noise); SALT_AND_PEPPER is density in [0, 1] (fraction of pixels replaced); SPECKLE is dimensionless std of the multiplicative component (0 means none). | SUCCESS requires non-null; NONE requires 0; SALT_AND_PEPPER non-null must lie in [0, 1]. |
| `noise_seed` | integer >= 0 or null | Deterministic noise seed. | NONE requires null; noisy SUCCESS requires non-null; otherwise null means not measured. |
| `blur_level` | number >= 0 or null | Gaussian blur sigma in pixels on a separate axis from noise; 0 means no blur. | SUCCESS requires non-null; otherwise null means not measured. |
| `connectivity_class` | enum: LONG_CONTOUR, MEDIUM_CONTOURS, SHORT_FRAGMENTS, ISOLATED_POINTS, MIXED, NOT_APPLICABLE | Marked-set connectivity label; provisional registry-bound placeholder pending the A6 dataset census with no frozen quantitative thresholds. | Always required, non-null; must not be interpreted as a measured threshold. |
| `input_model` | enum: IM-0, IM-1, IM-2, IM-3 | Frozen A1/A2 input model label. | Always required, non-null; records the configured model without selecting it. |
| `asymptotic_family` | enum: AF-1, AF-2, AF-3 | Frozen asymptotic image family label. | Always required, non-null. |
| `classical_model` | enum: C-BB, C-RAM, C-STREAM, NOT_APPLICABLE | Classical comparator model label. | Always required, non-null. |
| `scale_set` | array of integers, exact [1, ..., J] | Ordered dyadic scale list. | Always required, non-null; must equal [1, ..., J] with no duplicates. |
| `J` | integer >= 1 | Largest registered scale count. | Always required, non-null. |
| `threshold_policy` | enum: LAMBDA_1_32, LAMBDA_1_16, LAMBDA_1_8, LAMBDA_1_4 | Registered scale-normalized threshold policy lambda=p/q. | Always required, non-null; records configured policy without selecting an A7 point. |
| `threshold_values` | array of integers >= 1, length J, nondecreasing, exactly ceil(p*2^(2j-1)*(2^bit_depth-1)/q) | Integer thresholds per scale derived from the policy rational and bit depth. | Always required, non-null; mismatched sequences are rejected. |
| `L_min` | integer >= 1, exactly ceil(kappa * sum(scale_weights)) | Cross-scale score threshold bound to the frozen A2 coverage grid. | Always required, non-null; must equal the coverage-policy equality. |
| `scale_weights` | array of integers >= 1, length J, exactly UNIFORM or COARSE_LINEAR | Positive integer scale weights; UNIFORM is [1]*J and COARSE_LINEAR is [1, ..., J]. | Always required, non-null; arbitrary positive vectors are rejected. |
| `sign_consistency` | enum: OFF, ANCHOR_FINE | Frozen sign-consistency policy. | Always required, non-null. |
| `boundary_policy` | enum: EDGE_INCLUSIVE_SYMMETRIC_REFLECTION | Frozen reflection/boundary convention. | Always required, non-null; exactly this value. |
| `predicate_spec_hash` | string: lowercase 64-hex | Byte SHA-256 of algorithm_spec.md. | Always required, non-null; must equal the validated A2 digest. |
| `method_id` | string: CLASSICAL_*, QUANTUM_LOGICAL_*, QUANTUM_TRANSPILED_* | Method identity with category prefix. | Always required, non-null; prefix drives SUCCESS resource rules with the scope discriminators. |
| `backend` | string, non-empty | Execution backend label (for example CLASSICAL_NUMPY or AER_STATEVECTOR). | Always required, non-null. |
| `shots` | integer >= 1 or null | Finite-shot budget where applicable. | CLASSICAL SUCCESS requires null; quantum rows allow null (exact) or positive (shot-based). |
| `noise_model_id` | string, non-empty | Noise-model identity. | CLASSICAL requires NOT_APPLICABLE on SUCCESS; quantum requires a concrete model such as IDEAL. |
| `N_pixels` | integer >= 1 or null | Total pixel count; must equal height * width when non-null. | SUCCESS requires non-null. |
| `M_marked` | integer >= 0 or null | Number of marked locations; <= N_pixels when both non-null. | SUCCESS requires non-null exactly when predicate_scope is MEASURED or accuracy_metrics/retrieval_metrics is non-empty; resource-only SUCCESS may leave it null. |
| `K_requested` | integer >= 1 or null | Requested distinct outputs; non-null exactly when retrieval_task is T_K. | Every status: T_K exactly when K is non-null. |
| `Q_P_raw` | integer >= 0 or null | Predicate image-query cost without intra-predicate caching. | Governed by predicate_scope only; raw/cache paths stay distinct (M-002). |
| `Q_P_cache` | integer >= 0 or null | Predicate image-query cost with reversible reuse/caching. | Governed by predicate_scope only; raw/cache paths stay distinct (M-002). |
| `image_oracle_calls` | integer >= 0 or null | Total image-oracle call count. | Governed by oracle_scope only; distinct from predicate-oracle calls. |
| `predicate_oracle_calls` | integer >= 0 or null | Total predicate-oracle call count. | Governed by oracle_scope only; distinct from image-oracle calls. |
| `classical_preprocess_queries` | integer >= 0 or null | Classical preprocessing query cost. | Governed by classical_preprocess_scope; distinct from operations. |
| `classical_preprocess_ops` | integer >= 0 or null | Classical preprocessing operation cost. | Governed by classical_preprocess_scope; distinct from queries. |
| `classical_peak_memory` | integer >= 0 or null | Classical peak memory in bytes. | Governed by classical_preprocess_scope. |
| `logical_qubits` | integer >= 0 or null | Logical qubit count. | CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null. |
| `clean_ancillas` | integer >= 0 or null | Clean ancilla count. | CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null. |
| `peak_ancillas` | integer >= 0 or null | Peak ancilla width. | CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null. |
| `toffoli_count` | integer >= 0 or null | Toffoli count. | CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null. |
| `cx_count` | integer >= 0 or null | CX count in the frozen A3 basis [rz, sx, x, cx]; two-qubit CX gates after frozen transpilation. | CLASSICAL and LOGICAL SUCCESS require null; TRANSPILED SUCCESS requires non-null. |
| `t_depth` | integer >= 0 or null | T depth. | CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null. |
| `logical_depth` | integer >= 0 or null | Logical depth (resource-count view, no scheduler). | CLASSICAL SUCCESS requires null; quantum SUCCESS requires non-null. |
| `transpiled_depth` | integer >= 0 or null | Routed/transpiled depth. | CLASSICAL and LOGICAL SUCCESS require null; TRANSPILED SUCCESS requires non-null. |
| `precision` | number in [0, 1] or null | Detection precision. | Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null. |
| `recall` | number in [0, 1] or null | Detection recall. | Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null. |
| `f1_strict` | number in [0, 1] or null | Strict F1. | Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null. |
| `f1_tolerant` | number in [0, 1] or null | Tolerant F1. | Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null. |
| `auprc` | number in [0, 1] or null | Area under the precision-recall curve. | Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null. |
| `localisation_error` | number >= 0 or null | Localisation error in pixels. | Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null. |
| `orientation_error` | number >= 0 or null | Orientation error in degrees. | Governed by accuracy_metrics selection; selected SUCCESS non-null, unselected null. |
| `P_at_K` | number in [0, 1] or null | Precision at K. | Governed by retrieval_metrics selection; T_K SUCCESS requires all four retrieval metrics. |
| `R_at_K` | number in [0, 1] or null | Recall at K. | Governed by retrieval_metrics selection; T_K SUCCESS requires all four retrieval metrics. |
| `unique_hits` | integer >= 0 or null | Unique marked hits; <= M_marked and <= K_requested when applicable. | Governed by retrieval_metrics selection; T_sample may select unique_hits/duplicate_rate with K null. |
| `duplicate_rate` | number in [0, 1] or null | Duplicate measurement rate. | Governed by retrieval_metrics selection; T_sample may select unique_hits/duplicate_rate with K null. |
| `wall_time_s` | number >= 0 or null | Wall-clock time in seconds. | SUCCESS requires non-null. |
| `status` | enum: SUCCESS, FAILED, BLOCKED, NOT_RUN, NOT_APPLICABLE, SCHEMA_EXAMPLE_ONLY | Controlled row status. | Always required, non-null; SUCCESS enforces conditional measurement rules. |
| `notes` | string, non-empty | Human notes; example rows must disclaim execution and claims. | Always required, non-empty; never the machine applicability contract. |
| `fine_floor` | enum: OFF, ON_AT_PRIMARY_THRESHOLD | Frozen A2 fine-scale floor policy; ON requires A_(1,o) >= tau_1. | Always required, non-null. |
| `retrieval_task` | enum: T_find, T_sample, T_K, T_component, T_dense, NOT_APPLICABLE | Frozen A1/A2 retrieval task label; T_component is exploratory and T_dense admits no sublinear-output claim. | Always required, non-null; T_K exactly when K_requested is non-null. |
| `coverage_policy` | enum: 1/2, 3/4, 1 | Frozen A2 coverage fraction kappa; L_min must equal ceil(kappa * sum(scale_weights)). | Always required, non-null; semantic equality is authoritative. |
| `accuracy_metrics` | array of unique names from precision, recall, f1_strict, f1_tolerant, auprc, localisation_error, orientation_error | Declares which accuracy metrics apply; empty selection is legitimate for resource-only rows. | Always required; unselected metrics are null on every status, selected metrics are non-null on SUCCESS. |
| `predicate_scope` | enum: PREDICATE_MEASURED, PREDICATE_NOT_APPLICABLE | Declares whether QCWMS predicate-query costs Q_P_raw/Q_P_cache apply; NOT_APPLICABLE marks non-QCWMS baselines such as Sobel/Canny/LoG or QHED/quantum Sobel. | Always required; NOT_APPLICABLE requires both Q_P fields null on every status; MEASURED requires both non-null on SUCCESS. |
| `oracle_scope` | enum: ORACLE_MEASURED, ORACLE_NOT_APPLICABLE | Declares whether image/predicate oracle calls apply; quantum non-QCWMS baselines may declare predicate NOT_APPLICABLE with oracle MEASURED. | Always required; NOT_APPLICABLE requires both oracle fields null on every status; MEASURED requires both non-null on SUCCESS. |
| `classical_preprocess_scope` | enum: CLASSICAL_PREPROCESS_MEASURED, CLASSICAL_PREPROCESS_NOT_APPLICABLE | Declares whether classical preprocessing costs apply. | Always required; CLASSICAL_ rows require MEASURED; MEASURED requires all three non-null on SUCCESS; NOT_APPLICABLE requires all three null. |
| `retrieval_metrics` | array of unique names from P_at_K, R_at_K, unique_hits, duplicate_rate | Declares which retrieval metrics apply; T_K requires all four, T_sample may select unique_hits/duplicate_rate with K null and must not select P_at_K/R_at_K, other tasks require empty. | Always required; unselected metrics are null on every status, selected metrics are non-null on SUCCESS. |
| `environment_hash` | string: lowercase 64-hex | Validated stable A3 environment hash across all consumed artifacts. | Always required, non-null; must equal the recomputed A3 hash. |
| `transpilation_profile_id` | string, non-empty | Frozen synthetic profile ID from the A3 profile. | Always required, non-null. |
| `transpilation_profile_sha256` | string: lowercase 64-hex | Manifest-verified byte digest of the profile artifact. | Always required, non-null. |
| `simulator_ceiling_protocol_id` | string, non-empty | Frozen ceiling protocol ID from the A3 ceiling artifact. | Always required, non-null. |
| `simulator_ceiling_sha256` | string: lowercase 64-hex | Manifest-verified byte digest of the ceiling artifact. | Always required, non-null. |
| `benchmark_toolkit_statuses` | array of {toolkit_id, status} | Every A3 toolkit ID/status without omission or invented success. | Always required; must exactly match the validated A3 record including the pinned BSDS status; the current Tier-C NOT_SELECTED status blocks present Tier-C execution claims without freezing future upstream records. |

The optional `extensions` object is the only forward-extension point. All other
unknown top-level fields are rejected. When present, `extensions` must be a JSON
object; its contents do not alter the interpretation of the 78 required fields.

## Controlled enums and statuses

- `input_model`: `IM-0, IM-1, IM-2, IM-3`.
- `asymptotic_family`: `AF-1, AF-2, AF-3`.
- `classical_model`: `C-BB, C-RAM, C-STREAM, NOT_APPLICABLE`.
- `sign_consistency`: `OFF, ANCHOR_FINE`.
- `fine_floor`: `OFF, ON_AT_PRIMARY_THRESHOLD` (frozen A2 floor policy).
- `retrieval_task`: `T_find, T_sample, T_K, T_component, T_dense, NOT_APPLICABLE` (frozen A1/A2 tasks plus `NOT_APPLICABLE`).
- `coverage_policy`: `1/2, 3/4, 1` (frozen A2 kappa grid; `L_min == ceil(kappa * sum(scale_weights))`).
- `accuracy_metrics`: array of unique names from `precision`, `recall`, `f1_strict`,
  `f1_tolerant`, `auprc`, `localisation_error`, `orientation_error`; empty selection
  is legitimate for resource-only rows.
- `predicate_scope`: `PREDICATE_MEASURED, PREDICATE_NOT_APPLICABLE` (QCWMS `Q_P_raw`/`Q_P_cache` only).
- `oracle_scope`: `ORACLE_MEASURED, ORACLE_NOT_APPLICABLE` (`image_oracle_calls`/`predicate_oracle_calls`).
- `classical_preprocess_scope`: `CLASSICAL_PREPROCESS_MEASURED, CLASSICAL_PREPROCESS_NOT_APPLICABLE`.
- `retrieval_metrics`: array of unique names from `P_at_K`, `R_at_K`, `unique_hits`,
  `duplicate_rate`; `T_K` requires all four, `T_sample` may select `unique_hits`/`duplicate_rate`
  with `K_requested` null and must not select `P_at_K`/`R_at_K`, other tasks require empty.
- `boundary_policy`: exactly `EDGE_INCLUSIVE_SYMMETRIC_REFLECTION`.
- `noise_family`: `NONE, GAUSSIAN, POISSON, SALT_AND_PEPPER, SPECKLE`.
- `connectivity_class`: `LONG_CONTOUR, MEDIUM_CONTOURS, SHORT_FRAGMENTS, ISOLATED_POINTS, MIXED, NOT_APPLICABLE` (provisional, see below).
- `threshold_policy`: `LAMBDA_1_32, LAMBDA_1_16, LAMBDA_1_8, LAMBDA_1_4` with rationals `1/32`, `1/16`, `1/8`, `1/4`.
- `status`: `SUCCESS, FAILED, BLOCKED, NOT_RUN, NOT_APPLICABLE, SCHEMA_EXAMPLE_ONLY`.
- `SCHEMA_EXAMPLE_ONLY` is non-claiming and carries null measurements with fixed
  synthetic identifiers. `SUCCESS` means a completed row subject to conditional
  measurement rules. `FAILED`, `BLOCKED`, `NOT_RUN`, and `NOT_APPLICABLE` allow
  nulls for unmeasured fields but still enforce types, ranges, bindings, valid
  timestamps, threshold rationals, weight families, coverage equality, and unselected-metric
  nulls when fields are non-null.
- `method_id` must match `^(?:CLASSICAL_|QUANTUM_LOGICAL_|QUANTUM_TRANSPILED_)[A-Za-z0-9_.\-]+$` with prefix `CLASSICAL_`,
  `QUANTUM_LOGICAL_`, or `QUANTUM_TRANSPILED_`. The prefix drives SUCCESS
  resource rules together with the scope discriminators; `notes` is never the
  machine applicability contract. Retrieval applicability is driven by `retrieval_task`,
  `K_requested`, and the `accuracy_metrics`/`retrieval_metrics` selections. QCWMS predicate
  applicability is never inferred from the method being quantum: a quantum non-QCWMS
  baseline (for example QHED or quantum Sobel) declares `predicate_scope` not applicable
  while declaring `oracle_scope` measured.
- `benchmark_toolkit_statuses` entries use statuses
  `PINNED_PRIMARY_GIT, PINNED_OFFICIAL_ARCHIVE, PINNED_BIDS_MIRROR, REQUIRED_NOT_YET_CAPTURED, NOT_SELECTED, NOT_APPLICABLE, SOURCE_UNAVAILABLE, BLOCKED_BENCHMARK_PIN`.

## Null and extension policy

- All 78 core/discriminator/bridge keys remain present in every row. Numeric fields that are
  genuinely not measured or not applicable are JSON `null`, never magic numbers
  or strings such as `UNKNOWN`.
- Booleans are rejected where an integer or number is required. NaN and infinity
  are rejected.
- `image_sha256`, hashes, identifiers, configuration arrays, discriminator fields, and
  bridge fields are always non-null, except the `accuracy_metrics`/`retrieval_metrics`
  selections which are arrays (possibly empty). Measurement nullability is governed by `status`,
  `method_id`, `retrieval_task`, `coverage_policy`, the predicate/oracle/classical scopes,
  and the accuracy/retrieval selections.
- Unselected measurements must be null on every status: `PREDICATE_NOT_APPLICABLE`
  requires both `Q_P` costs null; `ORACLE_NOT_APPLICABLE` requires both oracle calls null;
  `CLASSICAL_PREPROCESS_NOT_APPLICABLE` requires all three classical preprocessing
  fields null; any accuracy metric absent from `accuracy_metrics` must be null; any
  retrieval metric absent from `retrieval_metrics` must be null; `K_requested` is non-null
  exactly when `retrieval_task` is `T_K`. Selected measurements must be complete and non-null
  on `SUCCESS`; on other statuses selected groups may be partially null but any
  non-null value must still satisfy types, ranges, and bindings.
- `retrieval_metrics` task rules apply on every status: `T_K` requires all four names,
  `T_sample` must not contain `P_at_K`/`R_at_K` and may contain `unique_hits`/`duplicate_rate`,
  and `T_find`/`T_component`/`T_dense`/`NOT_APPLICABLE` require an empty selection.
- `extensions`, when present, must be an object. It is the sole location for
  forward-compatible additions.

## Cross-field invariants

- `N_pixels == height * width` whenever `N_pixels` is non-null.
- `M_marked <= N_pixels` whenever both are non-null.
- `unique_hits <= M_marked` whenever both are non-null.
- `retrieval_task == T_K` exactly when `K_requested` is non-null (every status);
  non-null `K_requested` is positive; `unique_hits <= K_requested` when both are non-null.
- `scale_set` is exactly `[1, ..., J]` with no duplicates.
- `threshold_values` has length `J` and must equal the exact rational sequence
  `ceil(p * 2^(2j-1) * (2^bit_depth - 1) / q)` for the declared `threshold_policy`
  (`LAMBDA_1_32=1/32`, `LAMBDA_1_16=1/16`, `LAMBDA_1_8=1/8`, `LAMBDA_1_4=1/4`);
  thresholds are therefore positive and nondecreasing by construction.
- `scale_weights` has length `J` and must be exactly `UNIFORM=[1]*J` or
  `COARSE_LINEAR=[1, ..., J]`; arbitrary positive vectors are rejected.
- `coverage_policy` is exactly `1/2`, `3/4`, or `1` from `algorithm_spec.md`; `L_min`
  must equal `ceil(kappa * sum(scale_weights))` for the selected policy (semantic equality
  is authoritative; the JSON Schema carries feasible enum/range conditions). For example
  `UNIFORM [1, 1]` with `1` gives `2`, and `UNIFORM [1, 1, 1]` with `1/2` gives `2`.
- Precision, recall, F scores, AUPRC, P@K, R@K, and duplicate rate lie in `[0, 1]`
  when non-null. Time and error metrics are nonnegative finite numbers when non-null.
- Counts and resources are nonnegative integers when measured.
- `Q_P_raw` and `Q_P_cache` are distinct accounted quantities; image-oracle calls
  and predicate-oracle calls are distinct; classical preprocessing queries and
  operations are distinct. Their A0/A2 semantics are not redefined (M-002: H/V and
  compute/uncompute multiplicity behind later counts is preserved, not collapsed).
- `noise_family == NONE` requires `noise_level == 0` (when non-null) and
  `noise_seed is null`; noisy families require a non-null level and, for SUCCESS,
  a non-null seed. `SALT_AND_PEPPER` levels must lie in `[0, 1]` when non-null.
- SUCCESS retrieval rule: `retrieval_task == T_K` requires `K_requested` and all four
  selected retrieval metrics non-null with a full four-name `retrieval_metrics` selection;
  `T_sample` SUCCESS requires selected `unique_hits`/`duplicate_rate` non-null with `K_requested`
  null and no `P_at_K`/`R_at_K` selection; other tasks require `K_requested` and all retrieval
  companions null with an empty `retrieval_metrics` selection.
- SUCCESS `M_marked` rule: `M_marked` is required non-null exactly when `predicate_scope` is
  measured or `accuracy_metrics`/`retrieval_metrics` is non-empty; a resource-only SUCCESS row
  (predicate not applicable with both selections empty) may leave `M_marked` null. Bounds apply
  whenever `M_marked` is non-null.
- `timestamp_utc` must be RFC 3339 UTC with terminal `Z` and valid calendar/clock
  values; impossible dates or times such as month 99 or hour 99 are rejected.

## SUCCESS applicability with scope discriminators

- Scope discriminators and the `accuracy_metrics`/`retrieval_metrics` selections are the
  machine contract; `notes` is human commentary only.
- `CLASSICAL_*` SUCCESS requires `classical_preprocess_scope == CLASSICAL_PREPROCESS_MEASURED`
  with all three classical fields non-null; all quantum resource fields and `shots`
  must be null; `noise_model_id` must be `NOT_APPLICABLE`. Predicate, oracle, accuracy, and
  retrieval groups follow their scopes/selections: `PREDICATE_MEASURED` requires both `Q_P`
  costs non-null while `PREDICATE_NOT_APPLICABLE` (for example Sobel/Canny/LoG) requires both
  null; `ORACLE_MEASURED` requires both oracle calls non-null while `ORACLE_NOT_APPLICABLE`
  requires both null; each accuracy metric in `accuracy_metrics` must be non-null on SUCCESS
  while unselected metrics must be null (empty selection is legitimate for resource-only rows);
  each retrieval metric in `retrieval_metrics` must be non-null on SUCCESS while unselected
  metrics must be null.
- `QUANTUM_LOGICAL_*` SUCCESS requires `oracle_scope == ORACLE_MEASURED` with both oracle
  calls non-null; logical qubits, clean ancillas, peak ancillas, Toffoli count, T depth, and
  logical depth non-null; `cx_count` and `transpiled_depth` must be null; `noise_model_id` must
  be concrete (not `NOT_APPLICABLE`); predicate costs follow `predicate_scope` (both non-null
  when measured, both null for a quantum non-QCWMS baseline such as QHED or quantum Sobel);
  classical preprocessing follows its scope; accuracy follows the `accuracy_metrics` selection
  (empty selection gives a pure resource row, non-empty requires all selected non-null).
- `QUANTUM_TRANSPILED_*` SUCCESS requires all logical fields plus `cx_count` and
  `transpiled_depth` non-null, with the same oracle-measured, predicate-scope, classical-scope,
  shots-optional, noise-model, accuracy-selection, and retrieval-selection rules as logical rows.
- Common SUCCESS requirements: `N_pixels`, `wall_time_s`,
  `noise_level`, and `blur_level` non-null, plus the conditional `M_marked` rule, the
  `T_K`/`T_sample`/other retrieval rules above, and a valid `noise_seed` for noisy families.
- These rules accept legitimate nulls (for example empty-accuracy resource-only rows,
  non-predicate baseline `Q_P` nulls, quantum non-QCWMS `Q_P` nulls with oracle measured,
  quantum classical-preprocessing nulls when not applicable, or empty-retrieval nulls when
  the task has no retrieval selection) while rejecting hidden missing measurements in
  successful rows.

## Scientific value semantics

- `noise_level` units are explicit per family and reproducible: `NONE` is exactly `0`;
  `GAUSSIAN` is sigma in grayscale intensity levels (standard deviation of additive
  zero-mean Gaussian noise); `POISSON` is the peak scale in grayscale levels used to map
  intensities to Poisson rates (larger means less relative noise); `SALT_AND_PEPPER` is
  density in `[0, 1]` (fraction of pixels replaced); `SPECKLE` is the dimensionless
  standard deviation of the multiplicative component (`0` means none). No other units
  are permitted.
- `blur_level` is the Gaussian blur sigma in pixels on a separate axis from noise;
  `0` means no blur. Rows must not record blur in any other unit.
- `connectivity_class` labels (`LONG_CONTOUR`, `MEDIUM_CONTOURS`, `SHORT_FRAGMENTS`,
  `ISOLATED_POINTS`, `MIXED`, `NOT_APPLICABLE`) are provisional registry-bound placeholders
  pending the A6 dataset census. No quantitative connectivity thresholds are frozen in A4;
  rows must not interpret these labels as measured thresholds.
- `cx_count` is the CX count in the frozen A3 basis `[rz, sx, x, cx]` (two-qubit CX gates
  after frozen transpilation). The accepted A3 basis contains only CX as its
  two-qubit gate.
- `retrieval_task` values are the frozen A1/A2 tasks: `T_find` (one marked location),
  `T_sample` (samples from the search distribution), `T_K` (`K` distinct marked locations,
  only with full duplicate/update cost), `T_component` (one connected component, exploratory
  unless the connected-structure theorem is completed), `T_dense` (`N`-bit edge map, admits
  no sublinear-output claim), or `NOT_APPLICABLE` (no retrieval task). Every speed or
  resource sentence naming a task must also name its input model, asymptotic family, and
  classical comparator.
- `threshold_policy` rationals are exactly `LAMBDA_1_32=1/32`, `LAMBDA_1_16=1/16`,
  `LAMBDA_1_8=1/8`, `LAMBDA_1_4=1/4`; integer thresholds follow the frozen A2 ceiling
  formula above. `scale_weights` families are exactly `UNIFORM` and `COARSE_LINEAR`.
  `coverage_policy` values are exactly `1/2`, `3/4`, and `1` with
  `L_min == ceil(kappa * sum(scale_weights))` by exact integer arithmetic.
  A4 records configured values but does not select an A7 operating point.

## Exact A2/A3 bindings

- `predicate_spec_hash` must equal the byte SHA-256 of `algorithm_spec.md`:
  `2e9c7eb28185d9d3c109eb1faeb616bfeb228ae97dcde1417a7e4bd2ae126651`.
- The script reads and validates the A3 record, transpilation profile, simulator
  ceiling, and A3 manifest rather than hard-coding their hashes or statuses (M-003:
  prose and example provenance resolve to these structured inputs). The stable record
  is validated through the public A3 canonical validator and its environment hash is
  recomputed rather than trusted; the profile is validated against the stable record;
  the final ceiling top-level schema, method set, protocol, and environment bindings are
  validated; all consumed bytes are verified through the A3 manifest.
- `environment_hash` must equal the recomputed stable A3 hash `5185a2100afe49af355d72cd6d2b25943de8ceed7279dffc09a155bae7b753b9`
  shared by the record, profile, and ceiling artifacts.
- `transpilation_profile_id` comes from the A3 profile (`A3_CPU_SYNTHETIC_LINE32_V1`);
  `transpilation_profile_sha256` is the manifest-verified byte digest `0321e52cfdc105eb0835f990c38ad8075c5b89bb63ca705a51ac695e30e62863`.
- `simulator_ceiling_protocol_id` is `A3_CEILING_4GIB_CAP_2GIB_RESERVE_V1`;
  `simulator_ceiling_sha256` is the manifest-verified byte digest `9dcbb7803f73a6aae4ac59636d153821f3ff686539341501f8fedf975bbd353c`.
- `benchmark_toolkit_statuses` must retain every A3 toolkit ID/status without omission
  or invented success:
- `BSDS500`: status `PINNED_BIDS_MIRROR`
- `TIER_C_CRISP_EDGE`: status `NOT_SELECTED`
- In particular the mandatory BSDS status remains pinned. The current Tier-C
  `NOT_SELECTED` status is retained honestly, so the current projections cannot present
  Tier-C as executed while that status remains; the exact row-to-record equality binds
  whatever the validated upstream statuses are, without a separate permanent A4 rule
  freezing all future A3 records to today's Tier-C outcome.
- Fail closed on malformed upstream schemas, hash disagreement, manifest mismatch,
  duplicate toolkit IDs, missing mandatory toolkit status, a non-pinned
  mandatory BSDS status, a wrapper schema or
  hash-metadata mismatch, a stable-record validation failure, a profile/stable
  mismatch, or a ceiling schema/method/protocol/environment mismatch.

## Canonical serialization

- JSON output is canonical: sorted keys, compact separators, UTF-8 without BOM,
  LF-only bytes, exactly one final LF (M-001). Markdown follows the same byte contract.
- Regeneration is byte-identical across repeated runs.
- The manifest avoids a self-hash cycle: it hashes the three projections but never itself.
- The JSON Schema embeds the validated A2/A3 digests, identifiers, and toolkit statuses
  as `const` values and the scope/resource/retrieval applicability rules as Draft 2020-12
  `if`/`then`/`else`/`allOf`/`not`, so a real `Draft202012Validator` rejects drifted
  bindings and hidden missing measurements without relying on prose.

## Validation and regeneration commands

```text
python -B -m unittest -v tests.test_a4_provenance_schema
python -B scripts/a4_provenance_schema.py --root . --check
.venv-a3\Scripts\python.exe -B -m unittest -v tests.test_a4_provenance_schema
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B -m unittest -v tools.test_agent_workflow
python -B tools/agent_workflow.py status
```

Regenerate with:

```text
python -B scripts/a4_provenance_schema.py --root .
```

Check read-only with:

```text
python -B scripts/a4_provenance_schema.py --root . --check
```

Checking never rewrites artifacts; any byte drift fails closed.

## Downstream A5-A7/B/C/D obligations

- Later runners verify drift before execution and refuse comparability on
  `DRIFT_DETECTED`, missing bindings, or manifest mismatch.
- Every result row carries the frozen predicate hash, stable environment hash,
  profile/protocol identities and digests, honest toolkit statuses, frozen
  `fine_floor`/`retrieval_task`/`coverage_policy` identity, and explicit measurement
  scopes/selections.
- A2 fixture trace evidence is preserved and never reinterpreted by A4 (M-004);
  A4 records identity and provenance rather than re-deriving fixtures.
- Threshold and weight values are recorded as configured; A4 does not select an
  A7 operating point. `T_component` rows remain exploratory and `T_dense` rows admit
  no sublinear-output claim.

## Failure behavior

- The generator fails closed with a non-zero exit and a precise message on any
  upstream validation, binding, digest, status, schema, semantic, timestamp, threshold,
  weight, coverage, scope, selection, or byte error.
- The checker reports the first drift or validation failure without rewriting files.
- Downstream code must treat a schema-valid row as well-formed provenance-bound data,
  never as proof that the experiment ran or that any P1/P2/S1/S2 claim holds.
