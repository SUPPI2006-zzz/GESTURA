CXXFLAGS = -O2 -std=c++17 -Wall -Wextra -Wpedantic
TARGET = engine
ifeq ($(OS),Windows_NT)
TARGET = engine.exe
endif

$(TARGET): main.cpp image.cpp processing.cpp image.h processing.h
	$(CXX) $(CXXFLAGS) main.cpp image.cpp processing.cpp -o $@
