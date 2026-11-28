"""Regression for a false negative on the real OPUS Spanish imperative."""
import unittest
import unicodedata

from godot_real_probe import validate_spanish


class GodotR3SpanishSmokeTests(unittest.TestCase):
    def sample(self, action="Continúe, por favor."):
        return {
            "Thank you for your help.": "Gracias por tu ayuda.",
            "おはようございます。": "Buenos días.",
            "Continue please": action,
            "Next scene": "Siguiente escena",
        }

    def test_real_result_and_valid_spanish_variants(self):
        for action in (
            "Continúe, por favor.",
            "CONTINÚE, POR FAVOR.",
            unicodedata.normalize("NFD", "Continúe, por favor."),
            "Continúa, por favor.",
            "Continuar, por favor.",
            "Por favor, siga.",
            "Sigue, por favor.",
            "Adelante, por favor.",
            "Prosiga, por favor.",
        ):
            with self.subTest(action=action):
                observed=self.sample(action)
                self.assertIs(validate_spanish(observed),observed)
                self.assertEqual(observed["Continue please"],action)

    def test_reject_english_unrelated_and_reversed_action(self):
        for action in (
            "Continue please",
            "continue please",
            "Continue, please.",
            "Please continue.",
            "Continue.",
            "Please siga.",
            "Gracias por tu ayuda.",
            "Deténgase, por favor.",
            "No continúe, por favor.",
            "Continúe, por favor. \ufffd",
            "Continúe, por favor. 日本語",
            "",
            None,
        ):
            with self.subTest(action=action):
                with self.assertRaises(RuntimeError):
                    validate_spanish(self.sample(action))

    def test_remaining_native_keys_are_still_required(self):
        for key in ("Thank you for your help.","おはようございます。","Next scene"):
            with self.subTest(key=key):
                observed=self.sample()
                observed[key]=key
                with self.assertRaises(RuntimeError):
                    validate_spanish(observed)
        observed=self.sample()
        del observed["Next scene"]
        with self.assertRaises(RuntimeError):
            validate_spanish(observed)

    def test_unicode_comparison_preserves_exact_output(self):
        observed=self.sample()
        observed["おはようございます。"]=unicodedata.normalize("NFD","Buenos días.")
        before=dict(observed)
        self.assertEqual(validate_spanish(observed),before)
        self.assertEqual(observed,before)


if __name__=="__main__":
    unittest.main()
