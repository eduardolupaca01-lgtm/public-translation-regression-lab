import tempfile
import unittest
from pathlib import Path
import evidence
import materialize as m

def tsv(rows):
    return ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            + "\n".join("5\t1\t1\t1\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%s" % r for r in rows))

class EvidenceTests(unittest.TestCase):
    def test_whole_label(self):
        result=evidence.locate(tsv([(1,1,30,40,80,20,90,"Juego"),(1,2,115,40,80,20,91,"nuevo")]),
                               "Juego nuevo",400,200)
        self.assertEqual(result,{"text":"Juego nuevo","bounds":[30,40,195,60]})

    def test_no_substring_or_cross_line(self):
        self.assertIsNone(evidence.locate(tsv([(1,1,20,30,80,20,90,"Continuacion")]),"Continue",400,200))
        self.assertIsNone(evidence.locate(tsv([(1,1,20,30,80,20,90,"Juego"),
                                              (2,1,20,60,80,20,90,"nuevo")]),"Juego nuevo",400,200))

    def test_ambiguous_or_distant_click(self):
        self.assertIsNone(evidence.locate(tsv([(1,1,20,30,80,20,90,"Settings"),
                                              (2,1,20,60,80,20,90,"Settings")]),"Settings",400,200))
        self.assertIsNone(evidence.locate(tsv([(1,1,20,30,80,20,90,"New"),
                                              (1,2,300,30,50,20,90,"Game")]),"New Game",400,200))

    def test_accents_and_scale(self):
        self.assertEqual(evidence.locate(tsv([(1,1,40,60,180,40,88,"CONFIGURACIÓN")]),
                                         "Configuración",400,200,2)["bounds"],[20,30,110,50])
        self.assertIsNone(evidence.locate(tsv([(1,1,40,60,180,40,15,"Settings")]),"Settings",400,200))

class TransactionTests(unittest.TestCase):
    def test_rollback_after_body_error(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bundle";q=Path(d)/"catalog"
            p.write_bytes(b"old-b");q.write_bytes(b"old-c")
            with self.assertRaisesRegex(RuntimeError,"body-error"):
                with m.installed([(p,b"old-b",b"new-b"),(q,b"old-c",b"new-c")]):
                    self.assertEqual(p.read_bytes(),b"new-b")
                    self.assertEqual(q.read_bytes(),b"new-c")
                    raise RuntimeError("body-error")
            self.assertEqual(p.read_bytes(),b"old-b")
            self.assertEqual(q.read_bytes(),b"old-c")

    def test_preexisting_drift_leaves_all_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bundle";q=Path(d)/"catalog"
            p.write_bytes(b"old-b");q.write_bytes(b"drift")
            with self.assertRaises(ValueError):
                with m.installed([(p,b"old-b",b"new-b"),(q,b"old-c",b"new-c")]):
                    self.fail("partial-install")
            self.assertEqual(p.read_bytes(),b"old-b")
            self.assertEqual(q.read_bytes(),b"drift")

    def test_inventory_detects_added_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"one").write_bytes(b"1")
            before=m.snapshot(root);(root/"two").write_bytes(b"2")
            self.assertNotEqual(before,m.snapshot(root))

if __name__=="__main__":
    unittest.main()
