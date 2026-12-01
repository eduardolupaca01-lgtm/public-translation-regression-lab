"""Controlled contracts are never promoted to native execution."""
import copy,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import r35_family as f
import r35_catalog as c
from r35_matrix import rows
from fixtures import make_game,tiny_package,write_serialized
from installer import sidecar

class Contracts(unittest.TestCase):
    def test_all_manifest_profiles_are_distinct(self):
        values=rows();self.assertEqual(len(values),64)
        self.assertEqual(len({x["version"] for x in values}),28)
        self.assertEqual(sum(x["backend"]=="mono" for x in values),36)
    def test_independent_owner_pin_and_sidecar_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);pkg,pins=tiny_package(root/"package")
            for i,(version,backend,arch) in enumerate((("3.5.7f1","mono","x86"),("5.6.2f1","mono","x64"),
                ("2018.1.0f1","il2cpp","x86"),("2022.3.62f1","mono","x64"),("6000.0.62f1","il2cpp","x64"))):
                exe,pin=make_game(root/str(i),version=version,backend=backend,arch=arch)
                self.assertEqual(f.diagnose(exe)["route"],"owner-pin-required")
                self.assertFalse(f.diagnose(exe,"0"*64)["owner_sidecar_install_enabled"])
                self.assertEqual(f.diagnose(exe,pin)["route"],"verified-owner-sidecar")
                self.assertFalse(f.diagnose(exe,pin)["automatic_game_patch_enabled"])
                manifest=pins["manifest_sha256"];package_sha=pins["package_sha256"]
                with self.assertRaises(ValueError):f.operate("install",exe,"0"*64,manifest,pkg,package_sha,closed=lambda _:None)
                self.assertFalse((exe.parent/"IA Traductora").exists())
                self.assertEqual(f.operate("install",exe,pin,manifest,pkg,package_sha,closed=lambda _:None),"installed")
                self.assertEqual(f.operate("restore",exe,pin,manifest,closed=lambda _:None),"restored")
                self.assertEqual(f.operate("reactivate",exe,pin,manifest,package_sha=package_sha,closed=lambda _:None),"reactivated")
                self.assertEqual(f.operate("restore",exe,pin,manifest,closed=lambda _:None),"restored")
                self.assertEqual((exe.parent/"save.dat").read_bytes(),b"original-save")
    def test_protected_steam_unknown_and_preview_hold(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            exe,pin=make_game(root/"steam",steam=True);self.assertEqual(f.diagnose(exe,pin)["route"],"hold")
            exe,pin=make_game(root/"protected");(exe.parent/"EasyAntiCheat").mkdir()
            self.assertFalse(f.diagnose(exe,pin)["owner_sidecar_install_enabled"])
            exe,pin=make_game(root/"preview",version="7000.0.0a1")
            self.assertEqual(f.diagnose(exe,pin)["route"],"hold")
            exe,pin=make_game(root/"conflict");write_serialized(exe.parent/"Game_Data/resources.assets","2017.4.6f1")
            self.assertEqual(f.diagnose(exe,pin)["route"],"hold")
    def test_catalog_location_not_tied_to_game_or_bundle_filename(self):
        class Graph:
            string_keys={"Custom_en":0};buckets=[[2]]
            def location(self,i):return {"entry":i,"type":"UnityEngine.Localization.Tables.StringTable","internal_id":"Assets/Custom_en.asset"}
            def dependencies(self,i):return [{"entry":7,"internal_id":"{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/custom-abc.bundle"}]
        loc,deps=c.locate(Graph(),"Custom_en")
        self.assertEqual(deps,{"StandaloneWindows64/custom-abc.bundle":7})
        class Remote(Graph):
            def dependencies(self,i):return [{"entry":7,"internal_id":"https://example.org/game.bundle"}]
        with self.assertRaises(ValueError):c.locate(Remote(),"Custom_en")
    def test_full_audit_includes_unedited_dependencies(self):
        class Graph:
            string_keys={"Inventory_en":0,"Dialogue_en":1}
            buckets=[[2],[3]]
            def location(self,i):return {"entry":i,"type":"UnityEngine.Localization.Tables.StringTable","internal_id":"Assets/Table.asset"}
            def dependencies(self,i):
                name="inventory.bundle" if i==2 else "dialogue.bundle"
                return [{"entry":i+10,"internal_id":"{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/"+name}]
        graph=Graph();rows=[{"table":"Inventory_en"}]
        edited,addresses,deps=c.audit_scope(graph,rows)
        self.assertEqual((edited,addresses,deps),(["Inventory_en"],["Inventory_en"],["StandaloneWindows64/inventory.bundle"]))
        edited,addresses,deps=c.audit_scope(graph,rows,["Dialogue_en","Inventory_en"])
        self.assertEqual(edited,["Inventory_en"])
        self.assertEqual(addresses,["Dialogue_en","Inventory_en"])
        self.assertEqual(deps,["StandaloneWindows64/dialogue.bundle","StandaloneWindows64/inventory.bundle"])
        with self.assertRaises(ValueError):c.audit_scope(graph,rows,["Unknown_en"])
    def test_unedited_table_and_shared_keys_must_remain_exact(self):
        before={"Inventory_en":{"tree":{"text":"Open"},"shared":{"id":1}},
                "Dialogue_en":{"tree":{"text":"Already translated"},"shared":{"id":2}}}
        expected={"Inventory_en":{"text":"Abrir"}}
        after=copy.deepcopy(before);after["Inventory_en"]["tree"]=expected["Inventory_en"]
        c.verify_audited_trees(before,after,expected)
        for target in ("missing","text","shared"):
            bad=copy.deepcopy(after)
            if target=="missing":del bad["Dialogue_en"]
            elif target=="text":bad["Dialogue_en"]["tree"]["text"]="Changed"
            else:bad["Dialogue_en"]["shared"]["id"]=3
            with self.assertRaises(ValueError):c.verify_audited_trees(before,bad,expected)
    def test_combined_receipt_requires_full_28_object_audit(self):
        proof={"pass":True,"rows":10,"changed_objects":3,"original_objects":28,
            "preserved_objects":25,"audited_tables":sorted(c.tables.previous.EXPECTED),
            "modified_tables":sorted({s[0] for s in c.inventory.SPECS}),
            "audit_dependencies":[c.baseline.m.BUNDLE],"typed_roundtrip":True,
            "unrelated_objects_unchanged":True,"resource_streams_unchanged":True,"shared_keys_unchanged":True}
        self.assertEqual(c.known_fixture_scope(proof),proof)
        for field,value in (("original_objects",27),("preserved_objects",24),("rows",9),
                ("audited_tables",proof["modified_tables"]),("modified_tables",proof["audited_tables"]),
                ("unrelated_objects_unchanged",False),("audit_dependencies",[])):
            with self.assertRaises(ValueError):c.known_fixture_scope(dict(proof,**{field:value}))
    def test_select_only_exact_plain_authored_identity(self):
        row={"table":"Custom_en","bundle":"custom.bundle","asset":"Assets/Custom_en.asset","path_id":5,"id":9,"key":"open","source":"Open the door"}
        tree={"m_TableData":[{"m_Id":9,"m_Localized":"Open the door"},{"m_Id":10,"m_Localized":"Unrelated"}]}
        rec={"Custom_en":{"entries":[{**row,"plain":True}],"tree":tree}}
        edit={**row,"answer":"Abre la puerta"}
        expected=c.selected(rec,[edit])
        self.assertEqual(expected["Custom_en"]["m_TableData"][0]["m_Localized"],"Abre la puerta")
        self.assertEqual(expected["Custom_en"]["m_TableData"][1],tree["m_TableData"][1])
        self.assertEqual(tree["m_TableData"][0]["m_Localized"],"Open the door")
        for key,value in (("id",10),("source","Wrong"),("key","foreign"),("answer","Open the door"),("answer","{player}"),("bundle","other.bundle")):
            with self.assertRaises(ValueError):c.selected(rec,[{**edit,key:value}])
        with self.assertRaises(ValueError):c.selected(rec,[edit,edit])
        rec["Custom_en"]["entries"][0]["plain"]=False
        with self.assertRaises(ValueError):c.selected(rec,[edit])
if __name__=="__main__":unittest.main()
