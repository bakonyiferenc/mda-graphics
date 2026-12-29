#!/usr/bin/env python3
import argparse
import bisect
import re
import statistics
import struct
import zlib
from collections import defaultdict
from pathlib import Path

SIGNALS = ("VSYNC_PB5", "HSYNC_PH6", "VIDEO_PB7", "INTENSITY_PB6")
COLORS = {
    "VSYNC_PB5": (80, 200, 255),
    "HSYNC_PH6": (255, 210, 80),
    "VIDEO_PB7": (80, 230, 140),
    "INTENSITY_PB6": (255, 110, 180),
}
BACKGROUND = (7, 11, 17)
PANEL = (12, 19, 27)
GRID = (35, 48, 60)
TEXT = (210, 220, 225)
MUTED = (130, 150, 160)
FONT = {
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x12, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F),
    "3": (0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    " ": (0, 0, 0, 0, 0, 0, 0),
    "-": (0, 0, 0, 0x1F, 0, 0, 0),
    "_": (0, 0, 0, 0, 0, 0, 0x1F),
    ".": (0, 0, 0, 0, 0, 0x0C, 0x0C),
    ":": (0, 0x0C, 0x0C, 0, 0x0C, 0x0C, 0),
    "/": (0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10),
}


def parse_vcd(path):
    text = path.read_text()
    match = re.search(r"\$timescale\s+([0-9.]+)\s*(ms|us|ns|ps|fs|s)\s+\$end", text)
    if not match:
        raise ValueError("missing VCD timescale")
    factors = {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1.0, "ps": 1e-3, "fs": 1e-6}
    tick_ns = float(match.group(1)) * factors[match.group(2)]
    identifiers = {}
    changes = defaultdict(list)
    timestamp = 0
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("$var"):
            parts = line.split()
            identifiers[parts[3]] = parts[4]
        elif line.startswith("#"):
            timestamp = int(line[1:])
        elif line and line[0] in "01xXzZ" and line[1:] in identifiers:
            changes[identifiers[line[1:]]].append((timestamp, line[0].lower()))
    missing = [name for name in SIGNALS if name not in changes]
    if missing:
        raise ValueError("missing VCD signals: " + ", ".join(missing))
    end = max(timestamp, max(t for name in SIGNALS for t, _ in changes[name]))
    return changes, tick_ns, end


def binary_changes(changes, name):
    return [(t, value) for t, value in changes[name] if value in "01"]


def rising_edges(changes, name):
    entries = binary_changes(changes, name)
    return [t for (previous_t, previous), (t, value) in zip(entries, entries[1:])
            if previous == "0" and value == "1"]


def select_line(changes):
    edges = rising_edges(changes, "HSYNC_PH6")
    if len(edges) < 2:
        raise ValueError("not enough HSYNC rising edges")
    periods = [b - a for a, b in zip(edges, edges[1:]) if b > a]
    period = round(statistics.median(periods))
    # Index binary pixel events once; each candidate line then needs only
    # two searches instead of rescanning the entire capture.
    pixel_times = sorted(t for name in ("VIDEO_PB7", "INTENSITY_PB6")
                         for t, value in changes[name] if value in ("0", "1"))
    best_start = edges[0]
    best_score = -1
    for start in edges:
        end = start + period
        score = bisect.bisect_left(pixel_times, end) - bisect.bisect_left(pixel_times, start)
        if score > best_score:
            best_start = start
            best_score = score
    return best_start, best_start + period, best_score


def sample_signal(entries, start, end, columns):
    samples = []
    index = 0
    value = "x"
    span = end - start
    for column in range(columns):
        t0 = start + span * column / columns
        t1 = start + span * (column + 1) / columns
        while index < len(entries) and entries[index][0] <= t0:
            value = entries[index][1]
            index += 1
        values = {value}
        lookahead = index
        while lookahead < len(entries) and entries[lookahead][0] < t1:
            values.add(entries[lookahead][1])
            lookahead += 1
        samples.append(values)
    return samples


