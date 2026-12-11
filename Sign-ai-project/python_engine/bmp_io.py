"""Read and write 24-bit BMPs. In memory, pixels are flat, top-down RGB bytes."""

import struct
from pathlib import Path


def read_bmp(path: str | Path) -> tuple[int, int, bytearray]:
    data = Path(path).read_bytes()
    if data[:2] != b"BM":
        raise ValueError("Expected a BMP file beginning with BM.")
    if len(data) < 54:
        raise ValueError("Truncated BMP header.")

    file_size, _, _, offset = struct.unpack_from("<IHHI", data, 2)
    dib_size, width, signed_height, planes, depth, compression = struct.unpack_from(
        "<IiiHHI", data, 14
    )
    if dib_size not in (40, 52, 56, 108, 124):
        raise ValueError("Unsupported BMP DIB header. Use a Windows 24-bit BMP.")
    if planes != 1 or depth != 24 or compression != 0:
        raise ValueError("Expected a 24-bit uncompressed BMP with one color plane.")
    if width <= 0 or signed_height == 0:
        raise ValueError("BMP dimensions must have positive width and nonzero height.")
    if offset < 14 + dib_size:
        raise ValueError("BMP pixel offset overlaps the header.")

    height = abs(signed_height)
    row_bytes = 3 * width
    stride = (row_bytes + 3) // 4 * 4
    end = offset + stride * height
    # Check before allocating from dimensions supplied by the file.
    if end > len(data) or (file_size and not end <= file_size <= len(data)):
        raise ValueError("Truncated BMP pixels or inconsistent BMP file size.")
    rgb = bytearray(row_bytes * height)
    for y in range(height):
        stored_y = height - 1 - y if signed_height > 0 else y
        start = offset + stored_y * stride
        row = bytearray(data[start:start + row_bytes])
        row[0::3], row[2::3] = row[2::3], row[0::3]
        rgb[y * row_bytes:(y + 1) * row_bytes] = row
    return width, height, rgb


def write_bmp(path: str | Path, width: int, height: int, pixels: bytearray) -> None:
    """Use a fixed 54-byte header and zero padding for reproducible output bytes."""
    row_bytes = 3 * width
    if width <= 0 or height <= 0 or len(pixels) != row_bytes * height:
        raise ValueError("RGB buffer length must match the positive image dimensions.")
    padding = bytes((-row_bytes) % 4)
    image_size = (row_bytes + len(padding)) * height
    if 54 + image_size > 0xffffffff:
        raise ValueError("Image is too large for a BMP file.")
    with Path(path).open("wb") as bmp:
        bmp.write(struct.pack("<2sIHHI", b"BM", 54 + image_size, 0, 0, 54))
        bmp.write(struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0,
                              image_size, 0, 0, 0, 0))
        for y in reversed(range(height)):
            row = pixels[y * row_bytes:(y + 1) * row_bytes]
            row[0::3], row[2::3] = row[2::3], row[0::3]
            bmp.write(row)
            bmp.write(padding)
