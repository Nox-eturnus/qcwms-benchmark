# Frozen A1 Claim Specification

This file is the frozen A1 deliverable for Quantum Cross-Scale Wavelet Maxima
Search (QCWMS). It freezes the thesis language, model labels, permitted
outcomes, provenance boundary, and publication gates before mathematical and
implementation phases proceed. The project remains simulation-first and has no
QPU dependency.

## Freeze metadata and deterministic artifact encoding (M-001)

| Field | Frozen value |
|---|---|
| Phase | A1 — Freeze research thesis and claim language |
| Artifact | `claim_spec.md` |
| Status | `FROZEN` |
| Frozen on | `2026-08-30` / `Asia/Calcutta` |
| Upstream A0 gate | `A0_GREEN` (provisional analytical sign-off) |
| Upstream A1.0 gate | `A1_0_PROCEED` |
| A1.0 audit identifier | `A1.0-2026-08-25` |
| Literature-search cutoff | `2026-08-25` / `Asia/Calcutta` |
| Encoding contract | UTF-8 bytes, LF-only line endings, final newline |

`FROZEN` means that later work may supply evidence for, narrow, or reject a
claim, but may not silently broaden its model, support assumptions, comparator,
output task, or novelty wording. A future plan change must update this artifact
explicitly before the affected claim is used.

The `A0_GREEN` value is inherited from `a0_viability.md` as a provisional
analytical gate, not as a manuscript-grade runtime theorem. This claim
specification does not recalculate, replace, or invent A0 arithmetic.

## Canonical frozen claim block

The following wording is copied verbatim from the research plan. It is the
canonical wording for the four claims; surrounding sections constrain its
interpretation and do not turn a conditional claim into an achieved result.

### P1 — Reversible construction claim

A registered, undecimated, cross-scale wavelet-maxima predicate can be implemented as an exact clean reversible oracle with bit-for-bit agreement to a classical integer reference, explicit image-query cost, explicit arithmetic cost, and exact uncomputation.

This is a **constructive quantum-algorithm claim**, not an image-accuracy claim.

### P2 — Task-conditioned retrieval theorem

For each retrieval task and each registered input/asymptotic model, derive the quantum and classical costs including:

- image access;
- predicate construction;
- repeated retrieval;
- duplicate suppression;
- classical caching/reuse;
- preprocessing;
- output/readout.

The result must identify parameter regions in which:

1. a genuine black-box quantum query advantage exists;
2. that advantage survives a structure-exploiting classical RAM comparator;
3. the black-box advantage exists but disappears after classical amortisation;
4. input cost dominates;
5. output cost dominates;
6. predicate support growth destroys the advantage.

The paper is allowed to conclude that realistic image analysis lies predominantly in regions 3–6.

### S1 — Reversible-compatible signal-processing validation

The particular discrete predicate chosen for reversible implementation should preserve a useful subset of the known classical multiscale behaviour: true structural boundaries should survive cross-scale maxima tests more reliably than noise-only responses over predeclared regimes.

This is **validation of the chosen reversible-compatible predicate**, not a claim that multiscale maxima are a new edge-detection principle.

### S2 — Finite-shot/noise retrieval claim

At feasible circuit sizes, quantify how finite shots and gate/readout noise change the probability of retrieving useful marked boundary locations relative to ideal operation and selected quantum local-edge baselines under matched resource budgets.

No hardware or finite-shot observation may be used to repair a failed ideal resource theorem.

## A1.0 novelty qualification and gate

A1.0 is a two-sided, search-bounded novelty and attribution audit. It covers
the classical multiscale-wavelet lineage, the quantum image/wavelet/edge-search
lineage, and the retrieval/crossover-theorem lineage relevant to QCWMS. It is
not an exhaustive systematic review. Negative findings mean that no affirmative
work was located within the documented search boundary.

The literature-search cutoff is `2026-08-25` in `Asia/Calcutta`. A registered
source may have an evidence-depth upgrade after that cutoff; such an upgrade is
not a new search candidate and does not move the cutoff. `NOT_REPORTED` fields
are not affirmative evidence.

The four blocking novelty questions have the following frozen statuses:

| Question | Frozen status |
|---|---|
| N1 — equivalent reversible cross-scale maxima predicate as a reversible clean oracle | `NOT_LOCATED` |
| N2 — output-sensitive retrieval of that predicate, including repeated/distinct output accounting | `NOT_LOCATED` |
| N3 — support-cost versus ordinary classical memory/reuse crossover | `NOT_LOCATED` |
| N4 — compatible general theorem subsuming the local-predicate result | `NOT_LOCATED` |

