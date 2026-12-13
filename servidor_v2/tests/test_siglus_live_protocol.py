import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

WORKER = Path(__file__).resolve().parents[1] / "worker"
sys.path.insert(0, str(WORKER))

from siglus_live_protocol import (
    decode_request, decode_response, encode_request, encode_response,
    encode_cache_snapshot, decode_cache_snapshot, write_cache_snapshot,
)
from IATraductora import (
    SIGLUS_CACHE_SCHEMA, SIGLUS_LEGACY_FIXED_UI_CACHE_SCHEMA,
    SIGLUS_LEGACY_FIXED_UI_CACHE_SOURCES,
    TranslationMemory, native_quality_reason, translate_siglus_batch,
)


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

    def test_warm_cache_snapshot_supports_more_than_ten_thousand_rows(self):
        nonce = "0123456789abcdef0123456789abcdef"
        rows = [
            (f"source line {index}", f"línea traducida {index}")
            for index in range(12000)
        ]
        raw = encode_cache_snapshot(nonce, rows)
        decoded = decode_cache_snapshot(raw, nonce)
        self.assertEqual(len(decoded), 12000)
        self.assertEqual(decoded[0], rows[0])
        self.assertEqual(decoded[-1], rows[-1])

    def test_warm_cache_snapshot_supports_more_than_fifty_thousand_rows(self):
        nonce = "0123456789abcdef0123456789abcdef"
        rows = [
            (f"source row {index}", f"fila traducida {index}")
            for index in range(60000)
        ]
        raw = encode_cache_snapshot(nonce, rows)
        decoded = decode_cache_snapshot(raw, nonce)
        self.assertEqual(len(decoded), 60000)
        self.assertEqual(decoded[0], rows[0])
        self.assertEqual(decoded[-1], rows[-1])

    def test_snapshot_skips_rows_that_exceed_native_wstring_capacity(self):
        nonce = "0123456789abcdef0123456789abcdef"
        with tempfile.TemporaryDirectory() as temporary:
            cache_root = Path(temporary) / "game-cache"
            cache_root.mkdir()
            live_parent = cache_root / "live"
            live_parent.mkdir()
            live_root = live_parent / nonce
            live_root.mkdir()
            memory = TranslationMemory(cache_root, "SiglusBeta")
            try:
                long_source = "x" * 3000
                long_target = "y" * 3000
                long_key = hashlib.sha256(b"oversized-native-row").hexdigest()
                self.assertTrue(memory.put(long_key, "en", long_source, long_target))
                short_source, short_target = "Thank you.", "Gracias."
                short_key = hashlib.sha256(b"valid-native-row").hexdigest()
                self.assertTrue(memory.put(short_key, "en", short_source, short_target))
                count = write_cache_snapshot(
                    memory, live_root, nonce, native_quality_reason
                )
                rows = decode_cache_snapshot(
                    (live_root / "warm-cache.bin").read_bytes(), nonce
                )
                self.assertEqual(count, 1)
                self.assertEqual(rows, [(short_source, short_target)])
            finally:
                memory.close()

    def test_legacy_fixed_choice_rows_are_requeried_through_opus(self):
        nonce = "0123456789abcdef0123456789abcdef"
        choices = [
            ("Use something she likes", "Usa algo que le guste",
             "Elige algo que le guste."),
            ("Use something she dislikes", "Usa algo que no le guste",
             "Elige algo que no le guste."),
        ]

        class ChoiceNeural:
            def __init__(self):
                self.calls = []

            def translate_many(self, language, texts):
                self.calls.append((language, list(texts)))
                mapping = {
                    "Use something she likes": "Elige algo que le guste.",
                    "Use something she dislikes": "Elige algo que no le guste.",
                }
                return [mapping[text] for text in texts]

        with tempfile.TemporaryDirectory() as temporary:
            cache_root = Path(temporary) / "game-cache"
            cache_root.mkdir()
            live_parent = cache_root / "live"
            live_parent.mkdir()
            live_root = live_parent / nonce
            live_root.mkdir()
            memory = TranslationMemory(cache_root, "SiglusBeta")
            neural = ChoiceNeural()
            try:
                # Simulate fixed translations saved by the previous beta.
                for source, fixed_translation, _opus_translation in choices:
                    old_key = hashlib.sha256(
                        (SIGLUS_LEGACY_FIXED_UI_CACHE_SCHEMA + "\0live-full\0en\0" + source).encode("utf-8")
                    ).hexdigest()
                    self.assertTrue(memory.put(old_key, "en", source, fixed_translation))
                padded_source = "  Use something she likes\\n"
                padded_key = hashlib.sha256(
                    (SIGLUS_LEGACY_FIXED_UI_CACHE_SCHEMA + "\\0live-full\\0en\\0" + padded_source).encode("utf-8")
                ).hexdigest()
                self.assertTrue(memory.put(
                    padded_key, "en", padded_source, "  Usa algo que le guste\\n"
                ))

                excluded = SIGLUS_LEGACY_FIXED_UI_CACHE_SOURCES
                count = write_cache_snapshot(
                    memory, live_root, nonce, native_quality_reason,
                    legacy_cache_schema=SIGLUS_LEGACY_FIXED_UI_CACHE_SCHEMA,
                    legacy_excluded_sources=excluded,
                )
                rows = decode_cache_snapshot(
                    (live_root / "warm-cache.bin").read_bytes(), nonce
                )
                self.assertEqual(count, 0)
                self.assertEqual(rows, [])

                results = translate_siglus_batch(
                    neural, memory,
                    [{"id": index, "text": source}
                     for index, (source, _fixed, _opus) in enumerate(choices, 1)],
                )
                self.assertEqual(neural.calls, [(
                    "en", [source for source, _fixed, _opus in choices]
                )])
                self.assertEqual(
                    results,
                    [{"id": index, "translated": opus}
                     for index, (_source, _fixed, opus) in enumerate(choices, 1)],
                )
                count = write_cache_snapshot(
                    memory, live_root, nonce, native_quality_reason,
                    legacy_cache_schema=SIGLUS_LEGACY_FIXED_UI_CACHE_SCHEMA,
                    legacy_excluded_sources=excluded,
                )
                rows = decode_cache_snapshot(
                    (live_root / "warm-cache.bin").read_bytes(), nonce
                )
                self.assertEqual(count, 2)
                self.assertEqual(
                    set(rows),
                    {(source, opus) for source, _fixed, opus in choices},
                )
                self.assertEqual(SIGLUS_CACHE_SCHEMA, "siglus-v2")
            finally:
                memory.close()

    def test_warm_cache_snapshot_rejects_trailing_data(self):
        raw = encode_cache_snapshot(
            "0123456789abcdef0123456789abcdef", [("こんにちは。", "Hola.")]
        )
        with self.assertRaisesRegex(ValueError, "SNAPSHOT_TRAILING_DATA"):
            decode_cache_snapshot(raw + b"x", "0123456789abcdef0123456789abcdef")

    def test_sqlite_memory_exports_only_quality_checked_japanese_and_english(self):
        nonce = "0123456789abcdef0123456789abcdef"
        with tempfile.TemporaryDirectory() as temporary:
            cache_root = Path(temporary) / "game-cache"
            cache_root.mkdir()
            live_parent = cache_root / "live"
            live_parent.mkdir()
            live_root = live_parent / nonce
            live_root.mkdir()

            memory = TranslationMemory(cache_root, "SiglusBeta")
            try:
                ja = ("こんにちは。", "Hola.")
                en = ("Thank you.", "Gracias.")
                for language, source, translated in (
                    ("ja", ja[0], ja[1]),
                    ("en", en[0], en[1]),
                ):
                    key = hashlib.sha256(
                        (language + "\\0" + source).encode("utf-8")
                    ).hexdigest()
                    self.assertTrue(memory.put(key, language, source, translated))

                # Simulate a stale/low-quality row left by an older worker.
                bad_source = "おはようございます。"
                bad_key = hashlib.sha256(b"stale-low-quality-row").hexdigest()
                memory.db.execute(
                    "INSERT OR REPLACE INTO translations "
                    "(key_sha256,schema_version,source,original,translated,created_unix) "
                    "VALUES (?,?,?,?,?,?)",
                    (bad_key, 2, "ja", bad_source, bad_source, 9999999999),
                )
                memory.db.commit()

                count = write_cache_snapshot(
                    memory, live_root, nonce, native_quality_reason
                )
                rows = decode_cache_snapshot(
                    (live_root / "warm-cache.bin").read_bytes(), nonce
                )
                self.assertEqual(count, 2)
                self.assertEqual(set(rows), {ja, en})
            finally:
                memory.close()


if __name__ == "__main__":
    unittest.main()
