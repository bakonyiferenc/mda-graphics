#!/usr/bin/env python3
import argparse
import bisect
from pathlib import Path

import vcd_to_png as waveform

WIDTH = 216
HEIGHT = 150
OUTPUT_LINES = 300
SKIP_LINES = 1
PIXEL_CYCLES = 3
SAMPLE_OFFSET_CYCLES = 136
SAMPLE_PHASE_CYCLES = 1.5
CYCLE_NS = 62.5
LINE_CYCLES = 864
HSYNC_PERIOD_US = LINE_CYCLES * CYCLE_NS / 1000
HSYNC_TOLERANCE_US = 0.25
VSYNC_PERIOD_US = 19968.0
VSYNC_TOLERANCE_US = 50.0
PALETTE = ((0, 0, 0), (0, 85, 0), (0, 170, 0), (0, 255, 0))
UNKNOWN_COLOR = (255, 0, 255)


class PinDecoder:
    def __init__(self, changes, tick_ns):
        self.tick_ns = tick_ns
        self.series = {}
        for name in ("VIDEO_PB7", "INTENSITY_PB6"):
            entries = [(t, value) for t, value in changes[name] if value in "01xz"]
            self.series[name] = ([t for t, _ in entries], [value for _, value in entries])

    def value(self, name, timestamp):
        times, values = self.series[name]
        index = bisect.bisect_right(times, timestamp) - 1
        return "x" if index < 0 else values[index]

    def sample_line(self, line_start):
        row = []
        for x in range(WIDTH):
            cycles = SAMPLE_OFFSET_CYCLES + SAMPLE_PHASE_CYCLES + PIXEL_CYCLES * x
            timestamp = line_start + cycles * CYCLE_NS / self.tick_ns
            video = self.value("VIDEO_PB7", timestamp)
            intensity = self.value("INTENSITY_PB6", timestamp)
            if video not in ("0", "1") or intensity not in ("0", "1"):
                row.append(None)
            else:
                row.append((int(video) << 1) | int(intensity))
        return row


def count_unknown(rows):
    return sum(value is None for row in rows for value in row)


def validate_synchronization(changes, tick_ns):
    hsync_lines = waveform.rising_edges(changes, "HSYNC_PH6")
    if len(hsync_lines) < 2:
        raise ValueError("HSYNC has fewer than two known rising edges")
    for previous, current in zip(hsync_lines, hsync_lines[1:]):
        period_us = (current - previous) * tick_ns / 1000
        if abs(period_us - HSYNC_PERIOD_US) > HSYNC_TOLERANCE_US:
            raise ValueError(f"HSYNC period {period_us:.3f} us is outside 54 us +/- {HSYNC_TOLERANCE_US} us")
    vsync_rises = waveform.rising_edges(changes, "VSYNC_PB5")
    if len(vsync_rises) < 2:
        raise ValueError("VSYNC has fewer than two known rising edges")
    for previous, current in zip(vsync_rises, vsync_rises[1:]):
        period_us = (current - previous) * tick_ns / 1000
        if abs(period_us - VSYNC_PERIOD_US) > VSYNC_TOLERANCE_US:
            raise ValueError(f"VSYNC period {period_us:.3f} us is outside 19968 us +/- {VSYNC_TOLERANCE_US} us")
    return hsync_lines, vsync_rises


def decode_frames(changes, tick_ns):
    hsync_lines, vsync_rises = validate_synchronization(changes, tick_ns)
    # simavr timestamps hardware edges at instruction boundaries. Recover
    # one fixed timer grid from the earliest observed phase, rather than
    # shifting each pixel row according to the HSYNC timestamp jitter.
    line_period = LINE_CYCLES * CYCLE_NS / tick_ns
    origin = min(edge - index * line_period for index, edge in enumerate(hsync_lines))
    max_edge_delay = 4 * CYCLE_NS / tick_ns + 1  # allow one VCD tick of quantization
    if any(edge - (origin + index * line_period) > max_edge_delay
           for index, edge in enumerate(hsync_lines)):
        raise ValueError("HSYNC edges drift outside the fixed horizontal timing grid")
    decoder = PinDecoder(changes, tick_ns)
    frames = []
    for start, end in zip(vsync_rises, vsync_rises[1:]):
        # Timer 1 resets the row counter at VSYNC. Timer 2 skips one
        # scanline before emitting the 300 active lines. A coincident
        # HSYNC precedes the reset (Timer 2 has higher ISR priority).
        first = bisect.bisect_right(hsync_lines, start) + SKIP_LINES
        limit = bisect.bisect_left(hsync_lines, end)
        last = first + OUTPUT_LINES
        if last > limit:
            raise ValueError("complete VSYNC interval has too few active scanlines")
        selected = [decoder.sample_line(origin + index * line_period)
                    for index in range(first, last)]
        repeated_errors = sum(
            left != right
            for y in range(HEIGHT)
            for left, right in zip(selected[2 * y], selected[2 * y + 1])
        )
        frames.append({
            "rows": selected,
            "first_line": hsync_lines[first],
            "last_line": hsync_lines[last - 1],
            "repeated_errors": repeated_errors,
            "unknown_pixels": count_unknown(selected),
            "vsync_start": start,
            "vsync_end": end,
        })
    return frames, sum(frame["unknown_pixels"] for frame in frames)


