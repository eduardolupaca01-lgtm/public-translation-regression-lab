"""Controlled transaction and admission contracts, not native evidence."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import r36_approval as a
import r36_journal as j
import r36_router as router
class JournalTests(unittest.TestCase):
    def fixture(self,root):
        game=root/"game";game.mkdir();side=game/"IA Traductora";side.mkdir()
        out=root/"candidate";out.mkdir();(game/"menu").write_bytes(b"original")
        targets={"menu":(j.sha(b"original"),j.sha(b"translated")),
                 "Quests/story":(None,j.sha(b"story"))}
        for i,data in enumerate((b"translated",b"story")):(out/j.names(i)[1]).write_bytes(data)
        return game,side,side/"r36-mono",targets,out
    def test_create_replace_restore_cached_twice(self):
        with tempfile.TemporaryDirectory() as d:
            game,side,cache,targets,out=self.fixture(Path(d))
            j.publish(game,side,cache,targets,"a"*64,out)
            for _ in range(2):
                self.assertEqual(j.transition(game,cache,targets,"a"*64,True,lambda:None),"installed")
                self.assertEqual((game/"Quests/story").read_bytes(),b"story")
                self.assertEqual(j.transition(game,cache,targets,"a"*64,False,lambda:None),"restored")
                self.assertEqual((game/"menu").read_bytes(),b"original")
                self.assertFalse((game/"Quests/story").exists())
    def test_foreign_file_holds_before_journal(self):
        with tempfile.TemporaryDirectory() as d:
            game,side,cache,targets,out=self.fixture(Path(d));(game/"Quests").mkdir()
            (game/"Quests/story").write_bytes(b"story")
            with self.assertRaises(ValueError):j.publish(game,side,cache,targets,"a"*64,out)
            self.assertFalse(cache.exists())
    def test_partial_recovery_and_refuse_foreign_change(self):
        with tempfile.TemporaryDirectory() as d:
            game,side,cache,targets,out=self.fixture(Path(d))
            j.publish(game,side,cache,targets,"a"*64,out)
            (game/"menu").write_bytes(b"translated")
            self.assertEqual(j.state(game,targets,True),"pending")
            self.assertEqual(j.transition(game,cache,targets,"a"*64,False,lambda:None),"restored")
            j.transition(game,cache,targets,"a"*64,True,lambda:None)
            (game/"Quests/story").write_bytes(b"foreign")
            with self.assertRaises(ValueError):j.transition(game,cache,targets,"a"*64,False,lambda:None)
            self.assertEqual((game/"menu").read_bytes(),b"translated")
            self.assertEqual((game/"Quests/story").read_bytes(),b"foreign")
    def test_tampered_cache_and_wrong_pin_hold(self):
        with tempfile.TemporaryDirectory() as d:
            game,side,cache,targets,out=self.fixture(Path(d))
            j.publish(game,side,cache,targets,"a"*64,out)
            with self.assertRaises(ValueError):j.verify(cache,targets,"b"*64)
            (cache/j.names(0)[1]).write_bytes(b"wrong")
            with self.assertRaises(ValueError):j.transition(game,cache,targets,"a"*64,True,lambda:None)
            self.assertEqual((game/"menu").read_bytes(),b"original")
    def test_known_pins_and_scope_not_universal(self):
        self.assertEqual(len(a.MONO_TARGETS),4);self.assertEqual(len(a.IL_TARGETS),3)
        self.assertEqual(router.report("mono","available")["rows"],45)
        self.assertEqual(router.report("mono-legacy","available")["rows"],42)
        self.assertEqual(router.report("il2cpp","available")["rows"],30)
        self.assertFalse(router.report("il2cpp","available")["full_install"])
        with self.assertRaises(ValueError):a.validate({"pass":True})
        with self.assertRaises(ValueError):a.proof_gate({"pass":True})
if __name__=="__main__":unittest.main()
