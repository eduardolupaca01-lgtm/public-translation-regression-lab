import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
import unity_ra_runtime as ra
from unity_ra_literal import literal_close

class Fix9LiteralNarration(unittest.TestCase):
    def test_literal_not_eaten_as_tag(self):
        source='<You arrive at the harbor.>'
        parts=ra.protected_parts(source)
        self.assertEqual(''.join(s for control,s in parts if not control),'You arrive at the harbor.')
        self.assertEqual([s for control,s in parts if control],['<','>'])
        unit=ra.Unit('runtime/tmp','scene/test','en',source,'a'*64)
        self.assertTrue(ra.surface_valid(unit,'<Llegas al puerto.>',lambda *_:None))
        self.assertFalse(ra.surface_valid(unit,'Llegas al puerto.',lambda *_:None))

    def test_tags_and_attributes_stay_protected(self):
        for source in ['<color=#FF00FF>You arrive.</color>','<link="chapter 1">You arrive.</link>','<sprite name="blue icon">','<shake>You arrive.</shake>']:
            controls=[s for control,s in ra.protected_parts(source) if control]
            self.assertTrue(controls)
            self.assertNotEqual(controls[0],'<')
        for source in ['<color=broken','<go','<x=<bad>>']:
            with self.assertRaises(ValueError):ra.protected_parts(source)

    def test_atomic_literal_translation(self):
        class Model:
            def translate_many(self,locale,sources):
                self.seen=sources
                return ['Llegas al puerto.' for s in sources]
        m=Model();u=ra.Unit('runtime/tmp','scene/test','en','<You arrive at the harbor.>','a'*64)
        out=ra.translate_batch([u],m,lambda *_:None)
        self.assertEqual(out[0],'<Llegas al puerto.>')
        self.assertEqual(m.seen,['You arrive at the harbor.'])

    def test_literal_limits_and_invalid_controls(self):
        self.assertEqual(literal_close('<go>',0),-1)
        self.assertEqual(literal_close('<color=red>',0),-1)
        self.assertEqual(literal_close('<You <arrive>>',0),-1)
        self.assertEqual(literal_close('<You arrive',0),-1)
        for source in ['<You arrive> {broken','<You arrive> >','<You arrive> <color=red']:
            with self.assertRaises(ValueError):ra.protected_parts(source)

if __name__=='__main__':unittest.main()
