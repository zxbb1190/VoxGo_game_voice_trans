import unittest

from voxgo.runtime.work_items import VisibleSubtitleLatency


class VisibleSubtitleLatencyTests(unittest.TestCase):
    def test_only_first_paint_with_a_measured_voice_end_contributes(self):
        latency = VisibleSubtitleLatency()
        latency.await_paint("unknown", 0)
        self.assertIsNone(latency.painted("unknown", 40))
        for i in range(140):
            latency.await_paint(str(i), 50)
        self.assertEqual(len(latency.pending), 128)
        self.assertIsNone(latency.painted("0", 51))
        for i in range(12, 140):
            self.assertEqual(latency.painted(str(i), 50+i/1000), i)
        self.assertIsNone(latency.painted("139", 55))
        self.assertEqual(latency.summary(), {"voice_to_paint_ms": 139, "voice_to_paint_count": 128,
            "voice_to_paint_p50_ms": 76, "voice_to_paint_p95_ms": 133})
