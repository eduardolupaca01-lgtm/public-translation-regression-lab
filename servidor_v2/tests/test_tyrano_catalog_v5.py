import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from tyrano_runtime import catalog_tyrano, cached_catalog_tyrano

class TyranoCatalogV5Tests(unittest.TestCase):
    def test_prepares_inline_text_and_literal_macro_choices_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            scenes=root/"data"/"scenario";scenes.mkdir(parents=True)
            (scenes/"first.ks").write_text(
                'First[r]Second[p]\n'
                '[font color="white"]Third[resetfont][p]\n'
                '[macro name="fixture"]\n'
                '[glink text="Open menu" target="*menu"]\n'
                '[glink text="%caption" target="*menu"]\n'
                'Not safe macro body\n[endmacro]\n'
                '[iscript]\n[glink text="Never translate code"]\n[endscript]\n'
                '[eval exp="example"]Do not prewarm unknown command\n'
                '[button graphic="button/save.png" target="*save"]\n',
                encoding="utf8")
            result=catalog_tyrano(root,scenes)
            found=[x["text"] for x in result["items"]]
            self.assertEqual(found,["Open menu","First","Second","Third"])
            self.assertEqual(result["choices"],1)

    def test_cache_invalidates_changed_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            scenes=root/"data/scenario";scenes.mkdir(parents=True)
            (root/"IA Traductora/.local/Rpg/cache").mkdir(parents=True)
            f=scenes/"first.ks";f.write_text("First",encoding="utf8")
            self.assertEqual(cached_catalog_tyrano(root,scenes)["items"][0]["text"],"First")
            self.assertEqual(cached_catalog_tyrano(root,scenes)["items"][0]["text"],"First")
            f.write_text("Second line",encoding="utf8")
            self.assertEqual(cached_catalog_tyrano(root,scenes)["items"][0]["text"],"Second line")

if __name__=="__main__": unittest.main()
