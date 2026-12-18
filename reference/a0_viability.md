# A0 Viability Map

## Scope and status

This deterministic map expands the 2112 registered A0.3 rows into 4224 task records (`T_FIND` and `T_K`). It is a provisional accounting overlay: labels are not proven runtime separations and are not manuscript-grade claims.

## Label semantics and precedence

- `BB_ADVANTAGE_ONLY` — Strict matched C-BB predicate-call advantage exists, but no structured IM-1 C-RAM advantage is recorded.
- `STRUCTURED_ADVANTAGE_POSSIBLE` — Strict matched C-BB advantage and strict image-query improvement over the provisional C-RAM proxy, excluding K=M stress rows.
- `CLASSICAL_REUSE_DOMINATES` — Quantum image queries are greater than or equal to the provisional C-RAM response-plus-output proxy.
- `PREDICATE_SUPPORT_DOMINATES` — A predicate-call advantage exists, but inherited Q_P support makes quantum image queries greater than or equal to matched C-BB.
- `INPUT_DOMINATED` — IM-0 explicit Theta(N) image loading is an overlay that forbids an end-to-end sublinear claim; it is not an IM-1 arithmetic comparison.
- `OUTPUT_DOMINATED` — Exactly T_K records whose upstream A0.3 row is the K=M stress test.
- `UNRESOLVED` — No strict matched black-box advantage exists, or the required comparison terms are not comparable.

Primary precedence is: unresolved without a strict matched C-BB advantage or comparable terms; then structured advantage only when non-stress and strictly below the C-RAM proxy; otherwise black-box advantage only. Diagnostic labels are emitted in the seven-label vocabulary order with the primary omitted.

## Symbolic derivation

For `M=Theta(N^beta)`, fixed `K`, and `Q_P=Theta(N^alpha)`, predicate calls scale as `Theta(N^((1-beta)/2))` and image queries as `Theta(N^(alpha + (1-beta)/2))`. The IM-1 sublinear condition is `alpha + (1-beta)/2 < 1`, equivalently `beta > 2*alpha - 1`.

- AF-1: `alpha=0`; fixed-pixel-scale predicate support gives exponent `(1-beta)/2`.
- AF-2: `alpha=1`; square/bounded-aspect scene-relative scaling has no sublinear regime for `0 <= beta <= 1`; `beta=1` is linear.
- AF-3: `0 < alpha < 1`; the threshold is `beta > 2*alpha - 1`.
- IM-0 explicit loading remains input-dominated; `K=M` remains output-dominated and is excluded from positive gate evidence.
- Inherited qualification: A0.2 inheritance preserves H and V orientation multiplicity and exact clean compute/uncompute; the factor two remains explicit in the C-RAM response proxy.

## Registered-map summary and representative rows

The registered map has 2112 upstream rows and 4224 records. Primary counts:
- `BB_ADVANTAGE_ONLY`: 1242
- `STRUCTURED_ADVANTAGE_POSSIBLE`: 2790
- `CLASSICAL_REUSE_DOMINATES`: 0
- `PREDICATE_SUPPORT_DOMINATES`: 0
- `INPUT_DOMINATED`: 0
- `OUTPUT_DOMINATED`: 0
- `UNRESOLVED`: 192

| task | N | M | J | K | policy | Q calls | Q image queries | C-BB | C-RAM | primary |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| T_FIND | 256 | 1 | 1 | 1 | RAW | 16 | 768 | 257/2 | 513 | BB_ADVANTAGE_ONLY |
| T_K | 256 | 4 | 1 | 1 | RAW | 8 | 384 | 257/5 | 513 | STRUCTURED_ADVANTAGE_POSSIBLE |
| T_K | 256 | 1 | 1 | 1 | RAW | 16 | 768 | 257/2 | 513 | BB_ADVANTAGE_ONLY |

## C-BB, C-RAM, input, and output qualifications

C-BB selects the exact minimum of random-with-replacement expectation, random-permutation/without-replacement expectation, and exhaustive/adversarial worst case. For `T_FIND`, the latter two use their K=1 forms `(N+1)/(M+1)` and `N-M+1`; all stored comparator fractions are reduced exactly.

The IM-1 provisional C-RAM proxy is `2*N*J + output_events`: H and V are explicit orientation paths, so the factor two is retained, and output events are `1` for `T_FIND` and `K` for `T_K`. The inherited A0.2 clean compute/uncompute qualification remains explicit.

IM-0 explicit `Theta(N)` loading is an input-dominated overlay, separate from the IM-1 arithmetic comparison. `T_K`, `K=M` records are exactly output-dominated and cannot supply positive gate evidence.

## Formal gate and dated sign-off

**Decision:** `A0_GREEN`  
**Decision ID:** `A0-GATE-2026-08-25-A0.4`  
**Date/timezone:** `2026-08-25` / `Asia/Calcutta`  
**Signer:** `Codex analytical gate executor`  
**Signature type:** `named reproducible analytical sign-off`  
**Evidence:** 1011 non-stress structured-positive `T_K` records; 4032 records with strict matched C-BB advantage; 0 stress structured-positive records.

Decision rule: non-stress T_K structured positive evidence or plausible symbolic crossover theorem. This is a provisional analytical sign-off and not manuscript-grade; no cryptographic or human signature is claimed.

## Limitations

The A0.3 quantum values are unit-constant amplitude-amplification order proxies, not exact BBHT/Grover calls or success guarantees. C-RAM response reuse is a provisional ledger proxy, not a frozen circuit/resource bound. Connectivity, reversible membership/update costs, exact constants, and end-to-end input loading remain qualifications for later phases.
Exact-arithmetic portability: Consumers must support arbitrary-precision integers for exact JSON numerator, denominator, and count fields. Consumers without arbitrary-precision integers must use the exact fraction text mirrors (the *_text fields).

## Reproduction

```text
python scripts/a0_4_viability_map.py
```
