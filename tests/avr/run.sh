#!/bin/sh
set -e

export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "$0")/../.."

PIO="${PIO:-pio}"
CC="${CC:-cc}"
SIMAVR_CFLAGS="${SIMAVR_CFLAGS:--I/usr/include/simavr}"
SIMAVR_LIBS="${SIMAVR_LIBS:--lsimavr}"
CAPTURE_DELAY_MS="${CAPTURE_DELAY_MS:-7000}"
CAPTURE_SCENE="${CAPTURE_SCENE:-checkerboard}"
SCENE_PIN="${SCENE_PIN:-3}"

python3 -m unittest discover -s tests/avr -p 'test_*.py'

"$PIO" run -e megaatmega2560

mkdir -p tests/avr/out
$CC -std=c11 -Wall -Wextra $SIMAVR_CFLAGS \
  tests/avr/trace_avr.c -o tests/avr/out/trace_avr $SIMAVR_LIBS

"$PIO" run -d tests/avr/timing -e megaatmega2560
tests/avr/out/trace_avr \
  tests/avr/timing/.pio/build/megaatmega2560/firmware.elf --frame-waits

tests/avr/out/trace_avr \
  .pio/build/megaatmega2560/firmware.elf \
  tests/avr/out/waveforms.vcd \
  3 \
  "$CAPTURE_DELAY_MS" \
  "$SCENE_PIN"

python3 tests/avr/vcd_to_png.py \
  tests/avr/out/waveforms.vcd \
  tests/avr/out

python3 tests/avr/decode_frame.py \
  tests/avr/out/waveforms.vcd \
  tests/avr/out \
  --scene "$CAPTURE_SCENE"
