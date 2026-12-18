# A2 Normative Algorithm Specification — Quantum Cross-Scale Wavelet Maxima Search

This document is the frozen A2 mathematical contract for the QCWMS predicate. It is authoritative for definitions; the machine-readable mirror is `artifacts/a2_predicate_fixtures.json`. Any disagreement between this Markdown specification and the ledger is a blocking freeze failure, not a downstream choice.

## Freeze metadata and authority

| Field | Frozen value |
|---|---|
| Phase | A2 — mathematical predicate freeze |
| Artifact | `algorithm_spec.md` |
| Status | `FROZEN` |
| Frozen on | 2026-08-30 / Asia/Calcutta |
| Upstream A1 artifact | `claim_spec.md` (`A1_0_PROCEED`) |
| Fixture ledger | `artifacts/a2_predicate_fixtures.json` |
| Ledger schema | `A2_FIXTURES_V1` |
| Fixture ledger SHA-256 | `2b0d8170e9255c1be845c375ab6b79ef73a393a6897f512eeb6439bdf9c20cac` |
| Numeric encoding | JSON integers and reduced rational text; no floats |
| Execution boundary | Phase A2 only; local no-Git workflow |

The A1 task, input-model, asymptotic-family, and comparator blocks below are copied from `claim_spec.md` without semantic edits. A2 freezes the predicate and its finite development grid; it does not select an operating point, recalculate A0 arithmetic, or assert a new firstness result. M-001 requires UTF-8/LF/final-newline bytes, M-002 requires distinct H/V score paths and clean inverse paths, and M-003 requires every bracketed citation to resolve through the registered A1.0 source map.

## Mathematical domain and invalid addresses

For image height `H >= 1`, width `W >= 1`, and bit depth `b >= 1`, define

```text
Omega = {0, ..., H-1} x {0, ..., W-1}
I : Omega -> {0, ..., 2^b - 1}
```

The predicate is defined on `Omega`. A binary address register may encode values outside `Omega`; invalid encodings have `g_T(x)=0`, are unmarked, receive no marked phase, and leave all work registers clean. The total image oracle returns zero intensity on an invalid address. Invalid encodings are not valid image locations and modular wraparound is not a boundary convention.

## Exact H/V support coordinates

For scale `j >= 1`,

```text
s_j = 2^j
h_j = 2^(j-1)
```

The undecimated response is evaluated at every original-lattice address `x=(r,c)`. The support is half-open and anchored with `x` as the first row/column of the positive half:

```text
row_all(j) = {-h_j, ..., h_j-1}
col_all(j) = {-h_j, ..., h_j-1}
negative_half(j) = {-h_j, ..., -1}
positive_half(j) = {0, ..., h_j-1}
```

For H, rows use `row_all(j)`, columns use `negative_half(j)` for `left_sum` and `positive_half(j)` for `right_sum`. For V, rows use `negative_half(j)` for `top_sum` and `positive_half(j)` for `bottom_sum`, while columns use `col_all(j)`. Each half has exactly

```text
n_half(j) = 2^(2j-1)
```

samples counted with multiplicity after reflection. The exact signed and magnitude responses are:

```text
C_(j,H) = left_sum - right_sum
C_(j,V) = top_sum - bottom_sum
A_(j,o)(x) = abs(C_(j,o)(x))
```

There is no decimation, subpixel centering, diagonal primary channel, implicit phase shift, support truncation, or silent clipping. Cross-scale registration is the identity `pi_j(x)=x`.

## Reflection and boundary convention

For an axis of length `L`, integer address `q`, and period `2L`, let `t = q mod (2L)` be the canonical nonnegative remainder. Define edge-inclusive symmetric reflection exactly by

```text
reflect_L(q) = t                 if 0 <= t < L
               2L - 1 - t       if L <= t < 2L
```

This is defined for `L=1` and always returns a valid coordinate. Reflection is applied independently to row and column coordinates. Reflected supports are multisets: if multiple raw support offsets reflect to one pixel, that pixel contributes once per raw offset, preserving multiplicity. Periodic wraparound, zero padding, silent clipping, and support truncation are forbidden. Invalid encoded addresses remain unmarked rather than being reflected into `Omega`.

## Arithmetic widths

For input values in `{0, ..., 2^b-1}`, provision the exact logical widths

```text
half_sum_width(j,b) = b + 2j - 1
signed_response_width(j,b) = b + 2j
magnitude_width(j,b) = b + 2j - 1
```

A half sum has `n_half(j)` terms. Signed responses use two's-complement semantics and intermediate arithmetic must not overflow, saturate, or silently reduce modulo a smaller width. For positive integer weights, an orientation score has width

```text
score_width = ceil(log2(sum_j(w_j) + 1))
```

These widths cover both exact extrema; they are logical role widths, not a claim that all physical registers are simultaneously allocated.

## Undecimated lattice and translation rule

Every scale is evaluated on the original `H x W` lattice with no downsampling. The response support is translated by the identity registration `pi_j(x)=x`; only the support offsets change with `j`. A registered interior mask excludes every central location and unit normal neighbour whose largest support invokes reflection. For an image/mask translated by `(dr,dc)`, all raw supports translate by `(dr,dc)` and signed responses, magnitudes, threshold decisions, maxima bits, scores, orientation marks, and `g_T` must agree at paired interior points. Boundary checks are separate evidence for reflection and are not used to establish interior translation equivariance.

