CC := clang
CPPFLAGS := -I/opt/homebrew/include
CFLAGS := -std=c11 -O3 -DNDEBUG -Wall -Wextra -Wpedantic
LDFLAGS := -L/opt/homebrew/lib -Wl,-rpath,/opt/homebrew/lib
LDLIBS := -lSDL2 -lpng -lz -lm
ifeq ($(shell uname -s),Darwin)
LDLIBS += -framework CoreGraphics -framework CoreFoundation
endif
SOURCES := src/main.c src/native.c
.PHONY: all test clean debug
all: build/winter-night
build/winter-night: $(SOURCES) src/native.h
	mkdir -p build
	$(CC) $(CPPFLAGS) $(CFLAGS) $(SOURCES) $(LDFLAGS) $(LDLIBS) -o $@
test: build/winter-night-test
	./build/winter-night-test --self-test
build/winter-night-test: $(SOURCES) src/native.h
	mkdir -p build
	$(CC) $(CPPFLAGS) -std=c11 -O2 -Wall -Wextra -Wpedantic $(SOURCES) $(LDFLAGS) $(LDLIBS) -o $@
debug:
	mkdir -p build
	$(CC) $(CPPFLAGS) -std=c11 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer $(SOURCES) $(LDFLAGS) $(LDLIBS) -o build/winter-night-asan
clean:
	rm -f build/winter-night build/winter-night-test build/winter-night-asan
