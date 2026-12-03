import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra, Neural, native_quality_reason, GAME, PLAN, MODEL, unit
from unity_ra_sentences import split_sentences

class Fix6CompletePreparationTests(unittest.TestCase):
    def test_every_sentence_is_kept_and_missing_segment_is_not_cached(self):
        text='The gate is open. You can enter now.'
        self.assertEqual(split_sentences(text),['The gate is open. ','You can enter now.'])
        self.assertEqual(''.join(split_sentences('Dr. Vale is here. Hello!')),'Dr. Vale is here. Hello!')
        self.assertEqual(split_sentences('こんにちは。ありがとう。'),['こんにちは。','ありがとう。'])
        u=unit(text)
        partial=Neural({('en','The gate is open.'):'La puerta está abierta.'})
        self.assertEqual(ra.translate_batch([u],partial,native_quality_reason),{})
        full=Neural({('en','The gate is open.'):'La puerta está abierta.',('en','You can enter now.'):'Puedes entrar ahora.'})
        self.assertEqual(ra.translate_batch([u],full,native_quality_reason)[0],'La puerta está abierta. Puedes entrar ahora.')

    def test_warm_status_is_complete_before_any_inference_or_drain(self):
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp);u=unit()
            s=ra.Service(side,GAME,PLAN,MODEL,[u],lambda:Neural({('en','Start'):'Empezar'}),native_quality_reason)
            try:
                self.assertEqual(s.status()['initial_pending'],1)
                while s.process_once():pass
            finally:s.close()
            calls=[]
            def no_model():
                calls.append(True)
                raise AssertionError('warm cache must not start the model')
            s=ra.Service(side,GAME,PLAN,MODEL,[u],no_model,native_quality_reason)
            try:
                status=s.status()
                self.assertEqual(status['initial_pending'],0)
                self.assertEqual(status['pending'],0)
                self.assertTrue(status['startup_released'])
                self.assertEqual(status['cache_hits'],1)
                self.assertEqual(s.prepared_page({'cursor':0})['items'][0]['reply']['text'],'Empezar')
                self.assertFalse(s.process_once())
                self.assertEqual(calls,[])
            finally:s.close()
            s=ra.Service(side,GAME,PLAN,'f'*64,[u],no_model,native_quality_reason)
            try:self.assertEqual(s.status()['initial_pending'],1)
            finally:s.close()

    def test_live_gauges_can_decrease_but_event_counters_cannot(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=ra.Service(Path(tmp),GAME,PLAN,MODEL,[],lambda:Neural({}),native_quality_reason)
            try:
                report={'backend':'Mono','observed':0,'applied':0,'excluded':0,'font_rejected':0,'errors':0,'startup_released':False,'hook_methods':7,'hook_events':8,'font_fallbacks':2,'render_checks':10}
                s.record_presentation(report)
                s.record_presentation(dict(report,hook_methods=0,font_fallbacks=0))
                with self.assertRaises(ValueError):s.record_presentation(dict(report,hook_events=1))
            finally:s.close()

if __name__=='__main__':unittest.main()