## Scale-normalized threshold

Let the registered normalized threshold be the reduced rational `lambda = p/q`, with `0 < p <= q` and `gcd(p,q)=1`. No floating-point division is part of the predicate. The exact threshold comparison is

```text
q*A_(j,o)(x) >= p*n_half(j)*(2^b-1)
```

Equivalently, the integer threshold is the ceiling of the normalized right-hand quantity. The same `lambda` and integer threshold sequence apply to H and V, preserving transpose symmetry. Thresholds are configuration constants; per-image statistics, hidden quantiles, and post-hoc normalization are forbidden.

## Local maximum, displacement, and tie rule

The normal-direction displacements are distinct and fixed at every scale:

```text
Delta_H(j) = (0,1)
Delta_V(j) = (1,0)
```

The local maximum bit is

```text
m_(j,o)(x) = 1 iff
    A_(j,o)(x) passes the registered threshold
    and A_(j,o)(x) >= A_(j,o)(x - Delta_o(j))
    and A_(j,o)(x) >  A_(j,o)(x + Delta_o(j))
```

The weak comparison is toward the negative-direction neighbour and the strict comparison is toward the positive-direction neighbour. An eligible flat plateau therefore selects its positive-direction endpoint. Equal-magnitude ties are not centered, duplicated, or returned at every plateau point.

## Sign consistency, scores, and hard mark

For score notation, define the registered sign-consistency indicator formally:

```text
s_(j,o)(x) = sign_consistent_(j,o)(x) in {0,1}
s_(j,o)(x)=1 iff sign_policy=OFF or
    [C_(j,o)(x) != 0 and C_(1,o)(x) != 0
     and sign(C_(j,o)(x)) = sign(C_(1,o)(x))]
s_(j,o)(x)=0 otherwise
```

Under `OFF`, every local maximum contributes. Under `ANCHOR_FINE`, a local maximum contributes only when this indicator is one. The positive threshold grid ensures an eligible local maximum has a nonzero response.

The separate orientation scores are defined exactly as

```text
L_o(x) = sum_j w_j*m_(j,o)(x)*s_(j,o)(x)
```

where `UNIFORM` has `w_j=1` and `COARSE_LINEAR` has `w_j=j`. With `L_min = ceil(kappa * sum_j(w_j))`, evaluated by exact cross-multiplication,

```text
orientation_mark_o(x) =
    [L_o(x) >= L_min]
    and [fine-scale floor is OFF or A_(1,o)(x) passes its floor]
g_T(x) = orientation_mark_H(x) OR orientation_mark_V(x)
```

The optional policy is defined exactly as `ON_AT_PRIMARY_THRESHOLD` iff `A_(1,o)(x) >= tau_1`; `OFF` imposes no fine-scale floor. For `lambda=p/q`, the primary threshold is `tau_1 = ceil(p*n_half(1)*(2^b-1)/q)`. `L_H` and `L_V` are distinct logical score roles. At every scale the clean compute path performs one conditional H score update and one conditional V score update: **two forward updates**. Exact reversal performs their corresponding **two inverse updates**; the orientation paths may not be collapsed into a single counter.

## Frozen A7 candidate grid

The finite development grid is frozen exactly:

```text
J in {2,3,4}; J=1 is single-scale ablation only
lambda in {1/32,1/16,1/8,1/4}
weights in {UNIFORM, COARSE_LINEAR}
kappa in {1/2,3/4,1}
sign policy in {OFF, ANCHOR_FINE}
fine floor in {OFF, ON_AT_PRIMARY_THRESHOLD}
```

The scale set is `{1, ..., J}`. A7 selects one operating point using development data only, from this grid; held-out data do not select or alter the predicate. A7 may not invent weights, support sizes, thresholds, displacements, signs, or normalization rules.

## Input, output, and work registers

Let `addr_width(L)=max(1,ceil(log2(L)))` and `h_max=2^(J-1)`. The phase-oracle interface has row register `R` of width `addr_width(H)`, column register `C` of width `addr_width(W)`, and a phase target `P` prepared as `|->`. Registered configuration values are compile-time constants, not quantum inputs.

The clean-work ledger contains these semantic roles:

- an address-valid flag;
- signed raw row and column roles with widths `1+ceil(log2(H+h_max))` and `1+ceil(log2(W+h_max))`;
- reflected row and column roles of address width;
- `J`-bit two's-complement support-offset roles covering `[-h_max,h_max-1]`;
- one `b`-bit queried-intensity role;
- negative- and positive-half sum roles for central, negative-neighbour, and positive-neighbour H and V responses, each of `half_sum_width(J,b)`;
- central, negative-neighbour, and positive-neighbour signed-response roles for H and V, each of `signed_response_width(J,b)`;
- corresponding magnitude roles of `magnitude_width(J,b)`;
- threshold, neighbour-comparison, sign, maxima, and fine-floor flags;
- distinct `L_H` and `L_V` score roles of `score_width`;
- one final Boolean mark role.

