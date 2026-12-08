import importlib.util,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r54",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
class R54Shared(unittest.TestCase):
    def test_common_rpg_vocabulary(self):
        for src,want in (("新しく始める","Nueva partida"),("続きから","Continuar"),("乗組員達","Tripulantes"),("港湾管理人","Administrador del puerto"),("現在の目標","Objetivo actual")):
            self.assertEqual(ia.r50_fixed(src),want)
            self.assertEqual(ia.r50_surface("ja",src,"Texto anterior"),want)
            self.assertIsNone(ia.r50_quality_reason("ja",src,want))
            self.assertIsNotNone(ia.r50_quality_reason("ja",src,"Texto anterior"))
        self.assertEqual(ia.r50_surface("en","新しく始める","Text"),"Text")
        self.assertEqual(ia.r50_fixed("海賊A"),"Pirata A")
        self.assertEqual(ia.r50_fixed("謎の女性"),"Mujer misteriosa")
        self.assertIsNone(ia.r50_fixed("未確認の名前"))
        self.assertIsNone(ia.r50_fixed("\\V[1]"))
if __name__=="__main__":unittest.main()
