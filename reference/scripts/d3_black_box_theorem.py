"""D3 exact rational theorem checks; evaluation only, never a search controller."""
from __future__ import annotations

import argparse
from fractions import Fraction as F
import hashlib
import json
import math
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = Path('artifacts/d3_black_box_theorem.json')
MANUSCRIPT = Path('d3_black_box_theorem.md')
LOCAL_SOURCES = ('scripts/d3_black_box_theorem.py',
                 'tests/test_d3_black_box_theorem.py', str(MANUSCRIPT),
                 'artifacts/d2_distinct_retrieval.json', 'd2_distinct_retrieval.md',
                 'scripts/c7_exact_resources.py')
MAX_N = 4096


def integer(x, name, low=0, high=MAX_N):
    if type(x) is not int or not low <= x <= high:
        raise ValueError(f'{name} must be an integer in [{low},{high}]')
    return x


def domain(n, m, k=0):
    integer(n, 'n', 1)
    integer(m, 'm', 0, n)
    integer(k, 'k', 0, n+1)


def schedule(n):
    """Exact rational ramp including its first capped window, independent of m."""
    integer(n, 'n', 1)
    cap = math.isqrt(n)
    cap += cap*cap < n
    current, result = F(1), []
    while True:
        result.append(math.ceil(current))
        # The first rounded cap is sufficient: every later rounded window is cap.
        if result[-1] == cap:
            return result
        current = min(F(cap), current*F(6, 5))


def probabilities(n, m, count):
    """Rational two-amplitude recurrence, factoring out initial 1/sqrt(n)."""
    domain(n, m)
    integer(count, 'count', 1, 128)
    rho, good, bad = F(m, n), F(1), F(1)
    result = []
    for _ in range(count):
        result.append(rho*good*good)
        good, bad = ((1-2*rho)*good+2*(1-rho)*bad,
                     -2*rho*good+(1-2*rho)*bad)
    return result


def first_hit(n, m):
    domain(n, m)
    if not m:
        return None
    ramp = schedule(n)
    ps = probabilities(n, m, ramp[-1])
    p = sum(ps, F(0))/ramp[-1]
    e, v = F(ramp[-1]+1, 2)/p, 1/p
    for w in reversed(ramp[:-1]):
        p = sum(ps[:w], F(0))/w
        e, v = F(w+1, 2)+(1-p)*e, 1+(1-p)*v
    return dict(predicate_calls=e, verification_calls=v, phase_calls=e-v)


