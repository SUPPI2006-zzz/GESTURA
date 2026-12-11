#include "processing.h"
#include "image.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <queue>

namespace {
using Bytes = std::vector<std::uint8_t>;
using Clock = std::chrono::steady_clock;

struct Detection {
    Bytes mask;
    Bytes luminance;
};

Detection detect_skin(const Image& image) {
    const auto count = image.rgb.size() / 3;
    Detection result{Bytes(count), Bytes(count)};
    for (std::size_t p = 0; p < count; ++p) {
        const int r = image.rgb[3 * p];
        const int g = image.rgb[3 * p + 1];
        const int b = image.rgb[3 * p + 2];
        // Each weighted sum fits in a signed 32-bit integer. Chroma division
        // truncates toward zero, the same rule used explicitly in Python.
        result.luminance[p] = (299 * r + 587 * g + 114 * b) / 1000;
        const int cb = 128 + (-168736 * r - 331264 * g + 500000 * b) / 1000000;
        const int cr = 128 + (500000 * r - 418688 * g - 81312 * b) / 1000000;
        // For byte inputs both chroma values are already within [1, 255].
        result.mask[p] = 77 <= cb && cb <= 127 && 133 <= cr && cr <= 173;
    }
    return result;
}

enum class Operation { erosion, dilation };

Bytes morph(const Bytes& mask, std::size_t width, Operation operation) {
    // Combining a horizontal and vertical 3-pixel pass gives a square 3x3 filter.
    const bool dilate = operation == Operation::dilation;
    Bytes horizontal(mask.size());
    for (std::size_t start = 0; start < mask.size(); start += width) {
        for (std::size_t x = 0; x < width; ++x) {
            const auto p = start + x;
            const auto left = x > 0 ? mask[p - 1] : 0;
            const auto right = x + 1 < width ? mask[p + 1] : 0;
            horizontal[p] = dilate ? (left | mask[p] | right) : (left & mask[p] & right);
        }
    }
    Bytes result(mask.size());
    for (std::size_t p = 0; p < mask.size(); ++p) {
        const auto above = p >= width ? horizontal[p - width] : 0;
        const auto below = p < mask.size() - width ? horizontal[p + width] : 0;
        const auto center = horizontal[p];
        result[p] = dilate ? (above | center | below) : (above & center & below);
    }
    return result;
}

Bytes clean_mask(const Bytes& mask, std::size_t width) {
    auto result = morph(mask, width, Operation::erosion);
    result = morph(result, width, Operation::dilation);  // Opening removes specks.
    result = morph(result, width, Operation::dilation);
    return morph(result, width, Operation::erosion);     // Closing fills small holes.
}

Bytes largest_blob(const Bytes& mask, std::size_t width, std::size_t height) {
    std::vector<std::size_t> labels(mask.size());
    std::queue<std::size_t> pending;
    std::size_t label = 0, winner = 0, largest = 0;
    for (std::size_t start = 0; start < mask.size(); ++start) {
        if (!mask[start] || labels[start]) continue;
        labels[start] = ++label;
        pending.push(start);
        std::size_t size = 0;
        while (!pending.empty()) {
            const auto p = pending.front();
            pending.pop();
            ++size;
            const auto x = p % width, y = p / width;
            for (auto ny = y == 0 ? 0 : y - 1; ny <= std::min(y + 1, height - 1); ++ny) {
                for (auto nx = x == 0 ? 0 : x - 1; nx <= std::min(x + 1, width - 1); ++nx) {
                    const auto neighbor = ny * width + nx;
                    if (mask[neighbor] && !labels[neighbor]) {
                        // Label on discovery so each pixel enters the queue only once.
                        labels[neighbor] = label;
                        pending.push(neighbor);
                    }
                }
            }
        }
        if (size > largest) {  // First in row order wins ties.
            largest = size;
            winner = label;
        }
    }
    Bytes result(mask.size());
    for (std::size_t p = 0; p < mask.size(); ++p) {
        result[p] = winner != 0 && labels[p] == winner;
    }
    return result;
}

Image enhance_contrast(const Image& image, const Bytes& luminance) {
    std::array<std::uint64_t, 256> histogram{};
    for (const auto y : luminance) ++histogram[y];
    const auto first = std::find_if(histogram.begin(), histogram.end(),
                                    [](std::uint64_t count) { return count != 0; });
    Image result = image;
    const auto cdf_min = *first;  // The BMP reader always supplies a nonempty image.
    const auto denominator = luminance.size() - cdf_min;
    if (denominator == 0) return result;  // Flat luminance has no contrast to stretch.
    std::array<int, 256> table{};
    std::uint64_t cumulative = 0;
    for (std::size_t y = 0; y < histogram.size(); ++y) {
        cumulative += histogram[y];
        if (cumulative >= cdf_min) {
            table[y] = static_cast<int>((cumulative - cdf_min) * 255 / denominator);
        }
    }
    for (std::size_t p = 0; p < luminance.size(); ++p) {
        const int old_y = luminance[p];
        if (old_y == 0) continue;  // Preserve the input color when scaling is undefined.
        for (auto i = 3 * p; i < 3 * p + 3; ++i) {
            result.rgb[i] = std::min(255, image.rgb[i] * table[old_y] / old_y);
        }
    }
    return result;
}

Image remove_background(const Image& image, const Bytes& mask) {
    Image result = image;
    for (std::size_t p = 0; p < mask.size(); ++p) {
        if (!mask[p]) std::fill_n(result.rgb.begin() + 3 * p, 3, 255);
    }
    return result;
}

double milliseconds(Clock::time_point from, Clock::time_point to) {
    return std::chrono::duration<double, std::milli>(to - from).count();
}
}  // namespace

Timings run_pipeline(const std::string& input, const std::string& output) {
    const auto start = Clock::now();
    const auto image = read_bmp(input);
    const auto read = Clock::now();
    auto detection = detect_skin(image);
    const auto skin = Clock::now();
    detection.mask = clean_mask(detection.mask, image.width);
    const auto morphology = Clock::now();
    detection.mask = largest_blob(detection.mask, image.width, image.height);
    const auto bfs = Clock::now();
    const auto enhanced = enhance_contrast(image, detection.luminance);
    const auto histogram = Clock::now();
    const auto result = remove_background(enhanced, detection.mask);
    const auto background = Clock::now();
    write_bmp(output, result);
    const auto end = Clock::now();
    return {milliseconds(start, read), milliseconds(read, skin), milliseconds(skin, morphology),
            milliseconds(morphology, bfs), milliseconds(bfs, histogram),
            milliseconds(histogram, background), milliseconds(background, end),
            milliseconds(read, background), milliseconds(start, end)};
}
