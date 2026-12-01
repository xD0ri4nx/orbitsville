"""Regression coverage for CAMRAS bands with negotiated audio rates."""
import unittest

from shared.websdr import AudioDecoder, RATE


class ReceiverRateTest(unittest.TestCase):
    def test_fragmentation_preserves_samples_and_timebase(self):
        for rate in (RATE, 7682, 8333):
            with self.subTest(rate=rate):
                header = b"\x81" + rate.to_bytes(2, "big")
                # Absolute A-law records, 128 samples per record.
                records = [b"\x80" + bytes(range(i, i + 128)) for i in range(100)]
                continuous = AudioDecoder().decode(header + b"".join(records))
                decoder = AudioDecoder()
                decoder.decode(header)
                fragmented = b"".join(decoder.decode(record) for record in records)
                self.assertEqual(fragmented, continuous)
                self.assertAlmostEqual(len(fragmented)/2, 12800*RATE/rate, delta=1)