def distinct(n, m, k, protocol):
    domain(n, m, k)
    if protocol not in ('REPEATED', 'EXCLUSION'):
        raise ValueError('unknown protocol')
    if k > m:
        return None
    stages = []
    for s in range(k):
        e = first_hit(n, m if protocol == 'REPEATED' else m-s)
        factor = F(m, m-s) if protocol == 'REPEATED' else F(1)
        stages.append(dict(unique_before=s, novelty_factor=factor,
            predicate_calls=e['predicate_calls']*factor,
            verification_calls=e['verification_calls']*factor,
            phase_calls=e['phase_calls']*factor,
            duplicate_hits=factor-1,
            word_comparisons=(s+F(s*(s+1), 2*(m-s)) if protocol == 'REPEATED' else F(s)),
            equality_applications=(s*e['predicate_calls'] if protocol == 'EXCLUSION' else F(0))))
    keys = ('predicate_calls', 'verification_calls', 'phase_calls',
            'duplicate_hits', 'word_comparisons', 'equality_applications')
    return {key: sum((r[key] for r in stages), F(0)) for key in keys} | dict(
        stages=stages, insertions=k, update_count=max(0, k-1) if protocol == 'EXCLUSION' else 0,
        update_equality_records=k*(k-1)//2 if protocol == 'EXCLUSION' else 0)


def finite(n, m, k, protocol, attempts):
    """Exact marginal DP, independent of D2's floating cost-distribution DP."""
    domain(n, m, k)
    if protocol not in ('REPEATED', 'EXCLUSION'):
        raise ValueError('unknown protocol')
    integer(attempts, 'attempts', 0, 64)
    if n > 64:
        raise ValueError('finite rational DP host budget: n<=64')
    ramp = schedule(n)
    ps = {r: probabilities(n, r, ramp[-1]) for r in
          ({m} if protocol == 'REPEATED' else range(max(0, m-k+1), m+1))}
    live = {(0, 0): F(1)} if k else {}
    calls, history = F(0), []
    for attempt in range(attempts):
        after = {}

        def add(state, mass):
            if mass and state[0] < k:
                after[state] = after.get(state, F(0))+mass

        for (s, age), mass in live.items():
            w = ramp[min(age, len(ramp)-1)]
            residual = m if protocol == 'REPEATED' else m-s
            p = sum(ps[residual][:w], F(0))/w
            calls += mass*F(w+1, 2)
            novel = p*F(m-s, m) if protocol == 'REPEATED' and m else p
            add((s+1, 0), mass*novel)
            add((s, 0), mass*(p-novel))
            add((s, age+1), mass*(1-p))
        live = after
        history.append(dict(attempt=attempt+1, failure=sum(live.values(), F(0)),
                            expected_stopped_calls=calls))
    return dict(failure=sum(live.values(), F(0)), expected_stopped_calls=calls,
                rounds=history)


def classical(n, m, k, queries):
    """Random permutation C-BB order statistic, including impossible requests."""
    domain(n, m, k)
    integer(queries, 'queries', 0, n)

    def choose(a, b):
        return math.comb(a, b) if 0 <= b <= a else 0

    failure = F(sum(choose(m, i)*choose(n-m, queries-i) for i in range(k)),
                math.comb(n, queries))
    return dict(failure=failure, expected_calls=F(k*(n+1), m+1) if k <= m else None)


def capped_budget(n, delta):
    """m-independent first-hit guarantee, not an absence certificate."""
    integer(n, 'n', 1)
    if type(delta) is not F or not 0 < delta < 1:
        raise ValueError('delta must be an exact Fraction strictly between zero and one')
    if delta.denominator.bit_length() > 4096:
        raise ValueError('delta host budget exceeded')
    ramp = schedule(n)
    rounds, failure = 0, F(1)
    while failure > delta:
        rounds += 1
        failure *= F(3, 4)
    return dict(ramp=ramp[:-1], capped_window=ramp[-1], capped_rounds=rounds,
                failure_upper=failure,
                worst_case_predicate_calls=sum(ramp[:-1])+rounds*ramp[-1])


def image_queries(calls, qp, *, state=0, reflection=0, update=0):
    for x, name in ((qp, 'Q_P'), (state, 'state'), (reflection, 'reflection'), (update, 'update')):
        if type(x) is not int or x < 0:
            raise ValueError(f'{name} must be a nonnegative integer')
    if type(calls) not in (int, F) or calls < 0:
        raise ValueError('calls must be a nonnegative integer or exact Fraction')
    return calls*qp+state+reflection+update


def encode(value):
    def fraction(x):
        if isinstance(x, F):
            return dict(numerator=x.numerator, denominator=x.denominator)
        raise TypeError(type(x).__name__)
    return (json.dumps(value, default=fraction, indent=2, sort_keys=True,
                       allow_nan=False)+'\n').encode('utf-8')


def sources():
    from scripts import validate_d2_retrieval as upstream
    return dict(sorted((upstream.sources() | {
        p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in LOCAL_SOURCES}).items()))


def near(exact, stored, label):
    if type(stored) not in (int, float) or not math.isfinite(stored):
        raise ValueError(f'{label}: invalid stored numeric')
    if abs(float(exact)-stored) > 1e-9*max(1, abs(float(exact))):
        raise ValueError(f'{label}: rational derivation differs')


def build():
    from scripts import validate_d2_retrieval as upstream
    from scripts import c7_exact_resources as c7
    before = sources()
    prior = upstream.validate_pair((ROOT/upstream.JSON_PATH).read_bytes(),
        (ROOT/upstream.MARKDOWN_PATH).read_bytes(), semantic=False)
    rows, runs_checked, images = [], 0, []
    for case in prior['cases']:
        n, m = case['N_encoded'], case['M_evaluation_only']
        qp = case['per_base_predicate']['image_queries']
        if qp != len(case['actual_query_spans']):
            raise ValueError('D2 query span count differs from full predicate cost')
        if 'image' in case['declaration']:
            expr = c7.expression(case['declaration'])
            if qp != expr['model']['Q_P'] or qp != expr['terms'][('QUERY',)]:
                raise ValueError('C7 exact Q_P differs from D2 executed cost')
            images.append(dict(case_id=case['case_id'], Q_P=qp,
                               orientation_attribution=expr['model']['query_attribution'],
                               policy=case['declaration']['policy']))
        for comparison in case['comparisons']:
            k, protocol = comparison['K'], comparison['protocol']
            theory = distinct(n, m, k, protocol)
            law = finite(n, m, k, protocol, prior['protocol']['attempts'])
            near(law['failure'], comparison['exact_law']['failure'], 'D2 failure')
            near(law['expected_stopped_calls'],
                 comparison['exact_law']['expected_stopped_calls'], 'D2 stopped calls')
            old = comparison['unlimited']
            if old['infinite'] != (theory is None):
                raise ValueError('D2 infinite expectation differs')
            if theory is not None:
                for key in ('predicate_calls', 'duplicate_hits', 'equality_applications'):
                    near(theory[key], old[key], 'D2 '+key)
            for run in comparison['runs']:
                calls = sum(r['iterations']+1 for r in run['trace'])
                v = len(run['trace'])
                resources = run['resources']
                if (calls != resources['total_predicate_calls'] or
                    calls-v != resources['phase_predicate_calls'] or
                    v != resources['verification_predicate_calls'] or
                    calls-v != resources['address_reflections'] or
                    image_queries(calls, qp) != resources['image_query_calls']):
                    raise ValueError('D2 actual call/image-query ledger differs')
                runs_checked += 1
            rows.append(dict(case_id=case['case_id'], n=n, m=m, K=k, protocol=protocol,
                unlimited=theory, finite=law,
                expected_image_queries=None if theory is None else image_queries(theory['predicate_calls'], qp),
                Q_P=qp, scope='image' if 'image' in case['declaration'] else 'generic validation',
                classical=classical(n, m, k, min(n, 4))))
    grid = []
    for n in (1, 2, 3, 4, 8, 16, 32, 64):
        for m in range(n+1):
            e = first_hit(n, m)
            if e is not None and e['predicate_calls']**2 > F(32**2*n, m):
                raise ValueError('rounded schedule violates proven upper bound')
            grid.append(dict(n=n, m=m, first_hit=e))
    if before != sources():
        raise ValueError('D3 source drift during build')
    return dict(schema_version='d3-black-box-v1', source_hashes=before,
        frozen_A7_context=prior['frozen_A7_context'],
        references=[dict(source_id='BBHT_1996', title='Tight bounds on quantum searching',
            authors=['Michel Boyer', 'Gilles Brassard', 'Peter Hoyer', 'Alain Tapp'],
            url='https://arxiv.org/pdf/quant-ph/9605034', version='v1 (1996)',
            evidence='Primary full text sections 3, 4 (Lemma 2, Theorem 3), 7; inspected 2026-10-14')],
        tasks=['T_find', 'T_sample', 'T_K', 'T_component', 'T_dense'],
        claim_scope='C-BB theorem and accepted C7 composition; no D4/D5/D7 advantage acceptance',
        image_costs=images, comparisons=rows, first_hit_grid=grid,
        universal_budgets=[dict(n=n, delta=delta, **capped_budget(n, delta))
            for n in (1, 2, 8, 64, 4096) for delta in (F(1, 3), F(1, 100))],
        summary=dict(comparisons=len(rows), runs_reconciled=runs_checked,
                     image_cases=len(images), first_hit_cases=len(grid)))


def check(data):
    record = json.loads(data)
    if record.get('schema_version') != 'd3-black-box-v1' or encode(record) != data:
        raise ValueError('D3 canonical schema differs')
    if record.get('source_hashes') != sources():
        raise ValueError('D3 source bindings differ')
    if encode(build()) != data:
        raise ValueError('D3 semantic regeneration differs')
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--generate', action='store_true')
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--smoke', action='store_true')
    args = parser.parse_args(argv)
    start = time.monotonic()
    print(json.dumps(dict(event='start', mode=vars(args), exact_rational=True)), flush=True)
    if args.smoke:
        assert first_hit(8, 0) is None
        assert first_hit(8, 8)['predicate_calls'] == 1
        assert finite(4, 1, 1, 'EXCLUSION', 4)['failure'] < F(1, 3)
        assert classical(8, 3, 2, 8)['failure'] == 0
        summary = dict(smoke='passed')
    elif args.generate:
        result = build()
        (ROOT/ARTIFACT).write_bytes(encode(result))
        summary = result['summary']
    else:
        summary = check((ROOT/ARTIFACT).read_bytes())['summary']
    print(json.dumps(dict(event='complete', summary=summary,
                          elapsed_seconds=time.monotonic()-start)), flush=True)


if __name__ == '__main__':
    main()
