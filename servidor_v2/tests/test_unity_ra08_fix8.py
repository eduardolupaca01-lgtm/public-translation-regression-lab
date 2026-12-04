import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra, Neural, native_quality_reason, GAME, PLAN, MODEL

class Fix8StageTelemetry(unittest.TestCase):
    def test_stages_are_bounded_monotonic_and_private(self):
        with tempfile.TemporaryDirectory() as td:
            s=ra.Service(Path(td),GAME,PLAN,MODEL,[],lambda:Neural({}),native_quality_reason)
            try:
                fields=('capture_steady_max_us','capture_over_budget','hook_install_max_us','discovery_visits','discovery_global_queries','discovery_max_us')
                data=dict(backend='Mono',startup_released=True,observed=0,applied=0,excluded=0,font_rejected=0,errors=0)
                data.update({k:1 for k in fields})
                self.assertEqual(s.record_presentation(data)['state'],'accepted')
                for k in fields:
                    for value in (True,-1,2147483648,0):
                        bad=dict(data);bad[k]=value
                        with self.assertRaises(ValueError):s.record_presentation(bad)
                bad=dict(data,text='not part of a diagnostic')
                with self.assertRaises(ValueError):s.record_presentation(bad)
                self.assertNotIn('text',s.status()['presentation'])
            finally:s.close()

if __name__=='__main__':unittest.main()
