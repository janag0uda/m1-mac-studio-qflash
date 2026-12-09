CXX := clang++
CXXFLAGS := -O3 -std=c++20 -fobjc-arc -Wall -Wextra -Wno-unused-parameter -march=armv8.5-a
LDFLAGS := -framework Foundation -framework Metal

TARGET := qflash
SRCS := src/model_weights.mm src/engine.mm src/main.mm

all: $(TARGET)

$(TARGET): $(SRCS) src/json.hpp src/tokenizer.hpp src/engram.hpp src/model_weights.hpp src/engine.hpp src/kernels.metal src/kernels_batch.metal
	$(CXX) $(CXXFLAGS) $(SRCS) -o $(TARGET) $(LDFLAGS)

clean:
	rm -f $(TARGET)
