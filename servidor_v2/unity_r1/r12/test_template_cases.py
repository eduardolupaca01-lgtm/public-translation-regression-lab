import unittest
from template_cases import CASES,semantic
class TemplateCorpusTests(unittest.TestCase):
    def test_bilingual_fixed_template_cases(self):
        self.assertEqual(len(CASES),11)
        self.assertEqual(len({c.key for c in CASES}),11)
        self.assertEqual({c.lang for c in CASES},{"en","ja"})
        self.assertTrue(all("{" in c.source and "}" in c.source for c in CASES))
    def test_missing_variable_does_not_pass(self):
        c=next(c for c in CASES if c.key=="en-hud-coins")
        self.assertFalse(semantic(c,"<color=red>Monedas:</color> 12"))
        self.assertTrue(semantic(c,"<color=red>Monedas:</color> {count}"))
if __name__=="__main__":unittest.main()
