import csv,json,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r2"))
from unity_pipeline import Queue
from narrative import *

class NarrativeTests(unittest.TestCase):
    def csv(self,p,rows):
        with p.open("w",encoding="utf-8-sig",newline="") as f:csv.writer(f).writerows(rows)
    def test_localization_keys_and_spanish(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"strings.csv"
            self.csv(p,[["Key","Id","English(en)","Spanish(es)","Shared Comments"],["menu", "42","Open","Abrir","not translated"],["scene","43","Next scene.","","author comment"]])
            before=p.read_bytes()
            rows=list(localization_csv(p,"UI","en","English(en)","Spanish(es)"))
            self.assertEqual([x.key for x in rows],["id:42","id:43"])
            q=Queue(root)
            self.assertEqual(queue_entries(q,rows),{"queued":1,"existing_es":1,"unsupported":0})
            self.assertEqual(q.counts(),{"pending":1});q.close()
            self.assertEqual(p.read_bytes(),before)
    def test_localization_duplicate_id(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"strings.csv";self.csv(p,[["Key","Id","en"],["a","1","Open"],["b","1","Close"]])
            self.assertRaises(ValueError,lambda:list(localization_csv(p,"menu","en","en")))
    def test_localization_no_key_id_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"strings.csv";self.csv(p,[["Id","ja"],["9","こんにちは"]])
            self.assertEqual(list(localization_csv(p,"dialogue","ja","ja"))[0].key,"id:9")
    def test_yarn_actual_csv_shape(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"yarn.csv";self.csv(p,[["id","text","file","node","lineNumber","lock","comment"],["line:a1","Open\r\nNext.","test.yarn","Start","8","abc","developer-only"],["line:b2","Open","test.yarn","Later","9","xyz",""]])
            rows=list(yarn_csv(p,"Story","en"))
            self.assertEqual(rows[0].text,"Open\r\nNext.");self.assertEqual(rows[0].context,"Story/Start")
            q=Queue(d);self.assertEqual(queue_entries(q,rows)["queued"],2);self.assertEqual(q.counts(),{"pending":2});q.close()
    def test_yarn_markup_not_silently_sent(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"yarn.csv";self.csv(p,[["id","text"],["line:abc","[wave]Hello[/wave]"],["line:def","[plural value={0} one=one other=other/]"]])
            q=Queue(d)
            self.assertEqual(queue_entries(q,yarn_csv(p,"Story","en")),{"queued":0,"existing_es":0,"unsupported":2});q.close()
    def test_ink_naninovel_timeline_explicit_exports(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"export.json"
            for adapter in ("ink","naninovel","timeline","custom"):
                with self.subTest(adapter=adapter):
                    data={"schema":"unity-presentation-export-v1","adapter":adapter,"language":"ja","entries":[{"id":"a","context":"intro","role":"subtitle","text":"こんにちは"},{"id":"b","context":"intro","role":"choice","text":"次へ"}]}
                    p.write_text(json.dumps(data),encoding="utf8")
                    entries=list(authored_export(p,adapter,"ja"))
                    self.assertEqual(entries[0].context,"intro/subtitle");self.assertEqual(entries[1].key,"b")
                    q=Queue(d);self.assertEqual(queue_entries(q,entries)["queued"],2);q.close()
            p.write_text('{"inkVersion":21,"root":[]}',encoding="utf8")
            self.assertRaises(ValueError,lambda:list(authored_export(p,"ink","ja")))
    def test_smart_string_logic_deferred(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"strings.csv";self.csv(p,[["Key","en"],["a","You have {0:plural:one coin|many coins}"],["b","Open {player}"]])
            q=Queue(d)
            self.assertEqual(queue_entries(q,localization_csv(p,"UI","en","en")),{"queued":1,"existing_es":0,"unsupported":1});q.close()
    def test_large_yarn_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"large.csv"
            with p.open("w",encoding="utf8",newline="") as f:
                w=csv.writer(f);w.writerow(["id","text","node"]);w.writerows(("line:x"+str(i),"Open "+str(i),"Start") for i in range(100001))
            count=0
            for last in yarn_csv(p,"Story","en"):count+=1
            self.assertEqual(count,100001);self.assertEqual(last.key,"line:x100000")
if __name__=="__main__":unittest.main()
