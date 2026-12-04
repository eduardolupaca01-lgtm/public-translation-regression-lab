import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra, Neural, native_quality_reason, GAME, PLAN, MODEL, unit

class Fix10Prefetch(unittest.TestCase):
    def test_prefetch_is_lower_priority_and_reusable(self):
        with tempfile.TemporaryDirectory() as td:
            neural=Neural({("en","Welcome aboard."):"Bienvenido a bordo.",("en","Continue"):"Continuar"})
            s=ra.Service(Path(td),GAME,PLAN,MODEL,[],lambda:neural,native_quality_reason)
            try:
                background=unit("Welcome aboard.","later",priority=0)
                visible=unit("Continue","now",priority=0)
                self.assertEqual(s.lookup(background,prepare=True)["state"],"pending")
                self.assertEqual(s.lookup(visible,request=True)["state"],"pending")
                while s.process_once():pass
                self.assertEqual(s.lookup(background)["text"],"Bienvenido a bordo.")
                self.assertEqual(s.lookup(visible)["text"],"Continuar")
                self.assertEqual(neural.calls[0][1][0],"Continue")
                calls=len(neural.calls)
                self.assertEqual(s.lookup(background,request=True)["state"],"ready")
                self.assertEqual(len(neural.calls),calls)
            finally:s.close()
    def test_graph_paths_do_not_relax_unit_validation(self):
        bad=dict(resource="../outside",context="field/text",locale="en",text="Hello there.",resource_sha256="a"*64)
        with self.assertRaises(ValueError):ra.read_unit(bad,planned=False)

if __name__=="__main__":unittest.main()
