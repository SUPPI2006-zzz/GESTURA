"""Generate four small, repeatable 24-bit BMP fixtures using the standard library."""

from pathlib import Path
from struct import pack


# These RGB colors fall on opposite sides of the project's skin-color test.
BLUE = bytes((32, 80, 190))
SKIN = bytes((200, 145, 110))
SKIN_LIGHT = bytes((225, 170, 135))


def paint_rect(pixels: bytearray, width: int, left: int, top: int,
               right: int, bottom: int, color: bytes) -> None:
    """Fill a rectangle on the RGB canvas, excluding its right and bottom edges."""
    stripe = color * (right - left)
    for y in range(top, bottom):
        start = 3 * (y * width + left)
        pixels[start:start + len(stripe)] = stripe


def hand_canvas(width: int, height: int) -> bytearray:
    """Draw a palm, four fingers, a thumb and a wrist on a blue background."""
    # A flat buffer keeps each pixel's three RGB bytes next to one another.
    pixels = bytearray(BLUE * (width * height))
    paint_rect(pixels, width, 32, 24, 61, 48, SKIN)
    paint_rect(pixels, width, 40, 48, 54, 59, SKIN)
    for left, top in ((32, 14), (40, 7), (48, 5), (56, 10)):
        paint_rect(pixels, width, left, top, left + 5, 24, SKIN_LIGHT)
    paint_rect(pixels, width, 24, 32, 32, 39, SKIN_LIGHT)
    return pixels


def write_fixture(path: Path, width: int, height: int, rgb: bytearray) -> None:
    """Encode a top-down RGB canvas as a bottom-up, uncompressed BGR bitmap."""
    row_bytes = 3 * width
    padding = bytes((-row_bytes) % 4)
    image_size = (row_bytes + len(padding)) * height
    pixel_offset = 14 + 40  # File header followed by a BITMAPINFOHEADER.
    with path.open("wb") as bmp:
        bmp.write(pack("<2sIHHI", b"BM", pixel_offset + image_size, 0, 0, pixel_offset))
        bmp.write(pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, image_size,
                       0, 0, 0, 0))
        for y in reversed(range(height)):
            row = rgb[y * row_bytes:(y + 1) * row_bytes]
            row[0::3], row[2::3] = row[2::3], row[0::3]
            bmp.write(row)
            bmp.write(padding)
    print(f"{path.name}: {width} x {height}, {len(padding)} padding byte(s) per row")


def generate(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    width, height = 96, 64
    hand = hand_canvas(width, height)
    write_fixture(destination / "skin_blob.bmp", width, height, hand)

    noisy = hand.copy()
    # Isolated foreground specks exercise opening. A one-pixel hole tests closing.
    for x, y in ((5, 8), (80, 11), (10, 44), (74, 54), (88, 59)):
        paint_rect(noisy, width, x, y, x + 1, y + 1, SKIN)
    paint_rect(noisy, width, 45, 34, 46, 35, BLUE)
    write_fixture(destination / "noisy_blob.bmp", width, height, noisy)

    two = hand.copy()
    # This island survives morphology, so the largest-component stage must remove it.
    paint_rect(two, width, 72, 20, 83, 31, SKIN)
    write_fixture(destination / "two_blobs.bmp", width, height, two)

    odd_width = 97  # 291 bytes of pixels need one extra byte in every stored row.
    write_fixture(destination / "odd_width.bmp", odd_width, height,
                  hand_canvas(odd_width, height))


if __name__ == "__main__":
    generate(Path(__file__).resolve().parent / "fixtures")
