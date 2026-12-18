from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from enum import Enum
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = Path(__file__).resolve()
DEFAULT_CSV = ROOT / "artifacts" / "a0_1_support_query_arithmetic.csv"
DEFAULT_JSON = ROOT / "artifacts" / "a0_1_support_query_arithmetic.json"
DEFAULT_MARKDOWN = ROOT / "a0_1_support_query_arithmetic.md"

REGISTERED_J = (1, 2, 3, 4)
REGISTERED_BIT_DEPTHS = (8, 12, 16)


class DisplacementCase(str, Enum):
    UNIT = "UNIT"
    HALF_SUPPORT = "HALF_SUPPORT"
    DISJOINT_LIMIT = "DISJOINT_LIMIT"


@dataclass(frozen=True)
class ScaleMetrics:
    j: int
    b: int
    displacement_case: str
    displacement: int
    support_side: int
    support_pixels: int
    q_coeff_forward: int
    q_coeff_clean: int
    q_max_raw_forward_one_orientation: int
    q_max_raw_clean_one_orientation: int
    q_hv_raw_clean_scale: int
    distinct_cached_pixels_scale: int
    q_hv_cache_clean_scale: int
    half_sum_width: int
    signed_coefficient_width: int
    magnitude_width: int


@dataclass(frozen=True)
class ResultRow:
    J: int
    j: int
    b: int
    s_j: int
    displacement_case: str
    d_j: int
    q_coeff_forward: int
    q_coeff_clean: int
    q_max_raw_forward_one_orientation: int
    q_max_raw_clean_one_orientation: int
    q_hv_raw_clean_scale: int
    distinct_cached_pixels_scale: int
    q_hv_cache_clean_scale: int
    q_p_raw_cumulative: int
    q_p_cache_cumulative: int
    queried_data_bits_raw: int
    queried_data_bits_cache: int
    half_sum_width: int
    signed_coefficient_width: int
    magnitude_width: int


FORMULAS = {
    "Q_coeff_forward(j)": "s_j^2 = 4^j",
    "Q_coeff_clean(j)": "2*s_j^2",
    "Q_max_raw_forward(j,one_orientation)": "3*s_j^2",
    "Q_max_raw_clean(j,one_orientation)": "6*s_j^2",
    "Q_P_raw(J)": "12*sum_{j=1..J}(4^j) = 16*(4^J-1)",
    "U_j(d_j)": "s_j^2 + 4*s_j*min(d_j,s_j)",
    "Q_P_cache(J)": "2*sum_{j=1..J}(U_j(d_j))",
}

ASSUMPTIONS = [
    "One image-oracle call loads one b-bit pixel at a coherently supplied address.",
    "Raw and cached counts include compute and exact uncomputation.",
    "H and V central coefficients share one square support.",
    "Cached accounting reuses pixels within each scale but assumes no cross-scale nesting.",
    "Displacement cases are A0.1 sensitivities and do not freeze A2 geometry.",
    "Arithmetic operations and image queries are separate resource classes.",
]


def _require_j(j: int) -> None:
    if isinstance(j, bool) or not isinstance(j, int) or j < 1:
        raise ValueError("j must be in the positive integers")


def _require_b(b: int) -> None:
    if isinstance(b, bool) or not isinstance(b, int) or b < 1:
        raise ValueError("b must be positive")


def support_side(j: int) -> int:
    _require_j(j)
    return 1 << j


