import importlib.util,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r57",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class RPGDisplay(unittest.TestCase):
    def test_shared_stage_and_comparator(self):
        for src,dst in (("朝1","Mañana 1"),("夜２","Noche 2"),("名声49以下","Fama 49 o menos"),("HP10以上","HP 10 o más"),("MP5未満","MP menor que 5"),("HP8超","HP mayor que 8"),("直前から","Desde el último punto")):
            self.assertEqual(ia.r50_fixed(src),dst)
            self.assertIsNone(ia.r50_quality_reason("ja",src,dst))
            self.assertIsNotNone(ia.r50_quality_reason("ja",src,"No corresponde."))
        src="『朝1』『夜2』の二回だ。"
        dst="『Mañana 1』『Noche 2』 son dos etapas."
        self.assertEqual(ia.r50_fixed(src),dst)
        self.assertIsNone(ia.r50_quality_reason("ja",src,dst))
        self.assertIsNone(ia.r57_fixed("『朝1』『夜2』の三回だ。"))
        self.assertEqual(ia.r50_fixed("生徒A"),"Estudiante A")
        self.assertEqual(ia.r50_fixed("研究者達"),"Investigadores")
        self.assertIsNone(ia.r57_fixed("\\V[7]"))
        self.assertIsNone(ia.r57_fixed("HP10以下+1"))
        self.assertEqual(ia.r50_surface("en","朝1","Text"),"Text")
if __name__=="__main__":unittest.main()
