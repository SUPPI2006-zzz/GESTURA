"""Run both command-line engines on every fixture and compare the full BMP files."""

import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def run_engine(command: list[str], root: Path) -> None:
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed ({result.returncode}): {result.stderr.strip()}")
    timings = json.loads(result.stdout)
    stages = ("read", "skin", "morphology", "bfs", "histogram", "background", "write",
              "total_algorithm", "total_internal")
    for stage in stages:
        value = timings.get(f"{stage}_ms")
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{command[0]} reported an invalid {stage} timing.")


def compare() -> None:
    root = Path(__file__).resolve().parents[1]
    binary = root / "cpp_engine" / ("engine.exe" if os.name == "nt" else "engine")
    if not binary.is_file():
        make = "mingw32-make" if os.name == "nt" else "make"
        raise FileNotFoundError(f"Build the C++ engine from the project root: {make} -C cpp_engine")
    fixtures = sorted((root / "tests" / "fixtures").glob("*.bmp"))
    expected = {"skin_blob", "noisy_blob", "two_blobs", "odd_width"}
    if expected.difference(path.stem for path in fixtures):
        raise FileNotFoundError("Missing test fixtures. Run python tests/make_test_images.py")

    with TemporaryDirectory() as directory:
        for source in fixtures:
            python_out = Path(directory) / f"python_{source.name}"
            cpp_out = Path(directory) / f"cpp_{source.name}"
            run_engine([sys.executable, "-m", "python_engine.cli", str(source), str(python_out)], root)
            run_engine([str(binary), str(source), str(cpp_out)], root)
            reference, actual = python_out.read_bytes(), cpp_out.read_bytes()
            if reference != actual:
                raise AssertionError(f"{source.name}: Python and C++ output bytes differ.")
            print(f"PASS {source.name} ({len(actual):,} identical bytes)")
    print(f"All {len(fixtures)} BMP comparisons passed.")


if __name__ == "__main__":
    try:
        compare()
    except (OSError, RuntimeError, ValueError, AssertionError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
