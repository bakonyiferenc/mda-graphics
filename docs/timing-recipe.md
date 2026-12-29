# Fixed timing recipe

## Scope

This recipe applies only to the ATmega2560 at 16 MHz with the fixed 216×150, 2bpp framebuffer. It is not a general-purpose video timing configuration.

## Frame and line timers

| Resource | Setting | Result |
| --- | --- | --- |
| Timer 1 prescaler | 1024 | 64 µs per tick |
| `ICR1` | 311 | 312 ticks per frame |
| Frame period | `312 × 64 µs` | 19.968 ms |
| Frame rate | `1 / 19.968 ms` | 50.080 Hz |
| `OCR1A` | 300 | Vertical synchronization compare point |
| Timer 2 prescaler | 8 | 0.5 µs per tick |
| `OCR2A` | 107 | 108 ticks per line |
| Line period | `108 × 0.5 µs` | 54 µs |
| Line rate | `1 / 54 µs` | 18.519 kHz |
| `OCR2B` | 15 | 8 µs horizontal synchronization pulse |

The vertical synchronization low interval is approximately 0.70–0.77 ms, depending on the exact pulse-boundary accounting. Measure the physical signal rather than relying on that estimate.

## Vertical layout

- One line is skipped at the start of each frame.
- Each of the 150 framebuffer rows is emitted on two scanlines.
- Active output therefore occupies 300 scanlines.
- The frame and line timers span approximately 369.78 lines, leaving approximately 69 lines outside the active output and initial skip.

The frame counter increments in the frame interrupt.

## Frame-based delays

`MDA::frameCount()` takes repeated volatile snapshots until two consecutive reads match, avoiding a torn 32-bit read without disabling the video interrupts. Wait comparisons use unsigned subtraction so they remain valid when the counter wraps.

`MDA::delay(msec)` rounds positive milliseconds up to a whole number of 19.968 ms frames and then waits for that many frame-counter advances. `MDA::delayFrames(frames)` accepts an explicit count. Because a relative wait can begin at any point within a frame, its wall-clock duration can vary by one frame.

`MDA::waitFramesSince(start, frames)` waits until the counter has advanced by `frames` since an earlier `frameCount()` snapshot. Work performed after that snapshot therefore counts toward the budget instead of being added to it. An already satisfied deadline returns immediately, including when drawing has overrun its budget.

Blocking waits require the frame timer to be running and its interrupt to be enabled, with global interrupts enabled. Do not wait for future frames from an ISR, inside an interrupt-disabled critical section, before `MDA::begin()`, or after `MDA::end()`.

The Christmas animation takes its snapshot on entry to `animate()` and uses a four-frame budget for drawing and waiting. A complete 160-phase cycle occupies 640 frames, or 12.77952 seconds, unless drawing overruns the budget.

## Scanline instruction schedule

Each packed-output iteration contains:

```text
ld r16, Z+
out pixel_port, r16
mul r16, r20
out pixel_port, r0
mul r0, r20
out pixel_port, r0
mul r0, r20
out pixel_port, r0
```

One iteration takes 12 CPU cycles:

- `ld`: 2 cycles.
- Four `out` instructions: 4 cycles.
- Three `mul` instructions: 6 cycles.

The fixed 54 iterations therefore take 648 cycles, or 40.5 µs at 16 MHz. This measurement covers only the repeated pixel-output block, not interrupt entry, fixed entry padding, dejitter, setup, or exit.

Additional fixed delays are:

| Path | Instruction count | Time at 16 MHz |
| --- | ---: | ---: |
| Scanline entry padding | 16 NOP | 1.0 µs |
| Centering delay | 40 NOP | 2.5 µs |
| Repeated-line alignment | 17 NOP | 1.0625 µs |
| Dejitter landing area | 7 NOP | 0.4375 µs |

Including vector entry and the unchanged prologue, the reference and current builds both take **52 cycles (3.25 µs)** from vector entry to the first skip-counter load.
