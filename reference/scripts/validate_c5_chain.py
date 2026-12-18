"""Generate or read-only regenerate C5 executable evidence in the pinned runtime."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from pathlib import Path

from scripts import b2_exact_maxima_chain as b2
from scripts import c2_structured_arithmetic as c2
from scripts import c3_reversible_reuse as c3
from scripts import c4_local_maximum as c4
from scripts import c4_validation_extension as lanes
from scripts import c5_cross_scale_chain as c5

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = Path("artifacts/c5_cross_scale_chain.json")
MARKDOWN_PATH = Path("c5_cross_scale_chain.md")
SOURCE_PATHS = ("scripts/c5_cross_scale_chain.py", "scripts/validate_c5_chain.py",
                "tests/test_c5_cross_scale_chain.py", "tests/test_c5_artifacts.py",
                "scripts/c4_validation_extension.py", "scripts/b3_classical_multiscale_baselines.py",
                "artifacts/c4_local_maximum.json", "c4_local_maximum.md")


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def authority():
    if Path(c5.__file__).resolve() != ROOT / "scripts/c5_cross_scale_chain.py":
        raise ValueError("C5 implementation must execute from the bound repository")
    if Path(sys.prefix).resolve() != (ROOT / ".venv-a3").resolve():
        raise ValueError("C5 evidence requires the existing pinned .venv-a3 runtime")
    stored_json = (ROOT / "artifacts/c4_local_maximum.json").read_bytes()
    stored_md = (ROOT / "c4_local_maximum.md").read_bytes()
    accepted = c4._validate_stored_pair(stored_json, stored_md, ROOT)
    if c4._artifact_bytes(accepted)[1] != stored_md:
        raise ValueError("accepted C4 Markdown differs from its exact rendering")
    return accepted["frozen_A7_context"]


def sources():
    return dict(sorted((c4._source_hashes(ROOT) | {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_PATHS
    }).items()))


def declarations(frozen=None):
    cases = []
    base = dict(bit_depth=1, j_max=2, lambda_rational=[1, 8], weight_family="UNIFORM",
                coverage_rational=[1, 1], sign_policy="ANCHOR_FINE", fine_floor="OFF",
                policy="RECOMPUTE", ablation="FULL_CHAIN")
    for mask in range(16):
        image = [[(mask >> (2*r+c)) & 1 for c in range(2)] for r in range(2)]
        cases.append(dict(case_id=f"BINARY_2X2_{mask:02}", image=image,
                          points=[[r, c] for r, c in itertools.product(range(2), repeat=2)],
                          scope="all binary 2x2 images and every address", **base))
    for policy, ablation in itertools.product(c3.POLICIES, c5.ABLATIONS):
        cases.append(base | dict(case_id=f"ABLATION_{policy}_{ablation}",
                                image=[[0, 3, 1], [3, 3, 0]], bit_depth=2,
                                weight_family="COARSE_LINEAR", coverage_rational=[3, 4],
                                fine_floor="ON_AT_PRIMARY_THRESHOLD", policy=policy, ablation=ablation,
                                points=[[r, c] for r in range(2) for c in range(4)],
                                scope="all encoded addresses including padded column"))
    for fixture in c4._registered_a2_fixtures(ROOT):
        cfg = fixture["config"]
        cases.append(base | dict(case_id=fixture["fixture_id"], image=fixture["image"],
                                bit_depth=cfg["b"], j_max=cfg["j"],
                                lambda_rational=fixture["_lambda_pair"], weight_family=cfg["weight_family"],
                                coverage_rational=list(c4._parse_rational_text(cfg["coverage"], "coverage")),
                                sign_policy=cfg["sign_policy"], fine_floor=cfg["fine_floor"],
                                registered_points=[p["coordinate"] for p in fixture["points"]],
                                points=[[r, c] for r in range(len(fixture["image"]))
                                        for c in range(len(fixture["image"][0]))],
                                scope="entire registered A2 image lattice with complete support evidence"))
    if frozen is None:
        frozen = json.loads((ROOT / "artifacts/c3_reversible_reuse.json").read_bytes())["frozen_A7_context"]
    selected = frozen["selected_config"]
    template = next(c for c in cases if c["case_id"] == "F16_RECTANGLE_BASE")
    cases.append(template | dict(case_id="ACCEPTED_A7_OPERATING_POINT", j_max=selected["J"],
                                 lambda_rational=[selected["lambda_numerator"], selected["lambda_denominator"]],
                                 weight_family=selected["weight_family"],
                                 coverage_rational=list(c4._parse_rational_text(selected["coverage"], "A7 coverage")),
                                 sign_policy=selected["sign_policy"], fine_floor=selected["fine_floor"],
                                 scope="accepted A7 operating point on entire A2 rectangle lattice; no reselection"))
    return cases


def _execute(program, bases, width):
    return [x for start in range(0, len(bases), 256)
            for x in lanes.execute_lanes(program, bases[start:start+256], width)]


def case_record(case):
    args = {key: case[key] for key in ("image", "bit_depth", "j_max", "lambda_rational", "weight_family",
                                      "coverage_rational", "sign_policy", "fine_floor", "policy", "ablation")}
    bundle = c5.build_chain_circuit(**args)
    width, idx = bundle["circuit"].num_qubits, bundle["register_indices"]
    j = bundle["configuration"]["j_max"]
    reference = b2.exact_maxima_chain(case["image"], case["bit_depth"], j, *case["lambda_rational"],
                                     case["weight_family"], *case["coverage_rational"],
                                     case["sign_policy"], case["fine_floor"])
    bases = [c5.input_basis(bundle, r, c) for r, c in case["points"]]
    program, inverse = bundle["primitive_program"], bundle["inverse_primitive_program"]
    finals = _execute(program, bases, width)
    restored = _execute(inverse, finals, width)
    reversed_first = _execute(inverse, bases, width)
    if restored != bases or _execute(program, reversed_first, width) != bases:
        raise ValueError(f"{case['case_id']}: both inverse orders failed")
    output_positions = [n for v in idx["outputs"].values() for n in v]
    lanes._assert_output_target_independent(program, inverse, output_positions, "C5")
    mask = sum(1 << p for p in output_positions)
    ones = _execute(program, [b ^ mask for b in bases], width)
    if ones != [b ^ mask for b in finals]:
        raise ValueError("C5 arbitrary XOR output targets failed")
    diagnostic_program = c2.compile_permutation_program(
        bundle["diagnostic_circuit"], c4._c2_budget(c3.validate_budget()))
    diagnostic = _execute(diagnostic_program, bases, width)
    points = []
    for (r, c), initial, final, state in zip(case["points"], bases, finals, diagnostic):
        valid = r < len(case["image"]) and c < len(case["image"][0])
        expected = c5.reference_point(reference, r, c, case["ablation"]) if valid else dict.fromkeys(idx["outputs"], 0)
        observed = c5.output_values(bundle, final)
        if final != c5.input_basis(bundle, r, c, expected):
            raise ValueError(f"{case['case_id']} {(r,c)}: output/address/workspace mismatch")
        direct, sums, responses = c3._direct_c3_samples(case["image"], case["bit_depth"], j, r, c)
        di = bundle["c4_diagnostic_indices"]
        for key, positions in di["signed_responses"].items():
            if c4._register_value(state, positions) != responses[key]["signed_encoded"]:
                raise ValueError("C5 diagnostic signed response differs from independent support enumeration")
        for key, positions in di["endpoint_sums"].items():
            if c4._register_value(state, positions) != sums[key]:
                raise ValueError("C5 diagnostic half sum differs from support enumeration")
        per_scale = []
        for scale in range(1, j+1):
            for orientation in ("H", "V"):
                key = f"{orientation}_J{scale}"
                i = 2*(scale-1) + int(orientation == "V")
                signed = responses[f"{orientation}_CENTER_J{scale}"]["signed_mathematical"]
                anchor = responses[f"{orientation}_CENTER_J1"]["signed_mathematical"]
                mags = {probe: abs(responses[f"{orientation}_{probe}_J{scale}"]["signed_mathematical"])
                        for probe in ("CENTER", "NEGATIVE", "POSITIVE")}
                for probe, mag in mags.items():
                    if c4._register_value(state, di["magnitudes"][f"{orientation}_{probe}_J{scale}"]) != mag:
                        raise ValueError("C5 diagnostic magnitude mismatch")
                threshold = b2.threshold_value(scale, case["bit_depth"], *case["lambda_rational"])
                comparisons = dict(threshold=int(mags["CENTER"] >= threshold),
                                   ge=int(mags["CENTER"] >= mags["NEGATIVE"]),
                                   gt=int(mags["CENTER"] > mags["POSITIVE"]))
                if any(c4._register_value(state, di["comparisons"][key][k]) != v for k,v in comparisons.items()):
                    raise ValueError("C5 diagnostic comparison mismatch")
                maximum = int(all(comparisons.values()))
                sign = int(case["sign_policy"] == "OFF" or case["ablation"] == "ONE_SCALE" or signed * anchor > 0)
                eligible = sign * (comparisons["threshold"] if case["ablation"] in ("ONE_SCALE", "MULTISCALE_WITHOUT_MAXIMA") else maximum)
                for role, want in (("maxima", maximum), ("sign_consistent", sign), ("eligible", eligible)):
                    if c4._register_value(state, [bundle["diagnostic_indices"][role][i]]) != want:
                        raise ValueError(f"C5 diagnostic {role} mismatch")
                per_scale.append(dict(scale=scale, orientation=orientation, signed_response=signed,
                                      fine_anchor=anchor, magnitudes=mags, threshold=threshold,
                                      comparisons=comparisons, maximum=maximum, sign_consistent=sign,
                                      eligible=eligible, weight=bundle["configuration"]["weights"][scale-1],
                                      score_contribution=eligible*bundle["configuration"]["weights"][scale-1]))
        points.append(dict(coordinate=[r,c], valid=valid, expected=expected, observed=observed,
                           input_basis=str(initial), output_basis=str(final), workspace_clean=True,
                           both_inverse_orders=True, arbitrary_outputs=True, per_scale=per_scale,
                           support_samples=list(direct.values()), half_sums=sums, responses=responses))
    changed = [i for i in range(len(bases)) if bases[i] != finals[i]]
    coherent = {"scope": "two effective output flips" if len(changed) >= 2 else "no two-flip claim for this case"}
    if len(changed) >= 2:
        a, b = changed[:2]
        state = {bases[a]: 1/math.sqrt(2), bases[b]: 1j/math.sqrt(2)}
        expected_state = {finals[a]: 1/math.sqrt(2), finals[b]: 1j/math.sqrt(2)}
        actual = c2.execute_sparse_state(program, state, width)
        if actual != expected_state or c2.execute_sparse_state(inverse, actual, width) != state:
            raise ValueError("C5 complex coherent proof failed")
        coherent |= dict(input=c4._sparse_rows(state), expected=c4._sparse_rows(expected_state),
                         actual=c4._sparse_rows(actual), inverse_restored=c4._sparse_rows(state))
    return dict(declaration=case, configuration=bundle["configuration"], register_indices=idx,
                resources=bundle["resources"], points=points, coherent=coherent)


def canonical_payload(progress=False):
    before = sources()
    frozen = authority()
    records = []
    for case in declarations(frozen):
        if progress:
            print(f"C5 execute {case['case_id']}", flush=True)
        records.append(case_record(case))
    if sources() != before or authority() != frozen:
        raise ValueError("C5 source/frozen authority changed during generation")
    return dict(schema_version="c5-cross-scale-chain-v1", source_hashes=before,
                frozen_A7_context=frozen, cases=records,
                summary=dict(cases=len(records), points=sum(len(c["points"]) for c in records),
                             mark_agreement=1, all_work_clean=True, both_inverse_orders=True),
                limitations=["Exact bounded software evidence: b<=8, J<=3, inherited 1024-qubit cap.",
                             "J=4 is rejected, never replaced by J=3; frozen A7 choices remain unchanged.",
                             "C6 phase-oracle and C7 symbolic/transpiled whole-oracle resource acceptance remain separate.",
                             "No hardware fidelity, universal QRAM or speedup claim; primitive counts are logical."])


def render(record):
    digest = hashlib.sha256(encoded(record)).hexdigest()
    lines = ["# C5 cross-scale chain/counter", "", f"<!-- c5-json-sha256:{digest} -->", "",
             "Executable Qiskit composition of accepted C4 arithmetic, separate L_H/L_V counters,",
             "exact rational score threshold, fine-floor gating and Boolean H/V OR. No intermediate measurement.", "",
             "`build_chain_circuit` returns clean XOR outputs for both scores, both orientation marks and g_T.",
             "All outputs may start nonzero. Its diagnostic circuit intentionally retains intermediate work.", "",
             "| Ablation | Exact definition |", "| --- | --- |",
             "| ONE_SCALE | Finest-scale threshold response (B3 single-scale H/V); J=1, no maxima or sign gating |",
             "| MULTISCALE_WITHOUT_MAXIMA | Replace local maxima by threshold-pass bits; retain weights, sign, coverage and floor |",
             "| MAXIMA_WITHOUT_CHAIN_THRESHOLD | Retain maxima, weights, sign and floor; replace coverage threshold by score >= 1 |",
             "| FULL_CHAIN | Frozen B2 predicate exactly |", "",
             "These ablations are explicit component removals, not the B3 energy/product/correlation predicates.", "",
             "Each active scale has one forward and one inverse update for L_H and separately for L_V.",
             "Counter widths are bit_length(sum(weights)); reachable scores cannot wrap. C4 compute/uncompute,",
             "actual C1 load/unload spans, workspace and classical QROM storage are separately charged in JSON.", "",
             "| Case | Points | Qubits | Forward primitive gates |", "| --- | ---: | ---: | ---: |"]
    for case in record["cases"]:
        lines.append(f"| {case['declaration']['case_id']} | {len(case['points'])} | {case['resources']['num_qubits']} | {case['resources']['primitive_gate_count']} |")
    lines += ["", f"Validated {record['summary']['cases']} circuits and {record['summary']['points']} points with exact score/mark equality,",
              "clean workspace, arbitrary XOR output targets and both inverse orders. Per-point records include",
              "all ordered raw/reflected support samples and values, signed responses, magnitudes, comparisons,",
              "sign/eligibility flags and score contributions. Effective complex coherent cases are retained.", "",
              "Regenerate and check from the repository root using the existing pinned environment:", "", "```powershell",
              ".venv-a3/Scripts/python.exe -B -m unittest discover -s tests -p 'test_c5*.py' -v",
              ".venv-a3/Scripts/python.exe -B -m scripts.validate_c5_chain --generate",
              ".venv-a3/Scripts/python.exe -B -m scripts.validate_c5_chain --check", "```", "",
              "`--check` validates exact source/frozen bindings, then recomputes every declared circuit without writing.", ""]
    lines += [f"- {item}" for item in record["limitations"]]
    return "\n".join(lines).rstrip() + "\n"


def validate_pair(json_bytes, markdown_bytes):
    authority()
    record = json.loads(c4._assert_text_bytes(json_bytes, "C5 JSON"))
    c4._assert_text_bytes(markdown_bytes, "C5 Markdown")
    if record.get("schema_version") != "c5-cross-scale-chain-v1" or encoded(record) != json_bytes:
        raise ValueError("C5 JSON schema/canonical bytes differ")
    if record.get("source_hashes") != sources():
        raise ValueError("C5 source bindings differ")
    if record.get("frozen_A7_context") != authority():
        raise ValueError("C5 frozen authority differs")
    if render(record).encode() != markdown_bytes:
        raise ValueError("C5 Markdown differs from exact rendering")
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--generate", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.check:
            old = ((ROOT / JSON_PATH).read_bytes(), (ROOT / MARKDOWN_PATH).read_bytes())
            validate_pair(*old)
        record = canonical_payload(progress=True)
        data = encoded(record), render(record).encode("utf-8")
        if args.check:
            if old != data:
                raise ValueError("C5 semantic regeneration differs from stored evidence")
        else:
            for path, content in zip((JSON_PATH, MARKDOWN_PATH), data):
                (ROOT / path).write_bytes(content)
        print("C5_CHECK_PASS" if args.check else "C5_GENERATED", record["summary"])
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"C5_FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
