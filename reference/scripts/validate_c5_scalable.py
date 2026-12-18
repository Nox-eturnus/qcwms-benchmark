"""Deterministic, read-only reproducible evidence for the scalable C5 extension."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path

from scripts import b2_exact_maxima_chain as b2
from scripts import c5_cross_scale_chain as old
from scripts import c5_scalable_chain as s

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / 'artifacts/c5_scalable_chain.json'
SOURCES = ('scripts/c5_scalable_chain.py', 'scripts/validate_c5_scalable.py',
           'tests/test_c5_scalable.py', 'scripts/c1_image_oracle.py',
           'scripts/c2_structured_arithmetic.py', 'scripts/c3_reversible_reuse.py',
           'scripts/c5_cross_scale_chain.py', 'scripts/b1_bit_exact_response.py',
           'scripts/b2_exact_maxima_chain.py', 'artifacts/c5_cross_scale_chain.json',
           'c5_cross_scale_chain.md', 'c5_scalable_chain.md')


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()


def default_case():
    return dict(image=[[0,511,0],[511,511,0],[0,0,511]], bit_depth=9, j_max=4,
                lambda_rational=[1,64], weight_family='COARSE_LINEAR',
                coverage_rational=[1,2], sign_policy='OFF', fine_floor='OFF',
                policy='CACHE_INTENSITIES', ablation='FULL_CHAIN')


def validate_case(case):
    bundle = s.build_chain_circuit(**case)
    cfg = bundle['configuration']
    ref = b2.exact_maxima_chain(case['image'],case['bit_depth'],cfg['j_max'],
                                *case['lambda_rational'],case['weight_family'],
                                *case['coverage_rational'],case['sign_policy'],case['fine_floor'])
    idx = bundle['register_indices']
    coords = list(itertools.product(range(1 << len(idx['base_row'])),range(1 << len(idx['base_column']))))
    inputs = [old.input_basis(bundle,r,c) for r,c in coords]
    outputs, dynamic = s.execute_lanes(bundle['primitive_program'],bundle['circuit'].num_qubits,inputs,idx['workspace'])
    diagnostics,_ = s.execute_lanes(bundle['diagnostic_program'],bundle['circuit'].num_qubits,inputs)
    if dynamic['final_nonzero_workspace_wires']:
        raise ValueError('workspace did not return to zero')
    points = []
    for (r,c), x, y, diagnostic in zip(coords,inputs,outputs,diagnostics):
        expected = old.reference_point(ref,r,c,case['ablation']) if r < len(case['image']) and c < len(case['image'][0]) else dict.fromkeys(idx['outputs'],0)
        actual = old.output_values(bundle,y)
        if actual != expected or y != old.input_basis(bundle,r,c,expected):
            raise ValueError(f'C5 reference mismatch {(r,c)}: {actual} != {expected}')
        arithmetic=[]
        for (j,o,p),positions in bundle['response_indices'].items():
            signed=sum(((diagnostic>>wire)&1)<<i for i,wire in enumerate(positions))
            if signed >> (len(positions)-1):
                signed-=1 << len(positions)
            magnitude=sum(((diagnostic>>wire)&1)<<i for i,wire in enumerate(bundle['magnitude_indices'][j,o,p]))
            expected_signed=0
            if r < len(case['image']) and c < len(case['image'][0]):
                h=1 << (j-1)
                def reflect(x,length):
                    t=x%(2*length)
                    return t if t<length else 2*length-1-t
                for dr in range(-h,h):
                    for dc in range(-h,h):
                        pixel=case['image'][reflect(r+dr+(p if o=='V' else 0),len(case['image']))][reflect(c+dc+(p if o=='H' else 0),len(case['image'][0]))]
                        expected_signed+=pixel*(1 if (dc if o=='H' else dr)<0 else -1)
            if signed != expected_signed or magnitude != abs(expected_signed):
                raise ValueError(f'arithmetic mismatch {(r,c,j,o,p)}')
            arithmetic.append(dict(scale=j,orientation=o,probe=p,signed=signed,magnitude=magnitude))
        points.append(dict(row=r,column=c,outputs=actual,input_basis=x,output_basis=y,arithmetic=arithmetic))
    inverse = bundle['inverse_primitive_program']
    recovered,_ = s.execute_lanes(inverse,bundle['circuit'].num_qubits,outputs)
    before,_ = s.execute_lanes(inverse,bundle['circuit'].num_qubits,inputs)
    after,_ = s.execute_lanes(bundle['primitive_program'],bundle['circuit'].num_qubits,before)
    if recovered != inputs or after != inputs:
        raise ValueError('actual inverse composition failed')
    dirty=[inputs[0] | (1 << idx['workspace'][i]) for i in (0,len(idx['workspace'])//2,-1)]
    for first,second in ((bundle['primitive_program'],inverse),(inverse,bundle['primitive_program'])):
        mid,_=s.execute_lanes(first,bundle['circuit'].num_qubits,dirty)
        end,_=s.execute_lanes(second,bundle['circuit'].num_qubits,mid)
        if end != dirty:
            raise ValueError('dirty-workspace inverse composition failed')
    initial = {key:(1 << len(bits))-1 for key,bits in idx['outputs'].items()}
    nonzero = [old.input_basis(bundle,r,c,initial) for r,c in coords]
    actual,_ = s.execute_lanes(bundle['primitive_program'],bundle['circuit'].num_qubits,nonzero,idx['workspace'])
    if actual != [x ^ a ^ b for x,a,b in zip(nonzero,inputs,outputs)]:
        raise ValueError('arbitrary initial output XOR failed')
    # Nonuniform complex amplitudes on the full support: native permutation
    # compilation admits no relative phase; full actual basis mapping is above.
    coherent = [dict(input_basis=x,output_basis=y,amplitude_real=i+1,amplitude_imaginary=(-1)**i)
                for i,(x,y) in enumerate(zip(inputs,outputs))]
    return dict(configuration=cfg,image=case['image'],resources=bundle['resources'],
                primitive_program_sha256=hashlib.sha256(encoded(bundle['primitive_program'])).hexdigest(),
                query_spans=bundle['query_spans'],
                geometry=bundle['geometry'],points=points,dynamic_workspace=dynamic,
                coherent_unnormalized_state=coherent,
                effective_output_flips=sum(x != y for x,y in zip(inputs,outputs)),
                both_inverse_orders=True,dirty_workspace_inverse_inputs=dirty,arbitrary_output_xor=True)


def corpus():
    base = default_case()
    for policy,ablation in itertools.product(s.c3.POLICIES,old.ABLATIONS):
        yield f'B9_J4_{policy}_{ablation}',base | dict(policy=policy,ablation=ablation)
    for sign,floor in itertools.product(('OFF','ANCHOR_FINE'),('OFF','ON_AT_PRIMARY_THRESHOLD')):
        yield f'B16_J5_{sign}_{floor}',base | dict(bit_depth=16,j_max=5,image=[[0,65535,32767],[65535,0,65535],[0,65535,0]],sign_policy=sign,fine_floor=floor)
    yield 'B40_J4_CHUNKED',base | dict(bit_depth=40,image=[[0,(1<<40)-1,1<<35],[(1<<39)+7,0,1<<34],[0,(1<<40)-1,0]])
    yield 'B9_J4_SINGLETON_AXIS',base | dict(image=[[0] for _ in range(8)]+[[511] for _ in range(9)])


def generate():
    initial_sources={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}
    from scripts.validate_c5_chain import authority
    print('Validating preserved upstream authority',flush=True)
    frozen = authority()  # Reject invalid existing upstream authority; no fallback.
    records = []
    for name,case in corpus():
        print(name,flush=True)
        records.append(dict(case_id=name,**validate_case(case)))
    if not any(r['resources']['num_qubits'] > 1024 for r in records):
        raise ValueError('missing executable >1024-qubit witness')
    if not any(r['effective_output_flips'] >= 2 for r in records):
        raise ValueError('ineffective coherent fixtures')
    final_sources={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}
    if initial_sources != final_sources:
        raise ValueError('source changed during generation')
    return dict(schema_version=1, frozen_A7_context=frozen,
                source_hashes=final_sources,
                records=records,remaining_boundaries=['Finite caller-selected host resource budgets',
                'C6 phase-oracle and C7 symbolic/transpiled resource deliverables',
                'Physical hardware, QRAM and end-to-end speedup require separate evidence'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    fresh=encoded(generate())
    if args.check:
        if ARTIFACT.read_bytes() != fresh:
            raise ValueError('stored C5 scalable evidence differs from fresh execution')
        print('READ_ONLY_REGENERATION_PASS',flush=True)
    else:
        ARTIFACT.write_bytes(fresh)
        print('GENERATION_PASS',flush=True)


if __name__ == '__main__':
    main()
