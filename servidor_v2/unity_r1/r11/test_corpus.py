import unittest
from corpus import CASES,semantic
class CorpusContract(unittest.TestCase):
    def test_corpus_has_distinct_bilingual_surfaces(self):
        self.assertEqual(len({c.key for c in CASES}),len(CASES))
        self.assertEqual({c.lang for c in CASES},{"en","ja"})
        self.assertGreaterEqual(len({c.surface for c in CASES}),9)
    def test_repeated_long_clause_cannot_be_dropped(self):
        case=next(c for c in CASES if c.key=="en-long")
        self.assertFalse(semantic(case,"Gracias. Abre la puerta. Guarda el juego."))
        self.assertTrue(semantic(case,("Gracias. Abre la puerta. Guarda el juego. ")*6))
    def test_missing_markup_or_line_break_not_accepted(self):
        case=next(c for c in CASES if c.key=="en-sprite")
        self.assertFalse(semantic(case,"Peligro! [Enter]"))
        self.assertTrue(semantic(case,"<b>¡Peligro!</b> <sprite=1> [Enter]"))
        case=next(c for c in CASES if c.key=="en-multiline")
        self.assertFalse(semantic(case,'"Gracias."\nAbre la puerta.\nGuarda el juego.'))
if __name__=="__main__":unittest.main()
