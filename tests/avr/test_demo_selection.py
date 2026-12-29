"""Exercise the actual demo loop against a minimal host display and GPIO."""
import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

import decode_frame as decoder

ARDUINO_HEADER = """
#pragma once
#include <stdint.h>
#include <stdlib.h>
typedef uint8_t byte;
enum { LOW = 0, HIGH = 1, INPUT_PULLUP = 2 };
int digitalRead(int pin);
void pinMode(int pin, int mode);
"""

MDA_HEADER = """
#pragma once
#include <Arduino.h>
#include <string.h>
#define MDA_WIDTH 216
#define MDA_HEIGHT 150
extern byte pixels[MDA_HEIGHT][MDA_WIDTH];
extern unsigned writes, delays, waits;
extern unsigned long frameCounter, drawingFrames;
extern int delayMilliseconds[4];
struct MDA {
    void begin() {}
    void clear(byte color) {
        ++writes;
        memset(pixels, color, sizeof(pixels));
    }
    void putpixel(byte x, byte y, byte color) {
        ++writes;
        // Charge the simulated drawing time on the first pixel write.
        frameCounter += drawingFrames;
        drawingFrames = 0;
        pixels[y][x] = color;
    }
    void fillrect(byte x, byte y, byte width, byte height, byte color) {
        for (unsigned j = y; j < y + height; ++j)
            for (unsigned i = x; i < x + width; ++i)
                putpixel(i, j, color);
    }
    unsigned long frameCount() { return frameCounter; }
    void waitFramesSince(unsigned long start, unsigned long frames) {
        ++waits;
        unsigned long elapsed = frameCounter - start;
        if (elapsed < frames) frameCounter += frames - elapsed;
    }
    void delay(int msec) {
        if (delays < 4) delayMilliseconds[delays] = msec;
        ++delays;
    }
};
"""

HARNESS = """
#include <MDA.h>
#include <cassert>
#include <cstdio>

byte pixels[MDA_HEIGHT][MDA_WIDTH];
unsigned writes = 0, delays = 0, waits = 0;
unsigned long frameCounter = 0, drawingFrames = 0;
int delayMilliseconds[4] = {0, 0, 0, 0};
int scene = 0;
void pinMode(int pin, int mode) { assert(mode == INPUT_PULLUP); }
int digitalRead(int pin) {
    int bit = pin == 8 ? 0 : pin == 20 ? 1 : 2;
    assert(pin == 8 || pin == 20 || pin == 21);
    return scene & (1 << bit) ? LOW : HIGH;
}
void setup();
void loop();

int main() {
    setup();
    for (scene = 0; scene < 8; ++scene) {
        unsigned before = writes;
        delays = 0;
        waits = 0;
        unsigned long phaseStart = frameCounter;
        if (scene == 0) drawingFrames = 2;
        loop();
        assert(writes > before);
        if (scene == 0) {
            assert(delays == 0);
            assert(waits == 1);
            // Two frames of drawing plus two frames of waiting.
            assert(frameCounter - phaseStart == 4);
            // An overrun must not add another four-frame wait.
            phaseStart = frameCounter;
            drawingFrames = 5;
            loop();
            assert(frameCounter - phaseStart == 5);
        } else if (scene >= 1 && scene <= 5) {
            assert(delays == 0);
            assert(waits == 0);
            fwrite(pixels, 1, sizeof(pixels), stdout);
            before = writes;
            loop();
            assert(writes == before);
        } else if (scene >= 6) {
            const int expectedDelays[4] = {20000, 10000, 10000, 10000};
            assert(delays == 4);
            assert(waits == 0);
            for (unsigned i = 0; i < 4; ++i)
                assert(delayMilliseconds[i] == expectedDelays[i]);
        }
    }
    // Returning to a selected scene draws it again.
    scene = 5;
    loop();
    fwrite(pixels, 1, sizeof(pixels), stdout);
}
"""


class DemoSelectionTests(unittest.TestCase):
    def test_selected_scenes_are_correct_and_stable(self):
        source = Path(__file__).resolve().parents[2] / "src" / "main.cpp"
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "Arduino.h").write_text(ARDUINO_HEADER)
            (directory / "MDA.h").write_text(MDA_HEADER)
            (directory / "harness.cpp").write_text(HARNESS)
            exe = directory / "demo-test"
            subprocess.run(
                shlex.split(os.environ.get("CXX", "c++")) +
                ["-std=c++11", "-I", str(directory), str(source),
                 str(directory / "harness.cpp"), "-o", str(exe)], check=True)
            actual = subprocess.check_output([str(exe)])
        expected = bytes(
            pixel
            for scene in ("border", "diagonal", "checkerboard", "quadrants", "noise", "noise")
            for row in decoder.expected_frame(scene)
            for pixel in row
        )
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