The surviving opening is deliberately qualified:

> Within the documented boundary, no located source affirmatively combines all required dimensions: cross-scale maxima predicate, explicit reversible clean oracle, output-sensitive retrieval, predicate-resource accounting, and a compatible support-reuse crossover theorem. The provisional opening is therefore a search-bounded absence of located evidence, not a firstness claim.

This qualification does not assert that no such work exists. If later evidence
occupies N1 and N2, the project takes `STUDY_PIVOT`. If later evidence occupies
N3 or N4, the theorem is narrowed or redesigned before implementation.

### Formal A1.0 decision

| Field | Authoritative value |
|---|---|
| Decision | `A1_0_PROCEED` |
| Coverage complete | `true` |
| Decision rule | N1+N2 `OCCUPIED` -> `PIVOT`; N3/N4 `OCCUPIED` or incomplete/indeterminate coverage -> `NARROW_OR_REDESIGN`; all `NOT_LOCATED` with complete coverage -> `PROCEED` |

The authoritative upstream evidence paths are the paths recorded in the A1.0
register gate:

- `artifacts/a1_0_source_register.json`
- `artifacts/a1_0_source_register.csv`
- `artifacts/a1_0_search_log.json`
- `a1_0_novelty_attribution_audit.md`

These files, and not an unregistered prose bibliography, control the A1.0
status and source-specific attribution. The A1.0 report is a bounded search
record; its absence statements remain limited to the documented queries,
surfaces, and evidence levels.

## Established classical territory and prohibited novelty language

Classical wavelet-transform modulus maxima, multiscale edge characterization,
adjacent-scale correlation, scale multiplication, and maxima-line or maxima-
tree reasoning are established prior art. This project attributes those ideas
to the registered classical record, including [MallatHwang1992],
[MallatZhong1992], [XuWeaverHealyLu1994], [ZhangBao2002], [BaoZhangWu2005],
[DucottetFournelBarat2004], [KitanovskiTaskovskiPanovski2008],
[YouHanLiuZhuZuoSong2023], and [FujinokiAshizawa2024]. S1 validates the
chosen reversible-compatible predicate against that territory; it does not
claim to discover the underlying edge principle.

The following five firstness claims are expressly prohibited:

- first wavelet maxima;
- first cross-scale edge linking;
- first scale multiplication/correlation;
- first quantum wavelet edge detection;
- first Grover-style edge retrieval.

The manuscript also must not claim first use of multiscale persistence to
suppress noise, first multilevel QWT, first quantum directional edge detector,
or first QWT image-processing pipeline. Quantum transform, image
representation, local-gradient, and generic search precedents remain
attribution boundaries, including [FijanyWilliams1998], [LeDongHirota2011FRQI],
[ZhangLuGaoWang2013NEQR], [YaoWangLiao2017QHED], [LiFanPengSongLong2021QWT],
[WangZhaoZouWangYinYu2024Haar], [GiriSatoSaito2025QuantumWalk],
[GiriSato2026Grover], [Grover1996DatabaseSearch],
[BoyerBrassardHoyerTapp1998BBHT], and [BrassardHoyerMoscaTapp2000Amplitude].

The following claims are also prohibited unless the listed model and evidence
conditions are met:

- unconditional end-to-end speedup for ordinary classically stored images;
- hidden or omitted image loading, state-preparation, or input-access costs;
- any sublinear speedup claim for `T_dense`, which outputs an `N`-bit edge map;
- a free QRAM or free image-loading assumption;
- an exponential-speedup claim inferred only from `log2(N)` address qubits;
- superiority over classical scale multiplication or WTMM without the required
  baseline comparison;
- quantum-advantage title language before D5 and D7 support the exact
  model-qualified wording;
- treating a dense reconstruction or full-image measurement as sparse
  output-sensitive retrieval;
- using finite-shot, noisy, or hardware behavior to rescue a failed ideal
  resource theorem.

## Model qualification for every speed statement

Every future speed or resource comparison must label all four dimensions:

1. the retrieval task;
2. the input model (`IM-0`, `IM-1`, `IM-2`, or `IM-3`);
3. the asymptotic image family (`AF-1`, `AF-2`, or `AF-3`);
4. the classical comparator (`C-BB` or `C-RAM`; `C-STREAM` is optional and
   sensitivity-only).

