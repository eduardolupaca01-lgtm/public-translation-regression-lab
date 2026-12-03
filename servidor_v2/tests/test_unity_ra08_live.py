import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import unity_ra_runtime as ra
from test_unity_ra04 import Neural,native_quality_reason,GAME,PLAN,MODEL,unit,request

class LiveFix3Tests(unittest.TestCase):
    def test_new_and_legacy_data_folders(self):
        for name in ("IA Traductora","UnityRA"):
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp).resolve();game=root/"Game.exe";game.write_bytes(b"fixture")
                side=root/name;engine=side/"engine";engine.mkdir(parents=True)
                self.assertEqual(ra.installation_paths(game,engine),(game,side,engine))
                alternate=root/("UnityRA" if name=="IA Traductora" else "IA Traductora");alternate.mkdir()
                with self.assertRaisesRegex(ValueError,"SIDECAR_AMBIGUOUS"):ra.installation_paths(game,engine)
                self.assertTrue(engine.is_dir())
    def test_omission_schema_is_bounded_and_explained(self):
        data={"schema":ra.PLAN_SCHEMA,"game_sha256":GAME,"inventory_state":"partial","startup_seconds":25,
              "candidates":2,"skipped":1,"limited":False,"units":[{**request(unit()),"spanish":"","priority":10}],"omitted_reasons":{"language":1}}
        self.assertEqual(len(ra.checked_plan(data,GAME)),1)
        for reason in ({"private text":1},{"language":2},{"language":True}):
            with self.assertRaisesRegex(ValueError,"PLAN_OMISSION_COUNTS"):ra.checked_plan({**data,"omitted_reasons":reason},GAME)
    def test_capture_telemetry_does_not_masquerade_as_no_text(self):
        with tempfile.TemporaryDirectory() as temp:
            s=ra.Service(Path(temp),GAME,PLAN,MODEL,[],lambda:Neural({}),native_quality_reason)
            try:
                d={"backend":"Mono","observed":0,"applied":0,"excluded":5,"font_rejected":0,"errors":0,"startup_released":False,
                   "scanned":30,"capture_errors":2,"language_excluded":4,"sensitive_excluded":1,"elapsed_ms":5000}
                s.record_presentation(d)
                self.assertEqual(s.status()["presentation"]["capture_errors"],2)
                with self.assertRaises(ValueError):s.record_presentation({**d,"original":"private"})
                with self.assertRaises(ValueError):s.record_presentation({**d,"capture_errors":1})
            finally:s.close()
if __name__=="__main__":unittest.main()
