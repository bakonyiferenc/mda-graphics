/*
MDA Library for Arduino MEGA (ATmega2560)
https://github.com/bakonyiferenc/MDA

Fixed-timing 2bpp graphics library for driving an MDA monitor.
216x150px framebuffer, 4 intensity levels, interrupt-driven video output.

This library is derived from the VGAX library by Sandro Maffiodo:
  https://github.com/smaffer/vgax
  COPYRIGHT (C) 2014 Sandro Maffiodo <smaffer@gmail.com>
  http://www.sandromaffiodo.com
*/

#ifndef MDA_LIBRARY_H
#define MDA_LIBRARY_H

#ifdef ARDUINO
#include <Arduino.h>
#else
#include <stdint.h>
typedef uint8_t byte;
#endif

#if defined(__AVR__)
#include <avr/pgmspace.h>
#endif

#define MDA_VERSION "1.0.0"

#define MDA_HEIGHT 150
#define MDA_STRIDE 54
#define MDA_WIDTH (MDA_STRIDE * 4)
#define MDA_FRAMEBUFFER_SIZE (MDA_STRIDE * MDA_HEIGHT)
#define MDA_PIXEL_COUNT (MDA_WIDTH * MDA_HEIGHT)
#define MDA_FRAME_PERIOD_US 19968UL

extern byte mdaFramebuffer[MDA_FRAMEBUFFER_SIZE];
extern volatile unsigned long mdaFrameCounter;

class MDA {
public:
  static void begin();
  static void end();

  static inline void putpixel(byte x, byte y, byte color) {
    byte *p = mdaFramebuffer + y * MDA_STRIDE + (x >> 2);
    byte bitpos = 6 - (x & 3) * 2;
    *p = (*p & ~(3 << bitpos)) | color << bitpos;
  }

  static inline byte getpixel(byte x, byte y) {
    byte p = mdaFramebuffer[y * MDA_STRIDE + (x >> 2)];
    byte bitpos = 6 - (x & 3) * 2;
    return (p >> bitpos) & 3;
  }

  static inline void putpixel4(byte bx, byte y, byte fourpixels) {
    mdaFramebuffer[y * MDA_STRIDE + bx] = fourpixels;
  }

  static inline byte getpixel4(byte bx, byte y) {
    return mdaFramebuffer[y * MDA_STRIDE + bx];
  }

  static void clear(byte color);
  static void copy(byte *src);
  static void fillrect(byte x, byte y, byte width, byte height, byte color);

  static inline unsigned long frameCount() {
    unsigned long previous = mdaFrameCounter;
    unsigned long current = mdaFrameCounter;
    while (previous != current) {
      previous = current;
      current = mdaFrameCounter;
    }
    return current;
  }

  static inline void waitFramesSince(unsigned long start, unsigned long frames) {
    while (frameCount() - start < frames) {
    }
  }

  static inline void delayFrames(unsigned long frames) {
    waitFramesSince(frameCount(), frames);
  }

  static inline unsigned long millisecondsToFrames(int msec) {
    if (msec <= 0) return 0;
    return ((unsigned long)msec * 1000UL + MDA_FRAME_PERIOD_US - 1UL) /
           MDA_FRAME_PERIOD_US;
  }

  static void delay(int msec);

  static inline unsigned long millis() {
    return frameCount() * 16;
  }

  static inline unsigned long micros() {
    return frameCount() * 16000;
  }

};

#endif
