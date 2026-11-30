"""Exercise the actual generated fixtures before downloading any SDK or model.

The real-OPUS fixture previously replaced a substring also used by the
independent startup-gate diagnostic timer. Keep both contracts intact.
"""
import unittest

from godot_exported_probe import fixture_script
from godot_real_probe import real_script, REAL_MARKER
from godot_matrix_probe import mixed_script
from godot_classic_windows_probe import script_for


class FixtureCompositionTests(unittest.TestCase):
    def test_modern_dialogue_and_hud_deadlines_are_independent(self):
        for factory, deadline in ((fixture_script, 60000), (mixed_script, 60000),
                                  (real_script, 180000)):
            with self.subTest(factory=factory.__name__):
                script = factory()
                self.assertEqual(script.count(
                    f"    deadline = Time.get_ticks_msec()+{deadline}\n"), 1)
                self.assertEqual(script.count(
                    "    bridge.next_progress_read=Time.get_ticks_msec()+60000\n"), 1)
                self.assertIn("GODOT_FIX43_F10_AND_START_GATE_INDEPENDENT_PASS", script)
                self.assertIn("Fix4.3 F10 collapse must not cancel preparation", script)
                self.assertIn("Fix4.3 initial ready before full inventory", script)
                self.assertIn("Fix4.3 bounded timeout", script)
                self.assertIn("GODOT_FIX45_NATIVE_WARM_ARROW_PASS", script)
                self.assertIn("GODOT_FIX47_LOCALIZED_NATIVE_CHOICES_PASS", script)
                self.assertIn("GODOT_FIX47_44_DOMAIN_WITHOUT_ENABLED_PASS", script)
                self.assertIn("GODOT_FIX47_DOMAIN_ENABLE_TRANSITIONS_PASS", script)
                self.assertIn("Fix4.7 native localized option and original catalogue", script)
                self.assertIn("Fix4.7 explicit auto-disable protected", script)
                self.assertIn("GODOT_FIX45_NATIVE_LATE_ARROW_PASS", script)
                self.assertIn("GODOT_FIX45_LEGACY40_RICH_PRESENTATION_PASS", script)
                self.assertIn("Fix4.5 Godot 4.0 warm partial rich text", script)
                self.assertIn("Fix4.5 Godot 4.0 foreign stack untouched", script)
                self.assertIn('ClassDB.class_get_integer_constant("RichTextLabel","UPDATE_SIZE")', script)
                self.assertNotIn("RichTextLabel.UPDATE_COLOR", script)
                self.assertNotIn("RichTextLabel.UPDATE_SIZE", script)
        self.assertIn(REAL_MARKER, real_script())
        self.assertIn("write_receipt(JSON.stringify(observed))", real_script())

    def test_classic_source_and_exported_fixture_composition(self):
        for embedded, exported in ((False, False), (False, True), (True, True)):
            with self.subTest(embedded=embedded, exported=exported):
                script = script_for(embedded=embedded, exported=exported)
                self.assertEqual(script.count(
                    "    bridge.next_progress_read=OS.get_ticks_msec()+60000\n"), 1)
                self.assertIn("GODOT_FIX42_NATIVE_RICH_AND_DYNAMIC_PASS", script)
                self.assertIn("GODOT_FIX43_F10_AND_START_GATE_INDEPENDENT_PASS", script)
                self.assertIn("Fix4.3 original pause preserved", script)
                self.assertIn("write_receipt(to_json(observed))", script)


if __name__ == "__main__":
    unittest.main()
