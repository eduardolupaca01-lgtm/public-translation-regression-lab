import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from godot_runtime import acceptable, eligible

class Fix44Formats(unittest.TestCase):
    def test_numeric_percent_and_fraction(self):
        self.assertTrue(eligible("Gain 25% more points."))
        self.assertTrue(acceptable("Gain 25% more points.","Gana 25 % más puntos."))
        self.assertFalse(acceptable("Gain 25% more points.","Gana 25 puntos más."))
        self.assertFalse(acceptable("Gain 25% more points.","Gana 20% más puntos."))
        self.assertTrue(eligible("Complete 3/3."))
        for source in ("Hello %s","Use %d","50%name","Open res://x.gd","Open folder/file.txt","[url=x]Click[/url]"):
            self.assertFalse(eligible(source),source)

if __name__=="__main__":unittest.main()
