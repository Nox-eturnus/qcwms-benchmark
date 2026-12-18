"""D5 conditional crossover theory: separate currencies, exact finite evidence."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
import hashlib
import itertools
import json
from pathlib import Path
import time

from scripts import d3_black_box_theorem as d3
from scripts import d4_classical_bounds as d4

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = Path('artifacts/d5_crossover.json')
DIAGRAM = Path('d5_phase_diagram.md')
TASKS = ('T_find', 'T_sample', 'T_K', 'T_component', 'T_dense')
FAMILIES = ('AF-1', 'AF-2', 'AF-3')
INPUTS = ('IM-0', 'IM-1', 'IM-2', 'IM-3')
LABELS = ('Q_OVER_BB_ONLY', 'Q_OVER_RAM_POSSIBLE',
          'CLASSICAL_AMORTISATION_WINS', 'PREDICATE_SUPPORT_WINS',
          'INPUT_WINS', 'OUTPUT_WINS', 'INCOMPARABLE_MODEL_ASSUMPTIONS')
LOCAL = ('scripts/d5_crossover.py', 'tests/test_d5_crossover.py',
         'd5_crossover_theorem.md', 'quantum_cross_scale_wavelet_maxima_search_research_plan.md',
         'artifacts/d4_classical_sessions.json', 'd3_black_box_theorem.md')


def encode(value):
    # Full-K sums exceed Python's decimal conversion limit. Hex is exact and
    # local to this schema; never relax process-wide integer safety settings.
    def convert(x):
        if isinstance(x, F):
            return dict(numerator=convert(x.numerator), denominator=convert(x.denominator))
        if type(x) is int and x.bit_length() > 4096:
            return hex(x)
        if isinstance(x, dict):
            return {k: convert(v) for k, v in x.items()}
        if isinstance(x, (tuple, list)):
            return [convert(v) for v in x]
        return x
    return (json.dumps(convert(value), indent=2, sort_keys=True, allow_nan=False)+'\n').encode()


def stored_fraction(value):
    """Decode v2 exact rational fields (large integer limbs use hex strings)."""
    def limb(x):
        if type(x) is int:
            return x
        if type(x) is str and x.startswith(('0x', '-0x')) and len(x) <= 100000:
            return int(x, 16)
        raise ValueError('invalid rational limb')
    return F(limb(value['numerator']), limb(value['denominator']))


def integer(x, name, low=0, high=4096):
    if type(x) is not int or not low <= x <= high:
        raise ValueError(f'{name}: integer in [{low},{high}] required')
    return x


def rational(x, name, low=F(0), high=F(4)):
    if type(x) not in (int, F) or not low <= x <= high:
        raise ValueError(f'{name}: exact rational in [{low},{high}] required')
    return F(x)


def choice(x, values, name):
    if type(x) is not str or x not in values:
        raise ValueError(f'unsupported {name}')
    return x


@lru_cache(maxsize=512)
def hit(n, m):
    return d3.first_hit(n, m)


def task_law(n, m, task, k=1, component_size=None):
    """Evaluator only. n is the search domain, not necessarily image size."""
    d3.domain(n, m, k)
    choice(task, TASKS, 'task')
    if task != 'T_K' and k != 1:
        raise ValueError('K applies only to T_K; T_sample is one sample')
    if component_size is not None:
        integer(component_size, 'component_size', 1, m)
        if task != 'T_component':
            raise ValueError('component_size applies only to T_component')
    if task == 'T_dense':
        return dict(status='EXACT_SCAN', calls=F(n), classical_calls=F(n),
                    output_records=n, quantum= None)
    if task == 'T_K' and k == 0:
        return dict(status='EMPTY_REQUEST', calls=F(0), classical_calls=F(0),
                    output_records=0, quantum=d3.distinct(n, m, 0, 'EXCLUSION'))
    if not m or (task == 'T_K' and k > m):
        return dict(status='NO_FINITE_SUCCESS_EXPECTATION', calls=None,
                    classical_calls=None, output_records=None, quantum=None)
    if task == 'T_component':
        seed = hit(n, m)
        return dict(status='CONDITIONAL_GRAPH_BOUND' if component_size else 'GRAPH_REQUIRED',
                    calls=seed['predicate_calls'], classical_calls=F(n+1, m+1),
                    traversal_evaluations_upper=(min(n-1, 8*component_size)
                                                 if component_size else None),
                    output_records=component_size, quantum=seed)
    if task == 'T_K':
        if n > 256 and k > 8:
            raise ValueError('exact K-rational work budget: n<=256 or K<=8')
        quantum = d3.distinct(n, m, k, 'EXCLUSION')
        repeated = d3.distinct(n, m, k, 'REPEATED')
        return dict(status='FINITE_EXPECTATION', calls=quantum['predicate_calls'],
                    classical_calls=F(k*(n+1), m+1), output_records=k,
                    quantum=quantum, repeated= repeated)
    quantum = hit(n, m)
    return dict(status='FINITE_EXPECTATION', calls=quantum['predicate_calls'],
                classical_calls=F(n+1, m+1), output_records=1, quantum=quantum)


def query_panel(height, width, j, m, task, *, k=1, requests=1,
                memory_pixels=None, policy='RECOMPUTE', component_size=None):
    """IM-1 image-query comparison, NOT gate/work/timing comparison.

    Direct classical and read-once cache are specified algorithms, not optima.
    A cache can reuse N reads over R unchanged-image requests, with arbitrary
    free classical computation in this query currency. Memory is explicitly
    restricted only for this sensitivity panel, never in the main C-RAM claim.
    """
    integer(height, 'height', 1, 64)
    integer(width, 'width', 1, 64)
    integer(j, 'J', 1, 5)
    integer(requests, 'requests', 1, 1000000)
    ni = height*width
    ne = (1 << (height-1).bit_length())*(1 << (width-1).bit_length())
    integer(ne, 'encoded size', 1)
    integer(m, 'M', 0, ni)
    if memory_pixels is None:
        memory_pixels = ni
    integer(memory_pixels, 'memory_pixels', 0, 1000000)
    from scripts import c7_exact_resources as c7
    model = c7.geometry_model(height, width, 8, j, policy)
    classical = task_law(ni, m, task, k, component_size)
    quantum = task_law(ne, m, task, k, component_size)
    # Dense scans need only valid centres, never padded false addresses.
    if task == 'T_dense':
        quantum = task_law(ni, m, task)
    row = dict(height=height, width=width, N_image=ni, N_encoded=ne,
        J=j, M_evaluation_only=m, rho_image=F(m, ni), rho_encoded=F(m, ne),
        task=task, K=k, requests=requests, policy=policy,
        memory_pixels=memory_pixels, Q_P=model['Q_P'],
        query_attribution=model['query_attribution'],
        direct_reads=d4.bounds(height, width, j)['direct_reads_per_location'],
        quantum_law=quantum, classical_law=classical,
        currency='IM-1 image-interface invocations only', labels=[])
    if sum(model['query_attribution'].values()) != model['Q_P']:
        raise ValueError('C7 H/V attribution does not sum to full clean Q_P')
    if quantum['calls'] is None or quantum['status'] == 'EMPTY_REQUEST':
        row['comparison'] = 'INFEASIBLE' if quantum['calls'] is None else 'ZERO_COST'
        return row
    if task == 'T_component':
        row['comparison'] = 'CONDITIONAL_SEED_AND_TRAVERSAL_ONLY'
        row['labels'] = ['INCOMPARABLE_MODEL_ASSUMPTIONS'] if component_size is None else []
        # Seed is quantum, traversal is classical; do not multiply it by Q_P.
        t = classical['traversal_evaluations_upper']
        if t is not None:
            row['hybrid_image_queries_upper'] = (
                model['Q_P']*quantum['calls']+min(row['direct_reads']*t, ni)
                if memory_pixels >= ni else model['Q_P']*quantum['calls']+row['direct_reads']*t)
        return row
    q = model['Q_P']*quantum['calls']
    direct = row['direct_reads']*classical['classical_calls']
    candidates = dict(DIRECT=direct)
    if memory_pixels >= ni:
        candidates['READ_ONCE_CACHE'] = F(ni, requests)
    best = min(candidates.values())
    bb_win = quantum['calls'] < classical['classical_calls']
    if q < best:
        row['labels'].append('Q_OVER_RAM_POSSIBLE')
    elif bb_win:
        row['labels'].append('Q_OVER_BB_ONLY')
    if candidates.get('READ_ONCE_CACHE', q+1) < q:
        row['labels'].append('CLASSICAL_AMORTISATION_WINS')
    if quantum['calls'] < best < q and model['Q_P'] > 1:
        row['labels'].append('PREDICATE_SUPPORT_WINS')
    row.update(comparison='QUERY_PORTFOLIO_ONLY', quantum_image_queries=q,
        classical_image_queries=candidates, best_classical_image_queries=best,
        bb_predicate_win=bb_win, equality_boundary=q == best,
        output_records=quantum['output_records'],
        output_bits=(ni if task == 'T_dense' else
                     quantum['output_records']*max(1, (ne-1).bit_length())),
        read_once_cache_memory_pixels=ni,
        finite_boundary=dict(max_Q_P_for_strict_query_win=best/quantum['calls'],
            cache_tie_requests=F(ni)/q,
            meaning='Q_P below threshold wins this portfolio; R above cache tie loses to cache'),
        total_work_comparison='UNDETERMINED: retain C7 gates, D4 work, input and output separately')
    return row


def power_region(alpha, beta, kappa=0, reuse=0, *, task='T_find', input_model='IM-1'):
    """Leading-power IMAGE-QUERY diagram, conditional on S=Theta(N^alpha).

    rho=Theta(N^-beta), K=Theta(N^kappa), R=Theta(N^reuse).
    Exclusion is used for K, including K=M. T_sample is one sample/request.
    Equal powers do not settle constants or logarithms. No total-work score.
    """
    alpha = rational(alpha, 'alpha', high=F(1))
    beta = rational(beta, 'beta', high=F(1))
    kappa = rational(kappa, 'kappa', high=1-beta)
    reuse = rational(reuse, 'reuse')
    choice(task, TASKS, 'task')
    choice(input_model, INPUTS, 'input model')
    if task != 'T_K' and kappa:
        raise ValueError('kappa applies only to T_K')
    labels = []
    if task == 'T_component' or input_model == 'IM-2':
        return dict(alpha=alpha, beta=beta, kappa=kappa, reuse=reuse,
            task=task, input_model=input_model, labels=['INCOMPARABLE_MODEL_ASSUMPTIONS'],
            reason='graph size/distribution required' if task == 'T_component'
                   else 'quantum-native preparation and classical access unspecified')
    calls = F(1) if task == 'T_dense' else kappa+beta/2
    cb = F(1) if task == 'T_dense' else kappa+beta
    q = alpha+calls+reuse
    direct = alpha+cb+reuse
    ram = min(direct, F(1))
    boundary = q == ram
    bb_win = calls < cb
    # Numeric comparisons are conditional IM-1 invocation comparisons even for
    # IM-0/3 rows. Access preparation is NOT assigned zero in those rows.
    if q < ram:
        labels.append('Q_OVER_RAM_POSSIBLE')
    elif bb_win:
        labels.append('Q_OVER_BB_ONLY')
    if q > 1:
        labels.append('CLASSICAL_AMORTISATION_WINS')
    if alpha > 0 and calls+reuse < 1 < q:
        labels.append('PREDICATE_SUPPORT_WINS')
    # A work floor cannot establish dominance over unvalued gates/work.
    return dict(alpha=alpha, beta=beta, kappa=kappa, reuse=reuse,
        task=task, input_model=input_model, quantum_query_power=q,
        classical_direct_query_power=direct, classical_cache_query_power=F(1),
        classical_portfolio_query_power=ram, bb_quantum_call_power=calls,
        bb_classical_call_power=cb, output_word_power=reuse+(1 if task == 'T_dense' else kappa),
        input_word_floor_power=F(1) if input_model == 'IM-0' else None,
        work_dominance='UNDETERMINED: explicit common-unit costs required',
        equality_boundary=boundary, labels=labels,
        qualification=('conditional interface comparison; preparation cost unresolved'
                       if input_model in ('IM-0', 'IM-3') else
                       'IM-1 queries only; ordinary O(N) pixel memory; not global optimality'))


def work_scenario(*, quantum_compute, classical_compute, quantum_input,
                  classical_input, output, unit):
    """Exact sensitivity only; callers must value ALL costs in one stated unit.

    No conversion between image queries, gates, word operations or seconds is
    inferred. Compute includes all non-input/non-output overheads. Dominance
    means strictly exceeding the other costs combined on BOTH paths.
    """
    if type(unit) is not str or not unit.strip():
        raise ValueError('explicit common cost unit required')
    values = (quantum_compute, classical_compute, quantum_input, classical_input, output)
    if any(type(x) not in (int, F) or x < 0 for x in values):
        raise ValueError('costs must be nonnegative exact rationals')
    qc, cc, qi, ci, out = map(F, values)
    labels = []
    if out > max(qc+qi, cc+ci):
        labels.append('OUTPUT_WINS')
    if qi > qc+out and ci > cc+out:
        labels.append('INPUT_WINS')
    qt, ct = qc+qi+out, cc+ci+out
    return dict(unit=unit, quantum_compute=qc, classical_compute=cc,
        quantum_input=qi, classical_input=ci, output=out,
        quantum_total=qt, classical_total=ct, labels=labels,
        winner='TIE' if qt == ct else 'QUANTUM' if qt < ct else 'CLASSICAL',
        scope='conditional supplied valuation; not measured hardware or global optimality')


def fixture_panels():
    """Bridge every accepted D4 image to evaluator-only density and topology."""
    from scripts import b2_exact_maxima_chain as b2
    prior = json.loads((ROOT/'artifacts/d4_classical_sessions.json').read_bytes())
    rows = []
    for case in prior['cases']:
        image, cfg = case['image'], case['config']
        marks = b2.exact_maxima_chain(image, **cfg)['g_t']
        flat = sum(marks, [])
        for runs in case['runs'].values():
            dense = next(r for r in runs if r['kind'] == 'dense')
            if dense['output'] != flat:
                raise ValueError('D4 fixture dense map differs from exact predicate')
        h, w, m = len(image), len(image[0]), sum(flat)
        groups = d4.components(marks)
        panels = [query_panel(h, w, cfg['j_max'], m, t,
                    k=min(3, m) if t == 'T_K' else 1) for t in TASKS if t != 'T_component']
        components = [dict(coordinates=g, seed_probability=F(len(g), m),
            panel=query_panel(h, w, cfg['j_max'], m, 'T_component', component_size=len(g)))
            for g in groups]
        rows.append(dict(case_id=case['name'], config=cfg, mark_map=marks,
            image_sha256=hashlib.sha256(encode(image)).hexdigest(), M_evaluation_only=m,
            panels=panels, components=components,
            expected_seed_component_size=(F(sum(len(g)**2 for g in groups), m) if m else None),
            scope='accepted D4 fixtures only; graph/density never supplied to retrieval controller'))
    return rows


def contracts():
    """All 3*4*5 cells, with each cost contract explicit and machine-readable."""
    family = {'AF-1': 'S=Theta(1), J=J0; fixed support',
              'AF-2': 'square bounded-aspect family: S=Theta(N), J=Theta(log N)',
              'AF-3': 'square family: S=Theta(N^alpha), 0<alpha<1, J=Theta(log N)'}
    q = {'T_find': 'E(n,M)*S', 'T_sample': 'E(n,M)*S per independent sample',
         'T_K': 'S*sum(s=0..K-1) E(n,M-s); repeated alternative and overheads in theorem',
         'T_component': 'S*E(n,M) seed + classical traversal on seed component; graph required',
         'T_dense': 'N*S valid-centre Boolean scan; exact; N output bits'}
    bb = {'T_find': '(N+1)/(M+1)', 'T_sample': '(N+1)/(M+1) per uniform sample',
          'T_K': 'K*(N+1)/(M+1)', 'T_component': 'seed (N+1)/(M+1) + <=min(N-1,8c) probes',
          'T_dense': 'N exact Boolean calls'}
    ram = {'T_find': 'min direct, P+a*t, P+N*a then cached hit; t<=N',
           'T_sample': 'min rejection P+a*N/M, P+N*a then uniform cached-list draw',
           'T_K': 'min direct, P+a*t_K, P+N*a then K cached distinct outputs; t_K<=N',
           'T_component': 'P+a*min(N,t+8c)+O(t+c); no component size follows from rho',
           'T_dense': 'min N*a_direct, P+N*a; plus N output writes'}
    access = {'IM-0': 'L_Q charged (at least N for full array loading); classical resident array or charged N input; no one-shot sublinear total-work claim',
              'IM-1': 'matched reversible intensity interface, unit image query; classical writable memory and N-read cache allowed',
              'IM-2': 'INCOMPARABLE_MODEL_ASSUMPTIONS until coherent preparation/inverse and matched classical access are specified',
              'IM-3': 'classical P charged once per image; quantum equivalent NOT free; declare L_Q and per-call S separately'}
    out = {'T_find': '1 address word', 'T_sample': '1 address word/sample',
           'T_K': 'K address words', 'T_component': 'c address words', 'T_dense': 'N bits / N unpacked writes'}
    return [dict(family=f, input_model=i, task=t, support=family[f],
                 Q_quantum=q[t], C_BB=bb[t], C_RAM=ram[t],
                 input_cost=access[i], output_cost=out[t],
                 memory='direct O(J); integral O(A); recursive O(AJ); marked list O(N+M); traversal additional O(N+c)',
                 amortisation='P once over R unchanged-image requests; list valid only for unchanged predicate',
                 connectivity='eight-neighbour graph only for conditional T_component; not a universal contour promise')
            for f, i, t in itertools.product(FAMILIES, INPUTS, TASKS)]


def sources():
    from scripts import validate_d4_sessions as sessions
    upstream = sessions.sources()
    prior = json.loads((ROOT/'artifacts/d4_classical_sessions.json').read_bytes())
    if prior.get('source_hashes') != upstream:
        raise ValueError('accepted D4 session authority drift')
    return dict(sorted((upstream | {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
                                    for p in LOCAL}).items()))


def build(progress=None):
    before = sources()
    finite = []
    # Small exact evaluator grid; no allocation of circuits or new images.
    for family, side in itertools.product(FAMILIES, (4, 8, 16)):
        j = 1 if family == 'AF-1' else side.bit_length()-2 if family == 'AF-2' else max(1, (side.bit_length()-1)//2)
        n = side*side
        for m in sorted({0, 1, n//4, n}):
            for task in TASKS:
                ks = sorted({0, 1, min(3, m), m, m+1}) if task == 'T_K' else (1,)
                for k in ks:
                    row = query_panel(side, side, j, m, task, k=k)
                    row['family_sequence'] = family
                    finite.append(row)
        if progress:
            progress(f'{family}-{side}')
    # Explicit padding, memory, policy, reuse and conditional graph sensitivities.
    for policy in ('RECOMPUTE', 'CACHE_INTENSITIES', 'REUSE_PARTIAL_SUMS'):
        finite.append(query_panel(3, 5, 2, 2, 'T_find', policy=policy))
    for requests, memory in itertools.product((1, 16), (0, 64)):
        finite.append(query_panel(8, 8, 1, 1, 'T_K', k=1,
                                  requests=requests, memory_pixels=memory))
    finite.append(query_panel(8, 8, 1, 8, 'T_component', component_size=8))
    powers = []
    for alpha, beta, reuse, im, task in itertools.product(
            (F(0), F(1, 4), F(1, 2), F(3, 4), F(1)),
            (F(0), F(1, 4), F(1, 2), F(1)), (F(0), F(1, 2)), INPUTS, TASKS):
        ks = sorted({F(0), (1-beta)/2, 1-beta}) if task == 'T_K' else (F(0),)
        for k in ks:
            powers.append(power_region(alpha, beta, k, reuse, task=task, input_model=im))
    fixtures = fixture_panels()
    scenarios = [work_scenario(quantum_compute=q, classical_compute=c,
        quantum_input=i, classical_input=i, output=o,
        unit='illustrative common work units; stipulated costs, not measurements')
        for q, c, i, o in ((2, 3, 0, 10), (20, 3, 0, 10), (10, 10, 0, 10),
                           (2, 3, 10, 1), (2, 3, 0, 1))]
    if before != sources():
        raise ValueError('D5 source drift during build')
    return dict(schema='d5-crossover-v2', source_hashes=before,
        scope='conditional THEORY; no D7, global optimality or hardware advantage',
        contracts=contracts(), finite_query_panels=finite, power_diagram=powers,
        fixture_panels=fixtures, work_scenarios=scenarios,
        summary=dict(contracts=60, finite_panels=len(finite), power_cells=len(powers),
            fixture_cases=len(fixtures), work_scenarios=len(scenarios),
            power_label_counts=dict(sorted(Counter(x for r in powers for x in r['labels']).items()))))


def render(data):
    lines = ['# D5 phase diagram', '',
        'Conditional image-query regions; not a total-work or hardware speedup plot.',
        'Full derivations and qualifications: d5_crossover_theorem.md.', '',
        'For one find/sample request in IM-1: S=Theta(N^alpha), rho=Theta(N^-beta).',
        'Ordinary C-RAM may cache N pixels. The strict candidate region is',
        'alpha+beta/2<1 with beta>0; equality leaves constants unresolved.', '',
        '| alpha / beta | 0 | 1/4 | 1/2 | 1 |',
        '|---|---|---|---|---|']
    for a in (F(0), F(1, 4), F(1, 2), F(3, 4), F(1)):
        cells = []
        for b in (F(0), F(1, 4), F(1, 2), F(1)):
            r = power_region(a, b)
            label = ' / '.join(r['labels']) or 'NO_STRICT_SEPARATION'
            if r['equality_boundary']:
                label += ' (BOUNDARY)'
            cells.append(label)
        lines.append('| '+str(a)+' | '+' | '.join(cells)+' |')
    lines += ['', 'AF-1 has alpha=0; square AF-2 has alpha=1; AF-3 is interior.',
        'For K distinct outputs, add kappa to the quantum exponent. For R=N^r',
        'unchanged-image requests, add r: alpha+kappa+beta/2+r<1.',
        'Input/output floors do not establish dominance. IM-2 is incomparable.',
        'INPUT_WINS/OUTPUT_WINS require explicit common-unit work scenarios.',
        'IM-0/IM-3 query regions require separately charged quantum preparation.',
        'Component rows require the seed component graph; density is insufficient.', '',
        '## Complete AF / IM / task contracts', '',
        '| AF | IM | Task | Quantum image queries | C-BB calls | C-RAM work | Input | Output |',
        '|---|---|---|---|---|---|---|---|']
    for r in data['contracts']:
        lines.append('| '+' | '.join(r[k] for k in ('family', 'input_model', 'task',
            'Q_quantum', 'C_BB', 'C_RAM', 'input_cost', 'output_cost'))+' |')
    lines += ['', '## Explicit work sensitivity controls', '',
        'Stipulated common work units, not measured costs. Compute includes all',
        'non-input/non-output overheads. A dominance label requires that cost',
        'to exceed the other costs combined on both paths; ties earn no label.', '',
        '| Q compute | C compute | Q input | C input | Output | Q total | C total | Label |',
        '|---|---|---|---|---|---|---|---|']
    for r in data['work_scenarios']:
        values = [r[k] for k in ('quantum_compute', 'classical_compute', 'quantum_input',
                  'classical_input', 'output', 'quantum_total', 'classical_total')]
        values = [stored_fraction(v) if isinstance(v, dict) else v for v in values]
        lines.append('| '+' | '.join(map(str, values))+' | '+
                     (' / '.join(r['labels']) or 'NO_DOMINANCE')+' |')
    lines += ['', '## Reproducible evidence', '',
        f"Exact finite query panels: {data['summary']['finite_panels']}; rational power cells: {data['summary']['power_cells']}.",
        f"Accepted D4 image fixtures: {data['summary']['fixture_cases']}; explicit work scenarios: {data['summary']['work_scenarios']}.",
        'Full-K endpoints are included through N=256. Large rational limbs use exact hex strings.',
        'Finite panels retain the exact Q_P and reuse thresholds, including equality.',
        'artifacts/d5_crossover.json retains every cost, status, boundary and label.',
        'Finite panels compare specified algorithms, not an optimal C-RAM lower bound.',
        'No data-dependent controller, new circuit, timing fit or D6 claim is introduced.']
    return ('\n'.join(lines)+'\n').encode('utf-8')


def check(raw, diagram):
    data = json.loads(raw)
    if data.get('schema') != 'd5-crossover-v2' or encode(data) != raw:
        raise ValueError('D5 canonical schema differs')
    if data.get('source_hashes') != sources():
        raise ValueError('D5 source bindings differ')
    if encode(build()) != raw:
        raise ValueError('D5 semantic regeneration differs')
    if render(data) != diagram:
        raise ValueError('D5 phase diagram differs')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ('smoke', 'generate', 'check'):
        mode.add_argument('--'+name, action='store_true')
    args = parser.parse_args()
    start = time.monotonic()
    def event(kind, **values):
        print(json.dumps(dict(event=kind, elapsed_seconds=time.monotonic()-start, **values)), flush=True)
    event('start', mode=vars(args), seed='none; exact evaluation', max_finite_N=256)
    if args.smoke:
        assert task_law(8, 0, 'T_find')['calls'] is None
        assert task_law(8, 8, 'T_find')['calls'] == 1
        assert 'Q_OVER_RAM_POSSIBLE' in power_region(0, F(1, 2))['labels']
        query_panel(3, 5, 1, 1, 'T_K')
        summary = dict(smoke='passed')
    elif args.generate:
        data = build(lambda case: event('case', case=case))
        (ROOT/ARTIFACT).write_bytes(encode(data))
        (ROOT/DIAGRAM).write_bytes(render(data))
        summary = data['summary']
    else:
        summary = check((ROOT/ARTIFACT).read_bytes(), (ROOT/DIAGRAM).read_bytes())['summary']
    event('complete', summary=summary)


if __name__ == '__main__':
    main()