def expected_row(scene, y):
    if scene == "checkerboard":
        return [(x + y) % 4 for x in range(WIDTH)]
    if scene == "quadrants":
        return [0 if x < WIDTH // 2 and y < HEIGHT // 2 else
                1 if x >= WIDTH // 2 and y < HEIGHT // 2 else
                2 if x < WIDTH // 2 else 3
                for x in range(WIDTH)]
    if scene == "border":
        row = [0] * WIDTH
        if y == 0:
            for x in range(WIDTH):
                row[x] = x % 2
        elif y == 16:
            for x in range(WIDTH):
                row[x] = 3
        elif y == 32:
            for x in range(WIDTH):
                row[x] = 1
        elif y == 64:
            for x in range(WIDTH):
                row[x] = 3
        elif y == HEIGHT - 1:
            for x in range(WIDTH):
                row[x] = x % 4
        if y < HEIGHT:
            for x, val in ((0, y % 2), (16, 3), (32, 1), (64, 3), (WIDTH - 1, y % 4)):
                row[x] = val
        return row
    if scene == "diagonal":
        row = [0] * WIDTH
        if y < HEIGHT:
            row[y] = y % 4
        return row
    raise ValueError(f"unknown scene: {scene}")


def expected_frame(scene):
    if scene != "noise":
        return [expected_row(scene, y) for y in range(HEIGHT)]
    # Match the specified fixed-seed LFSR, not the host's rand().
    state = 0xACE1
    rows = []
    for _ in range(HEIGHT):
        row = []
        for _ in range(WIDTH):
            state = (state >> 1) ^ (0xB400 if state & 1 else 0)
            row.append(state & 3)
        rows.append(row)
    return rows


def scene_mismatches(rows, scene):
    mismatches = 0
    for y, expected in enumerate(expected_frame(scene)):
        for line in rows[2 * y:2 * y + 2]:
            mismatches += sum(actual != expected_value
                              for actual, expected_value in zip(line, expected))
    return mismatches


def draw_image(canvas, rows, x0, y0, scale):
    for y, row in enumerate(rows):
        for x, value in enumerate(row):
            color = UNKNOWN_COLOR if value is None else PALETTE[value]
            canvas.rectangle(x0 + x * scale, y0 + y * scale,
                             x0 + (x + 1) * scale, y0 + (y + 1) * scale, color)


def write_comparison(path, frame, scene, scene_errors, frame_number, frame_count):
    scale = 3
    image_width = WIDTH * scale
    image_height = HEIGHT * scale
    margin = 30
    gap = 30
    top = 130
    width = margin * 2 + image_width * 2 + gap
    height = top + image_height + 70
    canvas = waveform.Canvas(width, height)
    canvas.text(20, 18, "MDA SIMULATED PIN FRAME DECODER", scale=2)
    subtitle = f"SCENE {scene} / FRAME {frame_number}/{frame_count} / {HEIGHT * WIDTH * 2} PIXELS"
    canvas.text(20, 48, subtitle, color=waveform.MUTED, scale=2)
    expected_x = margin + image_width + gap
    canvas.text(margin, 92, "DECODED FROM PINS", color=waveform.TEXT, scale=2)
    canvas.text(expected_x, 92, f"EXPECTED {scene}", color=waveform.TEXT, scale=2)
    decoded_rows = [frame["rows"][2 * y] for y in range(HEIGHT)]
    draw_image(canvas, decoded_rows, margin, top, scale)
    draw_image(canvas, expected_frame(scene), expected_x, top, scale)
    for x in (margin, expected_x):
        canvas.rectangle(x - 2, top - 2, x + image_width + 2, top, waveform.GRID)
        canvas.rectangle(x - 2, top + image_height, x + image_width + 2,
                         top + image_height + 2, waveform.GRID)
        canvas.rectangle(x - 2, top, x, top + image_height, waveform.GRID)
        canvas.rectangle(x + image_width, top, x + image_width + 2,
                         top + image_height, waveform.GRID)
    repeated_errors = frame["repeated_errors"]
    unknown_errors = frame["unknown_pixels"]
    result_color = (80, 230, 140) if repeated_errors == 0 and scene_errors == 0 and unknown_errors == 0 else (255, 90, 90)
    result = f"UNKNOWN {unknown_errors} / ROW ERRORS {repeated_errors} / SCENE ERRORS {scene_errors}"
    canvas.text(margin, height - 42, result, color=result_color, scale=2)
    waveform.write_png(path, canvas)


def main():
    parser = argparse.ArgumentParser(description="Decode and verify MDA frames from simulated pins")
    parser.add_argument("vcd", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--scene", choices=("border", "diagonal", "checkerboard", "quadrants", "noise"), default="checkerboard")
    args = parser.parse_args()
    changes, tick_ns, _ = waveform.parse_vcd(args.vcd)
    try:
        frames, capture_unknowns = decode_frames(changes, tick_ns)
    except ValueError as error:
        raise SystemExit(f"frame decode failed: {error}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    failed = capture_unknowns > 0
    frame_count = len(frames)
    for frame_number, frame in enumerate(frames, 1):
        scene_errors = scene_mismatches(frame["rows"], args.scene)
        failed = failed or frame["repeated_errors"] > 0 or frame["unknown_pixels"] > 0 or scene_errors > 0
        if frame_count == 1:
            output = args.output_dir / "frame-comparison.png"
        else:
            output = args.output_dir / f"frame-comparison-{frame_number}.png"
        write_comparison(output, frame, args.scene, scene_errors, frame_number, frame_count)
        print(f"Frame {frame_number}/{frame_count}: HSYNC {frame['first_line']}..{frame['last_line']} ticks")
        print(f"  VSYNC interval {frame['vsync_start']}..{frame['vsync_end']} ticks")
        print(f"  repeated-row mismatches: {frame['repeated_errors']}")
        print(f"  unknown pixels: {frame['unknown_pixels']}")
        print(f"  {args.scene} mismatches: {scene_errors} / {HEIGHT * WIDTH * 2}")
        print(f"  wrote {output}")
    print(f"Validated {frame_count} complete frame(s) within VSYNC boundaries")
    print(f"Unknown pixel samples in complete active frames: {capture_unknowns}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
