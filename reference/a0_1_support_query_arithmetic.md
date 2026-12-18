# A0.1 Support/Query Arithmetic

## Scope and status

This is a rough, conservative, reproducible A0.1 support/query accounting model for the candidate undecimated H/V cross-scale maxima-chain predicate.
The estimates are not manuscript-grade and this report does not issue an A0 gate decision.
Choices deferred to A2 remain labelled as sensitivities or assumptions rather than frozen design decisions.

## Registered inputs

- Scales: `J in {1, 2, 3, 4}` with per-scale index `j = 1, ..., J`.
- Support side: `s_j = 2^j`.
- Grayscale bit depths: `b in {8, 12, 16}`.
- Primary orientations: H and V only.
- Maxima test: one central response and two normal-direction neighbours per orientation and scale.
- Displacement sensitivities: `UNIT`, `HALF_SUPPORT`, and `DISJOINT_LIMIT`.

## Symbolic derivation

One image-oracle invocation loads one `b`-bit pixel at a coherently supplied address, so `queried_data_bits = b * image_queries`. The raw and cached estimates include compute and exact inverse uncomputation.

For one square H or V response, the two half-support sums partition the same square:

- `Q_coeff_forward(j) = s_j^2 = 4^j`.
- `Q_coeff_clean(j) = 2 s_j^2` because the inverse image loads are included.
- `Q_max_raw_forward(j, one orientation) = 3 s_j^2`.
- `Q_max_raw_clean(j, one orientation) = 6 s_j^2`.
- H and V together require `Q_HV_raw_forward(j) = 6 s_j^2` and `Q_HV_raw_clean(j) = 12 s_j^2` without intra-predicate image-value reuse.

The canonical raw cumulative estimate is:

`Q_P_raw(J) = 16(4^J - 1)`. Equivalently, `Q_P_raw(J) = 12 sum(j=1..J)(4^j)`.

For cached accounting, the H/V central coefficients share one support. Before A2 fixes exact geometry, the conservative distinct-pixel upper estimate is:

`U_j(d_j) = s_j^2 + 4 s_j min(d_j, s_j)`.

The cached cumulative estimate is `Q_P_cache(J; d_1, ..., d_J) = 2 sum(j=1..J)(U_j(d_j))`. The factor two is exact uncomputation. `UNIT` uses `d_j = 1`, `HALF_SUPPORT` uses `d_j = max(1, s_j/2)`, and `DISJOINT_LIMIT` uses `d_j = s_j` as the saturation bound.

## Query totals

| J | Q_P_raw(J) | Q_P_cache(J; UNIT) | Q_P_cache(J; HALF_SUPPORT) | Q_P_cache(J; DISJOINT_LIMIT) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 48 | 24 | 24 | 40 |
| 2 | 240 | 88 | 120 | 200 |
| 3 | 1008 | 280 | 504 | 840 |
| 4 | 4080 | 920 | 2040 | 3400 |

The table reports image-oracle query counts after clean compute/uncompute. Queried-bit volume is reported separately in the machine-readable rows and scales with `b` without changing query counts.

## Bit-depth and arithmetic widths

For `n_j = s_j^2 = 2^(2j)` and `2^(2j-1)` pixels per half-support, the safe widths are:

- `half_sum_width(j,b) = b + 2j - 1`.
- `signed_coefficient_width(j,b) = b + 2j`.
- `magnitude_width(j,b) = b + 2j - 1`.

| j | b | s_j | half_sum_width | signed_coefficient_width | magnitude_width |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 8 | 2 | 9 | 10 | 9 |
| 1 | 12 | 2 | 13 | 14 | 13 |
| 1 | 16 | 2 | 17 | 18 | 17 |
| 2 | 8 | 4 | 11 | 12 | 11 |
| 2 | 12 | 4 | 15 | 16 | 15 |
| 2 | 16 | 4 | 19 | 20 | 19 |
| 3 | 8 | 8 | 13 | 14 | 13 |
| 3 | 12 | 8 | 17 | 18 | 17 |
| 3 | 16 | 8 | 21 | 22 | 21 |
| 4 | 8 | 16 | 15 | 16 | 15 |
| 4 | 12 | 16 | 19 | 20 | 19 |
| 4 | 16 | 16 | 23 | 24 | 23 |

These widths cover exact extrema for pixels in `[0, 2^b - 1]`; increasing bit depth changes queried-bit volume and arithmetic widths, not image-query counts.

## Arithmetic operation classes

These are image-independent operation classes, not Toffoli, Clifford+T, depth, ancillary, or other gate counts:

- Coefficient accumulator contributions: six H/V response evaluations per scale, with cached pixel values allowed to contribute to several accumulators.
- Absolute-value operations: the central and two neighbouring responses for each of H and V.
- Threshold comparisons: comparisons of the tested response magnitudes with the selected threshold.
- Neighbour comparisons: two normal-direction comparisons per orientation using the asymmetric tie convention.
- Conditional scale-counter updates: one conditional update per orientation per scale (two total across `L_H` and `L_V`), with corresponding inverse updates during clean uncomputation; the weights remain symbolic until A2 decisions are frozen.
- Final orientation/threshold combination: the Boolean combination of the H/V maxima and threshold predicates.
- Inverse operations required by clean uncomputation: reverse the image loads, accumulators, magnitudes, comparisons, and predicate workspace after use.

The symbolic counter-width requirement is `counter_width = ceil(log2(sum_j w_j + 1))`; exact gate synthesis is outside A0.1.

## Interpretation

Intra-predicate caching lowers image-oracle queries when shifted supports overlap and H/V central supports are shared. It does not imply equal arithmetic savings: a cached pixel may feed several coefficient accumulators.
The cached values are reversible within a predicate and do not claim classical cross-location reuse or cross-scale reuse. The displacement cases are sensitivity cases, so the savings are useful for comparison but are not a frozen circuit cost.

## Assumptions and A2 deferrals

- Raw and cached values include exact reversal of image loads and arithmetic workspace.
- H and V central coefficients share one square support; shifted-support overlap is represented by `U_j(d_j)`.
- `UNIT`, `HALF_SUPPORT`, and `DISJOINT_LIMIT` do not freeze A2 support coordinates, parity, centering, boundary reflection, or the local-max displacement convention.
- No cross-scale nesting is assumed. A full cross-scale union may not be labelled `Q_P_cache` until A2 proves the nesting and reversible schedule.
- The counts are rough and conservative, not manuscript-grade, and they do not decide the A0 gate.
- Image queries, queried-bit volume, arithmetic widths, and operation classes are separate resource categories.

## Reproduction

From the workspace root, run:

```text
python scripts/a0_1_support_query_arithmetic.py
```
