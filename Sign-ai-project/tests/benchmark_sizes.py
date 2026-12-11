"""Measure the same synthetic hand at three resolutions with the server's protocol."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from make_test_images import hand_canvas, write_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import benchmark


def scaled_hand(scale: int) -> bytearray:
    # Nearest-neighbor enlargement preserves the colors and foreground fraction.
    base = hand_canvas(96, 64)
    image = bytearray()
    for y in range(64):
        row = bytearray()
        for x in range(96):
            p = 3 * (y * 96 + x)
            row.extend(base[p:p + 3] * scale)
        image.extend(row * scale)
    return image


def main() -> None:
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        for scale in (1, 4, 8):
            source, py_path, cpp_path = (folder / name for name in ("input.bmp", "py.bmp", "cpp.bmp"))
            write_fixture(source, 96 * scale, 64 * scale, scaled_hand(scale))
            py, cpp = benchmark(source, py_path, cpp_path)
            if py_path.read_bytes() != cpp_path.read_bytes():
                raise AssertionError("Output mismatch in benchmark")
            for name, values in (("Python", py), ("C++", cpp)):
                print(name, *(f"{key}={values[key]:.4f}" for key in
                              ("total_algorithm_ms", "total_internal_ms", "wall_ms")))
            if cpp["total_algorithm_ms"]:
                print(f"Algorithm speedup: {py['total_algorithm_ms'] / cpp['total_algorithm_ms']:.2f}x")
            else:
                print("Algorithm speedup unavailable: C++ median was below clock resolution.")


if __name__ == "__main__":
    main()
