#ifndef SHOWDOWN_IMAGE_H
#define SHOWDOWN_IMAGE_H

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

struct Image {
    std::size_t width;
    std::size_t height;
    std::vector<std::uint8_t> rgb;  // Top row first, three adjacent bytes per pixel.
};

Image read_bmp(const std::string& path);
void write_bmp(const std::string& path, const Image& image);

#endif
