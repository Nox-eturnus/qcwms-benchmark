"""D4 C-RAM bounds and deterministic finite operation-count evidence."""
from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import time

from scripts import b1_bit_exact_response as b1
from scripts import b2_exact_maxima_chain as b2
from scripts import b4_structure_exploiting_cram as b4

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = Path('artifacts/d4_classical_bounds.json')
MANUSCRIPT = Path('d4_classical_upper_bounds.md')
LOCAL = ('scripts/d4_classical_bounds.py', 'tests/test_d4_classical_bounds.py',
         str(MANUSCRIPT), 'scripts/b1_bit_exact_response.py',
         'scripts/b2_exact_maxima_chain.py', 'scripts/b4_structure_exploiting_cram.py',
         'artifacts/a2_predicate_fixtures.json', 'algorithm_spec.md',
         'artifacts/d3_black_box_theorem.json')


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()


def integer(value, label, low=1, high=1000000):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label}: integer in [{low}, {high}] required')
    return value


def bounds(height, width, j):
    """Exact structural counts; dimensions remain explicit (no square assumption)."""
    integer(height, 'height')
    integer(width, 'width')
    integer(j, 'J', high=30)
    hr, wc = height+2**j+2, width+2**j+2
    halo = hr*wc
    levels = [(hr-2**k+1)*(wc-2**k+1) for k in range(j)]
    return dict(N=height*width, J=j, halo_rows=hr, halo_cols=wc,
        halo_cells=halo, direct_reads_per_location=8*(4**j-1),
        direct_reads_per_orientation=4*(4**j-1),
        integral_preprocessing_work=hr+11*halo,
        dyadic_preprocessing_work=hr+5*halo+8*sum(levels[1:]),
        dyadic_level_cells=levels,
        integral_resident_slots=halo+(hr+1)*(wc+1),
        dyadic_resident_slots=halo+sum(levels),
        integral_table_reads_per_location=48*j,
        dyadic_cache_reads_per_location=24*j)


def direct_map(image, config):
    """No reusable image preprocessing; six raw responses per scale and centre.

    Count actual sample reads/additions, including reflected multiplicities.
    This evidence evaluates all centres; task prefixes are derived separately.
    """
    b = config['bit_depth']
    clean, height, width = b1._validate_image(image, b)
    jmax = integer(config['j_max'], 'J', high=8)
    if height*width*8*(4**jmax-1) > 20000000:
        raise ValueError('direct evidence work budget exceeded')
    p, q = b4._require_reduced_rational(config['lambda_numerator'],
                                      config['lambda_denominator'], 'lambda')
    cp, cq = b4._require_reduced_rational(config['coverage_numerator'],
                                        config['coverage_denominator'], 'coverage')
    wf = b4._require_policy(config['weight_family'], b4._WEIGHT_FAMILIES, 'weight')
    sign = b4._require_policy(config['sign_policy'], b4._SIGN_POLICIES, 'sign')
    floor = b4._require_policy(config['fine_floor'], b4._FINE_FLOORS, 'floor')
    weights = b2.weights_for(wf, jmax)
    minimum = b2.score_threshold(jmax, wf, cp, cq)
    reads = dict(H=0, V=0)
    trace = []
    marks = []

    def response(r, c, j, orientation):
        h = 2**(j-1)
        negative = positive = 0
        for dr in range(-h, h):
            for dc in range(-h, h):
                value = clean[b1.reflect_index(r+dr, height)][b1.reflect_index(c+dc, width)]
                reads[orientation] += 1
                if (dc if orientation == 'H' else dr) < 0:
                    negative += value
                else:
                    positive += value
        return negative-positive

    for r in range(height):
        row = []
        for c in range(width):
            orientation_marks = []
            records = []
            for o, (dr, dc) in (('H', (0, 1)), ('V', (1, 0))):
                score, fine = 0, None
                for j in range(1, jmax+1):
                    centre = response(r, c, j, o)
                    neg = response(r-dr, c-dc, j, o)
                    pos = response(r+dr, c+dc, j, o)
                    if fine is None:
                        fine = centre
                    threshold = q*abs(centre) >= p*b1.half_sample_count(j)*(2**b-1)
                    maximum = threshold and abs(centre) >= abs(neg) and abs(centre) > abs(pos)
                    signed = sign == 'OFF' or centre*fine > 0
                    contribution = weights[j-1]*int(maximum)*int(signed)
                    score += contribution
                    records.append(dict(orientation=o, scale=j, signed=centre,
                        negative_signed=neg, positive_signed=pos, threshold=int(threshold),
                        maximum=int(maximum), sign_pass=int(signed), contribution=contribution))
                floor_pass = floor == 'OFF' or q*abs(fine) >= p*2*(2**b-1)
                orientation_marks.append(int(score >= minimum and floor_pass))
            mark = int(any(orientation_marks))
            row.append(mark)
            trace.append(dict(coordinate=[r, c], scales=records,
                              orientation_marks=orientation_marks, mark=mark))
        marks.append(row)
    return dict(mark_map=marks, sample_reads=reads, sample_additions=dict(reads),
                preprocessing_work=0, trace=trace)