No sentence may report a speedup, loss, crossover, or scaling law with one of
these labels omitted. In particular, a fixed-pixel-scale result may not be
written as a scene-relative result, and an oracle-model result may not be
written as an end-to-end claim.

### Input models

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

### Classical comparator models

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

### Asymptotic image families

The plan no longer speaks about scaling with `N` without stating how scale
support changes. The following definitions are frozen exactly.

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

## Task and predicate boundary

The permitted retrieval tasks are:

| Task | Required output | Quantum claim allowed? |
|---|---|---|
| `T_find` | one marked location with success >= 2/3 | yes, model-conditioned |
| `T_sample` | sample marked locations from the search distribution | yes, model-conditioned |
| `T_K` | `K` distinct marked locations | yes only with full duplicate/update cost |
| `T_component` | retrieve/trace one connected marked component | exploratory unless theorem completed |
| `T_dense` | output N-bit edge map | **no sublinear-output claim** |

`T_component` is included because connected spatial structure is exactly where
classical contour following may be strongest. It is a stress test of the
quantum approach, not an automatic speedup target.

For orientation `o in {H,V}`, the reversible-compatible reference uses

```text
A_{j,o}(x) = abs(C_{j,o}(x))
```

and the registered local-maxima and cross-scale score rules. The hard mark is
`g_T(x)=1 iff max(L_H(x), L_V(x)) >= L_min`. Any later algorithm specification
must freeze the normal-direction displacement, threshold, tie convention, and
sign-consistency policy before confirmatory experiments.

The clean-oracle target is

```text
O_P : |x>|0_work>|-> -> (-1)^{g_T(x)} |x>|0_work>|->
```

with coordinate/support generation, image intensity queries, integer H/V
response accumulation, absolute values, local-max comparisons, cross-scale
counters, threshold/orientation combination, phase kickback, and exact
uncomputation. Acceptance requires exact classical/quantum mark agreement,
all work registers returned to `|0>`, and `O_P * O_P = Identity` up to global
phase. An edge-map screenshot cannot substitute for these checks.

## Resource-accounting language and M-002 preservation

For each predicate implementation, report the distinct quantities:

```text
Q_P_raw      = image calls without intra-predicate caching
Q_P_cache    = image calls with reversible reuse/caching allowed within one predicate
Q_P_lower    = proven lower bound where available
Q_P_gate     = gate/arithmetic cost after fetched values are available
A_P_peak     = peak ancillary width
```

Classical cross-location reuse and reversible intra-predicate reuse are
different resources and must not be conflated. Any arithmetic or resource
prose must preserve separate H and V paths: one conditional update per
orientation per scale and the corresponding inverse updates during clean compute/uncompute.
This requirement is a language invariant, not a new A0
calculation. A0 arithmetic remains inherited from `a0_viability.md` and its
registered upstream artifacts; no count is recalculated or invented in this
document.

## Acceptable outcomes and decision rules

Positive, negative, null, and equivalence outcomes are all valid. The project
must report the outcome supported by the frozen model and evidence rather than
force a universal speedup.

### Acceptable positive or mixed outcomes

| Observed result | Interpretation | Reporting status |
|---|---|---|
| Clean reversible maxima-chain oracle + nontrivial crossover region that survives structure-exploiting classical reuse | P1 and strong P2 land | Full target result |
| Black-box Grover advantage exists, but classical caching/recursive filtering removes it in realistic image accounting | General negative/crossover theorem may be the main contribution | Strong result if generalized rigorously |
| Fixed-pixel-scale regime has an advantage, scene-relative scales make predicate cost grow too quickly | Asymptotic-family dependence is the result | Report; no universal speedup |
| Cross-scale predicate is useful but quantum search offers no meaningful total-resource benefit | Useful reversible primitive / QIP case study | Tier reduced; do not force advantage |

### Acceptable negative, null, or equivalence outcomes

- If C-RAM dominates and only C-BB advantage survives, reframe around the
  distinction between black-box and image-structured computation. Do not market
  it as practical edge-detection speedup.
- If C-RAM dominates but a general crossover theorem is clean, promote the
  negative/crossover theorem and treat wavelet maxima as the worked example.
- If C-RAM dominates and no general theorem exists, retain a specialist
  reversible-QIP paper only if the construction itself is sufficiently novel;
  otherwise pivot.
