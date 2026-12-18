# Quantum Cross-Scale Wavelet Maxima Search

QCWMS is a benchmark for an integer wavelet-maxima predicate and its
reversible implementation. It checks the circuit against a classical
reference, measures edge-detection scores on synthetic images, and compares
image-query costs for finding a marked location.

## Run the benchmark

From the repository root, verify the bundled files using Python.

```sh
python reproduce.py --verify
```

The replay was tested on Windows x86-64 with CPython 3.13.13 and the versions
in [requirements.txt](requirements.txt). The hashes in that file identify
the Windows resolver artifacts. Other platforms need their own wheel hashes.

```sh
python -m pip install --require-hashes -r requirements.txt
python reproduce.py --output replay-output
```

The replay runs offline after dependency setup. Use a new output directory
for each run. A successful run writes a `receipt.json` with its coverage.

| Output | What it checks |
|---|---|
| Resource tables | Regenerates eleven registered arithmetic files and checks them byte for byte. |
| Classical and reversible tests | Evaluates hand-worked fixtures and three saved oracle cases. The circuit checks include phase kickback, padded addresses, and workspace cleanup. |
| `query_crossover.svg` | Compares raw image calls for one verified find request against the named classical strategies. None of the 30 comparable finite cases favors the quantum protocol in that currency. |
| `synthetic_benchmark.svg` | Replays four exploratory cases from two synthetic scenes and plots mean tolerant F1. |

## Code and reference data

The [algorithm specification](reference/algorithm_spec.md) defines the
predicate and boundary handling. The [implementation and tests](reference)
contain the exact classical code, reversible builders, synthetic generator,
and benchmark records. The [synthetic design](reference/artifacts/e1_synthetic_design.json)
records the baseline settings, and the [result schema](reference/artifacts/a4_result_row.schema.json)
defines the result rows. The reference directory preserves the original
scientific filenames for byte-for-byte validation.

The repository uses synthetic data and simulated circuits. For upstream study
inputs held outside the repository, the replay preserves their recorded hashes
and verifies the source files included here.

## Benchmark data

[Download the dataset ZIP](https://github.com/Nox-eturnus/qcwms-benchmark/releases/download/benchmark-data-v1.0.0/qcwms-benchmark-data-v1.0.0.zip)
from the benchmark data release. It contains 132 synthetic cases, reference
fixtures, result tables, and both figures.

## Licensing

The project-authored benchmark code and its software documentation are
available under the [MIT License](LICENSE). The original synthetic case
data is available under [CC BY 4.0](LICENSE-DATA.md). Dependencies and
material from other rights holders retain their applicable terms.
