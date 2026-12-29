/*
MDA Library for Arduino MEGA (ATmega2560) — implementation
https://github.com/bakonyiferenc/MDA

Derived from the VGAX library by Sandro Maffiodo:
  https://github.com/smaffer/vgax
  COPYRIGHT (C) 2014 Sandro Maffiodo <smaffer@gmail.com>
  http://www.sandromaffiodo.com

The following code is adapted from VGAX:
  - ISR(TIMER1_OVF_vect) and ISR(TIMER2_OVF_vect) structure
    (VSYNC/HSYNC interrupt-driven scanline scheduler with skip-lines
    and line-repeat counters)
  - The interrupt dejitter computed-jump assembly (originally by
    Charles CNLOHR, https://github.com/cnlohr/avrcraft/tree/master/terminal)
  - The mul-based 2bpp pixel-unpacking output loop
    (ldi r20,4 / ld r16,Z+ / out / mul r16,r20 / out r0 / ...)
  - begin() / end() timer setup structure (originally adapted from
    Nick Gammon's "VGA color video generation",
    http://www.gammon.com.au/forum/?id=11608)
  - clear() / copy() / fillrect() framebuffer primitives
*/

#include "MDA.h"

#if !defined(__AVR_ATmega2560__)
#error "MDA requires an ATmega2560"
#endif

#define MDA_HSYNC_PIN 9
#define MDA_COLOR_PIN0 13
#define MDA_COLOR_PIN1 12
#define MDA_VSYNC_PIN 11
#define MDA_SKIP_LINES 1
#define MDA_DEJITTER_OFFSET 1
#define MDA_DEJITTER_SYNC -2
#define MDA_LINE_REPEAT (2 - 1)

volatile unsigned long mdaFrameCounter;
static byte mdaLinePhase, mdaRowIndex;
static byte mdaSkipCounter;
byte mdaFramebuffer[MDA_FRAMEBUFFER_SIZE];

ISR(TIMER1_OVF_vect) {
  mdaLinePhase = -1;
  mdaSkipCounter = MDA_SKIP_LINES;
  mdaFrameCounter++;
  mdaRowIndex = 0;
}

ISR(TIMER2_OVF_vect) {
  asm volatile(
    ".rept 16             \n\t"
    "    nop              \n\t"
    ".endr                \n\t"
  :
  :
  : "r16", "r18");

  if (mdaSkipCounter) {
    mdaSkipCounter--;
    return;
  }

  if (mdaRowIndex < MDA_HEIGHT) {
    asm volatile(
      "     lds r16, %[timer0]    \n\t"
      // SUBI with a negated immediate adds one without using a register.
      "     subi r16, %[toffset]  \n\t"
      "     subi r16, %[tsync]    \n\t"
      "     andi r16, 7           \n\t"
      "     call TL               \n\t"
      "TL:                        \n\t"
      "     pop r17               \n\t"
      "     pop r31               \n\t"
      "     pop r30               \n\t"
      // CALL pushes a word address; AVR assembler label differences are bytes.
      "     adiw r30, (LW-TL)/2   \n\t"
      "     add r30, r16          \n\t"
      // Propagate overflow into ZH before jumping into the NOP landing area.
      "     adc r31, __zero_reg__  \n\t"
      "     ijmp                  \n\t"
      "LW:                        \n\t"
      "     nop                   \n\t"
      "     nop                   \n\t"
      "     nop                   \n\t"
      "     nop                   \n\t"
      "     nop                   \n\t"
      "     nop                   \n\t"
      "     nop                   \n\t"
      "LBEND:                     \n\t"
    :
    : [timer0] "i" (&TCNT0),
      [toffset] "i" ((uint8_t)(-MDA_DEJITTER_OFFSET)),
      [tsync] "i" ((uint8_t)MDA_DEJITTER_SYNC)
    : "r30", "r31", "r16", "r17");

    asm volatile(
      "    ldi r20, 4       \n\t"
      ".rept 40             \n\t"
      "    nop              \n\t"
      ".endr                \n\t"
      ".rept 54             \n\t"
      "    ld r16, Z+       \n\t"
      "    out %[port], r16 \n\t"
      "    mul r16, r20     \n\t"
      "    out %[port], r0  \n\t"
      "    mul r0, r20      \n\t"
      "    out %[port], r0  \n\t"
      "    mul r0, r20      \n\t"
      "    out %[port], r0  \n\t"
      ".endr                \n\t"
      "    nop              \n\t"
      "    ldi r16, 0       \n\t"
      "    out %[port], r16 \n\t"
    :
    : [port] "I" (_SFR_IO_ADDR(PORTB)),
      "z" "I" ((byte*)mdaFramebuffer + mdaRowIndex * MDA_STRIDE)
    : "r16", "r17", "r20", "r21", "memory");

    if (++mdaLinePhase == MDA_LINE_REPEAT) {
      mdaLinePhase = -1;
      mdaRowIndex++;
    } else {
      asm volatile(
        ".rept 17 \n\t"
        "    nop  \n\t"
        ".endr    \n\t"
      :::);
    }
  }
}

void MDA::begin() {
  cli();

  TIMSK0 = 0;
  TCCR0A = 0;
  TCCR0B = (1 << CS00);
  OCR0A = 0;
  OCR0B = 0;
  TCNT0 = 0;

  pinMode(MDA_VSYNC_PIN, OUTPUT);
  TCCR1A = bit(WGM11) | bit(COM1A1);
  TCCR1B = bit(WGM12) | bit(WGM13) | bit(CS12) | bit(CS10);
  ICR1 = 311;
  OCR1A = 300;
  TIFR1 = bit(TOV1);
  TIMSK1 = bit(TOIE1);

  pinMode(MDA_HSYNC_PIN, OUTPUT);
  TCCR2A = bit(WGM20) | bit(WGM21) | bit(COM2B1);
  TCCR2B = bit(WGM22) | bit(CS21);
  OCR2A = 107;
  OCR2B = 15;
  TIFR2 = bit(TOV2);
  TIMSK2 = bit(TOIE2);

  pinMode(MDA_COLOR_PIN0, OUTPUT);
  pinMode(MDA_COLOR_PIN1, OUTPUT);
  sei();
}

void MDA::end() {
  TCCR0A = 0;
  TCCR0B = 0;
  TCCR1A = 0;
  TCCR1B = 0;
  TCCR2A = 0;
  TCCR2B = 0;
}

void MDA::clear(byte color) {
  register byte c = color;
  c &= 3;
  register byte c0 = (c * 4) | c;
  c0 |= c0 * 16;
  memset(mdaFramebuffer, c0, MDA_FRAMEBUFFER_SIZE);
}

void MDA::copy(byte *src) {
  byte *o = mdaFramebuffer;
  unsigned cnt = MDA_FRAMEBUFFER_SIZE;
  while (cnt--) {
    *o++ = pgm_read_byte(src++);
  }
}

void MDA::fillrect(byte x, byte y, byte width, byte height, byte color) {
  byte rh = height;
  while (rh--) {
    byte rw = width, rx = x;
    while (rw--) {
      if (rx < MDA_WIDTH && y < MDA_HEIGHT) {
        putpixel(rx, y, color);
      }
      rx++;
    }
    y++;
  }
}

void MDA::delay(int msec) {
  delayFrames(millisecondsToFrames(msec));
}
