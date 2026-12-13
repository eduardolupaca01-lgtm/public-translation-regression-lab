import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
from IATraductora import (
    SIGLUS_MAX_TEXT,
    SIGLUS_CACHE_SCHEMA,
    _siglus_language,
    _split_siglus_text,
    translate_siglus_batch,
    TranslationMemory,
    _siglus_exception_code,
    _siglus_safe_trace,
    _siglus_decode_protocol_line,
    _siglus_encode_protocol_response,
    native_quality_reason,
)


class FakeMemory:
    def __init__(self):
        self.rows = {}

    def get(self, key, lang, text):
        return self.rows.get((key, lang, text))

    def put(self, key, lang, text, output):
        self.rows[(key, lang, text)] = output
        return True


class FakeNeural:
    def __init__(self):
        self.calls = {"ja": 0, "en": 0}
        self.inputs = {"ja": [], "en": []}
        self.max_input = 0

    def translate_many(self, lang, texts):
        if lang not in self.calls:
            raise AssertionError(f"unexpected language: {lang}")
        self.calls[lang] += 1
        self.inputs[lang].extend(texts)
        self.max_input = max(self.max_input, *(len(text) for text in texts))
        if len(texts) > 6:
            raise AssertionError("OPUS batches must contain at most six chunks")
        if lang == "ja":
            return [text.replace("こんにちは", "Hola").replace("世界", "mundo") for text in texts]
        return [
            text.replace("Thank you for your help.", "Gracias por tu ayuda.")
                .replace("Hello world.", "Hola mundo.")
            for text in texts
        ]


