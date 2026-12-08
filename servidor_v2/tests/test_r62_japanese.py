import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import IATraductora as ia
class CounterRecovery(unittest.TestCase):
    def test_multiple_occurrences_and_month(self):
        raw="食事は3倍、仕事も3倍です。"
        out=ia.r62_counter_surface("ja",raw,"La comida es el triple y el trabajo también es el triple.")
        self.assertEqual(out,"La comida es el triple 3× y el trabajo también es el triple 3×.")
        self.assertIsNone(ia.quality_reason("ja",raw,out))
        raw="開館まで６カ月です。"
        self.assertEqual(ia.r62_counter_surface("ja",raw,"Faltan seis meses para la apertura."),"Faltan 6 meses para la apertura.")
        raw="もう1度くらい行きます。"
        self.assertEqual(ia.r62_counter_surface("ja",raw,"Iré una vez más."),"Iré 1 vez más.")
    def test_wrong_or_extra_number_not_repaired(self):
        raw="食事は3倍、仕事も3倍です。"
        for out in ("La comida es el doble y el trabajo es el triple.","La comida es el triple.","La comida es el triple y el trabajo es el triple, por 20 euros."):
            self.assertEqual(ia.r62_counter_surface("ja",raw,out),out)
        self.assertEqual(ia.r62_counter_surface("ja","2回行きます。","Iré el doble."),"Iré el doble.")
        self.assertEqual(ia.r62_counter_surface("ja","6カ月です。","Treinta y seis meses."),"Treinta y seis meses.")
    def test_singular_plural_exact_and_boundaries(self):
        cases=[
            ("1回行きます。","Iré una vez.","Iré 1 vez."),
            ("2回行きます。","Iré dos veces.","Iré 2 veces."),
            ("1カ月です。","Falta un mes.","Falta 1 mes."),
            ("2回行きます。","Iré una vez.","Iré una vez."),
            ("1回行きます。","Iré una vece.","Iré una vece."),
            ("1回行きます。","Iré una vecería.","Iré una vecería."),
            ("1回行きます。","Iré una vez en 20 días.","Iré una vez en 20 días."),
        ]
        for raw,value,want in cases:
            with self.subTest(raw=raw,value=value):
                self.assertEqual(ia.r62_counter_surface("ja",raw,value),want)
    def test_generic_reception(self):
        self.assertEqual(ia.r62_fixed("受付はこちらですよ～♡"),"La recepción está por aquí～♡")
        self.assertIsNone(ia.r62_fixed("受付はこちらですか？"))
if __name__=="__main__":unittest.main()
