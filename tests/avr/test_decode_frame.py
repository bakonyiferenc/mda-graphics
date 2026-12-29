import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decode_frame as decoder

TICK_NS = 10
LINES_PER_FRAME = 370


def synthetic_capture(frames=1, hsync_us=54.0, vsync_period_us=19968.0,
                      unknown_vsync=False, unknown_pixel_value=None,
                      corrupt_second_frame=False, scene="checkerboard", blank_first_line=False,
                      hsync_jitter=False, video_jitter=False):
    changes = {name: [] for name in
               ("VSYNC_PB5", "HSYNC_PH6", "VIDEO_PB7", "INTENSITY_PB6")}
    line_period = round(hsync_us * 1000 / TICK_NS)
    line_times = [index * line_period for index in range(frames * LINES_PER_FRAME + 1)]
    changes["HSYNC_PH6"].append((0, "0"))
    for index, start in enumerate(line_times):
        if hsync_jitter:
            start += round((index % 5) * decoder.CYCLE_NS / TICK_NS)
        if index == 0:
            changes["HSYNC_PH6"].append((start, "1"))
        else:
            changes["HSYNC_PH6"].extend(((start - 1, "0"), (start, "1")))
    if unknown_vsync:
        changes["VSYNC_PB5"].append((0, "x"))
    else:
        changes["VSYNC_PB5"].append((0, "0"))
        for frame in range(frames + 1):
            boundary = round(frame * vsync_period_us * 1000 / TICK_NS)
            if boundary == 0:
                changes["VSYNC_PB5"].append((boundary, "1"))
            else:
                changes["VSYNC_PB5"].extend(((boundary - 1000, "0"), (boundary, "1")))
    # Each frame begins at its own VSYNC boundary; line clocks are not locked.
    active_starts = [
        round(frame * vsync_period_us * 1000 / TICK_NS) // line_period + 2
        for frame in range(frames)
    ]
    changes["VIDEO_PB7"].append((0, "0"))
    changes["INTENSITY_PB6"].append((0, "0"))
    for line_index, line_start in enumerate(line_times):
        changes["VIDEO_PB7"].append((line_start, "0"))
        changes["INTENSITY_PB6"].append((line_start, "0"))
        frame_start = next((start for start in active_starts
                            if start <= line_index < start + 300), None)
        if frame_start is None:
            continue
        y = (line_index - frame_start) // 2
        if blank_first_line and line_index == active_starts[0] + 10:
            continue
        previous_video = 0
        previous_intensity = 0
        for x in range(decoder.WIDTH):
            value = ((x + y) % 4 if scene == "checkerboard"
                     else y % 4 if scene == "diagonal" and x == y
                     else 0)
            video = (value >> 1) & 1
            intensity = value & 1
            video_delay = 8 if video_jitter and line_index % 2 else 0
            timestamp = line_start + round(
                (video_delay + decoder.SAMPLE_OFFSET_CYCLES + decoder.PIXEL_CYCLES * x)
                * decoder.CYCLE_NS / TICK_NS)
            if x == 0 or video != previous_video:
                changes["VIDEO_PB7"].append((timestamp, str(video)))
            if x == 0 or intensity != previous_intensity:
                changes["INTENSITY_PB6"].append((timestamp, str(intensity)))
            previous_video = video
            previous_intensity = intensity
    if unknown_pixel_value is not None:
        line_start = line_times[active_starts[0]]
        timestamp = line_start + round(
            (decoder.SAMPLE_OFFSET_CYCLES + decoder.PIXEL_CYCLES)
            * decoder.CYCLE_NS / TICK_NS) + 1
        changes["VIDEO_PB7"].append((timestamp, unknown_pixel_value))
    if corrupt_second_frame and frames > 1:
        line_start = line_times[active_starts[1]]
        timestamp = line_start + round(decoder.SAMPLE_OFFSET_CYCLES * decoder.CYCLE_NS / TICK_NS)
        changes["VIDEO_PB7"].append((timestamp, "1"))
    for entries in changes.values():
        entries.sort(key=lambda entry: entry[0])
    return changes, TICK_NS


