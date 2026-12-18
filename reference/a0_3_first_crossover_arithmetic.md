# A0.3 First Crossover Arithmetic

## Scope and status

This is conservative A0 arithmetic for a representative first-crossover grid. It is not exact frozen A2/C6 oracle accounting and is not manuscript-grade.
No A0.4 viability classification or A0 gate decision is issued here.

## Registered grid

The deterministic grid contains **2112 rows** over square-image N = `[256, 1024, 4096, 16384]`, rho = `1/256, 1/64, 1/16, 1/4`, J = `[1, 2, 3, 4]`, all four inherited Q_P policies, and connectivity classes `ISOLATED_UNSTRUCTURED, MULTI_COMPONENT, SINGLE_CONNECTED_COMPONENT`.
K variants are deduplicated from `1`, `min(4,M)`, and `M`; each `K=M stress test` row is retained and explicitly labelled.

| connectivity class | semantics |
| --- | --- |
| ISOLATED_UNSTRUCTURED | Marked locations have no assumed connected contour; no contour shortcut. |
| MULTI_COMPONENT | Marked locations may form multiple components; component/seed accounting is required. |
| SINGLE_CONNECTED_COMPONENT | One connected component is assumed; conditional contour traversal is allowed only after a valid seed and same-component output condition. |

## Quantum order proxy

The quantum arithmetic uses a **unit-constant amplitude-amplification order proxy**, explicitly **not exact BBHT/Grover calls** and with **no success-probability guarantee**.

- `T_find predicate calls = ceil(sqrt(N/M))`, evaluated with exact integer arithmetic.
- `T_K sequential-exclusion predicate calls = sum_{r=0}^{K-1} ceil(sqrt(N/(M-r)))`.
- `image queries = predicate calls * inherited A0.2 Q_P(J, policy)`, exactly.
- Inherited A0.2 Q_P values preserve H and V orientation multiplicity and exact clean compute/uncompute; A0.3 does not alter that accounting.
- Sequential exclusion/update is an optimistic accounting assumption; actual reversible membership/update cost is deferred to D2.
- K=M is a stress test with `Theta(sqrt(N*M))` order behavior and an `Omega(K)` output lower bound; it is not presented as a speedup or as the primary task.

### Inherited A0.2 Q_P values

The four policy expressions below are imported from A0.2; A0.3 does not duplicate or redefine their arithmetic.

- `RAW`: `Q_P_raw(J) = 16(4^J - 1)`.
- `UNIT`: `Q_P_unit(J) = (8/3)(4^J - 1) + 16(2^J - 1)`.
- `HALF_SUPPORT`: `Q_P_half(J) = 8(4^J - 1)`.
- `DISJOINT_LIMIT`: `Q_P_disjoint(J) = (40/3)(4^J - 1)`.

| policy | Q_P(J=2) | Q_P(J=4) |
| --- | ---: | ---: |
| RAW | 240 | 4080 |
| UNIT | 88 | 920 |
| HALF_SUPPORT | 120 | 2040 |
| DISJOINT_LIMIT | 200 | 3400 |

### Representative quantum rows

| N | rho | M | J | K | policy | connectivity | T_find | T_K | Q_P | T_K image queries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 256 | 1/64 | 4 | 2 | 1 | RAW | ISOLATED_UNSTRUCTURED | 8 | 8 | 240 | 1920 |
| 256 | 1/64 | 4 | 2 | 4 | RAW | ISOLATED_UNSTRUCTURED | 8 | 46 | 240 | 11040 |
| 256 | 1/64 | 4 | 2 | 1 | RAW | MULTI_COMPONENT | 8 | 8 | 240 | 1920 |

## C-BB matched black-box comparison

C-BB receives the same Boolean predicate as a black box. Random-with-replacement values are **expected** query counts; random-permutation values are **expected** probes without replacement; exhaustive values are **guaranteed/adversarial worst-case** probes.

- Random with replacement, first hit: `N/M` expected.
- Random with replacement, K distinct: `sum_{r=0}^{K-1} N/(M-r)` expected, stored as exact reduced fractions.
- Random permutation / without replacement to the K-th mark: `K*(N+1)/(M+1)` expected.
- Exhaustive/adversarial worst case to K marks: `N-M+K`; K=M gives N.

## C-RAM upper-bound ledger

C-RAM has ordinary writable memory and may reuse image computations. The entries below are symbolic validity-qualified bounds plus only the frozen primitive event counts.

- One-pass image loading: `N random-access pixel reads`, `Theta(N)`.
- Integral/prefix preprocessing where rectangular box sums are valid: `O(N)` build work and memory, then `O(N*J)` location-scale response/predicate sweep.
- The response event count is `2*N*J`: H and V are one explicit event per orientation, location, and scale. The H/V factor two is not collapsed.
- Recursive/separable multiscale computation: `O(N*J)` conservative upper bound unless a stronger frozen recurrence is later proved.
- Output of K distinct locations: `Omega(K)` and `O(K)` emission once known.
- Single connected component: conditional `O(K)` contour traversal only after a valid seed and when requested outputs lie in that component.
- Multi-component: require component/seed accounting; do not collapse fragmented components to `O(K)`.
- Isolated/unstructured: no contour shortcut.

A universal output-sensitive shortcut is not asserted: any formula resembling `O(N/M+K)` requires connectivity assumptions and a proved task-specific bound.

## Input accounting

- **IM-1:** random-access intensity-oracle arithmetic used for this query comparison.
- **IM-0:** explicit classical image loading is charged `Theta(N)`; when it is included, end-to-end sublinear claims are forbidden.
- IM-1 oracle-query comparison and IM-0 explicit image loading are distinct resource statements.

## Explicit exclusions

- No A0.4 viability classification.
- No A0 gate decision.
- No A0.4 labels are assigned to grid rows.
- No exact frozen A2/C6 oracle accounting.
- No manuscript-grade claim.

## Reproduction

```text
python scripts/a0_3_first_crossover_arithmetic.py
```
