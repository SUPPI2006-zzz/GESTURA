# Gestura

## Aim and experimental design

Given one hand image, how much time does a Python implementation take compared with a compiled C++ implementation of the same algorithm? The experiment controls the input bytes, processing rules and output encoding. Byte equality checks implementation agreement. Correctness tests separately compare selected operations with known answers.

## The six stages

1. **Decode the BMP.** Read the little-endian file header and DIB header. Require one plane, 24 bits per pixel and uncompressed storage. For width W, the stored stride is `4 × floor((3W + 3) / 4)`. Start at the header's pixel offset. For a positive height, logical row y is stored at row H−1−y. A negative height indicates top-down storage. Swap blue and red and discard padding. This yields three adjacent RGB bytes per pixel, indexed by `3 × (yW + x)`.
2. **Classify candidate skin pixels.** Compute the following integer values. In each quotient, truncate toward zero before adding any offset. Constrain channels to the byte range. The formulas already yield valid bytes for RGB byte inputs.

   ```text
   Y  = trunc((299R + 587G + 114B) / 1000)
   Cb = 128 + trunc((-168736R - 331264G + 500000B) / 1000000)
   Cr = 128 + trunc((500000R - 418688G - 81312B) / 1000000)
   M  = 1 when 77 ≤ Cb ≤ 127 and 133 ≤ Cr ≤ 173, otherwise 0
   ```

   Y records brightness. Cb and Cr measure color differences. The RGB triplet (200,145,110) becomes (157,102,158), which passes both thresholds.

3. **Clean the mask.** For each 3 × 3 neighborhood, erosion takes the minimum of its nine bits and dilation takes the maximum. Pixels outside the image count as zero. Opening uses erosion then dilation, removing small islands. Closing uses dilation then erosion, filling small gaps. Each square filter uses a horizontal three-pixel pass followed by a vertical pass. The vertical pass combines three horizontal results, covering all nine positions.
4. **Keep the largest connected component.** Scan in row order. Each unlabelled foreground pixel starts a queue. Assign a label when a pixel enters the queue, then examine its eight neighbors when it leaves. Count every component and retain the label with the greatest count. Equal sizes keep the first component found. An empty mask stays empty.
5. **Equalize luminance.** Count each Y value in a 256-bin histogram over the entire original image. Let C(y) be the cumulative count up to y, Cmin the first positive cumulative count, and N the pixel count. For an occupied bin, `newY = floor(255 × (C(y) − Cmin) / (N − Cmin))`. If all pixels have the same Y, use the identity mapping. For each color channel v, compute `min(255, floor(v × newY / oldY))`. Preserve the original channels when oldY is zero. One shared scale preserves channel proportions until clipping or rounding occurs.
6. **Replace the background and encode.** Write the enhanced RGB triplet where the winning mask equals one, and (255,255,255) elsewhere. Both writers emit the same 54-byte header, bottom-up BGR rows and zero padding, so a file comparison checks headers and padding as well as pixels.

## Complexity and implementation

Let N = W × H. Reading, classification, morphology, color scaling, background replacement and writing each take O(N) time. BFS visits at most N pixels and considers at most eight neighbors per visit. Histogram equalization takes O(N + 256). The whole pipeline is O(N) time and O(N) auxiliary space. Linear terms include intermediate images, masks, labels and the BFS queue. The histogram and lookup table are fixed in size.

Python uses flat `bytearray` image buffers and masks, a list for labels, and a `collections.deque` for BFS. Flat buffers avoid creating a tuple object for every RGB pixel. C++ uses contiguous byte vectors, a vector of integer labels and a `std::queue`. Wide integer intermediates protect size arithmetic and CDF scaling. Python explicitly implements signed truncation because its floor division rounds negative results down. Both implementations use floating-point values only for reporting time.

## Measured results

Windows 11, Intel Core i7-12650H, 64-bit CPython 3.14.0 and MinGW.org g++ 6.3.0 targeting 32-bit Windows. The C++ build used `-O2 -std=c++17`. The inputs were nearest-neighbor enlargements of the same synthetic hand, preserving its colors and foreground fraction. All three output pairs matched byte for byte.

| Image | Python algorithm (ms) | C++ algorithm (ms) | Python internal (ms) | C++ internal (ms) | Python wall (ms) | C++ wall (ms) | Algorithm speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| 96 × 64 | 26.381 | 0.000 | 30.151 | 4.026 | 124.780 | 36.245 | Below clock resolution |
| 384 × 256 | 416.521 | 4.398 | 420.441 | 10.500 | 511.508 | 43.934 | 94.71× |
| 768 × 512 | 1710.589 | 17.966 | 1720.851 | 28.600 | 1816.594 | 59.052 | 95.21× |

Reproduce from the project root with `python tests/benchmark_sizes.py`. Each size uses six fresh processes in the order Python/C++, C++/Python, Python/C++. There is no discarded warm-up. Python uses `perf_counter` and C++ uses `steady_clock`. **Algorithm** spans skin detection through background replacement. **Internal** also includes BMP reading and writing. **Wall** surrounds the subprocess call and includes startup and exit. Input creation, browser conversion, upload validation, network transport and the equality check are outside those intervals. Each column and stage uses its own median, so adding stage medians can differ from the median total.

At 768 × 512, the C++ algorithm took 17.966 ms and its whole process took 59.052 ms. The resulting speedups were 95.21× for the algorithm and 30.76× for wall time. The small fixture finished between clock updates in two or more C++ runs. Reporting a finite algorithm ratio for that row would require a finer measurement.

Both engines execute a linear algorithm. Python's per-pixel loops involve interpreter dispatch, dynamically typed integer operations and object handling. C++ can compile loops into machine instructions specialized for the data types. Compact contiguous buffers help both engines, while native typed arithmetic and compiler optimization reduce overhead in C++. These observations explain plausible contributors. The experiment measures their combined effect on this machine. Clock resolution, toolchain, system load, caching and foreground shape can affect subsequent runs.

## Validation, limitations and future work

The unit tests check BMP round trips, padding at four widths, top-down input, malformed headers, known YCbCr values, border behavior, diagonal connectivity, ties, histogram mapping and color clipping. Four generated fixtures exercise a simple hand, foreground noise and a hole, two unequal components, and padded rows. The comparison script checks complete output bytes. The web app repeats that comparison on each completed upload.

Fixed chroma thresholds can exclude real skin under different lighting or white balance and can include wood, walls or clothing. A larger skin-colored object can win the BFS selection. Morphology can erase thin fingers, and zero padding affects shapes at the border. Histogram equalization uses background pixels too, so changing the background can change the hand's contrast. Synthetic fixtures establish repeatability and implementation agreement. Accuracy on real photographs remains unmeasured.

Useful extensions include user-adjustable thresholds, an optional region of interest, a foreground-only histogram experiment, and evaluation against manually labelled masks using intersection-over-union. For tiny images, a separate benchmark could time batches within a single process and report time per image, with the batching protocol documented alongside these fresh-process results.
