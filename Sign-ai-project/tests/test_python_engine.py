"""Run from the project root with python -m unittest discover -s tests -v."""

import struct
import tempfile
import unittest
from pathlib import Path

from python_engine.bmp_io import read_bmp, write_bmp
from python_engine.processor import (
    clean_mask, detect_skin, dilate, enhance_contrast, equalization_table,
    erode, largest_blob, remove_background, rgb_to_ycbcr, run_pipeline,
)


def mask(*rows: str) -> bytearray:
    return bytearray(int(bit) for row in rows for bit in row)


class BitmapTests(unittest.TestCase):
    def test_layout_round_trip_and_padding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "small.bmp"
            for width in range(1, 5):
                with self.subTest(width=width):
                    top = bytes((30, 20, 10)) * width
                    bottom = bytes((8, 7, 6)) * width
                    pixels = bytearray(top + bottom)
                    write_bmp(path, width, 2, pixels)
                    data = path.read_bytes()
                    pad = bytes((-3 * width) % 4)
                    expected = bytes((6, 7, 8)) * width + pad
                    expected += bytes((10, 20, 30)) * width + pad
                    self.assertEqual(data[54:], expected)
                    self.assertEqual(int.from_bytes(data[2:6], "little"), len(data))
                    self.assertEqual(read_bmp(path), (width, 2, pixels))

    def test_top_down_with_extra_header_space_and_nonzero_padding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "top.bmp"
            file_header = struct.pack("<2sIHHI", b"BM", 66, 0, 0, 58)
            dib = struct.pack("<IiiHHIIiiII", 40, 1, -2, 1, 24, 0, 8, 0, 0, 0, 0)
            path.write_bytes(file_header + dib + bytes(4) + bytes(range(1, 9)))
            self.assertEqual(read_bmp(path), (1, 2, bytearray((3, 2, 1, 7, 6, 5))))

    def test_rejects_invalid_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.bmp"
            write_bmp(path, 1, 1, bytearray(3))
            original = path.read_bytes()
            for offset, replacement in ((0, b"ZZ"), (10, bytes(4)), (14, bytes(4)),
                                        (18, bytes(4)), (22, bytes(4)), (26, b"\x02"),
                                        (28, b"\x20"), (30, b"\x01")):
                with self.subTest(offset=offset):
                    broken = bytearray(original)
                    broken[offset:offset + len(replacement)] = replacement
                    path.write_bytes(broken)
                    with self.assertRaises(ValueError):
                        read_bmp(path)
            for truncated in (original[:12], original[:-1]):
                path.write_bytes(truncated)
                with self.assertRaisesRegex(ValueError, "Truncated"):
                    read_bmp(path)


class StageTests(unittest.TestCase):
    def test_ycbcr_and_skin_thresholds(self) -> None:
        self.assertEqual(rgb_to_ycbcr(255, 0, 0), (76, 85, 255))
        self.assertEqual(rgb_to_ycbcr(0, 0, 255), (29, 255, 108))
        self.assertEqual(rgb_to_ycbcr(0, 255, 0), (149, 44, 22))
        self.assertEqual(rgb_to_ycbcr(255, 255, 255), (255, 128, 128))
        rgb = bytearray((200, 145, 110, 32, 80, 190))
        self.assertEqual(detect_skin(rgb), (bytearray((1, 0)), bytearray((157, 78))))

    def test_erosion_and_dilation(self) -> None:
        block = mask("00000", "01110", "01110", "01110", "00000")
        dot = mask("00000", "00000", "00100", "00000", "00000")
        self.assertEqual(erode(block, 5, 5), dot)
        self.assertEqual(dilate(dot, 5, 5), block)
        self.assertEqual(erode(bytearray([1] * 25), 5, 5), block)
        corner = mask("10000", "00000", "00000", "00000", "00000")
        self.assertEqual(dilate(corner, 5, 5), mask("11000", "11000", "00000", "00000", "00000"))
        self.assertEqual(clean_mask(dot, 5, 5), bytearray(25))

    def test_bfs_uses_diagonals_and_keeps_first_tie(self) -> None:
        source = mask("10001", "01001", "00100")
        self.assertEqual(largest_blob(source, 5, 3), mask("10000", "01000", "00100"))
        self.assertEqual(largest_blob(mask("101"), 3, 1), mask("100"))
        self.assertEqual(largest_blob(mask("000"), 3, 1), mask("000"))

    def test_histogram_and_color_scaling(self) -> None:
        # CDF counts at the occupied bins are 1, 3, 5. Subtract 1 and divide by 4.
        values = bytearray((0, 50, 50, 100, 100))
        table = equalization_table(values)
        self.assertEqual([table[y] for y in values], [0, 127, 127, 255, 255])
        rgb = bytearray((0, 0, 1, 50, 50, 50, 50, 50, 50, 180, 70, 50, 100, 100, 100))
        result = enhance_contrast(rgb, values)
        self.assertEqual(result[:6], bytearray((0, 0, 1, 127, 127, 127)))
        self.assertEqual(result[9:12], bytearray((255, 178, 127)))
        self.assertEqual(equalization_table(bytearray((42, 42)))[42], 42)
        self.assertEqual(remove_background(rgb[:6], mask("01")),
                         bytearray((255, 255, 255, 50, 50, 50)))


class PipelineTests(unittest.TestCase):
    def test_fixtures(self) -> None:
        fixtures = Path(__file__).resolve().parent / "fixtures"
        with tempfile.TemporaryDirectory() as directory:
            for name in ("skin_blob", "noisy_blob", "two_blobs", "odd_width"):
                with self.subTest(name=name):
                    output = Path(directory) / f"{name}.bmp"
                    timings = run_pipeline(fixtures / output.name, output)
                    width, height, pixels = read_bmp(output)
                    self.assertEqual((width, height), (97 if name == "odd_width" else 96, 64))
                    for x, y in ((0, 0), (5, 8), (75, 25)):
                        i = 3 * (y * width + x)
                        self.assertEqual(pixels[i:i + 3], bytes((255, 255, 255)))
                    for x, y in ((44, 33), (50, 8)):
                        i = 3 * (y * width + x)
                        self.assertNotEqual(pixels[i:i + 3], bytes((255, 255, 255)))
                    self.assertAlmostEqual(timings["total_internal_ms"],
                                           timings["read_ms"] + timings["total_algorithm_ms"]
                                           + timings["write_ms"])


if __name__ == "__main__":
    unittest.main()
