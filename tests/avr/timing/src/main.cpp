#include <Arduino.h>
#include <MDA.h>
#include <limits.h>

// The simulator reads PORTA: 1-5 = running check, 0x80 | check =
// failed assertion, 0xff = all checks passed. This is test firmware only.
static void require(bool condition) {
  if (!condition) {
    PORTA |= 0x80;
    for (;;) {}
  }
}

void setup() {
  DDRA = 0xff;
  PORTA = 1;
  MDA::begin();

  // Align the first measurement to a frame boundary. Subsequent waits
  // finish at a boundary, so snapshot/call overhead cannot add a frame.
  unsigned long start = MDA::frameCount();
  while (MDA::frameCount() == start) {}
  start = MDA::frameCount();

  MDA::delayFrames(4);
  require(MDA::frameCount() - start == 4);

  PORTA = 2;
  start = MDA::frameCount();
  MDA::delay(41);  // ceil(41 ms / 19.968 ms) = 3 frames
  require(MDA::frameCount() - start == 3);

  PORTA = 3;
  start = MDA::frameCount();
  MDA::delayFrames(2);
  MDA::waitFramesSince(start, 4);
  require(MDA::frameCount() - start == 4);

  PORTA = 4;
  start = MDA::frameCount();
  MDA::delayFrames(5);
  MDA::waitFramesSince(start, 4);
  require(MDA::frameCount() - start == 5);

  PORTA = 5;
  cli();
  mdaFrameCounter = ULONG_MAX - 1UL;
  sei();
  MDA::waitFramesSince(ULONG_MAX - 1UL, 4);
  require(MDA::frameCount() == 2);

  PORTA = 0xff;
}

void loop() {}
