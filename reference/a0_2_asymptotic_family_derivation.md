# A0.2 Asymptotic-Family Derivation

## Scope and preserved A0.1 arithmetic

This deterministic report derives the three mandatory asymptotic image families from the completed A0.1 support/query model.
All raw and cached model totals include clean compute/uncompute; H and V orientation multiplicity is preserved, and the factor two for clean uncomputation is retained.
No cross-scale nesting is assumed. Arithmetic and gate costs remain separate from image-oracle queries.

## A0.1 model status and limitations

The closed forms below are mathematically exact within the A0.1 conservative sensitivity/accounting model.
They are not frozen actual oracle costs and are not manuscript-grade.
Cached constants remain sensitivity/model estimates: A2 must prove support geometry and displacement plus a realizable reversible scheduling before actual cached-circuit constants can be established.
The raw/cached Theta exponents remain valid within this model; A0.2 does not freeze A2 geometry or a reversible schedule.

The closed forms within this model are:

- `Q_P_raw(J) = 16(4^J - 1)`.
- `Q_P_unit(J) = (8/3)(4^J - 1) + 16(2^J - 1)`.
- `Q_P_half(J) = 8(4^J - 1)`.
- `Q_P_disjoint(J) = (40/3)(4^J - 1)`.

Each is `Theta(4^J) = Theta(s_max^2)` for fixed policy. Cached policies change constants, not these exponents; the UNIT policy explicitly retains its lower-order `16(2^J - 1)` term.

## Theta proof certificates within the A0.1 model

Let `R_P(J) = Q_P(J) / 4^J`. For every integer `J >= 1`, the table gives positive lower and upper constants proving `lower * 4^J <= Q_P(J) <= upper * 4^J`, together with the exact normalized ratio and its limit.

| policy | lower bound | upper bound | normalized ratio | limit |
| --- | ---: | ---: | ---: | ---: |
| RAW | 12 * 4^J <= Q_P(J) | Q_P(J) <= 16 * 4^J | 16(1 - 4^-J) | 16 |
| UNIT | 2 * 4^J <= Q_P(J) | Q_P(J) <= 32/3 * 4^J | (8/3)(1 - 4^-J) + 16(2^-J - 4^-J) | 8/3 |
| HALF_SUPPORT | 6 * 4^J <= Q_P(J) | Q_P(J) <= 8 * 4^J | 8(1 - 4^-J) | 8 |
| DISJOINT_LIMIT | 10 * 4^J <= Q_P(J) | Q_P(J) <= 40/3 * 4^J | (40/3)(1 - 4^-J) | 40/3 |

For UNIT, `16(2^J - 1) / 4^J = 16(2^-J - 4^-J)` and `2^J / 4^J = 2^-J -> 0`, so the lower-order term cannot change the exponent.

## Registered A0.1 totals

| J | Q_P_raw(J) | Q_P_unit(J) | Q_P_half(J) | Q_P_disjoint(J) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 48 | 24 | 24 | 40 |
| 2 | 240 | 88 | 120 | 200 |
| 3 | 1008 | 280 | 504 | 840 |
| 4 | 4080 | 920 | 2040 | 3400 |

A queried-bit volume is a separate resource: `queried_data_bits = b * Q_P`. Fixed bit depth changes the multiplicative constant, not the N exponent; growing `b(N)` contributes a multiplicative `b(N)` factor.

## AF-1 — fixed-pixel-scale family

Held fixed: bit depth `b`, cache/displacement policy, and `J = J0 = O(1)` while `N -> infinity` by enlarging the image domain.

With `s_max = 2^J0 = O(1)`, `Q_P(N) = Q_P(J0; policy) = Theta(1)` and queried-bit volume is also `Theta(1)` for fixed `b`.
This remains finite/filter-bank multiscale, but it is not a scene-relative scale-space limit.

## AF-2 — scene-relative-scale family

Held fixed: bit depth `b`, cache/displacement policy, explicit A0.1 support accounting, and no cross-scale nesting. Let `s_max = Theta(min(H,W))` and `J = Theta(log2(min(H,W)))`.

Then `Q_P = Theta(4^J) = Theta(s_max^2) = Theta(min(H,W)^2)`.
For square or bounded aspect ratio image families, `min(H,W)^2 = Theta(HW) = Theta(N)`, so and only so does this simplify to `Theta(N)`.
For an unbounded aspect-ratio family, `min(H,W)^2` may be `o(N)`; no universal `Theta(N)` claim is made.

## AF-3 — intermediate-growth sensitivity family

Held fixed: `0 < alpha < 1`, bit depth `b`, cache/displacement policy, H/V multiplicity, clean uncomputation, and no cross-scale nesting. Let `s_max = Theta(N^(alpha/2))` and `J = (alpha/2) log2 N + O(1)`.

Therefore `Q_P(N) = Theta(s_max^2) = Theta(N^alpha)`. For fixed `b`, queried-bit volume has the same `N^alpha` exponent; if `b = b(N)`, it is multiplied by `b(N)`.

## Structured theorem assumptions

### AF-1 — fixed-pixel-scale family

Held fixed: bit depth b; cache/displacement policy; finite registered scale set and H/V predicate definition.

- Limit: N = N -> infinity by enlarging the image domain; J = J0 = O(1) held fixed; s_max = 2^J0 = O(1) held fixed.
- Query scaling: `Theta(1)`.
- A0.1 inheritance: A0.1 model accounting preserves both H and V orientation paths and exact clean compute/uncompute, and no cross-scale nesting; cached policies change constants, not exponents. The clean-compute/uncompute factor two remains in every policy.

### AF-2 — scene-relative-scale family

Held fixed: bit depth b; cache/displacement policy; explicit-support A0.1 query accounting and no cross-scale nesting.

- Limit: image_dimensions = image dimensions grow with s_max = Theta(min(H,W)); J = Theta(log2(min(H,W))); s_max = Theta(min(H,W)).
- Query scaling: `Theta(min(H,W)^2)`.
- A0.1 inheritance: A0.1 model accounting preserves both H and V orientation paths and exact clean compute/uncompute, and no cross-scale nesting; cached policies change constants, not exponents. The clean-compute/uncompute factor two remains in every policy.

### AF-3 — intermediate-growth sensitivity family

Held fixed: alpha in (0,1); bit depth b; cache/displacement policy; A0.1 H/V multiplicity, clean uncomputation, and no cross-scale nesting.

- Limit: N = N -> infinity; alpha = fixed 0 < alpha < 1; s_max = Theta(N^(alpha/2)); J = (alpha/2) log2 N + O(1).
- Query scaling: `Theta(N^alpha)`.
- A0.1 inheritance: A0.1 model accounting preserves both H and V orientation paths and exact clean compute/uncompute, and no cross-scale nesting; cached policies change constants, not exponents. The clean-compute/uncompute factor two remains in every policy.

## Reproduction

From the workspace root, run:

```text
python scripts/a0_2_asymptotic_family_derivation.py
```
