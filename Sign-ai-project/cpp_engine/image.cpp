#include "image.h"

#include <algorithm>
#include <array>
#include <fstream>
#include <limits>
#include <stdexcept>

namespace {
using Header = std::array<std::uint8_t, 54>;

// Assemble fields byte by byte so host endianness and struct padding cannot affect the file.
std::uint32_t field(const Header& header, std::size_t offset, unsigned bytes) {
    std::uint32_t value = 0;
    for (unsigned i = 0; i < bytes; ++i) {
        value |= std::uint32_t(header[offset + i]) << (8 * i);
    }
    return value;
}

void put(Header& header, std::size_t offset, unsigned bytes, std::uint32_t value) {
    for (unsigned i = 0; i < bytes; ++i) {
        header[offset + i] = static_cast<std::uint8_t>(value >> (8 * i));
    }
}

std::uint64_t row_stride(std::uint64_t width) {
    return (width * 3 + 3) / 4 * 4;
}
}  // namespace

Image read_bmp(const std::string& path) {
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    if (!input) throw std::runtime_error("Cannot open input BMP: " + path);
    const std::streamoff length = input.tellg();
    input.seekg(0);
    Header header{};
    input.read(reinterpret_cast<char*>(header.data()), header.size());
    if (header[0] != 'B' || header[1] != 'M') {
        throw std::runtime_error("Expected a BMP file beginning with BM.");
    }
    if (!input || length < 54) throw std::runtime_error("Truncated BMP header.");
    const auto file_size = field(header, 2, 4);
    const auto offset = field(header, 10, 4);
    const auto dib = field(header, 14, 4);
    if (dib != 40 && dib != 52 && dib != 56 && dib != 108 && dib != 124) {
        throw std::runtime_error("Unsupported BMP DIB header. Use a Windows 24-bit BMP.");
    }
    if (field(header, 26, 2) != 1 || field(header, 28, 2) != 24 || field(header, 30, 4) != 0) {
        throw std::runtime_error("Expected a 24-bit uncompressed BMP with one color plane.");
    }
    const auto width = field(header, 18, 4);
    const auto raw_height = field(header, 22, 4);
    const bool top_down = (raw_height >> 31) != 0;
    if (width == 0 || (width >> 31) || raw_height == 0) {
        throw std::runtime_error("Invalid BMP dimensions.");
    }
    // Decode the signed height in wide arithmetic, including the most negative value.
    const std::uint64_t height = top_down ? (std::uint64_t{1} << 32) - raw_height : raw_height;
    const auto stride = row_stride(width);
    const auto end = offset + stride * height;
    if (offset < 14 + dib || end > static_cast<std::uint64_t>(length) ||
        (file_size != 0 && (file_size < end || file_size > length))) {
        throw std::runtime_error("Invalid BMP pixel offset, file size, or truncated pixel data.");
    }
    const auto rgb_size = std::uint64_t{3} * width * height;
    if (rgb_size > std::vector<std::uint8_t>().max_size() ||
        stride > static_cast<std::uint64_t>(std::numeric_limits<std::streamsize>::max())) {
        throw std::runtime_error("Image is too large for this engine.");
    }
    Image image{width, static_cast<std::size_t>(height),
                std::vector<std::uint8_t>(static_cast<std::size_t>(rgb_size))};
    std::vector<std::uint8_t> row(static_cast<std::size_t>(stride));
    input.seekg(offset);
    for (std::size_t stored = 0; stored < image.height; ++stored) {
        input.read(reinterpret_cast<char*>(row.data()), static_cast<std::streamsize>(stride));
        if (!input) throw std::runtime_error("Cannot read BMP pixel row.");
        const auto y = top_down ? stored : image.height - 1 - stored;
        const auto start = y * image.width * 3;
        for (std::size_t x = 0; x < image.width * 3; x += 3) {
            image.rgb[start + x] = row[x + 2];
            image.rgb[start + x + 1] = row[x + 1];
            image.rgb[start + x + 2] = row[x];
        }
    }
    return image;
}

void write_bmp(const std::string& path, const Image& image) {
    const auto max_dimension = std::numeric_limits<std::int32_t>::max();
    if (image.width == 0 || image.width > static_cast<std::size_t>(max_dimension) ||
        image.height == 0 || image.height > static_cast<std::size_t>(max_dimension)) {
        throw std::runtime_error("Invalid output BMP dimensions.");
    }
    const auto stride = row_stride(image.width);
    const auto payload = stride * image.height;
    if (54 + payload > std::numeric_limits<std::uint32_t>::max() ||
        std::uint64_t{3} * image.width * image.height != image.rgb.size()) {
        throw std::runtime_error("Invalid output image size or RGB buffer length.");
    }
    Header header{};
    header[0] = 'B';
    header[1] = 'M';
    put(header, 2, 4, static_cast<std::uint32_t>(54 + payload));
    put(header, 10, 4, 54);
    put(header, 14, 4, 40);
    put(header, 18, 4, static_cast<std::uint32_t>(image.width));
    put(header, 22, 4, static_cast<std::uint32_t>(image.height));
    put(header, 26, 2, 1);
    put(header, 28, 2, 24);
    put(header, 34, 4, static_cast<std::uint32_t>(payload));
    std::ofstream output(path, std::ios::binary);
    if (!output) throw std::runtime_error("Cannot open output BMP: " + path);
    output.write(reinterpret_cast<const char*>(header.data()), header.size());

    // Leave padding zero. All other bytes in the row are overwritten each time.
    std::vector<std::uint8_t> row(static_cast<std::size_t>(stride), 0);
    for (std::size_t stored = 0; stored < image.height; ++stored) {
        const auto start = (image.height - 1 - stored) * image.width * 3;
        for (std::size_t x = 0; x < image.width * 3; x += 3) {
            row[x] = image.rgb[start + x + 2];
            row[x + 1] = image.rgb[start + x + 1];
            row[x + 2] = image.rgb[start + x];
        }
        output.write(reinterpret_cast<const char*>(row.data()), static_cast<std::streamsize>(stride));
    }
    output.close();
    if (!output) throw std::runtime_error("Cannot finish writing output BMP: " + path);
}
