#include <MDA.h>

#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>

byte mdaFramebuffer[MDA_FRAMEBUFFER_SIZE];
volatile unsigned long mdaFrameCounter;

static_assert(MDA_WIDTH == 216, "unexpected width");
static_assert(MDA_HEIGHT == 150, "unexpected height");
static_assert(MDA_STRIDE == 54, "unexpected row size");
static_assert(MDA_FRAMEBUFFER_SIZE == 8100, "unexpected framebuffer size");
static_assert(MDA_PIXEL_COUNT == 32400, "unexpected pixel count");

void resetFramebuffer() {
  for (uint16_t index = 0; index < MDA_FRAMEBUFFER_SIZE; ++index) {
    mdaFramebuffer[index] = 0;
  }
}

void testPackedPixels() {
  resetFramebuffer();
  MDA::putpixel(0, 0, 1);
  MDA::putpixel(1, 0, 2);
  MDA::putpixel(2, 0, 3);
  MDA::putpixel(3, 0, 1);

  assert(mdaFramebuffer[0] == 0x6D);
  assert(MDA::getpixel(0, 0) == 1);
  assert(MDA::getpixel(1, 0) == 2);
  assert(MDA::getpixel(2, 0) == 3);
  assert(MDA::getpixel(3, 0) == 1);
}

void testRowAddressing() {
  resetFramebuffer();
  MDA::putpixel(0, 1, 3);
  assert(mdaFramebuffer[MDA_STRIDE] == 0xC0);
  assert(MDA::getpixel(0, 1) == 3);

  MDA::putpixel4(2, 3, 0x6D);
  assert(mdaFramebuffer[3 * MDA_STRIDE + 2] == 0x6D);
  assert(MDA::getpixel4(2, 3) == 0x6D);
  assert(MDA::getpixel(8, 3) == 1);
  assert(MDA::getpixel(9, 3) == 2);
  assert(MDA::getpixel(10, 3) == 3);
  assert(MDA::getpixel(11, 3) == 1);
}

void testFrameCounterConversions() {
  mdaFrameCounter = 2;
  assert(MDA::frameCount() == 2);
  assert(MDA::millis() == 32);
  assert(MDA::micros() == 32000);
}

void testMillisecondFrameConversion() {
  assert(MDA::millisecondsToFrames(-1) == 0);
  assert(MDA::millisecondsToFrames(0) == 0);
  assert(MDA::millisecondsToFrames(1) == 1);
  assert(MDA::millisecondsToFrames(300) == 16);
  assert(MDA::millisecondsToFrames(10000) == 501);
  assert(MDA::millisecondsToFrames(19968) == 1000);
  assert(MDA::millisecondsToFrames(19969) == 1001);
  assert(MDA::millisecondsToFrames(20000) == 1002);
}

void testCompletedFrameWaits() {
  mdaFrameCounter = 10;
  MDA::waitFramesSince(10, 0);
  MDA::waitFramesSince(6, 4);
  MDA::delayFrames(0);

  mdaFrameCounter = 2;
  MDA::waitFramesSince(ULONG_MAX - 1UL, 4);
}

int main() {
  testPackedPixels();
  testRowAddressing();
  testFrameCounterConversions();
  testMillisecondFrameConversion();
  testCompletedFrameWaits();
  puts("MDA host tests passed");
  return 0;
}
