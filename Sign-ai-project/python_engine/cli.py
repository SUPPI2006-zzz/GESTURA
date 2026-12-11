"""Run with python -m python_engine.cli input.bmp output.bmp."""

import json
import sys

from .processor import run_pipeline


def main(args: list[str]) -> int:
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        timings = run_pipeline(args[0], args[1])
    except (OSError, ValueError) as error:
        print(f"Python engine: {error}", file=sys.stderr)
        return 1
    print(json.dumps(timings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
