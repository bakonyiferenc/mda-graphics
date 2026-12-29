#pragma once

// Keep all artwork in flash. The framebuffer alone occupies 8100 of 8192 bytes.
#ifdef __AVR__
#include <avr/pgmspace.h>
#else
#define PROGMEM
#define pgm_read_byte(p) (*(p))
#endif

namespace Christmas {
const byte center = MDA_WIDTH / 2;
const byte phaseFrames = 4;

void sparkle(byte x, byte y, byte size) {
  display.fillrect(x - size, y, 2 * size + 1, 1, 2);
  display.fillrect(x, y - size, 1, 2 * size + 1, 2);
  display.putpixel(x, y, 3);
}

byte branchWidth(byte y) {
  if (y < 41) return y - 22;
  if (y < 58) return y - 32;
  if (y < 76) return y - 43;
  return y - 56;
}

void drawTree() {
  for (byte i = 1; i < 80; ++i) {
    byte x = (i * 73) % 212 + 2;
    byte y = (i * i * 7U) % 69 + 4;
    if (x < 74 || x > 142) sparkle(x, y, i % 7 == 0 ? 2 : 0);
  }
  display.fillrect(center - 5, 100, 11, 12, 1);
  display.fillrect(center - 4, 100, 2, 11, 2);
  for (byte y = 23; y <= 99; ++y) {
    byte w = branchWidth(y);
    display.fillrect(center - w, y, 2 * w + 1, 1, 1);
    display.putpixel(center - w, y, 2);
    display.putpixel(center + w, y, 2);
    if (y == 40 || y == 57 || y == 75 || y == 99) {
      // A scalloped garland on each tier.
      for (int x = 3 - w; x <= w - 3; ++x) {
        byte d = abs(x) % 14;
        byte h = d < 7 ? 7 - d : d - 7;
        display.putpixel(center + x, y - h / 2, 2);
      }
    }
  }
  for (byte i = 0; i < 5; ++i) {
    byte r = i ? 5 - i : 9;
    display.fillrect(center - r, 15 + i, 2 * r + 1, 1, 3);
    display.fillrect(center - r, 15 - i, 2 * r + 1, 1, 3);
  }
  display.fillrect(center, 6, 1, 18, 3);
}

void lights(byte frame) {
  static const byte bulbs[][2] PROGMEM = {
    {107,30}, {99,36}, {116,37}, {104,46}, {118,49}, {92,52},
    {87,69}, {101,62}, {112,68}, {126,64}, {134,72},
    {82,88}, {96,81}, {109,91}, {120,83}, {138,91}
  };
  for (byte i = 0; i < sizeof(bulbs) / sizeof(bulbs[0]); ++i) {
    byte x = pgm_read_byte(&bulbs[i][0]);
    byte y = pgm_read_byte(&bulbs[i][1]);
    byte c = (i + frame / 8) % 3 ? 3 : 2;
    display.fillrect(x - 1, y - 1, 3, 3, c);
    display.putpixel(x - 1, y - 1, 3);
  }
}

// Right-facing tabby. The four pairs of leg rows form a walk cycle.
const char body[][33] PROGMEM = {
  "                     3       3",
  "                    333     33",
  "                    3233   323",
  "                    3333333333",
  " 333                 332323333",
  "33 33               3333333033",
  "33                  33333330333",
  "33                 3333333333322",
  " 33    3332332333333333333333",
  "  3333333323323323333222222",
  "    333333333333333333333",
  "     3333333333333333333",
  "     333333333333333333",
  "      3333333333333333",
  "      3333        3333"
};
const char legs[][3][27] PROGMEM = {
  {"     333 22      22 333", "    333   22    22   333", "    3333  222   222  3333"},
  {"      33322      22 33", "      33  22    22  33", "      333  222  222 333"},
  {"     22 333      333 22", "    22   333    333   22", "    222  3333   3333  222"},
  {"      22333       3322", "      22 33       3322", "      222333      33322"}
};


// A foreshortened pose bridges the two directions at each turn.
const char turn[][17] PROGMEM = {
  "   3        3", "   33      33", "   3233333323", "   3333223333",
  "  333333333333", "  330333333033", "  330333333033", " 33333322333333",
  "   3333333333", "    33333333", "    23333332", "    23333332",
  "    33333333", "    33333333", "    33322333", "    333  333",
  "    333  333", "   3333  3333"
};

struct Pose {
  byte x, feet, phase;
  bool behind, turning;

  explicit Pose(byte frame) : phase(frame) {
    behind = phase >= 80;
    byte step = behind ? phase - 80 : phase;
    byte edge = step < 40 ? step : 79 - step;
    turning = edge < 2;
    byte depth = edge < 10 ? edge * 2 + 1 : 20;
    feet = behind ? 116 - depth : 116 + depth;
    x = behind ? 187 - 2 * step : 29 + 2 * step;
  }

  void drawRow(byte y, bool erase) const {
    byte row = y + 17 - feet;
    if (row >= 18) return;
    const char *line = turning ? turn[row] :
        row < 15 ? body[row] : legs[phase % 4][row - 15];
    for (byte col = 0; ; ++col) {
      byte pixel = pgm_read_byte(line + col);
      if (!pixel) break;
      if (pixel == ' ') continue;
      byte px = turning ? x + col - 8 : behind ? x + 16 - col : x + col - 16;
      // Only the lowest tier overlaps the far side of the path.
      if (behind && y <= 99 && abs(int(px) - center) <= branchWidth(y)) continue;
      if (turning && x > center && row < 9) pixel = '3';
      display.putpixel(px, y, erase ? 0 : pixel - '0');
    }
  }
};

void animate(bool start) {
  const unsigned long phaseStart = display.frameCount();
  static byte phase;
  Pose old(phase);
  if (start) {
    phase = 0;
    drawTree();
  } else if (++phase == 160) {
    phase = 0;
  }
  Pose next(phase);
  // Replace one scanline at a time to avoid blanking the whole cat.
  for (byte y = next.feet - 19; y <= next.feet + 2; ++y) {
    if (!start) old.drawRow(y, true);
    next.drawRow(y, false);
  }
  if (phase % 8 == 0) lights(phase);
  display.waitFramesSince(phaseStart, phaseFrames);
}
}
