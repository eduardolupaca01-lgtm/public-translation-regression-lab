"""Synthetic regressions: never use private game dialogue or archived memory."""
import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra, unit, GAME, PLAN, MODEL

class Model:
    def translate_many(self,language,sources):
        return ['Hola' for _ in sources]

class Fix5WorkerTests(unittest.TestCase):
    def test_rejection_categories_do_not_record_source(self):
        events=[]
        answer=ra.translate_batch([unit()],Model(),lambda *a:'IA_QUALITY_TEST',events.append)
        self.assertEqual(answer,{})
        self.assertIn('quality',events)
        self.assertIn('incomplete',events)
        self.assertTrue(set(events)<={'quality','incomplete'})

    def test_service_exposes_bounded_safe_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=ra.Service(Path(tmp),GAME,PLAN,MODEL,[unit()],Model,lambda *a:'IA_QUALITY_TEST')
            try:
                self.assertTrue(service.process_once())
                status=service.status()
                self.assertEqual(status['rejected'],1)
                self.assertGreater(status['rejection_reasons'].get('quality',0),0)
                service.note_rejection('private content is not a category')
                self.assertNotIn('private content is not a category',service.status()['rejection_reasons'])
                self.assertNotIn('private content',str(service.status()))
                service.rejection_reasons['quality']=2147483647
                service.note_rejection('quality')
                self.assertEqual(service.status()['rejection_reasons']['quality'],2147483647)
            finally:service.close()

    def test_incorrect_model_shape_is_not_accepted(self):
        class BadModel:
            def translate_many(self,language,sources):return []
        events=[]
        self.assertEqual(ra.translate_batch([unit()],BadModel(),lambda *a:None,events.append),{})
        self.assertIn('model_shape',events)

if __name__=='__main__':unittest.main()
