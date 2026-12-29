# MDA

MDA is a fixed-timing, 2bpp graphics library for driving an MDA monitor from an ATmega2560. The video waveform is produced by interrupt-driven assembly with a fixed instruction schedule. Resolution, pixel format, borders, and delay counts are deliberately not configurable.

## Fixed format

| Property | Value |
| --- | ---: |
| Native MDA resolution | 720×350 pixels |
| Visible framebuffer | 216×150 pixels |
| Pixel format | 2 bits per pixel, four values |
| Row size | 54 bytes |
| Framebuffer size | 8,100 bytes |
| Output rows per framebuffer row | 2 |
| Active output lines | 300 (out of 350) |
| Microcontroller | ATmega2560 at 16 MHz |

These values are coupled to the assembly instruction sequence and timer setup. They must be treated as one fixed timing recipe.

## Controller and monitor connections

| ATmega2560 resource | Function |
| --- | --- |
| Timer 0 | Scanline dejitter reference |
| Timer 1 | Frame synchronization and frame counter |
| Timer 2 | Line synchronization and scanline interrupt |

The official MDA interface uses a DE-9 female socket on the adapter and a DE-9 male plug on the monitor cable. Wire the external monitor-cable plug according to its marked contact numbers:

| DE-9 pin | Official MDA signal | ATmega2560 connection |
| --- | --- | --- |
| 1 | Ground | `GND` |
| 2 | Ground | `GND` |
| 3 | Not connected | Leave unconnected |
| 4 | Not connected | Leave unconnected |
| 5 | Not connected | Leave unconnected |
| 6 | Intensity (`+I`) | Pin 12 (`PB6`), pixel bit 0 |
| 7 | Video (`+VIDEO`) | Pin 13 (`PB7`), pixel bit 1 |
| 8 | Horizontal sync (`+HSYNC`) | Pin 9 (`PH6`, `OC2B`) |
| 9 | Vertical sync (`-VSYNC`) | Pin 11 (`PB5`, `OC1A`) |

### Logical wiring

![Arduino Mega 2560 single-header MDA wiring diagram showing the DE-9 socket and three scene switches](docs/wiring-single-header.svg)