These are semantic roles; physical registers may be sequentially reused only after exact uncomputation. The data flow is support/address generation, image query, exact H/V sums, absolute values, threshold and local-max comparisons, sign gating, separate H/V score updates, orientation/floor combination, phase kickback, and exact reversal of every computation. No intermediate measurement is permitted. Acceptance requires `classical_mark == quantum_phase_mark`, all work registers return to `|0>`, and `O_P * O_P = Identity` up to global phase.

## Retrieval tasks

The following five-row table is copied verbatim from the frozen A1 claim specification:

| Task | Required output | Quantum claim allowed? |
|---|---|---|
| `T_find` | one marked location with success >= 2/3 | yes, model-conditioned |
| `T_sample` | sample marked locations from the search distribution | yes, model-conditioned |
| `T_K` | `K` distinct marked locations | yes only with full duplicate/update cost |
| `T_component` | retrieve/trace one connected marked component | exploratory unless theorem completed |
| `T_dense` | output N-bit edge map | **no sublinear-output claim** |

`T_component` remains exploratory because connected marked structure may favour contour tracing. `T_dense` outputs an `N`-bit edge map and admits **no sublinear-output claim**. Every speed or resource sentence must name its task, input model, asymptotic family, and classical comparator. In shorthand, every speed statement names task, IM, AF, and comparator. Image loading and state preparation remain charged, as do charged preprocessing/input costs, ordinary writable memory, duplicate suppression, component-tracing, preprocessing, and output/readout costs; no comparator restriction may be introduced after freeze.

## Input models

#### IM-0 — explicit classical image

The image begins as an ordinary classical array. Any QROM/state preparation is
charged. If image loading is `Theta(N)`, an end-to-end sublinear claim is
forbidden.

#### IM-1 — random-access intensity oracle

A reversible oracle is available:

```text
O_I : |x>|z> -> |x>|z XOR I(x)>
```

One invocation is one image query. The classical comparator receives the same
random-access image interface and ordinary writable memory unless the analysis
is explicitly labelled black-box predicate search.

#### IM-2 — quantum-native upstream data

The intensity/local-data interface is produced by an upstream quantum process
without first materialising all `N` values classically. This is future-facing
and is reported separately.

#### IM-3 — preprocessed classical data structure

For fairness analysis, allow a classical algorithm to pay a declared
preprocessing cost `P_C(N,J)` and store reusable sufficient statistics such as
integral images/prefix sums, recursive/separable wavelet responses, cached local
coefficients, and contour adjacency structures. IM-3 is not given to the
quantum method for free. If an equivalent quantum data structure is proposed,
its preparation and query costs are charged explicitly. [Fillinger2013QuantumDataStructures]

## Classical comparator models

#### C-BB — matched black-box predicate search

Classical and quantum methods receive access to the same Boolean predicate
`g_T(x)` as a black box.

This is the correct model for the textbook comparison:

```text
classical random-query T_find:  O(N/M)
quantum amplitude amplification: O(sqrt(N/M))
```

This comparison is retained because it is mathematically valid, but it is
never presented as the whole image-processing story. Generic amplitude-
amplification and unknown-marked-count controls are attributed through
[BoyerBrassardHoyerTapp1998BBHT] and [BrassardHoyerMoscaTapp2000Amplitude].

#### C-RAM — structure-exploiting image algorithm

The classical method receives random-access pixels plus normal RAM and may:

- cache values;
- reuse overlapping support sums;
- build integral images;
- use recursive/separable filtering;
- trace connected contours;
- reuse already-computed coefficients;
- choose any deterministic or randomized algorithm that solves the same
  declared output task without using ground truth.

All preprocessing and memory are reported, but reuse is not artificially
forbidden. A C-RAM comparison is not replaced by a deliberately weak
black-box baseline. Classical preprocessing and quantum-oracle overhead
trade-offs remain an explicit qualification, as in [BiassePring2021Preprocessing].

#### Optional C-STREAM

A streaming/no-large-memory classical comparator may be included as an
engineering sensitivity analysis but cannot replace C-RAM in the main theorem.

## Asymptotic image families

#### AF-1 — fixed-pixel-scale family

```text
J = J0 = O(1)
s_max = 2^J0 = O(1)
N -> infinity by enlarging the image domain
```

Interpretation: the algorithm detects features over a fixed set of pixel-scale
neighbourhoods in increasingly large images.

In AF-1, a properly local predicate can have `Q_P = O(1)` image queries with
respect to `N`, though the constant may be large. This is genuinely
multiscale in the finite/filter-bank sense, but it is not a scene-relative
scale-space limit.

#### AF-2 — scene-relative-scale family

The largest support is a fixed fraction of an image side:

```text
s_max = Theta(min(H,W))
J = Theta(log min(H,W))
```

For a naive explicit support sum on a square image, the coarsest support
contains `Theta(N)` pixels. Therefore one predicate can become `Theta(N)` in
image queries unless a nontrivial reusable/queryable data structure is
available.

#### AF-3 — intermediate growth sensitivity

Register

```text
s_max = Theta(N^alpha/2)   for 0 < alpha < 1
```

or an equivalent side-length parameterization. This exposes how quickly any
advantage collapses as the physical scale range grows. No theorem may silently
switch between AF-1 and AF-2.

## Hand-worked 8x8 fixtures

