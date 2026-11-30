import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r14"))
from test_r14 import fixture,Client
import loose_catalog as registry
import extended as e
from player import digest
class Tests(unittest.TestCase):
    def test_manifest_scope(self):
        self.assertEqual(len(e.RULES),34)
        self.assertTrue(set(e.SELECTED).issubset(e.RULES))
        self.assertEqual({v[0] for v in e.RULES.values()},{"menu","notification","dialogue","option","dynamic"})
    def test_custom_macros_exact(self):
        source="Store is closed. Open from %d1:00 to %d2:00."
        masked,markers=e.normalize(source)
        self.assertEqual(markers,("%d1:00","%d2:00"))
        answer="La tienda está cerrada. Abre de {ia_dfu_0} a {ia_dfu_1}."
        restored=e.restore_markers(source,answer)
        self.assertEqual(restored,"La tienda está cerrada. Abre de %d1:00 a %d2:00.")
        self.assertEqual(e.validate("storeClosed",source,restored),restored)
        for bad in ("Abre de {ia_dfu_1} a {ia_dfu_0}.","Abre de {ia_dfu_0}.","Abre de {ia_dfu_0} a {ia_dfu_1}. %x"):
            self.assertRaises(ValueError,e.restore_markers,source,bad)
        self.assertRaises(ValueError,e.normalize,"Other %unknown")
        self.assertRaises(ValueError,e.normalize,"Already {ia_dfu_0}")
    def test_context_rephrase_keeps_macros_and_original_validation(self):
        original="Guild is closed. Open from %d1:00 to %d2:00."
        hinted=e.source_hint("guildClosed",original)
        self.assertIn("Opening hours",hinted)
        self.assertEqual(e.normalize(hinted)[1],e.normalize(original)[1])
        self.assertRaises(ValueError,e.source_hint,"guildClosed","Other guild text")
        self.assertRaises(ValueError,e.validate,"guildClosed",original,"La tienda está cerrada. Abre de %d1:00 a %d2:00.")
        self.assertRaises(ValueError,e.validate,"thisHouseHasNothingOfValue","This house has nothing of value.","Esta casa no tiene valor.")
        self.assertEqual(e.validate("thisHouseHasNothingOfValue","This house has nothing of value.","No hay objetos de valor en esta casa."),"No hay objetos de valor en esta casa.")
    def test_complete_schedule_sentences_and_correct_valuable_objects(self):
        original="Guild is closed. Open from %d1:00 to %d2:00."
        parts=e.source_parts("guildClosed",original)
        self.assertEqual(parts,("The guild is closed.","Opening hours are from %d1:00 to %d2:00."))
        self.assertEqual(e.normalize(parts[1])[1],("%d1:00","%d2:00"))
        self.assertEqual(e.validate("thisHouseHasNothingOfValue","This house has nothing of value.","No hay objetos valiosos en esta casa."),"No hay objetos valiosos en esta casa.")
        self.assertRaises(ValueError,e.validate,"guildClosed",original,"El gremio está cerrado. %d1:00 a %d2:00.")
        with patch.object(registry,"PUBLISHED_PINS",{}),patch.object(e,"RULES",{"guildClosed":e.RULES["guildClosed"]}):
            with tempfile.TemporaryDirectory() as d:
                exe,pins=fixture(Path(d)/"g")
                root=exe.parent;table=root/registry.CATALOG
                table.write_bytes(e.encode_table({"guildClosed":original}))
                pins["catalog"]=digest(table)
                registry.PUBLISHED_PINS[registry.inspect(exe)["arch"]]=dict(pins)
                class Schedule:
                    def __init__(self):self.calls=[]
                    def infer(self,lang,text):
                        self.calls.append(text)
                        return {"The guild is closed.":"El gremio está cerrado.","Opening hours are from":"El horario de apertura es de","to":"a"}[text]
                client=Schedule()
                rows,fail=e.prepare(exe,pins,client,"r19-schedule-test")
                self.assertEqual(fail,{})
                self.assertEqual(rows["guildClosed"],"El gremio está cerrado. El horario de apertura es de %d1:00 a %d2:00.")
                self.assertEqual(set(client.calls),{"The guild is closed.","Opening hours are from","to"})
                calls=list(client.calls)
                self.assertEqual(e.prepare(exe,pins,client,"r19-schedule-test"),(rows,{}))
                self.assertEqual(client.calls,calls)
    def test_custom_potion_and_injection(self):
        self.assertEqual(e.restore_markers("Weight: %kg kilograms","Peso: {ia_dfu_0} kilogramos"),"Peso: %kg kilogramos")
        self.assertEqual(e.restore_markers("Recipe for Potion of %po","Receta de poción de {ia_dfu_0}"),"Receta de poción de %po")
        self.assertRaises(ValueError,e.validate,"potionRecipeWeight","Weight: %kg kilograms","Peso: %po kilogramos")
        self.assertRaises(ValueError,e.validate,"potionRecipeWeight","Weight: %kg kilograms","Hola %kg amigo")
    def test_durable_catalog_install_restore(self):
        rules={k:e.RULES[k] for k in ("saveGame","thingJustDied")}
        with patch.object(registry,"PUBLISHED_PINS",{}),patch.object(e,"RULES",rules):
            with tempfile.TemporaryDirectory() as d:
                exe,pins=fixture(Path(d)/"g");c=Client()
                before={p.relative_to(exe.parent).as_posix():digest(p) for p in exe.parent.rglob("*") if p.is_file()}
                rows,fail=e.prepare(exe,pins,c,"r19-test")
                self.assertEqual(fail,{})
                calls=c.calls
                self.assertEqual(e.prepare(exe,pins,c,"r19-test"),(rows,{}));self.assertEqual(c.calls,calls)
                plan=e.make_plan(exe,pins,rows)
                self.assertEqual(e.publish(exe,plan),"installed")
                self.assertEqual(e.publish(exe,plan),"already-installed")
                self.assertEqual(e.read_table(exe.parent/e.DEST),rows)
                self.assertEqual(e.restore(exe,plan),"restored")
                self.assertEqual(before,{p.relative_to(exe.parent).as_posix():digest(p) for p in exe.parent.rglob("*") if p.is_file() and "IA Traductora" not in p.relative_to(exe.parent).parts})
                self.assertEqual(e.publish(exe,plan),"installed")
                target=exe.parent/e.DEST;target.write_bytes(b"user edited")
                self.assertRaises(ValueError,e.restore,exe,plan)
                self.assertEqual(target.read_bytes(),b"user edited")
    def test_foreign_and_incomplete_held(self):
        rules={k:e.RULES[k] for k in ("saveGame","thingJustDied")}
        with patch.object(registry,"PUBLISHED_PINS",{}),patch.object(e,"RULES",rules):
            with tempfile.TemporaryDirectory() as d:
                exe,pins=fixture(Path(d)/"g");rows,fail=e.prepare(exe,pins,Client(),"r19-test")
                self.assertRaises(ValueError,e.make_plan,exe,pins,{"saveGame":rows["saveGame"]})
                plan=e.make_plan(exe,pins,rows);target=exe.parent/e.DEST
                target.write_bytes(b"foreign")
                self.assertRaises(ValueError,e.publish,exe,plan)
                self.assertEqual(target.read_bytes(),b"foreign")
if __name__=="__main__":unittest.main()
