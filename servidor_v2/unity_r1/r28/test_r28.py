import tempfile
import unittest
from unittest.mock import patch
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

    def test_parser_process_finishes_before_assets_are_deleted(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"assets").mkdir()
            inputs=[]
            for name in ("discovery.json","plan.json","report.json"):
                p=root/name;p.write_text("{}",encoding="utf8");inputs.append(p)
            def child(*args,**kwargs):
                self.assertTrue((root/"assets").is_dir())
                self.assertTrue(kwargs["check"])
                self.assertIn("--prepare-child",args[0])
            def ready(p):
                self.assertEqual(p,root.resolve())
                self.assertFalse((root/"assets").exists())
                return "player","changes"
            with patch.object(m.subprocess,"run",side_effect=child),patch.object(m,"read_prepared",side_effect=ready):
                self.assertEqual(m.prepare_isolated(root,*inputs),("player","changes"))

    def test_prepared_receipt_rejects_wrong_hash_and_foreign_target(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);player_root=root/"player";player_root.mkdir()
            candidate=root/"candidate";candidate.mkdir()
            player=player_root/"Chop Chop.exe";player.write_bytes(b"fixture")
            catalog=player_root/"Chop Chop_Data"/"StreamingAssets"/"aa"/"catalog.json"
            bundle=catalog.parent.joinpath(*m.relative_parts(m.BUNDLE))
            bundle.parent.mkdir(parents=True)
            oldb,newb,oldc,newc=b"old bundle",b"new bundle",b"old catalog",b"new catalog"
            bundle.write_bytes(oldb);catalog.write_bytes(oldc)
            (candidate/"bundle.bin").write_bytes(newb);(candidate/"catalog.json").write_bytes(newc)
            sha=m.labels.sha
            doc={"schema":"unity-r28-prepared-v1","player":player.name,"files":[
                 {"target":bundle.relative_to(player_root).as_posix(),"payload":"bundle.bin",
                  "old":sha(oldb),"new":sha(newb)},
                 {"target":catalog.relative_to(player_root).as_posix(),"payload":"catalog.json",
                  "old":sha(oldc),"new":sha(newc)}]}
            import json
            receipt=candidate/"receipt.json"
            def write():
                receipt.write_text(json.dumps(doc),encoding="utf8")
            write()
            with patch.object(m,"inspect",return_value={"version":"2020.3.12f1","arch":"x64","backend":"il2cpp"}),\
                 patch.object(m,"BEFORE",sha(oldb)),patch.object(m,"AFTER",sha(newb)),\
                 patch.object(m.labels,"CATALOG_PIN",sha(oldc)),patch.object(m,"CATALOG_AFTER",sha(newc)):
                found,changes=m.read_prepared(root)
                self.assertEqual(found,player)
                self.assertEqual(changes,[(bundle,oldb,newb),(catalog,oldc,newc)])
                (candidate/"bundle.bin").write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError,"prepared-resource-hash"):
                    m.read_prepared(root)
                (candidate/"bundle.bin").write_bytes(newb)
                doc["files"][0]["target"]="../candidate/bundle.bin";write()
                with self.assertRaises(ValueError):
                    m.read_prepared(root)

if __name__=="__main__":
    unittest.main()