def components(mark_map):
    """Evaluation-only connectivity labels; never supplied to a search procedure."""
    h, w = len(mark_map), len(mark_map[0])
    left = {(r, c) for r in range(h) for c in range(w) if mark_map[r][c]}
    result = []
    while left:
        seed = min(left)
        left.remove(seed)
        queue, found = deque([seed]), [seed]
        while queue:
            r, c = queue.popleft()
            for dr, dc in b4.NEIGHBOUR_ORDER_8:
                x = r+dr, c+dc
                if x in left:
                    left.remove(x)
                    queue.append(x)
                    found.append(x)
        result.append([list(x) for x in sorted(found)])
    return result


def probe_components(mark_map, first_only=False):
    """Instrumented scan/BFS on a graph fixture; no component-label input.

    A predicate callback is represented here by direct map lookup. Graph fixtures
    are explicitly combinatorial, not asserted to be realizable image predicates.
    """
    if not isinstance(mark_map, (list, tuple)) or not mark_map:
        raise ValueError('nonempty rectangular mark map required')
    h, w = len(mark_map), len(mark_map[0])
    if not w or any(len(row) != w for row in mark_map):
        raise ValueError('nonempty rectangular mark map required')
    if any(type(x) is not int or x not in (0, 1) for row in mark_map for x in row):
        raise ValueError('binary integer marks required')
    memo, seen, groups, probes, scan = {}, set(), [], 0, 0
    def query(x):
        if x not in memo:
            memo[x] = mark_map[x[0]][x[1]]
        return memo[x]
    for r in range(h):
        for c in range(w):
            scan += 1
            seed = r, c
            if seed in seen or not query(seed):
                continue
            seen.add(seed)
            queue, group = deque([seed]), [seed]
            while queue:
                x, y = queue.popleft()
                for dr, dc in b4.NEIGHBOUR_ORDER_8:
                    probes += 1
                    v = x+dr, y+dc
                    if 0 <= v[0] < h and 0 <= v[1] < w and v not in seen and query(v):
                        seen.add(v)
                        queue.append(v)
                        group.append(v)
            groups.append([list(x) for x in sorted(group)])
            if first_only:
                return dict(groups=groups, evaluations=len(memo), scan=scan, probes=probes)
    return dict(groups=groups, evaluations=len(memo), scan=scan, probes=probes)


