#include "processing.h"

#include <exception>
#include <iomanip>
#include <iostream>

int main(int argc, char* argv[]) {
    if (argc != 3) {
        std::cerr << "Usage: engine input.bmp output.bmp\n";
        return 2;
    }
    try {
        const auto t = run_pipeline(argv[1], argv[2]);
        std::cout << std::setprecision(12)
                  << "{\"read_ms\":" << t.read_ms
                  << ",\"skin_ms\":" << t.skin_ms
                  << ",\"morphology_ms\":" << t.morphology_ms
                  << ",\"bfs_ms\":" << t.bfs_ms
                  << ",\"histogram_ms\":" << t.histogram_ms
                  << ",\"background_ms\":" << t.background_ms
                  << ",\"write_ms\":" << t.write_ms
                  << ",\"total_algorithm_ms\":" << t.total_algorithm_ms
                  << ",\"total_internal_ms\":" << t.total_internal_ms << "}\n";
    } catch (const std::exception& error) {
        std::cerr << "C++ engine: " << error.what() << '\n';
        return 1;
    }
    return 0;
}
