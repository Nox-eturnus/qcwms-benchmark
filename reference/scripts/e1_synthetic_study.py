"""E1 factorial synthetic study. Direct execution; no agent workflow.

New scenes are exploratory under A5's registered-split rule. Algorithms never
receive truth. Exact B3 scores remain rational; no test-image threshold tuning.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.metadata
import itertools
import json
from pathlib import Path
import sys
import time

import numpy as np
from scipy import ndimage
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from skimage.feature import canny
from skimage.filters import sobel

from scripts import b3_classical_multiscale_baselines as b3
from scripts.d1_validation_checkpoint import Checkpoint, atomic_write, encoded

ROOT = Path(__file__).resolve().parents[1]
DESIGN = 'artifacts/e1_synthetic_design.json'
DESIGN_SHA256 = '9bfe5b4e5465791c72db4b9710b07840d2ddb7e3a0675b5dc82edb3d51890b89'
METHODS = (*b3.METHOD_IDS, 'SOBEL', 'CANNY')
QC = 'MATCHED_DISCRETE_MAXIMA_CHAIN'
FACTORS = dict(geometry=['STEP', 'CIRCLE', 'ELLIPSE', 'CORNER', 'T_JUNCTION',
                         'CURVE', 'PAIRED_EDGES', 'TEXTURE'],
               orientation=[0, 45, 90, 135], contrast=[64, 192],
               scale=[2, 4], connectivity=['LONG_CONTOUR', 'SHORT_FRAGMENTS',
                                         'ISOLATED_POINTS'],
               blur=[0, 0.8], noise_family=['GAUSSIAN', 'POISSON',
                                          'SALT_AND_PEPPER', 'SPECKLE'],
               noise_level=[0.02, 0.1], replicate=[0, 1])
METRICS = ('auprc', 'auroc', 'f1_strict', 'f1_tolerant', 'localisation_error',
           'false_positive_rate', 'clean_mark_survival')


def compact(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def seed(value):
    return int(digest(compact(['E1_SCENE_V1', value]))[:16], 16)


def load_design(root=ROOT):
    raw = (root / DESIGN).read_bytes()
    if digest(raw) != DESIGN_SHA256:
        raise ValueError('E1 pre-execution design changed')
    design = json.loads(raw)
    for rel, expected in design['upstream'].items():
        if digest((root / rel).read_bytes()) != expected:
            raise ValueError('frozen upstream changed: '+rel)
    for package, version in design['packages'].items():
        if importlib.metadata.version(package) != version:
            raise ValueError('pinned runtime changed: '+package)
    if sys.version.split()[0] != design['python']:
        raise ValueError('pinned Python changed')
    return design


def bindings(root=ROOT):
    d = load_design(root)
    paths = [*d['upstream'], DESIGN, 'scripts/e1_synthetic_study.py',
             'scripts/d1_validation_checkpoint.py']
    return {p: digest((root/p).read_bytes()) for p in paths}


def scene_specs():
    # Contrast, blur and noise are nested conditions, never independent scenes.
    keys = ['geometry', 'orientation', 'scale', 'connectivity']
    return [dict(zip(keys, values)) for values in itertools.product(*(FACTORS[k] for k in keys))]


def clean_scene(spec, contrast):
    """Raster analytic regions; truth is the inner 4-neighbour region boundary.

    Connectivity is an image-generating intervention, not a guarantee about
    detected components. Actual ground-truth and detected components are saved.
    """
    if set(spec) != {'geometry', 'orientation', 'scale', 'connectivity'}:
        raise ValueError('invalid scene fields')
    if any(type(v) is not type(FACTORS[k][0]) or v not in FACTORS[k] for k, v in spec.items()):
        raise ValueError('unsupported scene factor')
    if type(contrast) is not int or contrast not in FACTORS['contrast']:
        raise ValueError('unsupported contrast')
    y, x = np.indices((16, 16), dtype=float)
    # Source-bound subpixel offsets distinguish these from development fixtures.
    rng = np.random.Generator(np.random.PCG64(seed(spec)))
    x = x - 7.5 - rng.uniform(-0.4, 0.4)
    y = y - 7.5 - rng.uniform(-0.4, 0.4)
    angle = np.deg2rad(spec['orientation'])
    u, v = x*np.cos(angle)+y*np.sin(angle), -x*np.sin(angle)+y*np.cos(angle)
    s, g = spec['scale'], spec['geometry']
    if g == 'STEP': region = u >= s-3
    elif g == 'CIRCLE': region = u*u+v*v <= s*s
    elif g == 'ELLIPSE': region = (u/s)**2+(v/(1.5*s))**2 <= 1
    elif g == 'CORNER': region = (u >= -s/2) & (v >= -s/2)
    elif g == 'T_JUNCTION': region = ((abs(u) <= s/2) & (v >= 0)) | ((abs(v) <= s/2) & (abs(u) <= 6))
    elif g == 'CURVE': region = u >= s*np.sin(v/3)
    elif g == 'PAIRED_EDGES': region = abs(u) <= s/2
    else: region = (np.floor(u/s)+np.floor(v/s)).astype(int) % 2 == 0
    row, col = np.indices(region.shape)
    if spec['connectivity'] == 'SHORT_FRAGMENTS':
        region &= ((row % 6) < 3) & ((col % 6) < 3)
    elif spec['connectivity'] == 'ISOLATED_POINTS':
        region &= (row % 3 == 1) & (col % 3 == 1)
    padded = np.pad(region, 1, mode='edge')
    interior = region.copy()
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        interior &= padded[1+dy:17+dy, 1+dx:17+dx]
    truth = region & ~interior
    if g == 'TEXTURE': truth[:] = False  # No designated structural boundary.
    image = 128-contrast/2+contrast*region.astype(float)
    return image, truth


def corrupt(image, blur, family, level, noise_seed):
    if blur not in FACTORS['blur'] or family not in FACTORS['noise_family'] or level not in [0, *FACTORS['noise_level']]:
        raise ValueError('unsupported corruption')
    rng = np.random.Generator(np.random.PCG64(noise_seed))
    out = ndimage.gaussian_filter(image/255, blur, mode='reflect') if blur else image/255
    if level:
        if family == 'GAUSSIAN': out = out + rng.normal(0, level, out.shape)
        elif family == 'POISSON': out = rng.poisson(out/(level*level))*(level*level)
        elif family == 'SPECKLE': out = out*(1+rng.normal(0, level, out.shape))
        else:
            r = rng.random(out.shape)
            out = np.where(r < level/2, 0, np.where(r > 1-level/2, 1, out))
    return np.rint(np.clip(out, 0, 1)*255).astype(np.uint8)


def run_methods(image):
    """Image-only API: no annotations, per-image tuning or hidden statistics."""
    a = np.asarray(image)
    if a.shape != (16, 16) or a.dtype != np.uint8:
        raise ValueError('expected uint8 16x16 image')
    # Explicit shared input snapshot: 256 byte reads/copies and 256 payload
    # bytes. This narrow setup currency excludes algorithm work and allocations.
    a = np.frombuffer(a.tobytes(), dtype=np.uint8).reshape(16, 16)
    panel = b3.classical_multiscale_baselines(a.tolist(), 8, 3, 1, 4,
                                             'COARSE_LINEAR', 1, 2, 'OFF', 'OFF')
    result = {}
    for method, node in panel['methods'].items():
        result[method] = dict(scores=[list(p) for row in node['scores']['combined'] for p in row],
                              mark=np.asarray(node['final_mark'], dtype=bool))
    f = a.astype(float)/255
    score = sobel(f, mode='reflect')
    result['SOBEL'] = dict(scores=score.ravel().tolist(), mark=score >= 0.1)
    mark = canny(f, sigma=1, low_threshold=0.1, high_threshold=0.2,
                 use_quantiles=False, mode='reflect')
    result['CANNY'] = dict(scores=mark.astype(int).ravel().tolist(), mark=mark)
    chain = panel['matched_b2']
    evidence = dict(scores=chain['scores'], orientation_marks=chain['orientation_marks'],
                    local_maxima={str(j): {o: panel['local_maxima'][j][o]['local_maximum']
                                          for o in ('H', 'V')} for j in range(1, 4)})
    return result, evidence


def pack(mask):
    return np.packbits(np.asarray(mask, dtype=bool).ravel(), bitorder='little').tobytes().hex()


def unpack(value):
    raw = bytes.fromhex(value)
    if len(raw) != 32: raise ValueError('invalid mask length')
    return np.unpackbits(np.frombuffer(raw, dtype=np.uint8), bitorder='little').astype(bool).reshape(16, 16)


def ranked_metrics(scores, truth):
    values = [Fraction(*s) if isinstance(s, (list, tuple)) else s for s in scores]
    labels = np.asarray(truth, dtype=bool).ravel().tolist()
    if len(values) != len(labels) or not all(np.isfinite(float(v)) for v in values):
        raise ValueError('invalid score vector')
    positives, negatives = sum(labels), len(labels)-sum(labels)
    reason = ('SINGLE_CLASS' if not positives or not negatives else
              'CONSTANT_SCORES' if len(set(values)) == 1 else None)
    if reason: return dict(auprc=None, auroc=None, rank_invalid_reason=reason)
    levels = defaultdict(lambda: [0, 0])
    for s, y in zip(values, labels): levels[s][int(y)] += 1
    tp = fp = 0
    ap = auc = 0.0
    for s in sorted(levels, reverse=True):
        n, p = levels[s]
        ap += (tp+p)/(tp+p+fp+n)*p/positives
        auc += (tp+p/2)*n/(positives*negatives)
        tp += p
        fp += n
    return dict(auprc=ap, auroc=auc, rank_invalid_reason=None)


def tolerant_matches(pred, truth):
    """Maximum cardinality one-to-one matching within Euclidean distance 1."""
    a, b = np.argwhere(pred), np.argwhere(truth)
    if not len(a) or not len(b): return 0
    adjacency = ((a[:, None, :]-b[None, :, :])**2).sum(axis=2) <= 1
    return int((maximum_bipartite_matching(csr_matrix(adjacency), perm_type='column') >= 0).sum())


def metrics(scores, pred, truth, clean_mark):
    pred, truth = np.asarray(pred, dtype=bool), np.asarray(truth, dtype=bool)
    if pred.shape != (16, 16) or truth.shape != pred.shape: raise ValueError('invalid metric shape')
    p, t = int(pred.sum()), int(truth.sum())
    tp = int((pred & truth).sum())
    match = tolerant_matches(pred, truth)
    # Empty predictions score zero against nonempty truth; both-empty F1 is
    # undefined so negative controls cannot inflate mean boundary accuracy.
    result = ranked_metrics(scores, truth)
    result.update(precision=tp/p if p else 0.0, recall=tp/t if t else None,
                  f1_strict=2*tp/(p+t) if p+t else None,
                  f1_tolerant=2*match/(p+t) if p+t else None,
                  localisation_error=float(ndimage.distance_transform_edt(~truth)[pred].mean()) if p and t else None,
                  false_positive_rate=int((pred & ~truth).sum())/(256-t) if t < 256 else None,
                  clean_mark_survival=int((pred & clean_mark).sum())/int(clean_mark.sum()) if clean_mark.any() else None,
                  marked_count=p, truth_count=t, strict_matches=tp, tolerant_matches=match,
                  detected_components=int(ndimage.label(pred, structure=np.ones((3, 3)))[1]))
    return result


def compute_scene(spec, smoke=False, observations=None):
    sid = 'E1_'+digest(compact(spec))[:16]
    records = []
    contrasts = FACTORS['contrast'][:1] if smoke else FACTORS['contrast']
    for contrast in contrasts:
        image, truth = clean_scene(spec, contrast)
        started = time.perf_counter()
        clean, clean_evidence = run_methods(corrupt(image, 0, 'GAUSSIAN', 0, 0))
        clean_elapsed = time.perf_counter()-started
        conditions = list(itertools.product(FACTORS['blur'], FACTORS['noise_family'],
                                           FACTORS['noise_level'], FACTORS['replicate']))
        if smoke: conditions = conditions[:1]
        # One explicit clean control per contrast, not repeated for each family.
        conditions = [(0, 'GAUSSIAN', 0, 0), *conditions]
        for blur, family, level, replicate in conditions:
            condition = dict(contrast=contrast, blur=blur, noise_family=family if level else 'NONE',
                             noise_level=level, replicate=replicate)
            ns = seed([spec, condition]) if level else None
            a = corrupt(image, blur, family, level, ns or 0)
            started = time.perf_counter()
            methods, evidence = run_methods(a) if level else (clean, clean_evidence)
            elapsed = time.perf_counter()-started if level else clean_elapsed
            rows = {}
            for method, node in methods.items():
                rows[method] = dict(scores=node['scores'], mark=pack(node['mark']),
                                    metrics=metrics(node['scores'], node['mark'], truth, clean[method]['mark']))
            cid = sid+'_'+digest(compact(condition))[:12]
            if observations is not None:
                observations.append(dict(case_id=cid, panel_wall_time_s=elapsed,
                    timestamp_utc=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')))
            records.append(dict(case_id=cid, scene_id=sid, scene=spec, condition=condition,
                                noise_seed=ns, image=a.ravel().tolist(), image_sha256=digest(a.tobytes()),
                                truth=pack(truth), truth_components=int(ndimage.label(truth, structure=np.ones((3, 3)))[1]),
                                methods=rows, chain_evidence=evidence))
    return records


def summaries(records):
    grouped = defaultdict(list)
    attrition = defaultdict(int)
    contrasts = defaultdict(list)
    for row in records:
        for method in METHODS:
            m = row['methods'][method]['metrics']
            if m['rank_invalid_reason']: attrition[method+':'+m['rank_invalid_reason']] += 1
            for metric in METRICS:
                if m[metric] is not None:
                    grouped[(method, metric)].append(m[metric])
        q = row['methods'][QC]['metrics']['auprc']
        c = row['methods']['SCALE_MULTIPLICATION']['metrics']['auprc']
        if q is not None and c is not None:
            contrasts[row['scene_id']].append(q-c)
    values = [float(np.mean(contrasts[k])) for k in sorted(contrasts)]
    interval = None
    if len(values) >= 2:
        rng = np.random.Generator(np.random.PCG64(seed(['EXPLORATORY_BOOTSTRAP', sorted(contrasts)])))
        means = np.mean(rng.choice(values, (10000, len(values)), replace=True), axis=1)
        interval = np.quantile(means, [0.025, 0.975]).tolist()
    return dict(methods={method: {metric: dict(mean=float(np.mean(grouped[method, metric]))
                               if grouped[method, metric] else None, valid_cases=len(grouped[method, metric]))
                               for metric in METRICS} for method in METHODS},
                rank_attrition=dict(sorted(attrition.items())),
                paired_scale_multiplication=dict(scene_means=values, scene_ids=sorted(contrasts),
                    mean=float(np.mean(values)) if values else None, descriptive_scene_bootstrap_ci95=interval,
                    reporting_class='EXPLORATORY', p_value=None, holm_decision='NOT_APPLICABLE'))


def render_report(result):
    lines = ['# E1 synthetic controlled study', '',
             'Exploratory CLASSICAL-BENCH results at the frozen A5 operating point.',
             'New synthetic scenes are absent from the frozen A6 census; they cannot',
             'enter confirmatory E-H2. E-H1 remains disabled. No advantage claim.', '',
             f"Executed {result['case_count']} images in {result['scene_count']} scene clusters, with eight methods.",
             'Contrast, blur, noise and repeated seeds are nested within scene identity.', '',
             '| Method | Mean AP | Strict F1 | Tolerant F1 |', '|---|---:|---:|---:|']
    def fmt(x): return 'undefined' if x is None else f'{x:.6f}'
    for method in METHODS:
        m = result['summary']['methods'][method]
        lines.append('| '+method+' | '+' | '.join(fmt(m[k]['mean']) for k in ('auprc', 'f1_strict', 'f1_tolerant'))+' |')
    p = result['summary']['paired_scale_multiplication']
    lines += ['', f"QCWMS minus scale multiplication, mean of paired scene means: {fmt(p['mean'])}.",
              f"Descriptive 95% scene bootstrap interval: {p['descriptive_scene_bootstrap_ci95']}.",
              'This finite-design exploratory interval is not a confirmatory noninferiority decision.', '',
              'See e1_synthetic_protocol.md for geometry, corruption, metric conventions,',
              'baseline scope, attrition, reproduction and limits. The machine artifact',
              'retains all per-case maps/scores, orientation evidence, factor summaries',
              'and exact source bindings. WTMM is the accepted fixed-location B3',
              'reference; Canny AP uses its binary output, not a threshold sweep.', '']
    return '\n'.join(lines)


def build_result(shards, source_bindings, output):
    records = []
    for shard in shards:
        raw = (output/shard['name']).read_bytes()
        if digest(raw) != shard['sha256']: raise ValueError('stored shard changed')
        for line in gzip.decompress(raw).splitlines():
            row = json.loads(line)
            records.append({k: row[k] for k in ('scene_id', 'scene', 'condition')} |
                           {'methods': {m: {'metrics': node['metrics']} for m, node in row['methods'].items()}})
    stratified = {}
    for factor in FACTORS:
        if factor == 'replicate': continue
        strata = defaultdict(list)
        for row in records:
            value = row['scene'].get(factor, row['condition'].get(factor))
            strata[str(value)].append(row)
        # Point summaries by factor; no per-cell hypothesis testing.
        stratified[factor] = {key: {m: {metric: float(np.mean(v)) if (v := [r['methods'][m]['metrics'][metric]
                                              for r in rows if r['methods'][m]['metrics'][metric] is not None]) else None
                                       for metric in METRICS} for m in METHODS}
                              for key, rows in sorted(strata.items())}
    return dict(schema='E1_SYNTHETIC_STUDY_V1', reporting_class='EXPLORATORY',
                case_count=len(records), scene_count=len(shards), sources=source_bindings,
                shards=shards, summary=summaries(records), factor_summaries=stratified,
                confirmatory=dict(E_H1='DISABLED_BY_A5', E_H2='INELIGIBLE_UNREGISTERED_SPLIT',
                                  p_values=None, decisions=None))


def a4_row(record, method, seconds, template, timestamp='2026-10-24T00:00:00Z'):
    """A4 projection with explicit E1 extensions and observed shared-panel time."""
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or not np.isfinite(seconds) or seconds < 0:
        raise ValueError('invalid observed timing')
    row = dict(template)
    m = record['methods'][method]['metrics']
    row.update(study_version='QCWMS_E1_V1', run_id=record['case_id']+'_'+method,
               timestamp_utc=timestamp, image_id=record['case_id'],
               split='E1_EXPLORATORY_FACTORIAL_V1', image_sha256=record['image_sha256'],
               height=16, width=16, N_pixels=256, J=3, scale_set=[1, 2, 3],
               threshold_policy='LAMBDA_1_4', threshold_values=[128, 510, 2040],
               L_min=3, scale_weights=[1, 2, 3], coverage_policy='1/2', sign_consistency='OFF',
               fine_floor='OFF', method_id='CLASSICAL_'+method, backend='E1_B3_SKIMAGE_CPU',
               M_marked=m['marked_count'], status='SUCCESS', wall_time_s=seconds,
               noise_family=record['condition']['noise_family'], noise_level=record['condition']['noise_level'],
               noise_seed=record['noise_seed'], blur_level=record['condition']['blur'],
               connectivity_class=record['scene']['connectivity'],
               predicate_scope='PREDICATE_NOT_APPLICABLE', oracle_scope='ORACLE_NOT_APPLICABLE',
               classical_preprocess_scope='CLASSICAL_PREPROCESS_MEASURED',
               classical_preprocess_queries=256, classical_preprocess_ops=256,
               classical_peak_memory=256,
               accuracy_metrics=[k for k in ('precision', 'recall', 'f1_strict', 'f1_tolerant', 'auprc', 'localisation_error') if m[k] is not None],
               notes='EXPLORATORY. Wall time is shared eight-method panel time, not additive method timing. Preprocessing counters and memory cover only the explicit shared 256-byte input snapshot; they exclude all algorithm work, Python overhead and algorithm peak memory. No total-resource claim. A5 fields describe the common QCWMS reference; method-specific thresholds are in extensions.',
               extensions=dict(reporting_class='EXPLORATORY', scene_id=record['scene_id'],
                               geometry=record['scene']['geometry'], scene_scale=record['scene']['scale'],
                               orientation=record['scene']['orientation'], contrast=record['condition']['contrast'],
                               replicate=record['condition']['replicate'], rank_invalid_reason=m['rank_invalid_reason'],
                               auroc=m['auroc'], false_positive_rate=m['false_positive_rate'],
                               clean_mark_survival=m['clean_mark_survival'],
                               method_definition='B3' if method in b3.METHOD_IDS else
                               'SOBEL_REFLECT_THRESHOLD_0.1' if method == 'SOBEL' else 'CANNY_SIGMA_1_LOW_0.1_HIGH_0.2_REFLECT'))
    for k in ('precision', 'recall', 'f1_strict', 'f1_tolerant', 'auprc', 'localisation_error'): row[k] = m[k]
    return row


def export_a4(shards, output, mode):
    template = json.loads((ROOT/'artifacts/a4_result_row_example.json').read_bytes())
    exports = []
    for shard in shards:
        name = shard['name'].replace('.jsonl.gz', '.a4.jsonl.gz')
        obs_name = shard['name'].replace('.jsonl.gz', '.observations.json')
        obs_raw = (output/obs_name).read_bytes()
        observations = json.loads(obs_raw)
        records = [json.loads(line) for line in gzip.decompress((output/shard['name']).read_bytes()).splitlines()]
        if [o['case_id'] for o in observations] != [r['case_id'] for r in records]:
            raise ValueError('observations do not match cases')
        raw = gzip.compress(b''.join(compact(a4_row(r, m, o['panel_wall_time_s'], template, o['timestamp_utc']))
                            for r, o in zip(records, observations) for m in METHODS), mtime=0)
        if mode == 'generate': atomic_write(output/name, raw)
        elif (output/name).read_bytes() != raw: raise ValueError('A4 projection changed')
        exports.append(dict(name=name, sha256=digest(raw), observations=obs_name,
                            observations_sha256=digest(obs_raw)))
    return exports


def run(mode, checkpoint, resume=False, smoke=False, stop_after=None):
    d = load_design()
    source_bindings = bindings()
    output = ROOT/'artifacts/e1_synthetic'
    if mode == 'generate': output.mkdir(parents=True, exist_ok=True)
    specs = scene_specs()[:2] if smoke else scene_specs()
    cp = Checkpoint(checkpoint, dict(study='E1', mode=mode, smoke=smoke,
                    design_sha256=DESIGN_SHA256, packages=d['packages']), bindings, resume=resume)
    shards = []
    with cp.open():
        for index, spec in enumerate(specs):
            name = f'scene_{index:03d}.jsonl.gz'
            def stage():
                observations = []
                rows = compute_scene(spec, smoke, observations)
                raw = gzip.compress(b''.join(compact(r) for r in rows), mtime=0)
                if mode == 'generate' and not smoke:
                    atomic_write(output/name, raw)
                    atomic_write(output/name.replace('.jsonl.gz', '.observations.json'), encoded(observations))
                elif mode == 'check' and not smoke:
                    if (output/name).read_bytes() != raw: raise ValueError('semantic regeneration differs: '+name)
                return dict(name=name, sha256=digest(raw), case_count=len(rows))
            shard = cp.stage(f'scene_{index:03d}', stage)
            if not smoke and digest((output/name).read_bytes()) != shard['sha256']:
                raise ValueError('checkpoint shard missing or changed')
            shards.append(shard)
            if stop_after is not None and index+1 == stop_after: raise KeyboardInterrupt()
        if not smoke:
            result = build_result(shards, source_bindings, output)
            result['a4_exports'] = export_a4(shards, output, mode)
            expected = {'artifacts/e1_synthetic_study.json': encoded(result),
                        'e1_synthetic_study.md': render_report(result).encode()}
            for rel, raw in expected.items():
                if mode == 'generate': atomic_write(ROOT/rel, raw)
                elif (ROOT/rel).read_bytes() != raw: raise ValueError('stored projection changed: '+rel)
        cp.event('success', scene_count=len(specs), case_count=sum(s['case_count'] for s in shards))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--generate', action='store_true')
    group.add_argument('--check', action='store_true')
    group.add_argument('--smoke', action='store_true')
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--stop-after', type=int, help='Exercise graceful interruption after completed scenes')
    args = parser.parse_args()
    try:
        run('generate' if args.generate or args.smoke else 'check', args.checkpoint,
            args.resume, args.smoke, args.stop_after)
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
