"""Canonical C6 phase, cleanup, and involution evidence; --check is read-only."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from pathlib import Path

from scripts import b2_exact_maxima_chain as b2
from scripts import c5_cross_scale_chain as old
from scripts import c5_scalable_chain as scalable
from scripts import c6_clean_phase_oracle as c6
from scripts import validate_c5_chain as prior
from scripts import validate_c5_scalable as wider

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = Path('artifacts/c6_clean_phase_oracle.json')
MARKDOWN_PATH = Path('c6_clean_phase_oracle.md')
SOURCES = ('scripts/c6_clean_phase_oracle.py', 'scripts/validate_c6_oracle.py',
           'tests/test_c6_clean_phase_oracle.py', 'artifacts/c5_scalable_chain.json',
           'artifacts/c5_cross_scale_chain.json', 'c5_cross_scale_chain.md',
           'algorithm_spec.md', 'quantum_cross_scale_wavelet_maxima_search_research_plan.md')
ARGS = ('image', 'bit_depth', 'j_max', 'lambda_rational', 'weight_family',
        'coverage_rational', 'sign_policy', 'fine_floor', 'policy', 'ablation')
encoded = prior.encoded


def authority():
    """Validate existing upstream pairs, source bindings and frozen authority."""
    frozen = prior.authority()
    data = (ROOT/prior.JSON_PATH).read_bytes()
    record = json.loads(data)
    if (record.get('schema_version') != 'c5-cross-scale-chain-v1' or encoded(record) != data
            or record.get('source_hashes') != prior.sources()
            or record.get('frozen_A7_context') != frozen):
        raise ValueError('C5 bounded schema/source/frozen authority differs')
    if prior.render(record).encode() != (ROOT/prior.MARKDOWN_PATH).read_bytes():
        raise ValueError('C5 bounded Markdown differs from exact rendering')
    data = (ROOT/'artifacts/c5_scalable_chain.json').read_bytes()
    record = json.loads(data)
    expected = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in wider.SOURCES}
    if encoded(record) != data or record.get('schema_version') != 1:
        raise ValueError('C5 scalable canonical schema differs')
    if record.get('source_hashes') != expected:
        raise ValueError('C5 scalable source bindings differ')
    if record.get('frozen_A7_context') != frozen:
        raise ValueError('C5 scalable frozen authority differs')
    return frozen


def sources():
    return dict(sorted((prior.sources() | {
        p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
        for p in (*wider.SOURCES, *SOURCES)}).items()))


def declarations(frozen):
    for case in prior.declarations(frozen):
        yield case['case_id'], {k: case[k] for k in ARGS}
    yield from wider.corpus()
    base = wider.default_case()
    yield 'ZERO_SINGLETON', base | dict(image=[[0]], bit_depth=1, j_max=1)
    yield 'ONE_SCALE_CHECKERBOARD', base | dict(
        image=[[0, 1], [1, 0]], bit_depth=1, j_max=1, ablation='ONE_SCALE')


def case_record(name, case):
    bundle = c6.build_phase_oracle(**case)
    idx, width = bundle['register_indices'], bundle['circuit'].num_qubits
    phase_mask = 1 << bundle['phase_index']
    coords = list(itertools.product(range(1 << len(idx['base_row'])),
                                   range(1 << len(idx['base_column']))))
    bases = [c6.input_basis(bundle, r, c, p) for r, c in coords for p in (0, 1)]
    program, spans = c6.c2.compile_permutation_program_with_spans(bundle['circuit'], bundle['budget'])
    inverse = c6.c2.compile_permutation_program(bundle['circuit'].inverse(), bundle['budget'])
    if program != bundle['primitive_program'] or spans != bundle['query_spans']:
        raise ValueError('C6 cached executable evidence differs')
    run = lambda pg, xs: scalable.execute_lanes(pg, width, xs, idx['workspace'], bundle['budget'])
    observed, dynamic = run(program, bases)
    ref = b2.exact_maxima_chain(case['image'], case['bit_depth'], bundle['configuration']['j_max'],
                               *case['lambda_rational'], case['weight_family'],
                               *case['coverage_rational'], case['sign_policy'], case['fine_floor'])
    points, expected, coherent_in, coherent_expected = [], [], {}, {}
    for i, (r, c) in enumerate(coords):
        valid = r < len(case['image']) and c < len(case['image'][0])
        values = old.reference_point(ref, r, c, case['ablation']) if valid else dict(
            L_H=0, L_V=0, orientation_H=0, orientation_V=0, g_t=0)
        mark = values['g_t']
        pair = bases[2*i:2*i+2]
        desired = [x ^ (mark*phase_mask) for x in pair]
        actual = observed[2*i:2*i+2]
        if actual != desired:
            raise ValueError(f'C6 mark/cleanup mismatch at {(r,c)}')
        expected.extend(desired)
        a = complex(i+1, (-1)**i)
        for p, x in enumerate(pair):
            coherent_in[x] = a * (-1)**p
            coherent_expected[x] = a * (-1)**(p+mark)
        points.append(dict(row=r, column=c, valid=valid, reference=values,
                           input_basis=pair, observed_basis=actual, expected_basis=desired,
                           phase_sign=(-1)**mark, final_workspace_value=0))
    if dynamic['final_nonzero_workspace_wires']:
        raise ValueError('C6 workspace not clean')
    # Transport amplitudes through the actual full-circuit permutation. This
    # includes both target branches; phases cannot be inferred from mark bits.
    transported = {y: coherent_in[x] for x, y in zip(bases, observed)}
    if transported != coherent_expected:
        raise ValueError('C6 complex phase kickback mismatch')
    coherent = [dict(basis=x, input=[coherent_in[x].real, coherent_in[x].imag],
                     observed=[transported[x].real, transported[x].imag],
                     expected=[coherent_expected[x].real, coherent_expected[x].imag]) for x in bases]
    squared, _ = run(program, observed)
    inv_after, _ = run(inverse, observed)
    inv_first, _ = run(inverse, bases)
    after_inv, _ = run(program, inv_first)
    if squared != bases or inv_after != bases or after_inv != bases:
        raise ValueError('C6 involution or inverse failure')
    dirty = [bases[0] | (1 << idx['workspace'][i]) for i in (0, len(idx['workspace'])//2, -1)]
    dirty += [(1 << width)-1]
    dirty_records = []
    for first, second, label in ((program, program, 'square'), (program, inverse, 'inverse_after'),
                                  (inverse, program, 'inverse_first')):
        mid, _ = run(first, dirty)
        end, _ = run(second, mid)
        if end != dirty:
            raise ValueError('C6 dirty-workspace total-unitary inverse failure')
        dirty_records.append(dict(order=label, inputs=dirty, intermediate=mid, outputs=end))
    return dict(case_id=name, declaration=case, configuration=bundle['configuration'],
                registers=idx, resources=bundle['resources'], query_spans=spans,
                primitive_program_sha256=hashlib.sha256(encoded(program)).hexdigest(),
                points=points, dynamic_workspace=dynamic, coherent_state=coherent,
                coherent_norm_squared=int(sum(a.real*a.real+a.imag*a.imag for a in coherent_in.values())),
                squared_outputs=squared, inverse_after_outputs=inv_after,
                inverse_first_outputs=after_inv, dirty_work_tests=dirty_records,
                marked_addresses=sum(p['reference']['g_t'] for p in points),
                invalid_addresses=sum(not p['valid'] for p in points))


def canonical_payload(progress=False):
    if progress:
        print('C6 validate upstream authority and source bindings', flush=True)
    before, frozen = sources(), authority()
    cases = []
    for name, case in declarations(frozen):
        if progress:
            print('C6 execute', name, flush=True)
        cases.append(case_record(name, case))
    if sources() != before or authority() != frozen:
        raise ValueError('C6 source/frozen authority changed during generation')
    if not any(0 < c['marked_addresses'] < len(c['points']) for c in cases):
        raise ValueError('missing effective relative-phase witness')
    return dict(schema_version='c6-clean-phase-oracle-v1', source_hashes=before,
                frozen_A7_context=frozen, cases=cases,
                summary=dict(circuits=len(cases), addresses=sum(len(c['points']) for c in cases),
                             marked_addresses=sum(c['marked_addresses'] for c in cases),
                             invalid_addresses=sum(c['invalid_addresses'] for c in cases),
                             mark_agreement=1, all_work_clean=True, oracle_squared_identity=True),
                limitations=['Finite caller-selected host budgets; software exact-permutation evidence.',
                             'Full image circuits use sparse complex support, not dense Statevector allocation.',
                             'C7 symbolic/transpiled resource models and Phase D retrieval remain separate.',
                             'No hardware fidelity, universal QRAM, noise tolerance or speedup claim.'])


def render(record):
    lines = ['# C6 clean phase oracle', '',
             '<!-- c6-json-sha256:'+hashlib.sha256(encoded(record)).hexdigest()+' -->', '',
             '`build_phase_oracle` in `scripts/c6_clean_phase_oracle.py` returns an executable Qiskit circuit.',
             'Its interface is |row,column,0_work,-> -> (-1)^g_T |row,column,0_work,->.',
             'Prepare the separate phase target with X then H before calling the oracle.',
             'Every C5 score, orientation flag and Boolean output is C6 workspace and returns to zero.', '',
             'Construction in time order: U_C5, CX(g_T,phase), U_C5.inverse(). Thus O_P is',
             'a conjugated involution on the entire Hilbert space, including dirty-work inputs.',
             'The registered mark contract requires initially clean work. Invalid encoded addresses are unmarked.',
             'Three reuse policies and four C5 ablations retain their accepted definitions.', '',
             'The complete C6 budget reserves one phase wire and both C5 calls before allocation.',
             'Actual nested query spans and logical primitive counts include forward and inverse calls.',
             'Shared H/V pixel queries remain shared; they are not assigned fictitious independent counts.',
             'The two C5 calls each include both H/V score computations and their uncomputation.',
             'This compositional version pays two complete C5 calls. No optimized C7 count is asserted.', '',
             'Evidence stores both computational target branches for every encoded address, full complex',
             'amplitude transport, all-work cleanup, square and both inverse orders, and dirty-work controls.',
             'Amplitudes are unnormalized integer complex pairs; divide by sqrt(coherent_norm_squared).',
             'Native phase-zero primitive admission makes this sparse execution exact on arbitrary coherent',
             'superpositions of the tested full address support. Separate tiny Operator/Statevector tests',
             'validate the generic kickback wrapper without claiming dense simulation of the image circuits.', '',
             '| Case | Addresses | Marked | Qubits | Primitive gates | Image queries |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']
    for c in record['cases']:
        r = c['resources']
        lines.append(f"| {c['case_id']} | {len(c['points'])} | {c['marked_addresses']} | {r['num_qubits']} | {r['primitive_gates']} | {r['query_calls']} |")
    lines += ['', 'All acceptance checks pass for the declared corpus: '+json.dumps(record['summary'], sort_keys=True)+'.', '',
              'Run from the project root in the pinned environment with OPENBLAS_NUM_THREADS,',
              'OMP_NUM_THREADS and MKL_NUM_THREADS set to 1:', '', '```powershell',
              '.venv-a3/Scripts/python.exe -B -m unittest tests.test_c6_clean_phase_oracle -v',
              '.venv-a3/Scripts/python.exe -B -m scripts.validate_c6_oracle --generate',
              '.venv-a3/Scripts/python.exe -B -m scripts.validate_c6_oracle --check', '```', '',
              '`--check` validates upstream authority and source bindings, then executes every case afresh',
              'and compares exact JSON/Markdown bytes without writing either artifact.', '']
    lines.extend('- '+x for x in record['limitations'])
    return '\n'.join(lines)+'\n'


def validate_pair(data, markdown):
    frozen = authority()
    record = json.loads(prior.c4._assert_text_bytes(data, 'C6 JSON'))
    prior.c4._assert_text_bytes(markdown, 'C6 Markdown')
    if record.get('schema_version') != 'c6-clean-phase-oracle-v1' or encoded(record) != data:
        raise ValueError('C6 canonical schema differs')
    if record.get('source_hashes') != sources():
        raise ValueError('C6 source bindings differ')
    if record.get('frozen_A7_context') != frozen:
        raise ValueError('C6 frozen authority differs')
    if render(record).encode() != markdown:
        raise ValueError('C6 Markdown differs from exact rendering')
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--generate', action='store_true')
    mode.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.check:
            stored = (ROOT/JSON_PATH).read_bytes(), (ROOT/MARKDOWN_PATH).read_bytes()
            validate_pair(*stored)
        record = canonical_payload(progress=True)
        fresh = encoded(record), render(record).encode()
        if args.check:
            if stored != fresh:
                raise ValueError('C6 semantic regeneration differs')
        else:
            for path, content in zip((JSON_PATH, MARKDOWN_PATH), fresh):
                (ROOT/path).write_bytes(content)
        print('C6_CHECK_PASS' if args.check else 'C6_GENERATED', record['summary'], flush=True)
        return 0
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print('C6_FAIL:', exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