The 8x8 records use `H=W=8`, `b=8`, explicit integer images, edge-inclusive reflection, and the half-open support convention. `F8_REFLECT_COORDINATE_CODED` is deliberately a **geometry/boundary-only** fixture: it registers no predicate configuration or maxima/score fields, so predicate-only fields are not applicable rather than missing. Its explicit image rule, reflection checks, and selected response queries are rendered here. Raw coordinate/value traces remain authoritative in `artifacts/a2_predicate_fixtures.json`.

### F8_REFLECT_COORDINATE_CODED — geometry/boundary-only

Image formula: `I(r,c)=8r+c`; the explicit registered image is:

```text
[0, 1, 2, 3, 4, 5, 6, 7]
[8, 9, 10, 11, 12, 13, 14, 15]
[16, 17, 18, 19, 20, 21, 22, 23]
[24, 25, 26, 27, 28, 29, 30, 31]
[32, 33, 34, 35, 36, 37, 38, 39]
[40, 41, 42, 43, 44, 45, 46, 47]
[48, 49, 50, 51, 52, 53, 54, 55]
[56, 57, 58, 59, 60, 61, 62, 63]
```

| axis_length | raw | reflected |
| --- | --- | --- |
| 8 | [-2, -1, 0, 1] | [1, 0, 0, 1] |
| 8 | [6, 7, 8, 9] | [6, 7, 7, 6] |

| coordinate | H negative_sum | H positive_sum | H signed_response | H magnitude | V negative_sum | V positive_sum | V signed_response | V magnitude |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| (0,0) | 36 | 36 | 0 | 0 | 36 | 36 | 0 | 0 |
| (0,1) | 32 | 44 | -12 | 12 | 38 | 38 | 0 | 0 |
| (1,0) | 52 | 52 | 0 | 0 | 4 | 100 | -96 | 96 |

### F8_VERTICAL_STEP — predicate fixture

Configuration: `{"b":8,"coverage":"1","fine_floor":"OFF","j":2,"l_min":2,"lambda":"1/8","lambda_denominator":8,"lambda_numerator":1,"sign_policy":"ANCHOR_FINE","weight_family":"UNIFORM","weights":[1,1]}`. The explicit image matrix is:

```text
[0,0,0,0,64,64,64,64]
[0,0,0,0,64,64,64,64]
[0,0,0,0,64,64,64,64]
[0,0,0,0,64,64,64,64]
[0,0,0,0,64,64,64,64]
[0,0,0,0,64,64,64,64]
[0,0,0,0,64,64,64,64]
[0,0,0,0,64,64,64,64]
```

### F8_HORIZONTAL_STEP — predicate fixture

Configuration: `{"b":8,"coverage":"1","fine_floor":"OFF","j":2,"l_min":2,"lambda":"1/8","lambda_denominator":8,"lambda_numerator":1,"sign_policy":"ANCHOR_FINE","weight_family":"UNIFORM","weights":[1,1]}`. The explicit image matrix is:

```text
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
[64,64,64,64,64,64,64,64]
[64,64,64,64,64,64,64,64]
[64,64,64,64,64,64,64,64]
[64,64,64,64,64,64,64,64]
```

### F8_H_TIE — predicate fixture

Configuration: `{"b":8,"coverage":"1","fine_floor":"OFF","j":1,"l_min":1,"lambda":"1/8","lambda_denominator":8,"lambda_numerator":1,"sign_policy":"ANCHOR_FINE","weight_family":"UNIFORM","weights":[1]}`. The explicit image matrix is:

```text
[0,0,0,64,0,0,0,0]
[0,0,0,64,0,0,0,0]
[0,0,0,64,0,0,0,0]
[0,0,0,64,0,0,0,0]
[0,0,0,64,0,0,0,0]
[0,0,0,64,0,0,0,0]
[0,0,0,64,0,0,0,0]
[0,0,0,64,0,0,0,0]
```

### F8_V_TIE — predicate fixture

Configuration: `{"b":8,"coverage":"1","fine_floor":"OFF","j":1,"l_min":1,"lambda":"1/8","lambda_denominator":8,"lambda_numerator":1,"sign_policy":"ANCHOR_FINE","weight_family":"UNIFORM","weights":[1]}`. The explicit image matrix is:

```text
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
[64,64,64,64,64,64,64,64]
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
[0,0,0,0,0,0,0,0]
```

The selected points below are complete predicate derivations at every registered scale and orientation. Each row gives the two central half sums, signed response and magnitude, threshold, both unit-neighbour magnitudes, the asymmetric maximum bit, the sign-consistency indicator, the orientation score/mark, and the final `g_t`. Raw support coordinates, reflected coordinates, and queried values are retained in the JSON authority.

### Full 8x8 predicate table