class SiglusWorkerTests(unittest.TestCase):
    def test_language_is_detected_per_chunk(self):
        self.assertEqual(_siglus_language("こんにちは。"), "ja")
        self.assertEqual(_siglus_language("Thank you for your help."), "en")
        self.assertEqual(_siglus_language("こんにちは。Thank you for your help."), "ja")

    def test_japanese_placeholders_and_escape_sequences_are_preserved(self):
        neural = FakeNeural()
        source = r"こんにちは%s\n{player}"
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 7, "text": source}]
        )
        self.assertEqual(result, [{"id": 7, "translated": r"Hola%s\n{player}"}])
        self.assertEqual(neural.calls["ja"], 1)
        self.assertEqual(neural.calls["en"], 0)
        self.assertEqual(neural.inputs["ja"], ["こんにちは"])

    def test_double_backslash_escape_is_preserved_without_sending_it_to_opus(self):
        neural = FakeNeural()
        source = r"こんにちは%s\n{player}"
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 8, "text": source}]
        )
        self.assertEqual(result, [{"id": 8, "translated": r"Hola%s\n{player}"}])
        self.assertEqual(neural.inputs["ja"], ["こんにちは"])
        self.assertEqual(neural.calls["en"], 0)

    def test_english_uses_english_to_spanish_model(self):
        neural = FakeNeural()
        source = "Thank you for your help."
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 3, "text": source}]
        )
        self.assertEqual(result, [{"id": 3, "translated": "Gracias por tu ayuda."}])
        self.assertEqual(neural.calls["en"], 1)
        self.assertEqual(neural.calls["ja"], 0)

    def test_screenshot_confirmed_ui_strings_use_exact_spanish_cache(self):
        memory = FakeMemory()
        neural = FakeNeural()
        fixed_ui = [
            ("Use something she likes", "Usa algo que le guste"),
            ("Use something she dislikes", "Usa algo que no le guste"),
            ("Volume", "Volumen"),
            ("Character-specific voices", "Voces específicas por personaje"),
            ("Only a specific portion of Kotarou voiced lines will be played back.",
             "Solo se reproducirá una parte específica de las líneas de voz de Kotarou."),
            ("BGM volume is lowered during voice playback",
             "El volumen de la música se reduce durante la reproducción de voces."),
            ("Voice speed", "Velocidad de voz"),
            ("Enable voice speed adjustment", "Activar el ajuste de velocidad de voz"),
            ("Voice playback speed can be increased from 1x to 3x.",
             "La velocidad de reproducción de voz puede aumentarse de 1x a 3x."),
            ("Playback settings", "Ajustes de reproducción"),
            ("The voice continues playing when advancing to the next line.",
             "La voz continúa reproduciéndose al avanzar a la siguiente línea."),
            ("I could hold a conversation with anyone.", "Podía conversar con cualquiera."),
            ("Absolutely anyone.", "Absolutamente con cualquiera."),
            ("I could hold a conversation with anyone.\\nAbsolutely anyone.",
             "Podía conversar con cualquiera.\\nAbsolutamente con cualquiera."),
            ("Invert movement direction", "Invertir la dirección del movimiento"),
            ("Enable/disable scroll inertia", "Activar/desactivar la inercia del desplazamiento"),
            ("Enable/disable scroll inertia.", "Activar/desactivar la inercia del desplazamiento."),
            ("Controls", "Controles"),
            ("Move map", "Mover el mapa"),
            ("Location", "Ubicación"),
            ("Events", "Eventos"),
            ("SCALE", "ESCALA"),
            ("Scale", "Escala"),
            ("Change map display size", "Cambiar el tamaño de visualización del mapa"),
            ("FLICK", "INERCIA"),
            ("Flick", "Inercia"),
            ("Toggle scroll inertia when dragging the map", "Activar o desactivar la inercia al arrastrar el mapa"),
            ("ARROW", "FLECHAS"),
            ("Arrow", "Flechas"),
            ("Toggle the onscreen movement arrows on and off", "Mostrar u ocultar las flechas de movimiento en pantalla"),
            ("KEY", "TECLAS"),
            ("Key", "Teclas"),
            ("Invert the directional buttons' movement direction", "Invertir la dirección de movimiento de los botones direccionales"),
            ("AUTOSKIP", "AVANCE AUTOMÁTICO"),
            ("Autoskip", "Avance automático"),
            ("Automatically advance to the next important destination in the story", "Avanzar automáticamente al siguiente destino importante de la historia"),
            ("HELP", "AYUDA"),
            ("Help", "Ayuda"),
            ("Enables skipping while the message skip feature is turned on", "Permite saltar mientras la función de omitir mensajes está activada"),
            ("Dragging the map on the phone screen will move it around.", "Arrastrar el mapa por la pantalla del teléfono lo moverá."),
            ("Click on the icon in the destination.", "Pulsa el icono del destino."),
            ("(more detailed instructions can be found by pressing the HELP button on the phone's screen)", "(puedes consultar instrucciones más detalladas pulsando el botón AYUDA en la pantalla del teléfono)"),
            ("Dragging the map on the phone screen will move it around.\nClick on the icon in the destination.\n(more detailed instructions can be found by pressing the HELP button on the phone's screen)", "Arrastrar el mapa por la pantalla del teléfono lo moverá.\nPulsa el icono del destino.\n(puedes consultar instrucciones más detalladas pulsando el botón AYUDA en la pantalla del teléfono)"),
            ("Drag the map on the screen, click the onscreen arrows, or use the directional buttons to move the map around", "Arrastra el mapa por la pantalla, pulsa las flechas en pantalla o usa los botones direccionales para moverlo"),
            ("Icons might appear whenever you pass over certain areas; clicking on the icon will trigger an event", "Pueden aparecer iconos al pasar por ciertas zonas; al pulsar uno se activará un evento"),
            ("Back", "Volver"),
            ("Log", "Registro"),
            ("Voice", "Voz"),
            ("V.Spd", "Velocidad"),
            ("Auto", "Automático"),
            ("Skip", "Saltar"),
            ("A.Skip", "Salto auto."),
            ("Close", "Cerrar"),
            ("Q.Save", "Guard. ráp."),
            ("Q.Load", "Carg. ráp."),
            ("Save", "Guardar"),
            ("Load", "Cargar"),
            ("Title", "Título"),
            ("Quit", "Salir"),
            ("Memories", "Recuerdos"),
            ("Config", "Configuración"),
            ("I thought my pockets were full of happiness,", "Pensé que mis bolsillos estaban llenos de felicidad,"),
            ("but it turned out they were empty.", "pero resultó que estaban vacíos."),
            ("I thought my pockets were full of happiness, but it turned out they were empty.",
             "Pensé que mis bolsillos estaban llenos de felicidad, pero resultó que estaban vacíos."),
            ("I thought my pockets were full of happiness,\nbut it turned out they were empty.",
             "Pensé que mis bolsillos estaban llenos de felicidad,\npero resultó que estaban vacíos."),
            ("That only made sense; I made no effort", "Eso tenía sentido; no hice ningún esfuerzo"),
            ("to fill them with anything.", "por llenarlos con nada."),
            ("That only made sense; I made no effort to fill them with anything.",
             "Eso tenía sentido; no hice ningún esfuerzo por llenarlos con nada."),
            ("That only made sense; I made no effort\nto fill them with anything.",
             "Eso tenía sentido; no hice ningún esfuerzo\npor llenarlos con nada."),
        ]
        result = []
        for offset in range(0, len(fixed_ui), 6):
            batch = fixed_ui[offset:offset + 6]
            result.extend(translate_siglus_batch(
                neural, memory,
                [{"id": index, "text": source}
                 for index, (source, _) in enumerate(batch, offset + 1)],
            ))
        self.assertEqual(
            result,
            [{"id": index, "translated": translated}
             for index, (_, translated) in enumerate(fixed_ui, 1)],
        )
        self.assertEqual(neural.calls, {"ja": 0, "en": 0})
        for source, translated in fixed_ui:
            live_key = hashlib.sha256(
                (SIGLUS_CACHE_SCHEMA + "\\0live-full\\0en\\0" + source).encode("utf-8")
            ).hexdigest()
            self.assertEqual(memory.get(live_key, "en", source), translated)

    def test_quoted_english_dialogue_is_translated_and_quote_tokens_are_preserved(self):
        neural = FakeNeural()
        memory = FakeMemory()
        source = '"Thank you for your help. Hello world."'
        result = translate_siglus_batch(
            neural, memory, [{"id": 90, "text": source}]
        )
        self.assertEqual(
            result,
            [{"id": 90, "translated": '"Gracias por tu ayuda. Hola mundo."'}],
        )
        self.assertTrue(all('"' not in text for text in neural.inputs["en"]))
        self.assertIsNone(native_quality_reason("en", source, result[0]["translated"]))
        self.assertEqual(
            native_quality_reason("en", source, result[0]["translated"].strip('"')),
            "IA_QUALITY_NATIVE_QUOTES",
        )

    def test_curly_quoted_dialogue_keeps_both_quote_glyphs(self):
        neural = FakeNeural()
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 91, "text": "“Thank you for your help.”"}]
        )
        self.assertEqual(
            result,
            [{"id": 91, "translated": "“Gracias por tu ayuda.”"}],
        )
        self.assertTrue(all("“" not in text and "”" not in text for text in neural.inputs["en"]))

    def test_mixed_text_routes_each_fragment_to_its_model(self):
        neural = FakeNeural()
        source = "こんにちは。Thank you for your help."
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 4, "text": source}]
        )
        self.assertEqual(
            result,
            [{"id": 4, "translated": "Hola。Gracias por tu ayuda."}],
        )
        self.assertGreaterEqual(neural.calls["ja"], 1)
        self.assertGreaterEqual(neural.calls["en"], 1)

    def test_mixed_scripts_without_sentence_punctuation_use_both_models(self):
        neural = FakeNeural()
        source = "こんにちは Thank you for your help."
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 5, "text": source}]
        )
        self.assertEqual(
            result,
            [{"id": 5, "translated": "Hola Gracias por tu ayuda."}],
        )
        self.assertGreaterEqual(neural.calls["ja"], 1)
        self.assertGreaterEqual(neural.calls["en"], 1)

    def test_long_japanese_entry_is_chunked_not_rejected(self):
        neural = FakeNeural()
        source = "こんにちは。世界。" * 1200
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 1, "text": source}]
        )
        self.assertEqual(result[0]["translated"], "Hola。mundo。" * 1200)
        self.assertLessEqual(neural.max_input, 160)

    def test_long_english_entry_is_chunked_not_rejected(self):
        neural = FakeNeural()
        source = "Thank you for your help. " * 500
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 2, "text": source}]
        )
        self.assertEqual(result[0]["translated"], "Gracias por tu ayuda. " * 500)
        self.assertLessEqual(neural.max_input, 160)

    def test_total_batch_can_exceed_ten_thousand_characters(self):
        neural = FakeNeural()
        memory = FakeMemory()
        items = [
            {"id": index, "text": ("こんにちは。世界。" * 250) + str(index)}
            for index in range(6)
        ]
        self.assertGreater(sum(len(item["text"]) for item in items), 10000)
        result = translate_siglus_batch(neural, memory, items)
        self.assertEqual(len(result), 6)
        self.assertTrue(all("translated" in item for item in result))

    def test_single_entry_limit_is_one_hundred_thousand_characters(self):
        neural = FakeNeural()
        source = "こんにちは。世界。" * 1100
        self.assertLessEqual(len(source), SIGLUS_MAX_TEXT)
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 9, "text": source}]
        )
        self.assertIn("translated", result[0])
        with self.assertRaisesRegex(ValueError, "IA_SIGLUS_TEXTO_INVALIDO"):
            translate_siglus_batch(
                neural, FakeMemory(), [{"id": 10, "text": "あ" * (SIGLUS_MAX_TEXT + 1)}]
            )

    def test_chunker_never_splits_placeholder_tokens(self):
        source = "こんにちは" + "あ" * 395 + "%s" + "い" * 395 + "{player}"
        chunks = _split_siglus_text(source)
        joined = "".join(chunk + glue for chunk, glue in chunks)
        self.assertEqual(joined, source)
        self.assertEqual(sum(chunk.count("%s") for chunk, _ in chunks), 1)
        self.assertEqual(sum(chunk.count("{player}") for chunk, _ in chunks), 1)

    def test_translation_memory_creates_nested_siglus_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "siglus-cache-root"
            root.mkdir()
            memory = TranslationMemory(root, "SiglusBeta")
            memory.close()
            database = root / "IA Traductora" / ".local" / "SiglusBeta" / "cache" / "translation-memory-v2.sqlite3"
            self.assertTrue(database.is_file())
            self.assertGreater(database.stat().st_size, 0)

    def test_siglus_diagnostics_expose_stage_without_sensitive_details(self):
        error = RuntimeError(r"failed to open vocabulary at C:\private\model with dialogue こんにちは")
        code = _siglus_exception_code("MODEL_LOAD", error)
        self.assertEqual(code, "IA_SIGLUS_MODEL_LOAD_VOCABULARY_RUNTIMEERROR")
        self.assertNotIn("private", code)
        self.assertNotIn("こんにちは", code)

    def test_siglus_trace_exposes_only_function_names_and_line_numbers(self):
        def synthetic_failure():
            raise RuntimeError(r"private path C:\\private\\model dialogue こんにちは")
        try:
            synthetic_failure()
        except RuntimeError as error:
            trace = _siglus_safe_trace(error)
        else:
            self.fail("synthetic exception did not run")
        self.assertIn("SYNTHETIC_FAILURE_L", trace)
        self.assertNotIn("private", trace)
        self.assertNotIn("こんにちは", trace)
        self.assertNotIn("C:", trace)

    def test_siglus_worker_protocol_uses_utf8_bytes_for_japanese_and_mixed_text(self):
        import json
        request = {"items": [{"id": 1, "text": "こんにちは。Thank you 😀"}]}
        raw = json.dumps(request, ensure_ascii=False).encode("utf-8")
        decoded = _siglus_decode_protocol_line(raw)
        self.assertEqual(json.loads(decoded), request)

        response = _siglus_encode_protocol_response(
            [{"id": 1, "translated": "Hola. Gracias 😀"}]
        )
        self.assertTrue(response.endswith(b"\n"))
        self.assertEqual(
            json.loads(response),
            {"results": [{"id": 1, "translated": "Hola. Gracias 😀"}]},
        )

    def test_screenshot_confirmed_ui_choices_preserve_edge_whitespace(self):
        memory = FakeMemory()
        neural = FakeNeural()
        rows = translate_siglus_batch(
            neural,
            memory,
            [
                {"id": 1, "text": "  Use something she likes\n"},
                {"id": 2, "text": " \tUse something she dislikes  "},
            ],
        )
        self.assertEqual(
            rows,
            [
                {"id": 1, "translated": "  Usa algo que le guste\n"},
                {"id": 2, "translated": " \tUsa algo que no le guste  "},
            ],
        )
        self.assertEqual(neural.calls, {"ja": 0, "en": 0})

    def test_siglus_worker_protocol_rejects_invalid_utf8(self):
        with self.assertRaisesRegex(ValueError, "IA_SIGLUS_PROTOCOLO_UTF8_INVALIDO"):
            _siglus_decode_protocol_line(b"\xff")

    def test_siglus_rejects_unpaired_surrogates_with_a_safe_code(self):
        with self.assertRaisesRegex(ValueError, "IA_SIGLUS_TEXTO_UNICODE_INVALIDO"):
            translate_siglus_batch(
                FakeNeural(), FakeMemory(), [{"id": 12, "text": "\ud800"}]
            )

    def test_full_entry_is_cached_for_native_live_hook(self):
        neural = FakeNeural()
        memory = FakeMemory()
        source = "こんにちは。"
        result = translate_siglus_batch(
            neural, memory, [{"id": 21, "text": source}]
        )
        self.assertEqual(result, [{"id": 21, "translated": "Hola。"}])
        live_key = hashlib.sha256(
            (SIGLUS_CACHE_SCHEMA + "\\0live-full\\0ja\\0" + source).encode("utf-8")
        ).hexdigest()
        self.assertEqual(memory.get(live_key, "ja", source), "Hola。")

    def test_translation_memory_is_reused(self):
        neural = FakeNeural()
        memory = FakeMemory()
        first = translate_siglus_batch(
            neural, memory, [{"id": 1, "text": "こんにちは"}]
        )
        second = translate_siglus_batch(
            neural, memory, [{"id": 2, "text": "こんにちは"}]
        )
        self.assertEqual(first[0]["translated"], "Hola")
        self.assertEqual(second[0]["translated"], "Hola")
        self.assertEqual(neural.calls["ja"], 1)

    def test_non_translatable_text_is_preserved(self):
        neural = FakeNeural()
        result = translate_siglus_batch(
            neural, FakeMemory(), [{"id": 11, "text": "12345……"}]
        )
        self.assertEqual(result, [{"id": 11, "translated": "12345……"}])
        self.assertEqual(neural.calls, {"ja": 0, "en": 0})


if __name__ == "__main__":
    unittest.main()
