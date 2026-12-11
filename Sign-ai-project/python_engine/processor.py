"""Integer-only image processing. Timings are reported in milliseconds."""

from collections import deque
from pathlib import Path
from time import perf_counter

from .bmp_io import read_bmp, write_bmp


def _truncate_chroma(value: int) -> int:
    # C++ integer division truncates toward zero, including for negative values.
    return value // 1_000_000 if value >= 0 else -((-value) // 1_000_000)


def rgb_to_ycbcr(r: int, g: int, b: int) -> tuple[int, int, int]:
    y = (299 * r + 587 * g + 114 * b) // 1000
    cb = 128 + _truncate_chroma(-168736 * r - 331264 * g + 500000 * b)
    cr = 128 + _truncate_chroma(500000 * r - 418688 * g - 81312 * b)
    # Y is a weighted average of three bytes, so it is already within 0..255.
    return y, max(0, min(255, cb)), max(0, min(255, cr))


def detect_skin(rgb: bytearray) -> tuple[bytearray, bytearray]:
    count = len(rgb) // 3
    mask, luminance = bytearray(count), bytearray(count)
    for p in range(count):
        i = 3 * p
        y, cb, cr = rgb_to_ycbcr(rgb[i], rgb[i + 1], rgb[i + 2])
        mask[p] = 77 <= cb <= 127 and 133 <= cr <= 173
        luminance[p] = y
    return mask, luminance


def _morph(mask: bytearray, width: int, height: int, *, dilate: bool) -> bytearray:
    # A horizontal 3-pixel pass followed by a vertical pass covers the 3x3 square.
    # AND requires every neighbor (erosion). OR requires any neighbor (dilation).
    horizontal = bytearray(len(mask))
    for y in range(height):
        for x in range(width):
            p = y * width + x
            left = mask[p - 1] if x > 0 else 0
            right = mask[p + 1] if x + 1 < width else 0
            horizontal[p] = (left | mask[p] | right) if dilate else (left & mask[p] & right)

    result = bytearray(len(mask))
    for p, center in enumerate(horizontal):
        above = horizontal[p - width] if p >= width else 0
        below = horizontal[p + width] if p + width < len(mask) else 0
        result[p] = (above | center | below) if dilate else (above & center & below)
    return result


def erode(mask: bytearray, width: int, height: int) -> bytearray:
    return _morph(mask, width, height, dilate=False)


def dilate(mask: bytearray, width: int, height: int) -> bytearray:
    return _morph(mask, width, height, dilate=True)


def clean_mask(mask: bytearray, width: int, height: int) -> bytearray:
    opened = dilate(erode(mask, width, height), width, height)
    return erode(dilate(opened, width, height), width, height)


def largest_blob(mask: bytearray, width: int, height: int) -> bytearray:
    labels = [0] * len(mask)
    label = best_label = best_size = 0
    for start, foreground in enumerate(mask):
        if not foreground or labels[start]:
            continue
        label += 1
        labels[start] = label
        queue = deque([start])
        size = 0
        while queue:
            y, x = divmod(queue.popleft(), width)
            size += 1
            for ny in range(max(0, y - 1), min(height, y + 2)):
                for nx in range(max(0, x - 1), min(width, x + 2)):
                    neighbor = ny * width + nx
                    if mask[neighbor] and not labels[neighbor]:
                        # Mark on entry so two neighbors cannot enqueue the same pixel.
                        labels[neighbor] = label
                        queue.append(neighbor)
        if size > best_size:  # Equal sizes keep the first component in row order.
            best_size, best_label = size, label
    if best_size == 0:
        return bytearray(len(mask))
    return bytearray(value == best_label for value in labels)


def equalization_table(luminance: bytearray) -> list[int]:
    histogram = [0] * 256
    for y in luminance:
        histogram[y] += 1
    cdf_min = next((count for count in histogram if count), 0)
    denominator = len(luminance) - cdf_min
    if denominator == 0:
        return list(range(256))  # Constant luminance has no contrast to stretch.
    table = []
    cumulative = 0
    for count in histogram:
        cumulative += count
        table.append(max(0, cumulative - cdf_min) * 255 // denominator)
    return table


def enhance_contrast(rgb: bytearray, luminance: bytearray) -> bytearray:
    # Use the whole original image for the CDF, before whitening the background.
    table = equalization_table(luminance)
    result = rgb.copy()
    for p, old_y in enumerate(luminance):
        if old_y == 0:
            continue  # Scaling is undefined here. Preserve the original color.
        new_y = table[old_y]
        for i in range(3 * p, 3 * p + 3):
            result[i] = min(255, rgb[i] * new_y // old_y)
    return result


def remove_background(rgb: bytearray, mask: bytearray) -> bytearray:
    result = rgb.copy()
    for p, keep in enumerate(mask):
        if not keep:
            result[3 * p:3 * p + 3] = b"\xff\xff\xff"
    return result


def run_pipeline(path_in: str | Path, path_out: str | Path) -> dict[str, float]:
    """Measure one run. total_algorithm_ms spans skin through background."""
    start = perf_counter()
    width, height, rgb = read_bmp(path_in)
    after_read = perf_counter()
    mask, luminance = detect_skin(rgb)
    after_skin = perf_counter()
    mask = clean_mask(mask, width, height)
    after_morph = perf_counter()
    mask = largest_blob(mask, width, height)
    after_bfs = perf_counter()
    enhanced = enhance_contrast(rgb, luminance)
    after_hist = perf_counter()
    result = remove_background(enhanced, mask)
    after_bg = perf_counter()
    write_bmp(path_out, width, height, result)
    end = perf_counter()
    return {
        "read_ms": (after_read - start) * 1000,
        "skin_ms": (after_skin - after_read) * 1000,
        "morphology_ms": (after_morph - after_skin) * 1000,
        "bfs_ms": (after_bfs - after_morph) * 1000,
        "histogram_ms": (after_hist - after_bfs) * 1000,
        "background_ms": (after_bg - after_hist) * 1000,
        "write_ms": (end - after_bg) * 1000,
        "total_algorithm_ms": (after_bg - after_read) * 1000,
        "total_internal_ms": (end - start) * 1000,
    }
