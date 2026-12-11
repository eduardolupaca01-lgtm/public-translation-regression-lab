import sys
import unittest
from pathlib import Path

WORKER = Path(__file__).resolve().parents[1] / "worker"
sys.path.insert(0, str(WORKER))

from siglus_live_protocol import (decode_request, decode_response, encode_request, encode_response, encode_cache_snapshot, decode_cache_snapshot)


class SiglusLiveProtocolTests(unittest.TestCase):
    def test_japanese_request_round_trip(self):
        sequence, text = decode_request(encode_request(17, "おはようございます。"))
        self.assertEqual((sequence, text), (17, "おはようございます。"))

    def test_english_and_placeholders_round_trip(self):
        source = r"Open the door \V[12] now."
        self.assertEqual(decode_request(encode_request(23, source)), (23, source))

    def test_translation_response_round_trip(self):
        self.assertEqual(decode_response(encode_response(41, 0, "Abre la puerta.")),
                         (41, 0, "Abre la puerta."))

    def test_rejected_response_has_no_payload(self):
        self.assertEqual(decode_response(encode_response(9, 1)), (9, 1, ""))

    def test_oversized_request_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "FRAME_TOO_LARGE"):
            encode_request(1, "x" * (16 * 1024 + 1))

    def test_truncated_request_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "REQUEST_TRUNCATED"):
            decode_request(b"\x01\x00")

    def test_mismatched_response_size_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "RESPONSE_SIZE_INVALID"):
            decode_response(encode_response(1, 0, "hola")[:-1])

    def test_warm_cache_snapshot_round_trip_japanese_and_english(self):
        rows = [("こんにちは。", "Hola."), ("Thank you.", "Gracias.")]
        raw = encode_cache_snapshot("0123456789abcdef0123456789abcdef", rows)
        self.assertEqual(
            decode_cache_snapshot(raw, "0123456789abcdef0123456789abcdef"),
            rows,
        )

    def test_warm_cache_snapshot_rejects_wrong_session_nonce(self):
        raw = encode_cache_snapshot(
            "0123456789abcdef0123456789abcdef", [("こんにちは。", "Hola.")]
        )
        with self.assertRaisesRegex(ValueError, "SNAPSHOT_HEADER_INVALID"):
            decode_cache_snapshot(raw, "fedcba9876543210fedcba9876543210")

    def test_warm_cache_snapshot_rejects_trailing_data(self):
        raw = encode_cache_snapshot(
            "0123456789abcdef0123456789abcdef", [("こんにちは。", "Hola.")]
        )
        with self.assertRaisesRegex(ValueError, "SNAPSHOT_TRAILING_DATA"):
            decode_cache_snapshot(raw + b"x", "0123456789abcdef0123456789abcdef")


if __name__ == "__main__":
    unittest.main()