def cases():
    result = []
    for family in ('AF-1', 'AF-2'):
        for side in (4, 8, 16):
            j = 1 if family == 'AF-1' else side.bit_length()-2
            for kind in ('zero', 'step', 'islands'):
                image = [[(0 if kind == 'zero' else 255*int(c >= side//2)
                          if kind == 'step' else 255*int(r % 4 == 1 and c % 4 == 1))
                          for c in range(side)] for r in range(side)]
                result.append((f'{family}_{side}_{kind}', image, j, family, 'OFF', 'OFF'))
    for h, w, j in ((1, 5, 2), (5, 1, 2), (3, 7, 3)):
        result.append((f'boundary_{h}_{w}', [[(37*r+61*c) % 256 for c in range(w)]
                       for r in range(h)], j, 'AF-1', 'ANCHOR_FINE', 'ON_AT_PRIMARY_THRESHOLD'))
    return result


def sources():
    from scripts import d3_black_box_theorem as d3
    prior = json.loads((ROOT/d3.ARTIFACT).read_bytes())
    upstream = d3.sources()
    if prior.get('source_hashes') != upstream:
        raise ValueError('accepted D3 source authority drift')
    return dict(sorted((upstream | {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
                                   for p in LOCAL}).items()))


def run_case(case):
    name, image, j, family, sign, floor = case
    config = dict(bit_depth=8, j_max=j, lambda_numerator=1, lambda_denominator=8,
        weight_family='UNIFORM', coverage_numerator=1, coverage_denominator=1,
        sign_policy=sign, fine_floor=floor)
    h, w = len(image), len(image[0])
    theory = bounds(h, w, j)
    actual = b4.structure_exploiting_cram(image, **config, K=3, asymptotic_family=family)
    reference = b2.exact_maxima_chain(image, **config)['g_t']
    direct = direct_map(image, config)
    if direct['mark_map'] != reference:
        raise ValueError('direct predicate differs from B2')
    for o in ('H', 'V'):
        if direct['sample_reads'][o] != h*w*theory['direct_reads_per_orientation']:
            raise ValueError('direct H/V read count differs')
    groups = components(reference)
    hits = [[r, c] for r in range(h) for c in range(w) if reference[r][c]]
    first_scan = hits[0][0]*w+hits[0][1]+1 if hits else h*w
    k_scan = hits[2][0]*w+hits[2][1]+1 if len(hits) >= 3 else h*w
    strategies = {}
    for strategy in b4.STRATEGY_IDS:
        node = actual[strategy]
        prefix = 'integral' if strategy == 'INTEGRAL_PREFIX' else 'dyadic'
        if node['g_t'] != reference:
            raise ValueError('B4 predicate differs from B2')
        for entry in direct['trace']:
            r, c = entry['coordinate']
            for record in entry['scales']:
                scale, o = record['scale'], record['orientation']
                if record['signed'] != node['responses'][scale][o]['signed_response'][r][c]:
                    raise ValueError('signed response differs')
                per = node['per_scale'][scale][o]
                for key, expected in (('threshold_pass', record['threshold']),
                        ('local_maximum', record['maximum']), ('sign_consistent', record['sign_pass']),
                        ('negative_neighbour_magnitude', abs(record['negative_signed'])),
                        ('positive_neighbour_magnitude', abs(record['positive_signed'])),
                        ('score_contribution', record['contribution'])):
                    if per[key][r][c] != expected:
                        raise ValueError('per-scale decision differs')
        if node['preprocessing']['preprocessing_work_total'] != theory[prefix+'_preprocessing_work']:
            raise ValueError('preprocessing formula differs')
        if node['memory']['resident_data_structure_slots'] != theory[prefix+'_resident_slots']:
            raise ValueError('resident memory formula differs')
        comp = node['tasks']['T_component']
        tasks = node['tasks']
        if (tasks['T_find']['coordinate'] != (hits[0] if hits else None)
                or tasks['T_find']['locations_scanned'] != first_scan
                or tasks['T_K']['coordinates'] != hits[:3]
                or tasks['T_K']['locations_scanned'] != k_scan
                or tasks['T_K']['complete'] != int(len(hits) >= 3)
                or tasks['T_dense']['mark_map'] != reference):
            raise ValueError('task output differs from independent scan')
        first = groups[0] if groups else []
        if sorted(comp['traversal']) != first:
            raise ValueError('first component differs')
        t = node['tasks']['T_find']['locations_scanned']
        c = len(first)
        if comp['predicate_evaluations'] > min(h*w, t+8*c) or comp['neighbour_probes'] != 8*c:
            raise ValueError('component bound violated')
        pwork = theory[prefix+'_preprocessing_work']
        inc = node['incremental_cost']['per_location_total']
        task_bounds = dict(T_find=pwork+first_scan*(inc+1)+2*int(bool(hits)),
            T_K=pwork+k_scan*(inc+1)+3*min(3, len(hits)),
            T_dense=pwork+h*w*inc+h*w,
            T_component=pwork+min(h*w,t+8*c)*inc+t+11*c)
        for task, bound in task_bounds.items():
            if tasks[task]['ledger']['total_work'] > bound:
                raise ValueError('total task bound violated')
        observed_read_key = ('per_location_table_reads' if prefix == 'integral'
                             else 'per_location_cache_reads')
        bound_read_key = prefix+('_table_reads_per_location' if prefix == 'integral'
                                 else '_cache_reads_per_location')
        if node['incremental_cost'][observed_read_key] != theory[bound_read_key]:
            raise ValueError('incremental read formula differs')
        strategies[strategy] = dict(preprocessing={k: v for k, v in node['preprocessing'].items()
            if k not in ('halo', 'integral_table', 'dyadic_levels')},
            incremental_cost=node['incremental_cost'], memory=node['memory'], tasks=node['tasks'],
            task_total_work_upper_bounds=task_bounds)
    return dict(case_id=name, image=image, configuration=config, asymptotic_family=family,
        bounds=theory, direct=direct, components_evaluation_only=groups, strategies=strategies)


def build(progress=None):
    before = sources()
    rows = []
    for case in cases():
        rows.append(run_case(case))
        if progress:
            progress(case[0])
    graphs = []
    for name, mask in (
        ('empty', [[0]*8 for _ in range(8)]),
        ('full', [[1]*8 for _ in range(8)]),
        ('connected_line', [[int(r == 3) for c in range(8)] for r in range(8)]),
        ('separated_singletons', [[int(r % 2 == 0 and c % 2 == 0) for c in range(8)] for r in range(8)]),
        ('late_hit', [[int(r == 7 and c == 7) for c in range(8)] for r in range(8)])):
        all_groups = probe_components(mask)
        first = probe_components(mask, first_only=True)
        if all_groups['groups'] != components(mask):
            raise ValueError('fragment discovery differs')
        m = sum(map(sum, mask))
        if all_groups['evaluations'] != 64 or all_groups['probes'] != 8*m:
            raise ValueError('fragment operation bound differs')
        graphs.append(dict(case_id=name, mark_map=mask, all_components=all_groups,
                           first_component=first, M=m))
    if sources() != before:
        raise ValueError('source drift during D4 build')
    return dict(schema_version='d4-classical-bounds-v1', source_hashes=before,
        comparator='C-RAM', input_model='IM-3', cases=rows, graph_fixtures=graphs,
        summary=dict(image_cases=len(rows), graph_cases=len(graphs),
                     image_locations=sum(r['bounds']['N'] for r in rows)))


def check(data):
    parsed = json.loads(data)
    if encode(parsed) != data or parsed.get('schema_version') != 'd4-classical-bounds-v1':
        raise ValueError('D4 canonical schema differs')
    if parsed.get('source_hashes') != sources():
        raise ValueError('D4 source bindings differ')
    if encode(build()) != data:
        raise ValueError('D4 semantic regeneration differs')
    return parsed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for option in ('generate', 'check', 'smoke'):
        mode.add_argument('--'+option, action='store_true')
    args = parser.parse_args(argv)
    start = time.monotonic()
    def event(kind, **extra):
        print(json.dumps(dict(event=kind, elapsed_seconds=time.monotonic()-start, **extra)), flush=True)
    event('start', mode=vars(args), image_cases=len(cases()), seed='deterministic_no_rng')
    if args.smoke:
        result = run_case(cases()[1])
        summary = dict(smoke='passed', case_id=result['case_id'])
    elif args.generate:
        result = build(lambda case: event('case', case_id=case))
        (ROOT/ARTIFACT).write_bytes(encode(result))
        summary = result['summary']
    else:
        summary = check((ROOT/ARTIFACT).read_bytes())['summary']
    event('complete', summary=summary)


if __name__ == '__main__':
    main()
