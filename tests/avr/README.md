# AVR simulator waveform test

```sh
tests/avr/run.sh
```

The test builds the standard ATmega2560 firmware, runs it in simavr, and renders the simulated signal transitions as PNG images. After a default 7000 ms pre-capture delay, it records three frame periods of the stable checkerboard produced by the nested drawing loops in `src/main.cpp`. It also decodes a complete frame from the simulated signals, checks all 64,800 emitted pixels against the expected scene, and writes a human-readable decoded-versus-expected PNG. It uses the actual timer interrupts, drawing code, and assembly; it does not replace them with a host-side framebuffer simulation.

The waveform test uses the same firmware image as the hardware build. A separate timing fixture checks blocking frame waits with the same library and target configuration. Physical-monitor validation remains necessary for timing-sensitive changes.

## Frame-wait regression

The runner builds the timing fixture in `tests/avr/timing/` using the reference PlatformIO environment and the same MDA library. It runs the fixture in simavr with real Timer 1 and Timer 2 interrupts, checks the number of frame-counter advances for the following operations, and fails if a check does not finish within one second of simulated time:

1. A four-frame relative wait.
2. A 41 ms delay (three frame advances).
3. A four-frame deadline after two frames of prior work.
4. An already overrun deadline (five frames of prior work, no additional wait).
5. A four-frame wait across the 32-bit frame-counter wraparound.

The fixture uses PORTA (Arduino pins 22–29) only to report its current check and result to the simulator. It is not part of the production firmware. To rerun it independently after building the tracer:

```sh
pio run -d tests/avr/timing -e megaatmega2560
tests/avr/out/trace_avr tests/avr/timing/.pio/build/megaatmega2560/firmware.elf --frame-waits
```

The host demo-selection test additionally simulates two frames of drawing and verifies a four-frame total animation phase, then simulates a five-frame drawing overrun and verifies that no extra wait is added. Unlike the AVR fixture, this check exercises the actual Christmas animation's placement of its initial frame snapshot and not the implementation of the wait itself.

## Capture delay

The real firmware runs for **7000 ms** before VCD recording starts. The runner selects the static checkerboard on startup. The delay is configurable:

```sh
SCENE_PIN=4 CAPTURE_DELAY_MS=1000 CAPTURE_SCENE=quadrants tests/avr/run.sh
```

VCD timestamps are relative to the start of the delayed capture, not to reset.

## Scene selection pins

The simulator drives the scene selection pins directly. Set `SCENE_PIN` to the 3-bit scene value (0–7) matching the pin table in the main README:

```sh
SCENE_PIN=3 CAPTURE_SCENE=checkerboard CAPTURE_DELAY_MS=1000 tests/avr/run.sh
SCENE_PIN=4 CAPTURE_SCENE=quadrants CAPTURE_DELAY_MS=1000 tests/avr/run.sh
SCENE_PIN=1 CAPTURE_SCENE=border CAPTURE_DELAY_MS=1000 tests/avr/run.sh
SCENE_PIN=2 CAPTURE_SCENE=diagonal CAPTURE_DELAY_MS=1000 tests/avr/run.sh
SCENE_PIN=5 CAPTURE_SCENE=noise CAPTURE_DELAY_MS=1000 tests/avr/run.sh
```

`SCENE_PIN=3` is the runner default. Values 1–5 select static scenes. Leaving the pins open (`SCENE_PIN=0`) runs the Christmas animation, which has no static reference frame. Values 6 and 7 run the test pattern loop. Allow enough `CAPTURE_DELAY_MS` for the one-time drawing operation to finish while display interrupts are running. For quadrants, 500 ms was observed to capture a partially drawn image, while 1000 ms produced a complete image. The examples use 1000 ms as a starting point for all selected scenes; increase it if needed. The tracer configures persistent external low levels for grounded inputs and checks the simulated port direction and pin values before reporting success.

## Output

The test writes these files under `tests/avr/out/`:

| File | Contents |
| --- | --- |
| `waveforms.vcd` | Raw simulated signal transitions for three frame periods |
| `waveforms-frame.png` | Four traces over the complete capture |
| `waveforms-line.png` | A 54 µs active-scanline window selected for the most pixel edges |
| `frame-comparison.png` | Decoded frame beside the expected scene, with error counts; multiple frames use `frame-comparison-N.png` |

## Frame regression

VSYNC rising edges establish the frame intervals. The decoder validates every HSYNC period against 54 µs and every VSYNC frame period against 19.968 ms, then skips the first HSYNC after each VSYNC and decodes the next 300 scanlines, regardless of pixel content. Every complete VSYNC interval is validated; the partial intervals at the ends of the capture are excluded. Three frame periods ensure a full interval even when the initial sync state is unknown. The tracer records the current levels of already configured output pins when capture begins, so a pin that stays constant is not incorrectly left unknown. Uninitialized pins remain unknown.

HSYNC timestamps can be delayed by up to four CPU cycles because simavr records timer events at instruction boundaries. The decoder uses one fixed 864-cycle horizontal grid anchored to the earliest observed HSYNC phase, and rejects edges outside that grid's four-cycle window (plus one VCD tick for quantization). VIDEO and INTENSITY are sampled at the centers of the firmware's 3-cycle pixel slots, starting at cycle 136 on that grid, and the two emissions of each framebuffer row are paired. The test fails if repeated rows differ, any of the 64,800 emitted pixels differs from `CAPTURE_SCENE`, or any active-frame pixel is unknown (`x` or `z`). Unknown pixels are magenta in the comparison image. The expected scene defaults to `checkerboard`; supported values are `border`, `diagonal`, `checkerboard`, `quadrants`, and `noise` (the selected scene uses a reproducible 16-bit LFSR pattern). Waveform rendering remains enabled alongside this regression check.

Synthetic tests cover synchronization periods, HSYNC timestamp jitter, actual video jitter, accumulated timing drift, multiple complete frames, corrupt or black scanlines, unknown pixels, and wrong-scene rejection. A host C++ harness drives all eight selection values through the actual demo loop and compares the static scenes against the decoder's expectations:

```sh
python3 -m unittest discover -s tests/avr -p 'test_*.py' -v
```

On this PORTB pinout, simavr's GPIO model can expose PORTB latch writes as spurious transitions on PB5 even while Timer 1 owns OC1A. VSYNC is therefore traced from the Timer 1 channel A compare-output IRQ rather than the GPIO pin IRQ. Its initial level also comes from the timer IRQ, never the PORTB latch. The tracer checks that PB5 is configured as an output. HSYNC and pixel data still come from the simulated GPIO pins. This preserves the decoder's existing timing and pixel assertions, but physical PB5 waveform validation requires an oscilloscope.

The captured signals are:

| Signal | ATmega2560 pin |
| --- | --- |
| `VSYNC_PB5` | `PB5`, Arduino pin 11 (Timer 1 OC1A IRQ) |
| `HSYNC_PH6` | `PH6`, Arduino pin 9 |
| `VIDEO_PB7` | `PB7`, Arduino pin 13 |
| `INTENSITY_PB6` | `PB6`, Arduino pin 12 |

## Requirements

Requirements are PlatformIO, host C and C++ compilers, Python 3, and simavr with its development headers and library. The PNG renderer uses only the Python standard library. The default simulator compile flags are `-I/usr/include/simavr` and `-lsimavr`; set `SIMAVR_CFLAGS` and `SIMAVR_LIBS` when simavr is installed elsewhere. `PIO`, `CC`, and `CXX` can also be overridden.