class DecoderTests(unittest.TestCase):
    def test_checkerboard_frame_passes(self):
        changes, tick_ns = synthetic_capture()
        frames, capture_unknowns = decoder.decode_frames(changes, tick_ns)
        self.assertEqual(len(frames), 1)
        self.assertEqual(capture_unknowns, 0)
        self.assertEqual(frames[0]["repeated_errors"], 0)
        self.assertEqual(decoder.scene_mismatches(frames[0]["rows"], "checkerboard"), 0)

    def test_two_complete_frames_are_accepted_and_validated(self):
        changes, tick_ns = synthetic_capture(frames=2)
        frames, capture_unknowns = decoder.decode_frames(changes, tick_ns)
        self.assertEqual(len(frames), 2)
        self.assertEqual(capture_unknowns, 0)
        for frame in frames:
            self.assertEqual(frame["repeated_errors"], 0)
            self.assertEqual(decoder.scene_mismatches(frame["rows"], "checkerboard"), 0)

    def test_second_frame_is_not_ignored(self):
        changes, tick_ns = synthetic_capture(frames=2, corrupt_second_frame=True)
        frames, _ = decoder.decode_frames(changes, tick_ns)
        self.assertEqual(len(frames), 2)
        self.assertEqual(decoder.scene_mismatches(frames[0]["rows"], "checkerboard"), 0)
        self.assertGreater(decoder.scene_mismatches(frames[1]["rows"], "checkerboard"), 0)

    def test_diagonal_with_black_rows_passes(self):
        changes, tick_ns = synthetic_capture(scene="diagonal")
        frames, unknowns = decoder.decode_frames(changes, tick_ns)
        self.assertEqual(len(frames), 1)
        self.assertEqual(unknowns, 0)
        self.assertEqual(frames[0]["repeated_errors"], 0)
        self.assertEqual(decoder.scene_mismatches(frames[0]["rows"], "diagonal"), 0)

    def test_black_frame_is_decoded_not_discarded(self):
        changes, tick_ns = synthetic_capture(scene="black")
        frames, _ = decoder.decode_frames(changes, tick_ns)
        self.assertEqual(len(frames), 1)
        self.assertEqual(decoder.scene_mismatches(frames[0]["rows"], "checkerboard"), 48600)

    def test_missing_line_in_first_frame_cannot_be_ignored(self):
        changes, tick_ns = synthetic_capture(frames=2, blank_first_line=True)
        frames, _ = decoder.decode_frames(changes, tick_ns)
        self.assertEqual(len(frames), 2)
        self.assertGreater(decoder.scene_mismatches(frames[0]["rows"], "checkerboard"), 0)
        self.assertEqual(decoder.scene_mismatches(frames[1]["rows"], "checkerboard"), 0)

    def test_checkerboard_does_not_pass_as_noise(self):
        changes, tick_ns = synthetic_capture()
        frames, _ = decoder.decode_frames(changes, tick_ns)
        self.assertGreater(decoder.scene_mismatches(frames[0]["rows"], "noise"), 0)

    def test_permanently_unknown_vsync_fails(self):
        changes, tick_ns = synthetic_capture(unknown_vsync=True)
        with self.assertRaisesRegex(ValueError, "VSYNC"):
            decoder.decode_frames(changes, tick_ns)

    def test_hsync_timestamp_jitter_does_not_shift_pixel_sampling(self):
        changes, tick_ns = synthetic_capture(hsync_jitter=True)
        frames, unknowns = decoder.decode_frames(changes, tick_ns)
        self.assertEqual(unknowns, 0)
        self.assertEqual(frames[0]["repeated_errors"], 0)
        self.assertEqual(decoder.scene_mismatches(frames[0]["rows"], "checkerboard"), 0)

    def test_actual_video_jitter_is_not_corrected_by_decoder(self):
        changes, tick_ns = synthetic_capture(hsync_jitter=True, video_jitter=True)
        frames, _ = decoder.decode_frames(changes, tick_ns)
        self.assertGreater(frames[0]["repeated_errors"], 0)
        self.assertGreater(decoder.scene_mismatches(frames[0]["rows"], "checkerboard"), 0)

    def test_accumulated_hsync_drift_fails(self):
        changes, tick_ns = synthetic_capture(hsync_us=54.01)
        with self.assertRaisesRegex(ValueError, "fixed horizontal timing grid"):
            decoder.decode_frames(changes, tick_ns)

    def test_incorrect_hsync_period_fails(self):
        changes, tick_ns = synthetic_capture(hsync_us=62.5)
        with self.assertRaisesRegex(ValueError, "HSYNC period"):
            decoder.decode_frames(changes, tick_ns)

    def test_incorrect_vsync_period_fails(self):
        changes, tick_ns = synthetic_capture(vsync_period_us=21000.0)
        with self.assertRaisesRegex(ValueError, "VSYNC period"):
            decoder.decode_frames(changes, tick_ns)

    def test_unknown_and_high_impedance_pixels_fail(self):
        for value in ("x", "z"):
            with self.subTest(value=value):
                changes, tick_ns = synthetic_capture(unknown_pixel_value=value)
                frames, capture_unknowns = decoder.decode_frames(changes, tick_ns)
                self.assertEqual(capture_unknowns, 1)
                self.assertEqual(frames[0]["unknown_pixels"], 1)
                self.assertGreater(decoder.scene_mismatches(frames[0]["rows"], "checkerboard"), 0)

    def test_initial_pin_snapshot_preserves_constant_level(self):
        # simavr emits x in dumpvars, followed by the observer snapshot.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snapshot.vcd"
            path.write_text(
                "$timescale 10ns $end\n"
                "$var wire 1 ! VSYNC_PB5 $end\n"
                "$var wire 1 # HSYNC_PH6 $end\n"
                "$var wire 1 % VIDEO_PB7 $end\n"
                "$var wire 1 & INTENSITY_PB6 $end\n"
                "$enddefinitions $end\n$dumpvars\nx!\nx#\nx%\nx&\n$end\n"
                "#0\n0!\n1#\n0%\n1&\n#10000\n0#\n"
            )
            changes, tick_ns, _ = decoder.waveform.parse_vcd(path)
        pin_decoder = decoder.PinDecoder(changes, tick_ns)
        self.assertEqual(pin_decoder.sample_line(0), [1] * decoder.WIDTH)

    def test_missing_pixel_history_is_unknown(self):
        changes = {"VIDEO_PB7": [], "INTENSITY_PB6": [(0, "0")]}
        pin_decoder = decoder.PinDecoder(changes, TICK_NS)
        self.assertEqual(pin_decoder.value("VIDEO_PB7", 100), "x")
        self.assertTrue(all(value is None for value in pin_decoder.sample_line(0)))


if __name__ == "__main__":
    unittest.main()
