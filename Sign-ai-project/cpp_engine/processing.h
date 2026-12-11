#ifndef SHOWDOWN_PROCESSING_H
#define SHOWDOWN_PROCESSING_H

#include <string>

struct Timings {
    double read_ms, skin_ms, morphology_ms, bfs_ms, histogram_ms, background_ms, write_ms;
    double total_algorithm_ms, total_internal_ms;
};

Timings run_pipeline(const std::string& input, const std::string& output);

#endif
