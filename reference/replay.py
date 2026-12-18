"""Verify or replay the QCWMS benchmark checkout."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
REPOSITORY = ROOT.parent
A0 = (
    ("a0_1_support_query_arithmetic", "a0_1_support_query_arithmetic", True),
    ("a0_2_asymptotic_family_derivation", "a0_2_asymptotic_family_derivation", False),
    ("a0_3_first_crossover_arithmetic", "a0_3_first_crossover_arithmetic", True),
    ("a0_4_viability_map", "a0_viability", True),
)
C6_CASES = ("BINARY_2X2_00", "ABLATION_CACHE_INTENSITIES_FULL_CHAIN", "F8_HORIZONTAL_STEP")
C6_TESTS = ("test_native_operator_and_statevector_all_basis_and_complex",
            "test_fresh_executable_not_cached_program")


def read_json(path):
    return json.loads(path.read_bytes())


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))


def verify(root):
    manifest = read_json(root / "manifest.json")
    if manifest["schema"] != "QCWMS_BENCHMARK_V1" or not manifest["files"]:
        raise ValueError("unrecognized or empty package manifest")
    seen = set()
    for item in manifest["files"]:
        name = item["path"]
        path = PurePosixPath(name)
        root_dotfiles = {".gitattributes", ".gitignore"}
        if (path.is_absolute() or path.as_posix() != name or not path.parts
                or (name not in root_dotfiles and
                    any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", p) for p in path.parts))):
            raise ValueError(f"invalid manifest path: {name}")
        if name.casefold() in seen:
            raise ValueError(f"duplicate manifest entry: {name}")
        seen.add(name.casefold())
        member = root / path
        if member.resolve().relative_to(root.resolve()).as_posix() != name:
            raise ValueError(f"manifest entry resolves outside its declared path: {name}")
        raw = member.read_bytes()
        if len(raw) != item["bytes"] or sha256(raw) != item["sha256"]:
            raise ValueError(f"package member changed: {name}")
    return len(seen)


def run_python(*args):
    subprocess.run([sys.executable, "-B", "-E", "-s", *args], cwd=ROOT, check=True)


def arithmetic(output):
    compared = []
    for module, report, has_csv in A0:
        dataset = f"{module}.json"
        markdown = f"{report}.md"
        args = ["--json", str(output / dataset), "--markdown", str(output / markdown)]
        expected = {dataset: ROOT / "artifacts" / dataset, markdown: ROOT / markdown}
        if has_csv:
            csv = f"{module}.csv"
            args.extend(["--csv", str(output / csv)])
            expected[csv] = ROOT / "artifacts" / csv
        run_python("-m", f"scripts.{module}", *args)
        for name, reference in expected.items():
            actual = (output / name).read_bytes()
            if actual != reference.read_bytes():
                raise ValueError(f"A0 regeneration differs: {name}")
            compared.append(name)
    return compared


def fixtures():
    for suite in ("a2_algorithm_spec", "b1_bit_exact_response", "b2_exact_maxima_chain",
                  "b3_classical_multiscale_baselines"):
        run_python("-m", "unittest", "discover", "-s", "tests", "-p", f"test_{suite}.py")
    selectors = [arg for method in C6_TESTS for arg in ("-k", method)]
    run_python("-m", "unittest", "discover", "-s", "tests",
               "-p", "test_c6_clean_phase_oracle.py", *selectors)
    from scripts import validate_c6_oracle as c6

    ledger = read_json(ROOT / "artifacts/c6_clean_phase_oracle.json")
    cases = {row["case_id"]: row for row in ledger["cases"]}
    for label in C6_CASES:
        accepted = cases[label]
        actual = c6.case_record(label, accepted["declaration"])
        if c6.encoded(actual) != c6.encoded(accepted):
            raise ValueError(f"C6 replay differs: {label}")
    return list(C6_CASES)


def crossover():
    from scripts import d5_crossover as d5

    artifact = read_json(ROOT / "artifacts/d5_crossover.json")
    powers = [row for row in artifact["power_diagram"]
              if row["task"] == "T_find" and row["input_model"] == "IM-1"]
    finite = [row for row in artifact["finite_query_panels"] if row["task"] == "T_find"]
    for row in powers:
        args = [d5.stored_fraction(row[key]) for key in ("alpha", "beta", "kappa", "reuse")]
        if json.loads(d5.encode(d5.power_region(*args))) != row:
            raise ValueError(f"D5 power replay differs at {args}")
    for row in finite:
        actual = d5.query_panel(row["height"], row["width"], row["J"], row["M_evaluation_only"],
                                "T_find", k=row["K"], requests=row["requests"],
                                memory_pixels=row["memory_pixels"], policy=row["policy"])
        if "family_sequence" in row:
            actual["family_sequence"] = row["family_sequence"]
        if json.loads(d5.encode(actual)) != row:
            raise ValueError("D5 finite T_find replay differs")
    comparable = [row for row in finite if row["comparison"] == "QUERY_PORTFOLIO_ONLY"]
    return dict(power=powers, finite=comparable)


def synthetic():
    import jsonschema
    from scripts import e1_synthetic_study as e1

    from importlib.metadata import version
    from platform import python_version

    design_raw = (ROOT / e1.DESIGN).read_bytes()
    if sha256(design_raw) != e1.DESIGN_SHA256:
        raise ValueError("E1 pre-execution design changed")
    design = json.loads(design_raw)
    if python_version() != design["python"]:
        raise ValueError("pinned Python changed")
    for package, expected in design["packages"].items():
        if version(package) != expected:
            raise ValueError(f"pinned runtime changed: {package}")

    artifact = read_json(ROOT / "artifacts/e1_synthetic_study.json")
    source_paths = ("scripts/e1_synthetic_study.py", "scripts/d1_validation_checkpoint.py")
    available = (e1.DESIGN, *source_paths)
    expected_sources = design["upstream"] | {path: sha256((ROOT / path).read_bytes()) for path in available}
    if artifact["sources"] != expected_sources:
        raise ValueError("accepted E1 source bindings differ")
    provenance_only = read_json(REPOSITORY / "manifest.json")["e1_provenance_only"]
    if set(provenance_only) != set(design["upstream"]) - set(
        path for path in design["upstream"] if (ROOT / path).is_file()
    ):
        raise ValueError("E1 public source inventory differs")
    for path, expected in design["upstream"].items():
        if path not in provenance_only and sha256((ROOT / path).read_bytes()) != expected:
            raise ValueError(f"frozen upstream changed: {path}")
    schema = read_json(ROOT / "artifacts/a4_result_row.schema.json")
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    template = read_json(ROOT / "artifacts/a4_result_row_example.json")
    validator.validate(template)
    summaries, cases = [], []
    for index, spec in enumerate(e1.scene_specs()[:2]):
        name = f"scene_{index:03d}.jsonl.gz"
        reference = next(row for row in artifact["shards"] if row["name"] == name)
        packed = (ROOT / "artifacts/e1_synthetic" / name).read_bytes()
        if sha256(packed) != reference["sha256"]:
            raise ValueError(f"accepted E1 shard changed: {name}")
        by_id = {record["case_id"]: record for record in map(json.loads, gzip.decompress(packed).splitlines())}
        observations = []
        regenerated = e1.compute_scene(spec, smoke=True, observations=observations)
        for case, observation in zip(regenerated, observations, strict=True):
            if case != by_id[case["case_id"]]:
                raise ValueError(f"E1 replay differs: {case['case_id']}")
            cases.append(case["case_id"])
            metric = {}
            for method in e1.METHODS:
                row = e1.a4_row(case, method, observation["panel_wall_time_s"], template,
                                observation["timestamp_utc"])
                validator.validate(row)
                metric[method] = case["methods"][method]["metrics"]["f1_tolerant"]
            summaries.append(metric)
    return dict(case_ids=cases, method_metrics=summaries, a4_rows=len(cases) * len(e1.METHODS))


def replay(output, verified):
    from figures import render_figures

    arithmetic_files = arithmetic(output)
    fixture_cases = fixtures()
    theory = crossover()
    empirical = synthetic()
    render_figures(output, theory, empirical)
    result = dict(schema="QCWMS_BENCHMARK_REPLAY_V1", verified_files=verified,
                  package_manifest_sha256=sha256((REPOSITORY / "manifest.json").read_bytes()),
                  arithmetic_files=arithmetic_files, oracle_cases=fixture_cases,
                  crossover_power_cells=len(theory["power"]), crossover_finite_comparable=len(theory["finite"]),
                  synthetic_cases=empirical["case_ids"], a4_rows=empirical["a4_rows"],
                  figures=["query_crossover.svg", "synthetic_benchmark.svg"])
    write_json(output / "receipt.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Check package hashes without scientific dependencies.")
    mode.add_argument("--output", type=Path, help="Replay into a new output directory.")
    args = parser.parse_args()
    verified = verify(REPOSITORY)
    if args.verify:
        print(f"Verified {verified} package members.")
    else:
        output = args.output.resolve()
        output.mkdir(parents=True)
        print(json.dumps(replay(output, verified), sort_keys=True))


if __name__ == "__main__":
    main()
