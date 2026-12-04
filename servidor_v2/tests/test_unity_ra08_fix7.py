import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra, Neural, native_quality_reason, GAME, PLAN, MODEL

class Fix7PerformanceTelemetry(unittest.TestCase):
    def test_capture_budget_metrics_are_bounded_and_monotonic(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=ra.Service(Path(tmp),GAME,PLAN,MODEL,[],lambda:Neural({}),native_quality_reason)
            try:
                sample={'backend':'Mono','observed':0,'applied':0,'excluded':0,'font_rejected':0,'errors':0,'startup_released':True,
                        'capture_passes':5,'capture_max_us':2300}
                service.record_presentation(sample)
                self.assertEqual(service.status()['presentation']['capture_max_us'],2300)
                with self.assertRaises(ValueError):service.record_presentation(dict(sample,capture_max_us=-1))
                with self.assertRaises(ValueError):service.record_presentation(dict(sample,capture_passes=4))
                with self.assertRaises(ValueError):service.record_presentation(dict(sample,capture_max_us=True))
                service.record_presentation(dict(sample,capture_passes=6,capture_max_us=2400))
                self.assertEqual(service.status()['presentation']['capture_passes'],6)
            finally:service.close()