def displacement_for_case(case: DisplacementCase, side: int) -> int:
    if isinstance(side, bool) or not isinstance(side, int) or side < 1:
        raise ValueError("side must be positive")
    if not isinstance(case, DisplacementCase):
        raise ValueError("case must be a DisplacementCase")
    if case is DisplacementCase.UNIT:
        return 1
    if case is DisplacementCase.HALF_SUPPORT:
        return max(1, side // 2)
    return side


def half_sum_width(j: int, b: int) -> int:
    _require_j(j)
    _require_b(b)
    return b + 2 * j - 1


def signed_coefficient_width(j: int, b: int) -> int:
    return half_sum_width(j, b) + 1


def magnitude_width(j: int, b: int) -> int:
    return half_sum_width(j, b)


def raw_cumulative(J: int) -> int:
    _require_j(J)
    return 16 * (4**J - 1)


def scale_metrics(j: int, b: int, case: DisplacementCase) -> ScaleMetrics:
    _require_j(j)
    _require_b(b)
    side = support_side(j)
    pixels = side * side
    displacement = displacement_for_case(case, side)
    distinct = pixels + 4 * side * min(displacement, side)
    return ScaleMetrics(
        j=j,
        b=b,
        displacement_case=case.value,
        displacement=displacement,
        support_side=side,
        support_pixels=pixels,
        q_coeff_forward=pixels,
        q_coeff_clean=2 * pixels,
        q_max_raw_forward_one_orientation=3 * pixels,
        q_max_raw_clean_one_orientation=6 * pixels,
        q_hv_raw_clean_scale=12 * pixels,
        distinct_cached_pixels_scale=distinct,
        q_hv_cache_clean_scale=2 * distinct,
        half_sum_width=half_sum_width(j, b),
        signed_coefficient_width=signed_coefficient_width(j, b),
        magnitude_width=magnitude_width(j, b),
    )


def cache_cumulative(J: int, case: DisplacementCase) -> int:
    _require_j(J)
    return sum(scale_metrics(j, 1, case).q_hv_cache_clean_scale for j in range(1, J + 1))


def registered_rows() -> list[ResultRow]:
    rows: list[ResultRow] = []
    for J in REGISTERED_J:
        for b in REGISTERED_BIT_DEPTHS:
            for case in DisplacementCase:
                metric = scale_metrics(J, b, case)
                q_p_raw = raw_cumulative(J)
                q_p_cache = cache_cumulative(J, case)
                rows.append(
                    ResultRow(
                        J=J,
                        j=J,
                        b=b,
                        s_j=metric.support_side,
                        displacement_case=metric.displacement_case,
                        d_j=metric.displacement,
                        q_coeff_forward=metric.q_coeff_forward,
                        q_coeff_clean=metric.q_coeff_clean,
                        q_max_raw_forward_one_orientation=metric.q_max_raw_forward_one_orientation,
                        q_max_raw_clean_one_orientation=metric.q_max_raw_clean_one_orientation,
                        q_hv_raw_clean_scale=metric.q_hv_raw_clean_scale,
                        distinct_cached_pixels_scale=metric.distinct_cached_pixels_scale,
                        q_hv_cache_clean_scale=metric.q_hv_cache_clean_scale,
                        q_p_raw_cumulative=q_p_raw,
                        q_p_cache_cumulative=q_p_cache,
                        queried_data_bits_raw=b * q_p_raw,
                        queried_data_bits_cache=b * q_p_cache,
                        half_sum_width=metric.half_sum_width,
                        signed_coefficient_width=metric.signed_coefficient_width,
                        magnitude_width=metric.magnitude_width,
                    )
                )
    return rows


def payload(rows: list[ResultRow]) -> dict[str, object]:
    return {
        "schema_version": 1,
        "phase": "A0.1",
        "registered": {
            "J": list(REGISTERED_J),
            "bit_depths": list(REGISTERED_BIT_DEPTHS),
            "displacement_cases": [case.value for case in DisplacementCase],
        },
        "formulas": FORMULAS,
        "assumptions": ASSUMPTIONS,
        "rows": [asdict(row) for row in rows],
    }


def write_csv(path: str | Path, rows: list[ResultRow]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [field.name for field in fields(ResultRow)]
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


def write_json(path: str | Path, rows: list[ResultRow]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        json.dump(payload(rows), handle, indent=2, sort_keys=True)
        handle.write("\n")


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---:" if index else "---" for index in range(len(headers))) + " |",
    ]
    lines.extend(
        "| " + " | ".join(str(value) for value in row) + " |"
        for row in rows
    )
    return "\n".join(lines)


def render_markdown(rows: list[ResultRow]) -> str:
    by_j_case: dict[tuple[int, str], ResultRow] = {}
    by_j_b: dict[tuple[int, int], ResultRow] = {}
    for row in sorted(rows, key=lambda item: (item.J, item.b, item.displacement_case)):
        by_j_case.setdefault((row.J, row.displacement_case), row)
        by_j_b.setdefault((row.j, row.b), row)

    total_rows = []
    for J in REGISTERED_J:
        total_rows.append(
            (
                J,
                by_j_case[(J, DisplacementCase.UNIT.value)].q_p_raw_cumulative,
                by_j_case[(J, DisplacementCase.UNIT.value)].q_p_cache_cumulative,
                by_j_case[(J, DisplacementCase.HALF_SUPPORT.value)].q_p_cache_cumulative,
                by_j_case[(J, DisplacementCase.DISJOINT_LIMIT.value)].q_p_cache_cumulative,
            )
        )

    width_rows = [
        (
            row.j,
            row.b,
            row.s_j,
            row.half_sum_width,
            row.signed_coefficient_width,
            row.magnitude_width,
        )
        for row in (by_j_b[key] for key in sorted(by_j_b))
    ]

    sections = [
        "# A0.1 Support/Query Arithmetic",
        "",
        "## Scope and status",
        "",
        "This is a rough, conservative, reproducible A0.1 support/query accounting model for the candidate undecimated H/V cross-scale maxima-chain predicate.",
        "The estimates are not manuscript-grade and this report does not issue an A0 gate decision.",
        "Choices deferred to A2 remain labelled as sensitivities or assumptions rather than frozen design decisions.",
        "",
        "## Registered inputs",
        "",
        "- Scales: `J in {1, 2, 3, 4}` with per-scale index `j = 1, ..., J`.",
        "- Support side: `s_j = 2^j`.",
        "- Grayscale bit depths: `b in {8, 12, 16}`.",
        "- Primary orientations: H and V only.",
        "- Maxima test: one central response and two normal-direction neighbours per orientation and scale.",
        "- Displacement sensitivities: `UNIT`, `HALF_SUPPORT`, and `DISJOINT_LIMIT`.",
        "",
        "## Symbolic derivation",
        "",
        "One image-oracle invocation loads one `b`-bit pixel at a coherently supplied address, so `queried_data_bits = b * image_queries`. The raw and cached estimates include compute and exact inverse uncomputation.",
        "",
        "For one square H or V response, the two half-support sums partition the same square:",
        "",
        "- `Q_coeff_forward(j) = s_j^2 = 4^j`.",
        "- `Q_coeff_clean(j) = 2 s_j^2` because the inverse image loads are included.",
        "- `Q_max_raw_forward(j, one orientation) = 3 s_j^2`.",
        "- `Q_max_raw_clean(j, one orientation) = 6 s_j^2`.",
        "- H and V together require `Q_HV_raw_forward(j) = 6 s_j^2` and `Q_HV_raw_clean(j) = 12 s_j^2` without intra-predicate image-value reuse.",
        "",
        "The canonical raw cumulative estimate is:",
        "",
       "`Q_P_raw(J) = 16(4^J - 1)`. Equivalently, `Q_P_raw(J) = 12 sum(j=1..J)(4^j)`.",
        "",
        "For cached accounting, the H/V central coefficients share one support. Before A2 fixes exact geometry, the conservative distinct-pixel upper estimate is:",
        "",
        "`U_j(d_j) = s_j^2 + 4 s_j min(d_j, s_j)`.",
        "",
        "The cached cumulative estimate is `Q_P_cache(J; d_1, ..., d_J) = 2 sum(j=1..J)(U_j(d_j))`. The factor two is exact uncomputation. `UNIT` uses `d_j = 1`, `HALF_SUPPORT` uses `d_j = max(1, s_j/2)`, and `DISJOINT_LIMIT` uses `d_j = s_j` as the saturation bound.",
        "",
        "## Query totals",
        "",
        _markdown_table(
            ("J", "Q_P_raw(J)", "Q_P_cache(J; UNIT)", "Q_P_cache(J; HALF_SUPPORT)", "Q_P_cache(J; DISJOINT_LIMIT)"),
            total_rows,
        ),
        "",
        "The table reports image-oracle query counts after clean compute/uncompute. Queried-bit volume is reported separately in the machine-readable rows and scales with `b` without changing query counts.",
        "",
        "## Bit-depth and arithmetic widths",
        "",
        "For `n_j = s_j^2 = 2^(2j)` and `2^(2j-1)` pixels per half-support, the safe widths are:",
        "",
        "- `half_sum_width(j,b) = b + 2j - 1`.",
        "- `signed_coefficient_width(j,b) = b + 2j`.",
        "- `magnitude_width(j,b) = b + 2j - 1`.",
        "",
        _markdown_table(
            ("j", "b", "s_j", "half_sum_width", "signed_coefficient_width", "magnitude_width"),
            width_rows,
        ),
        "",
        "These widths cover exact extrema for pixels in `[0, 2^b - 1]`; increasing bit depth changes queried-bit volume and arithmetic widths, not image-query counts.",
        "",
        "## Arithmetic operation classes",
        "",
        "These are image-independent operation classes, not Toffoli, Clifford+T, depth, ancillary, or other gate counts:",
        "",
        "- Coefficient accumulator contributions: six H/V response evaluations per scale, with cached pixel values allowed to contribute to several accumulators.",
        "- Absolute-value operations: the central and two neighbouring responses for each of H and V.",
        "- Threshold comparisons: comparisons of the tested response magnitudes with the selected threshold.",
        "- Neighbour comparisons: two normal-direction comparisons per orientation using the asymmetric tie convention.",
        "- Conditional scale-counter updates: one conditional update per orientation per scale (two total across `L_H` and `L_V`), with corresponding inverse updates during clean uncomputation; the weights remain symbolic until A2 decisions are frozen.",
        "- Final orientation/threshold combination: the Boolean combination of the H/V maxima and threshold predicates.",
        "- Inverse operations required by clean uncomputation: reverse the image loads, accumulators, magnitudes, comparisons, and predicate workspace after use.",
        "",
        "The symbolic counter-width requirement is `counter_width = ceil(log2(sum_j w_j + 1))`; exact gate synthesis is outside A0.1.",
        "",
        "## Interpretation",
        "",
        "Intra-predicate caching lowers image-oracle queries when shifted supports overlap and H/V central supports are shared. It does not imply equal arithmetic savings: a cached pixel may feed several coefficient accumulators.",
        "The cached values are reversible within a predicate and do not claim classical cross-location reuse or cross-scale reuse. The displacement cases are sensitivity cases, so the savings are useful for comparison but are not a frozen circuit cost.",
        "",
        "## Assumptions and A2 deferrals",
        "",
        "- Raw and cached values include exact reversal of image loads and arithmetic workspace.",
        "- H and V central coefficients share one square support; shifted-support overlap is represented by `U_j(d_j)`.",
        "- `UNIT`, `HALF_SUPPORT`, and `DISJOINT_LIMIT` do not freeze A2 support coordinates, parity, centering, boundary reflection, or the local-max displacement convention.",
        "- No cross-scale nesting is assumed. A full cross-scale union may not be labelled `Q_P_cache` until A2 proves the nesting and reversible schedule.",
        "- The counts are rough and conservative, not manuscript-grade, and they do not decide the A0 gate.",
        "- Image queries, queried-bit volume, arithmetic widths, and operation classes are separate resource categories.",
        "",
        "## Reproduction",
        "",
        "From the workspace root, run:",
        "",
        "```text",
        "python scripts/a0_1_support_query_arithmetic.py",
        "```",
        "",
    ]
    return "\n".join(sections)


def write_markdown(path: str | Path, rows: list[ResultRow]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        handle.write(render_markdown(rows))


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate A0.1 support/query arithmetic artifacts")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parse_args(argv)
    rows = registered_rows()
    write_csv(arguments.csv, rows)
    write_json(arguments.json, rows)
    write_markdown(arguments.markdown, rows)
    print(f"Generated {len(rows)} registered rows")
    print(f"CSV: {arguments.csv.resolve()}")
    print(f"JSON: {arguments.json.resolve()}")
    print(f"Markdown: {arguments.markdown.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
