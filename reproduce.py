"""Run the QCWMS benchmark checks and reproduce its figures."""

from pathlib import Path
import subprocess
import sys


if __name__ == "__main__":
    benchmark = Path(__file__).resolve().parent / "reference" / "replay.py"
    raise SystemExit(subprocess.call([sys.executable, "-B", "-E", "-s", str(benchmark), *sys.argv[1:]]))