- If AF-1 works and AF-2 fails, state that advantage is limited to fixed support
  scales; do not imply scene-relative scale-space speedup.
- If natural images are too dense for sparse retrieval, restrict the use case to
  externally validated sparse scientific/industrial feature retrieval or
  pivot.
- If scale multiplication matches all empirical gains, treat that as the
  expected classical outcome and retain only P1/P2 if their evidence remains
  valid; do not claim signal-processing novelty.
- If realistic input loading removes an apparent benefit, label it an
  oracle-model-only result and make input cost explicit in title, abstract, and
  methods.
- If output cost dominates, preserve the task boundary and do not convert a
  `T_find` or `T_K` result into a dense-output claim.
- Null and statistical-equivalence results are first-class results; equivalence
  margins must be frozen before confirmatory empirical work.

### Immediate stop or pivot conditions

| Condition | Required action |
|---|---|
| A prior paper contains an equivalent reversible cross-scale maxima predicate plus output-sensitive retrieval/resource theorem | `STUDY_PIVOT` |
| A0 has no nontrivial positive region and no general negative/crossover theorem beyond direct textbook substitution | Stop before implementation |
| The simplified reversible predicate is materially worse than the nearest classical multiscale references and cannot be repaired without losing locality/resource plausibility | Redesign predicate or pivot |
| One predicate requires hidden `Omega(N)` image scanning under the claimed family and no legitimate reusable quantum data structure is available | Remove that advantage claim; retain only the valid family/theorem |
| Garbage cannot be uncomputed without violating the resource ceiling | Redesign before retrieval experiments |
| Exact quantum and classical predicate outputs disagree | Block further quantum experiments |

Finite-shot or hardware weakness demotes near-term hardware claims; it does
not repair an invalid ideal theorem. A valid ideal theorem may be retained as
such while noisy evidence is reported separately.

## Publication-tier gates

The publication tier is determined by the theorem and resource model, not by
edge-map appearance.

### Tier S — stretch interdisciplinary/high-impact

Candidate only if:

- A1.0 establishes a clean gap;
- D5/D6 produces a general and nontrivial result beyond this edge detector;
- positive and negative regions are rigorously characterized;
- the theorem applies to a useful class of local predicates;
- the wavelet case study is convincing and reproducible;
- resource accounting includes regions where quantum loses;
- code/data/theorem derivations are independently audited.

A small F1 gain is irrelevant to this tier.

### Tier A — strong quantum-information target

Candidate fit may include PRX Quantum or npj Quantum Information only if the
work contains more than “known predicate + Grover.” The required package is:

- new clean reversible construction;
- exact predicate-support resource model;
- fair C-BB and C-RAM comparison;
- rigorous crossover theorem;
- explicit AF-family dependence;
- meaningful result even when advantage disappears;
- strong simulation validation.

### Tier B — strong specialist target

Candidate fit may include Quantum Science and Technology, IEEE Transactions on
Quantum Engineering, Quantum Machine Intelligence, or a strong
quantum/image-processing venue depending on emphasis. It is appropriate if:

- the reversible oracle is novel/useful;
- the crossover result is narrower or case-study specific;
- the advantage is mainly black-box or strongly conditional;
- hardware scale remains small.

No tier is awarded solely for a visually plausible edge map, an uncharged input
model, or a dense full-image measurement.

## Claim-use, provenance (M-003), and freeze rules

The claim ledger used in later phases must record, for every intended sentence,
the claim identifier, exact wording, task, IM label, AF label, comparator label,
resource currency, supporting evidence, allowed publication tier, and any
negative or pivot condition. Every classical comparison must name `C-BB` or
`C-RAM`; every speed sentence must include task, IM, AF, and comparator labels.

Source-specific bracketed citations in this artifact and later prose must be
exact `citation_key` values registered in
`artifacts/a1_0_source_register.json`. No unregistered named-source provenance
may be introduced. The registered keys used here resolve to the A1.0 source
register; the bracket syntax is not a firstness signal.

Before large implementation, the project must still satisfy the plan's full
freeze conditions: A0 gate not RED, signed A1.0 audit, this claim specification
frozen, `algorithm_spec.md` frozen, AF/IM/C models frozen, classical baseline
panel frozen, A7 pilot gate passed, and statistical analysis frozen. After that
freeze there may be no silent support-size change, no comparator restriction
added to improve quantum results, and no new confirmatory baseline without an
exploratory label.