| fixture_id | coordinate | orientation | j | negative_sum | positive_sum | signed_response | magnitude | maximum | sign_consistent | tau | negative_neighbour_magnitude | positive_neighbour_magnitude | score | orientation_mark | g_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F8_VERTICAL_STEP | (4,4) | H | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 64 | 0 | 0 | 2 | 1 | 1 |
| F8_VERTICAL_STEP | (4,4) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 1 |
| F8_VERTICAL_STEP | (4,4) | H | 2 | 0 | 512 | -512 | 512 | 1 | 1 | 255 | 256 | 256 | 2 | 1 | 1 |
| F8_VERTICAL_STEP | (4,4) | V | 2 | 256 | 256 | 0 | 0 | 0 | 0 | 255 | 0 | 0 | 0 | 0 | 1 |
| F8_HORIZONTAL_STEP | (4,4) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 1 |
| F8_HORIZONTAL_STEP | (4,4) | V | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 64 | 0 | 0 | 2 | 1 | 1 |
| F8_HORIZONTAL_STEP | (4,4) | H | 2 | 256 | 256 | 0 | 0 | 0 | 0 | 255 | 0 | 0 | 0 | 0 | 1 |
| F8_HORIZONTAL_STEP | (4,4) | V | 2 | 0 | 512 | -512 | 512 | 1 | 1 | 255 | 256 | 256 | 2 | 1 | 1 |
| F8_H_TIE | (4,3) | H | 1 | 0 | 128 | -128 | 128 | 0 | 1 | 64 | 0 | 128 | 0 | 0 | 0 |
| F8_H_TIE | (4,3) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 0 |
| F8_H_TIE | (4,4) | H | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 64 | 128 | 0 | 1 | 1 | 1 |
| F8_H_TIE | (4,4) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 1 |
| F8_V_TIE | (3,4) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 0 |
| F8_V_TIE | (3,4) | V | 1 | 0 | 128 | -128 | 128 | 0 | 1 | 64 | 0 | 128 | 0 | 0 | 0 |
| F8_V_TIE | (4,4) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 64 | 0 | 0 | 0 | 0 | 1 |
| F8_V_TIE | (4,4) | V | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 64 | 128 | 0 | 1 | 1 | 1 |

For a worked non-tie derivation, `F8_VERTICAL_STEP` at `x=(4,4)` and
`j=1,H` has `left_sum=0`, `right_sum=128`, so `C_(1,H)=-128` and
`A_(1,H)=128 >= tau_1=64`; both unit-neighbour magnitudes are `0`, hence
the weak/strict comparisons select `m_(1,H)=1`, the anchor sign is
consistent, and the H score/mark is `2/1` with `g_t=1`. At the same point
and scale for V, the two half sums are `64` and `64`, giving response and
magnitude `0`, no maximum, and score/mark `0/0`; the final mark remains one
because the H orientation is marked. At scale `j=2,H`, the corresponding
half sums are `0` and `512`, `tau_2=255`, and the unit-neighbour magnitudes
are `256` and `256`, so the same maximum and score decision is reproduced.
For the tie rule, `F8_H_TIE` at `(4,3),H` has halves `0` and `128`, but its
positive neighbour also has magnitude `128`, so the strict positive test
rejects it (`m=0`); at `(4,4),H`, halves `128` and `0` and neighbour
magnitudes `128` and `0` satisfy the weak/strict pair (`m=1`).

The vertical/horizontal step records are exact transposes, and the H/V tie records are exact transposes. The tie rows have equal eligible magnitudes at the plateau positions; the strict positive-neighbour comparison selects only the positive-direction endpoint.

## Hand-worked 16x16 fixtures

The two explicit `16 x 16`, `b=8` image records form an interior translation pair. Their complete response/maxima/sign table is rendered below; raw coordinate/value traces remain authoritative in `artifacts/a2_predicate_fixtures.json`, whose schema is `A2_FIXTURES_V1` and whose SHA-256 is recorded in the freeze metadata.

### Paired mask and configuration table

| fixture_id | image_formula | translation | mask_rows | mask_columns | lambda | J | weights | coverage | fine_floor | sign_policy | l_min | thresholds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F16_RECTANGLE_BASE | I(r,c)=64 when 6<=r<10 and 6<=c<9, otherwise 0 | [1, 2] | [5, 6, 7, 8, 9, 10] | [5, 6, 7, 8, 9] | 1/16 | 3 | [1, 1, 1] | 1/2 | ON_AT_PRIMARY_THRESHOLD | ANCHOR_FINE | 2 | [32, 128, 510] |
| F16_RECTANGLE_TRANSLATED | I(r,c)=64 when 7<=r<11 and 8<=c<11, otherwise 0 | [1, 2] | [6, 7, 8, 9, 10, 11] | [7, 8, 9, 10, 11] | 1/16 | 3 | [1, 1, 1] | 1/2 | ON_AT_PRIMARY_THRESHOLD | ANCHOR_FINE | 2 | [32, 128, 510] |

thresholds = [32, 128, 510] for `j=1,2,3`; the registered translation is `(1,2)`. Each mask has 30 row-major points.

### Representative derivations

Each listed representative has complete `j=1,2,3` H/V derivations in the full paired table, including raw/reflected authority in JSON. This summary records the paired coordinate, per-orientation score/mark, and `g_t`.

| fixture_id | coordinate | H score | H mark | V score | V mark | g_t |
| --- | --- | --- | --- | --- | --- | --- |
| F16_RECTANGLE_BASE | (7,6) | 3 | 1 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (7,9) | 2 | 1 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (6,7) | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,7) | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,8) | 3 | 1 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,11) | 2 | 1 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,9) | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,9) | 0 | 0 | 3 | 1 | 1 |

### Separate boundary checks

Boundary checks are outside both interior masks and deliberately invoke reflection. They are not used to make the interior translation equality pass.

