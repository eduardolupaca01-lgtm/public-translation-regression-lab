import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from IATraductora import r58_age_course_surface,quality_reason
class AgeCourse(unittest.TestCase):
    def test_two_exact_units(self):
        raw="私は25歳で大学3年です。"
        out=r58_age_course_surface("ja",raw,"Tengo veinticinco años y estoy en tercer año de universidad.")
        self.assertEqual(out,"Tengo 25 años y estoy en 3.º año de universidad.")
        self.assertIsNone(quality_reason("ja",raw,out))
    def test_mismatch_and_unrelated(self):
        raw="私は25歳で大学3年です。"
        for out in ["Tengo veinticuatro años y estoy en tercer año de universidad.","Tengo veinticinco años y estoy en segundo año de universidad.","Tengo veinticinco años y estudio en la universidad."]:
            self.assertEqual(r58_age_course_surface("ja",raw,out),out)
        self.assertEqual(r58_age_course_surface("en",raw,"third year"),"third year")
if __name__=="__main__":unittest.main()
