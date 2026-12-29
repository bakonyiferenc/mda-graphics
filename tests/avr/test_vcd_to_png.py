import unittest

import vcd_to_png as waveform


def capture(video=(), intensity=()):
    return {
        "HSYNC_PH6": [(0, "0"), (10, "1"), (15, "0"), (20, "1"),
                      (25, "0"), (30, "1")],
        "VIDEO_PB7": list(video),
        "INTENSITY_PB6": list(intensity),
    }


class SelectLineTests(unittest.TestCase):
    def test_selects_busiest_window(self):
        changes = capture(video=[(11, "1"), (20, "0"), (21, "1"), (30, "0")],
                          intensity=[(20, "1"), (22, "x"), (23, "z")])
        # Include the left endpoint and both pins at the same timestamp;
        # exclude unknown events and the right endpoint.
        self.assertEqual(waveform.select_line(changes), (20, 30, 3))

    def test_tied_windows_choose_first(self):
        changes = capture(video=[(10, "1"), (20, "0"), (30, "1")])
        self.assertEqual(waveform.select_line(changes), (10, 20, 1))

    def test_no_pixel_events_choose_first(self):
        self.assertEqual(waveform.select_line(capture()), (10, 20, 0))

    def test_missing_sync_edges_fail(self):
        changes = capture()
        changes["HSYNC_PH6"] = [(0, "0"), (10, "1")]
        with self.assertRaisesRegex(ValueError, "not enough HSYNC"):
            waveform.select_line(changes)


if __name__ == "__main__":
    unittest.main()