| fixture_id | coordinate | orientation | scale | uses_reflection | signed_response | magnitude | maximum | negative_neighbour_magnitude | positive_neighbour_magnitude |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F16_RECTANGLE_BASE | (0,0) | H | 3 | True | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (0,0) | V | 3 | True | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (15,15) | H | 3 | True | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (15,15) | V | 3 | True | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (0,0) | H | 3 | True | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (0,0) | V | 3 | True | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (15,15) | H | 3 | True | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (15,15) | V | 3 | True | 0 | 0 | 0 | 0 | 0 |

### Full paired response/maxima/sign table

This is the full 30-pair table: every one of the 30 base points and its translated partner appears for both orientations and all three scales. The `score` and `orientation_mark` columns are per-orientation values; `g_t` is the Boolean OR of the H and V marks.

| fixture_id | coordinate | orientation | j | negative_sum | positive_sum | signed_response | magnitude | maximum | sign_consistent | tau | negative_neighbour_magnitude | positive_neighbour_magnitude | score | orientation_mark | g_t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F16_RECTANGLE_BASE | (5,5) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,5) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,5) | H | 2 | 0 | 64 | -64 | 64 | 0 | 0 | 128 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,5) | V | 2 | 0 | 64 | -64 | 64 | 0 | 0 | 128 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,5) | H | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,5) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,6) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,6) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,6) | H | 2 | 0 | 128 | -128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,6) | V | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,6) | H | 3 | 0 | 576 | -576 | 576 | 1 | 0 | 510 | 576 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,6) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,7) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,7) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,7) | H | 2 | 64 | 128 | -64 | 64 | 0 | 0 | 128 | 128 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,7) | V | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,7) | H | 3 | 192 | 384 | -192 | 192 | 0 | 0 | 510 | 576 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,7) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,8) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,8) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,8) | H | 2 | 128 | 64 | 64 | 64 | 0 | 0 | 128 | 64 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,8) | V | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,8) | H | 3 | 384 | 192 | 192 | 192 | 0 | 0 | 510 | 192 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,8) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,9) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,9) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,9) | H | 2 | 128 | 0 | 128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,9) | V | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,9) | H | 3 | 576 | 0 | 576 | 576 | 0 | 0 | 510 | 192 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (5,9) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (6,5) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (6,5) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (6,5) | H | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (6,5) | V | 2 | 0 | 128 | -128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (6,5) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (6,5) | V | 3 | 0 | 768 | -768 | 768 | 1 | 0 | 510 | 576 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (6,6) | H | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,6) | V | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,6) | H | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,6) | V | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,6) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,6) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,7) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (6,7) | V | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,7) | H | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (6,7) | V | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,7) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (6,7) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,8) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (6,8) | V | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,8) | H | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 128 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (6,8) | V | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,8) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (6,8) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,9) | H | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,9) | V | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,9) | H | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,9) | V | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,9) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (6,9) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (7,5) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,5) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,5) | H | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,5) | V | 2 | 64 | 128 | -64 | 64 | 0 | 0 | 128 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,5) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,5) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,6) | H | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (7,6) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (7,6) | H | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (7,6) | V | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (7,6) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (7,6) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (7,7) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,7) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,7) | H | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,7) | V | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,7) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,7) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,8) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,8) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,8) | H | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 192 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,8) | V | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,8) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,8) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (7,9) | H | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (7,9) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (7,9) | H | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (7,9) | V | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (7,9) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (7,9) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (8,5) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,5) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,5) | H | 2 | 0 | 256 | -256 | 256 | 0 | 0 | 128 | 0 | 512 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,5) | V | 2 | 128 | 128 | 0 | 0 | 0 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,5) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,5) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,6) | H | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (8,6) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (8,6) | H | 2 | 0 | 512 | -512 | 512 | 1 | 1 | 128 | 256 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (8,6) | V | 2 | 256 | 256 | 0 | 0 | 0 | 0 | 128 | 128 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (8,6) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (8,6) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (8,7) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,7) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,7) | H | 2 | 256 | 512 | -256 | 256 | 0 | 0 | 128 | 512 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,7) | V | 2 | 384 | 384 | 0 | 0 | 0 | 0 | 128 | 192 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,7) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,7) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,8) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,8) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,8) | H | 2 | 512 | 256 | 256 | 256 | 0 | 0 | 128 | 256 | 512 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,8) | V | 2 | 384 | 384 | 0 | 0 | 0 | 0 | 128 | 192 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,8) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,8) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (8,9) | H | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (8,9) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (8,9) | H | 2 | 512 | 0 | 512 | 512 | 1 | 1 | 128 | 256 | 256 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (8,9) | V | 2 | 256 | 256 | 0 | 0 | 0 | 0 | 128 | 128 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (8,9) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (8,9) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (9,5) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,5) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,5) | H | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,5) | V | 2 | 128 | 64 | 64 | 64 | 0 | 0 | 128 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,5) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,5) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,6) | H | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (9,6) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (9,6) | H | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (9,6) | V | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (9,6) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (9,6) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (9,7) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,7) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,7) | H | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,7) | V | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,7) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,7) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,8) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,8) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,8) | H | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 192 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,8) | V | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,8) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,8) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (9,9) | H | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (9,9) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (9,9) | H | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (9,9) | V | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (9,9) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (9,9) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (10,5) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (10,5) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (10,5) | H | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (10,5) | V | 2 | 128 | 0 | 128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (10,5) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (10,5) | V | 3 | 768 | 0 | 768 | 768 | 1 | 0 | 510 | 384 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_BASE | (10,6) | H | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,6) | V | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,6) | H | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,6) | V | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,6) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,6) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,7) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (10,7) | V | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,7) | H | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (10,7) | V | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,7) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (10,7) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,8) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (10,8) | V | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,8) | H | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 128 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (10,8) | V | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,8) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_BASE | (10,8) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,9) | H | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,9) | V | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,9) | H | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,9) | V | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,9) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_BASE | (10,9) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (6,7) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,7) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,7) | H | 2 | 0 | 64 | -64 | 64 | 0 | 0 | 128 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,7) | V | 2 | 0 | 64 | -64 | 64 | 0 | 0 | 128 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,7) | H | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,7) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,8) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,8) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,8) | H | 2 | 0 | 128 | -128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,8) | V | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,8) | H | 3 | 0 | 576 | -576 | 576 | 1 | 0 | 510 | 576 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,8) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,9) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,9) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,9) | H | 2 | 64 | 128 | -64 | 64 | 0 | 0 | 128 | 128 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,9) | V | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,9) | H | 3 | 192 | 384 | -192 | 192 | 0 | 0 | 510 | 576 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,9) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,10) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,10) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,10) | H | 2 | 128 | 64 | 64 | 64 | 0 | 0 | 128 | 64 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,10) | V | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,10) | H | 3 | 384 | 192 | 192 | 192 | 0 | 0 | 510 | 192 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,10) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,11) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,11) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,11) | H | 2 | 128 | 0 | 128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,11) | V | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,11) | H | 3 | 576 | 0 | 576 | 576 | 0 | 0 | 510 | 192 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (6,11) | V | 3 | 0 | 576 | -576 | 576 | 0 | 0 | 510 | 384 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (7,7) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (7,7) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (7,7) | H | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (7,7) | V | 2 | 0 | 128 | -128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (7,7) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (7,7) | V | 3 | 0 | 768 | -768 | 768 | 1 | 0 | 510 | 576 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (7,8) | H | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,8) | V | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,8) | H | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,8) | V | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,8) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,8) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,9) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,9) | V | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,9) | H | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,9) | V | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,9) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,9) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,10) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,10) | V | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,10) | H | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 128 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,10) | V | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,10) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,10) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,11) | H | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,11) | V | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,11) | H | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,11) | V | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,11) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (7,11) | V | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 576 | 384 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,7) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,7) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,7) | H | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,7) | V | 2 | 64 | 128 | -64 | 64 | 0 | 0 | 128 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,7) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,7) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,8) | H | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,8) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,8) | H | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,8) | V | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,8) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,8) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,9) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,9) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,9) | H | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,9) | V | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,9) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,9) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,10) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,10) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,10) | H | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 192 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,10) | V | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,10) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,10) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (8,11) | H | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,11) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,11) | H | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,11) | V | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,11) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (8,11) | V | 3 | 192 | 576 | -384 | 384 | 0 | 0 | 510 | 768 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,7) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,7) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,7) | H | 2 | 0 | 256 | -256 | 256 | 0 | 0 | 128 | 0 | 512 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,7) | V | 2 | 128 | 128 | 0 | 0 | 0 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,7) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,7) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,8) | H | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,8) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,8) | H | 2 | 0 | 512 | -512 | 512 | 1 | 1 | 128 | 256 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,8) | V | 2 | 256 | 256 | 0 | 0 | 0 | 0 | 128 | 128 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,8) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,8) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,9) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,9) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,9) | H | 2 | 256 | 512 | -256 | 256 | 0 | 0 | 128 | 512 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,9) | V | 2 | 384 | 384 | 0 | 0 | 0 | 0 | 128 | 192 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,9) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,9) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,10) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,10) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,10) | H | 2 | 512 | 256 | 256 | 256 | 0 | 0 | 128 | 256 | 512 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,10) | V | 2 | 384 | 384 | 0 | 0 | 0 | 0 | 128 | 192 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,10) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,10) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (9,11) | H | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,11) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,11) | H | 2 | 512 | 0 | 512 | 512 | 1 | 1 | 128 | 256 | 256 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,11) | V | 2 | 256 | 256 | 0 | 0 | 0 | 0 | 128 | 128 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,11) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (9,11) | V | 3 | 384 | 384 | 0 | 0 | 0 | 0 | 510 | 384 | 384 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,7) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,7) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,7) | H | 2 | 0 | 192 | -192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,7) | V | 2 | 128 | 64 | 64 | 64 | 0 | 0 | 128 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,7) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,7) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,8) | H | 1 | 0 | 128 | -128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,8) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,8) | H | 2 | 0 | 384 | -384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,8) | V | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,8) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,8) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,9) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 128 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,9) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,9) | H | 2 | 192 | 384 | -192 | 192 | 0 | 0 | 128 | 384 | 192 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,9) | V | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,9) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,9) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,10) | H | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,10) | V | 1 | 128 | 128 | 0 | 0 | 0 | 0 | 32 | 0 | 128 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,10) | H | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 192 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,10) | V | 2 | 384 | 192 | 192 | 192 | 0 | 0 | 128 | 0 | 384 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,10) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,10) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (10,11) | H | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,11) | V | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,11) | H | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,11) | V | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,11) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (10,11) | V | 3 | 576 | 192 | 384 | 384 | 0 | 0 | 510 | 0 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,7) | H | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (11,7) | V | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 32 | 0 | 0 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (11,7) | H | 2 | 0 | 128 | -128 | 128 | 0 | 0 | 128 | 0 | 256 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (11,7) | V | 2 | 128 | 0 | 128 | 128 | 1 | 0 | 128 | 64 | 64 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (11,7) | H | 3 | 0 | 768 | -768 | 768 | 0 | 0 | 510 | 512 | 768 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (11,7) | V | 3 | 768 | 0 | 768 | 768 | 1 | 0 | 510 | 384 | 576 | 0 | 0 | 0 |
| F16_RECTANGLE_TRANSLATED | (11,8) | H | 1 | 0 | 64 | -64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,8) | V | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,8) | H | 2 | 0 | 256 | -256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,8) | V | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,8) | H | 3 | 0 | 768 | -768 | 768 | 1 | 1 | 510 | 768 | 256 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,8) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,9) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 64 | 0 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,9) | V | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,9) | H | 2 | 128 | 256 | -128 | 128 | 0 | 0 | 128 | 256 | 128 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,9) | V | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,9) | H | 3 | 256 | 512 | -256 | 256 | 0 | 0 | 510 | 768 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,9) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,10) | H | 1 | 64 | 64 | 0 | 0 | 0 | 0 | 32 | 0 | 64 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,10) | V | 1 | 128 | 0 | 128 | 128 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,10) | H | 2 | 256 | 128 | 128 | 128 | 0 | 0 | 128 | 128 | 256 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,10) | V | 2 | 384 | 0 | 384 | 384 | 1 | 1 | 128 | 192 | 192 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,10) | H | 3 | 512 | 256 | 256 | 256 | 0 | 0 | 510 | 256 | 768 | 0 | 0 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,10) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,11) | H | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,11) | V | 1 | 64 | 0 | 64 | 64 | 1 | 1 | 32 | 0 | 0 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,11) | H | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,11) | V | 2 | 256 | 0 | 256 | 256 | 1 | 1 | 128 | 128 | 128 | 3 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,11) | H | 3 | 768 | 0 | 768 | 768 | 0 | 1 | 510 | 256 | 768 | 2 | 1 | 1 |
| F16_RECTANGLE_TRANSLATED | (11,11) | V | 3 | 768 | 0 | 768 | 768 | 1 | 1 | 510 | 384 | 576 | 3 | 1 | 1 |


