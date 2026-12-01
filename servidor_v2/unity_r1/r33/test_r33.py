import contextlib,copy,json,sqlite3,tempfile,unittest
from pathlib import Path
from prepare import assemble,VERSIONS,MODERN
from memory_evidence import SOURCES,CONTEXT,read,reopened
from local_native import verify_receipt,FIELDS

class Contracts(unittest.TestCase):
    def test_all_six_prepared_projects_only_extend_disposable_copy(self):
        with tempfile.TemporaryDirectory() as d:
            for version in VERSIONS:
                path=Path(d)/version;assemble(path,version)
                runtime=path/"Assets/Runtime"
                for name in ("FirstAppearance.cs","OwnerFirstAppearanceHost.cs","Corpus.cs","LocalStore.cs"):
                    self.assertTrue((runtime/name).is_file())
                self.assertIn("PresentationStore", (runtime/"UnityOwnedHost.cs").read_text(encoding="utf8"))
                code=(path/"Assets/Player/R33Player.cs").read_text(encoding="utf8")
                self.assertEqual(code.startswith("#define IA_R33_TMP"),version in MODERN)
                self.assertTrue((path/"Assets/Editor/R33Build.cs").is_file())
                with self.assertRaises(ValueError):assemble(path,version)
            self.assertEqual(len(VERSIONS),6)
    def receipt(self):
        return dict({k:True for k in FIELDS},schema="unity-r33-owner-native-v1",unity="2022.3.62f1",backend="mono",
                    reopened=False,width=960,height=720,tmp_full_animation=True,hidden_frames=1,first_frame_pixels=200,
                    layout_2x_pixels=100,layout_3x_pixels=150)
    def test_native_receipt_cannot_be_promoted_from_partial_evidence(self):
        v=self.receipt()
        self.assertEqual(verify_receipt(v,"2022.3.62f1","mono",False,(960,720)),v)
        for k,bad in (("real_framebuffer",False),("tmp_full_animation",False),("hidden_frames",0),("layout_3x_pixels",0),
                      ("backend","il2cpp"),("reopened",True),("width",1024)):
            other=dict(v);other[k]=bad
            with self.assertRaises(ValueError):verify_receipt(other,"2022.3.62f1","mono",False,(960,720))
    def make_db(self,path):
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE queue(id TEXT,context TEXT,lang TEXT,source TEXT,model TEXT,priority INT,state TEXT,attempts INT,translated TEXT,error TEXT)")
            for i,((ident,lang),source) in enumerate(SOURCES.items()):
                db.execute("INSERT INTO queue VALUES(?,?,?,?,?,?,?,?,?,?)",(str(i),json.dumps([CONTEXT,ident]),lang,source,"model",0,"done",1,"answer "+ident,None))
    def test_exact_template_memory_and_reopened_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"queue.sqlite";self.make_db(path)
            first=read(path);self.assertEqual(reopened(first,read(path))["entries"],3)
            with contextlib.closing(sqlite3.connect(path)) as db, db:db.execute("UPDATE queue SET translated='other' WHERE id='1'")
            with self.assertRaisesRegex(ValueError,"REOPEN_DRIFT"):reopened(first,read(path))
            with contextlib.closing(sqlite3.connect(path)) as db, db:db.execute("UPDATE queue SET source='Coins: 1000000' WHERE lang='en'")
            with self.assertRaisesRegex(ValueError,"RUNTIME_VALUE_LEAK"):read(path)
    def test_evidence_reader_releases_file_before_rename(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"queue.sqlite";self.make_db(path)
            expected=read(path)
            moved=path.with_name("relocated.sqlite");path.rename(moved)
            self.assertEqual(read(moved),expected)
            moved.unlink()
            self.assertFalse(moved.exists())
    def test_extra_queue_entry_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"queue.sqlite";self.make_db(path)
            with contextlib.closing(sqlite3.connect(path)) as db, db:db.execute("INSERT INTO queue SELECT * FROM queue LIMIT 1")
            with self.assertRaisesRegex(ValueError,"CACHE_COUNT"):read(path)
if __name__=="__main__":unittest.main()