The socket inset shows the female connector from its mating face, not the solder side. Verify the marked contact numbers on the actual connector before soldering. See the [Arduino Mega 2560 pinout](https://docs.arduino.cc/resources/pinouts/A000067-full-pinout.pdf) for header identification.

### Physical wiring

![Physical wiring view of the Arduino Mega 2560 Rev3 board, three-position DIP switch and DE-9 female socket](docs/wiring-physical.svg)

The physical drawing uses the header beside the USB connector and shows the DE-9 female socket from the **solder side** (opposite the mating-face view above).

Board artwork adapted from the [Fritzing Arduino Mega 2560 Rev3 breadboard part](https://github.com/fritzing/fritzing-parts/blob/master/svg/core/breadboard/Arduino_MEGA_2560-Rev3_breadboard.svg). The physical wiring illustration is licensed under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).

Connect both ground pins to the controller ground. Pixel values 0–3 therefore select black, dark, normal, and bright on monitors that support all four MDA intensity levels. (Original MDA monitors only support three intensity levels.) 

MDA uses digital TTL signals. Use this wiring with a 5 V ATmega2560 board and a monitor with a compatible MDA/Hercules TTL input. Confirm the monitor’s pinout, signal levels, and sync requirements before connecting it. Other DE-9 monitors and VGA adapters may use different signals.

With the CRT disconnected, use an oscilloscope to verify the sync frequencies and polarities at the DE-9 socket against the monitor’s requirements. The firmware generates positive HSYNC at about 18.519 kHz and negative VSYNC at about 50.080 Hz. The IBM 5151 specifies 18.432 kHz horizontal sync and relies on that input to drive horizontal deflection. An incorrect sync signal can damage it. Confirm that your monitor accepts the generated timing before connecting it. Work only on the external video cable and never open the CRT. See the [IBM 5151 hardware reference](https://retrotechwiki.com/IBM_Options_and_Adapters_-_IBM_Monochrome_Display) and the [Centre for Computing History’s IBM 5151 notes](https://www.computinghistory.org.uk/det/39463/IBM-5151-Personal-Computer-Display/).

Pinout references: [Monochrome Display Adapter Notes](https://www.seasip.info/VintagePC/mda.html) and [IBM MDA/CGA/EGA pin assignments](https://www.minuszerodegrees.net/mda_cga_ega/mda_cga_ega.htm).

## Scene selection

Leave pins 8, 20 and 21 open for the default animation. A tabby walks around a Christmas tree with twinkling lights, passing behind the branches on the far side. Ground one or more pins to select a test pattern or a demo loop.

![Green monochrome preview of the Christmas cat demo](docs/christmas-cat.gif)

The preview above is rendered from the framebuffer; the video shows the same demo running on the actual ATmega2560 and MDA monitor.

[![Video of the Christmas cat demo running on the ATmega2560 and MDA monitor](docs/xmas-cat-video.jpg)](https://youtu.be/2QCXk_SBCTI)

| Arduino pin | ATmega2560 port | Scene bit |
| --- | --- | --- |
| 8 | `PH5` | bit 0 |
| 20 | `PD1` | bit 1 |
| 21 | `PD0` | bit 2 |

All three pins use the internal pull-up resistor. A pin reads LOW when closed to `GND` and HIGH when open. Patterns 1–5 remain static until the selection changes.

| Bit 2 (pin 21) | Bit 1 (pin 20) | Bit 0 (pin 8) | Scene |
| --- | --- | --- | --- |
| open | open | open | Christmas cat animation (default) |
| open | open | closed | Border grid |
| open | closed | open | Diagonal |
| open | closed | closed | Checkerboard |
| closed | open | open | Four quadrants |
| closed | open | closed | Random noise |
| closed | closed | open | Test pattern loop |
| closed | closed | closed | Test pattern loop |

## Build

```sh
pio run
```

The reference build uses PlatformIO's Atmel AVR platform 5.3.0 and GCC 7.3.0 with the project's existing optimization and link-time optimization settings.

## AVR simulator test

```sh
tests/avr/run.sh
```

This builds and runs the same hardware firmware in simavr, including the computed dejitter jump. It also runs a separate AVR firmware that checks the frame-wait API with the real timer interrupts. After a 7000 ms pre-capture delay, it captures the demo's checkerboard scene, renders the simulated sync and pixel output pins as VCD and PNG waveforms, and decodes complete frames for synchronization and pixel-level regression checks plus a human-readable comparison PNG. See [the simulator test documentation](tests/avr/README.md) for requirements, delay configuration, output files, and rendered examples.

## API

```cpp
#include <Arduino.h>
#include <MDA.h>

MDA display;

void setup() {
  display.begin();
  display.clear(0);
  display.putpixel(0, 0, 3);
  display.fillrect(8, 8, 32, 16, 1);
}

void loop() {
}
```

The API provides packed and unpacked pixel access, framebuffer clear and copy, rectangle filling, frame-based time functions, and delay routines. Pixel coordinates and color values must stay within the fixed format.

`MDA::begin()` reconfigures Timers 0, 1, and 2. `MDA::end()` stops them but does not restore their previous configuration. The normal Arduino timebase is unavailable during display operation. For elapsed time, take the difference between two `MDA::frameCount()` readings and use 19.968 ms per frame at 16 MHz. `MDA::millis()` and `MDA::micros()` currently advance by 16 ms and 16,000 µs per frame, respectively, and underreport elapsed time by about 20%. Blocking delays require the frame timer started by `MDA::begin()` and enabled interrupts. Do not call them from an interrupt handler, with interrupts disabled, before `begin()`, or after `end()`; a wait for a future frame cannot complete in those conditions.

`delay(msec)` converts positive milliseconds to whole 19.968 ms frames, rounding up. `delayFrames(frames)` waits for an explicit number of frame-counter advances, while `waitFramesSince(start, frames)` includes work performed since a `frameCount()` snapshot in the same budget. Relative waits can vary by one frame depending on where they begin within a frame.

## Documentation

- [Fixed timing recipe](docs/timing-recipe.md)

Any change to the scanline or frame interrupt handlers requires a new machine-code comparison and physical-monitor validation.

## Credits

MDA is derived from the **[VGAX](https://github.com/smaffer/vgax)** library by **Sandro Maffiodo** (Copyright (C) 2014, [smaffer@gmail.com](mailto:smaffer@gmail.com), [sandromaffiodo.com](http://www.sandromaffiodo.com)).

### AI contributors

- **Implementation** — GPT Sol 6.2 and Mistral 5
- **Christmas artwork** — GPT Astra

> **License note:** The upstream [VGAX](https://github.com/smaffer/vgax) and [VGAXUA](https://github.com/smaffer/vgaxua) repositories do not include an explicit open-source license file — only copyright notices. All rights to the original code remain with their respective authors.