The registered fixture IDs are `F8_REFLECT_COORDINATE_CODED`, `F8_VERTICAL_STEP`, `F8_HORIZONTAL_STEP`, `F8_H_TIE`, `F8_V_TIE`, `F16_RECTANGLE_BASE`, and `F16_RECTANGLE_TRANSLATED`; no registered fixture is omitted.

## Downstream invariants and forbidden reinterpretations

Later implementations must preserve the exact support geometry, half-open offset ranges, edge-inclusive reflection and multiplicity, undecimated lattice, identity cross-scale registration, integer widths, rational threshold comparison, unit H/V displacement, asymmetric tie rule, sign-consistency indicator, fine floor, separate `L_H`/`L_V` scores, Boolean OR final mark, retrieval task definitions, input models, asymptotic families, comparator labels, and provenance boundary. No silent support-size change, boundary substitution, modular wraparound, clipping, decimation, floating-point threshold, plateau reinterpretation, sign change, score collapse, comparator restriction, task relabeling, or model relabeling is permitted after A2 freeze.

A2 contains no reusable Phase B response/maxima implementation, no NumPy/reference production algorithm, no reversible circuit or gate synthesis, no empirical result, no new A0 arithmetic, and no new source-register entry. The classical and quantum predicate must agree exactly before any retrieval experiment; finite-shot or hardware behavior cannot repair a failed ideal predicate or resource theorem. Dense output remains output-sensitive only when its full `N`-bit output cost is charged.

## Validation and freeze gate

The freeze gate requires all of the following:

- `python -B -m unittest tests.test_a2_algorithm_spec -v` passes, followed by the complete pre-existing suite;
- `algorithm_spec.md` and the fixture ledger decode as UTF-8, contain LF-only bytes, and end with exactly one final LF;
- all JSON values are integers or reduced rational text, and the compact Markdown tables recompute from the ledger;
- every fixture ID is rendered, with geometry-only applicability stated for `F8_REFLECT_COORDINATE_CODED`;
- support, reflection multiplicity, width, threshold, tie, sign, score, floor, mark, transpose, translation, and invalid-address checks pass;
- all bracketed citations resolve to `artifacts/a1_0_source_register.json` `citation_key` values;
- the prescribed repository unfinished-marker/prohibited-language scan is run externally and returns no matches.

The A2 artifact is frozen only when the Markdown contract and JSON ledger agree, A1 task/model blocks remain synchronized, and the implementation boundary above remains intact. No Git operation or commit is part of this local workflow.