class Canvas:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.pixels = bytearray(BACKGROUND * (width * height))

    def rectangle(self, x0, y0, x1, y1, color):
        x0 = max(0, min(self.width, int(x0)))
        x1 = max(0, min(self.width, int(x1)))
        y0 = max(0, min(self.height, int(y0)))
        y1 = max(0, min(self.height, int(y1)))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        for y in range(y0, y1):
            offset = (y * self.width + x0) * 3
            self.pixels[offset:offset + len(row)] = row

    def text(self, x, y, value, color=TEXT, scale=2):
        for character in value.upper():
            glyph = FONT.get(character, FONT[" "])
            for row, bits in enumerate(glyph):
                for column in range(5):
                    if bits & (1 << (4 - column)):
                        self.rectangle(x + column * scale, y + row * scale,
                                       x + (column + 1) * scale, y + (row + 1) * scale, color)
            x += 6 * scale


def png_chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path, canvas):
    raw = bytearray()
    row_size = canvas.width * 3
    for y in range(canvas.height):
        raw.append(0)
        start = y * row_size
        raw += canvas.pixels[start:start + row_size]
    header = struct.pack(">IIBBBBB", canvas.width, canvas.height, 8, 2, 0, 0, 0)
    with path.open("wb") as output:
        output.write(b"\x89PNG\r\n\x1a\n")
        output.write(png_chunk(b"IHDR", header))
        output.write(png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
        output.write(png_chunk(b"IEND", b""))


def format_duration(ticks, tick_ns):
    seconds = ticks * tick_ns * 1e-9
    if abs(seconds) >= 0.001:
        return f"{seconds * 1e3:.2f} MS"
    return f"{seconds * 1e6:.2f} US"


def render_waveforms(path, changes, tick_ns, start, end, title, subtitle):
    width = 1800
    left = 210
    right = 40
    top = 94
    row_height = 96
    bottom = 74
    plot_width = width - left - right
    height = top + row_height * len(SIGNALS) + bottom
    canvas = Canvas(width, height)
    canvas.text(20, 18, title, scale=2)
    canvas.text(20, 48, subtitle, color=MUTED, scale=2)
    for division in range(7):
        x = left + round(plot_width * division / 6)
        canvas.rectangle(x, top - 8, x + 1, top + row_height * len(SIGNALS), GRID)
        label = format_duration((end - start) * division / 6, tick_ns)
        canvas.text(x - 24, height - 42, label, color=MUTED, scale=1)
    for index, name in enumerate(SIGNALS):
        row_top = top + index * row_height
        high_y = row_top + 18
        low_y = row_top + 66
        canvas.rectangle(left, row_top, width - right, row_top + row_height - 4,
                         PANEL if index % 2 == 0 else BACKGROUND)
        canvas.rectangle(left, high_y, width - right, high_y + 1, GRID)
        canvas.rectangle(left, low_y, width - right, low_y + 1, GRID)
        canvas.text(18, row_top + 26, name, color=COLORS[name], scale=2)
        entries = sorted(changes[name])
        samples = sample_signal(entries, start, end, plot_width)
        color = COLORS[name]
        for column, values in enumerate(samples):
            x = left + column
            high = "1" in values
            low = "0" in values or "x" in values or "z" in values
            if high:
                canvas.rectangle(x, high_y - 1, x + 1, high_y + 2, color)
            if low:
                canvas.rectangle(x, low_y - 1, x + 1, low_y + 2, color)
            if high and low:
                canvas.rectangle(x, high_y, x + 1, low_y + 1, color)
    canvas.text(left, height - 20, "TIME FROM WINDOW START", color=MUTED, scale=1)
    write_png(path, canvas)


def main():
    parser = argparse.ArgumentParser(description="Render simulated MDA pin VCD waveforms as PNGs")
    parser.add_argument("vcd", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    changes, tick_ns, end = parse_vcd(args.vcd)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    frame_path = args.output_dir / "waveforms-frame.png"
    render_waveforms(frame_path, changes, tick_ns, 0, end,
                     "MDA AVR SIMULATOR - FRAME CAPTURE",
                     "SIMULATED OUTPUT PINS")
    line_start, line_end, score = select_line(changes)
    line_path = args.output_dir / "waveforms-line.png"
    render_waveforms(line_path, changes, tick_ns, line_start, line_end,
                     "MDA AVR SIMULATOR - ACTIVE SCANLINE",
                     f"START {format_duration(line_start, tick_ns)} / {score} PIXEL EDGES")
    print(f"{args.vcd} -> {frame_path}")
    print(f"{args.vcd} -> {line_path}")


if __name__ == "__main__":
    main()
