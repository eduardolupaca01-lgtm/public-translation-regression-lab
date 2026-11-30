import json,struct,tempfile,unittest,zipfile
from pathlib import Path
import native_gameplay as n
import api_matrix as a
from windows_input import client_point,typing_events

class R25Contracts(unittest.TestCase):
    def test_owned_client_geometry(self):
        self.assertEqual(client_point((10,20,970,740),128,100),(394,380))
        self.assertRaises(ValueError,client_point,(0,0,960,720),320,100)
        self.assertRaises(ValueError,client_point,(0,0,960,720),128,-1)
    def test_fixture_name_only(self):
        self.assertEqual(typing_events("Unity QA"),[(85,True),(78,False),(73,False),(84,False),(89,False),(32,False),(81,True),(65,True)])
        self.assertRaises(ValueError,typing_events,"foreign")
    def test_unmodified_english_intermediate_prompt(self):
        raw=b"Quest: _TUTOR__\nQRC:\nMessage:  1025\n<ce> Page 5\n<ce> Open spellbook.\n\nQBN:\n prompt 1025 yes _yes4_ no _no_\n"
        self.assertEqual(n.original_prompt(raw,1025),"Page 5 Open spellbook.")
        for bad in (raw.replace(b"prompt 1025",b"say 1025"),raw.replace(b"_yes4_",b"_wrong_"),raw.replace(b"<ce> Open",b"<lt> Open")):
            self.assertRaises(ValueError,n.original_prompt,bad,1025)
    def test_broad_matrix_uses_actual_known_manifest_pins(self):
        rows=a.matrix()
        self.assertEqual(tuple(rows),a.VERSIONS)
        self.assertEqual(len(rows),10)
        for r in rows.values():
            self.assertEqual((r["arch"],r["backend"]),("x64","mono"))
            self.assertEqual(len(r["sha256"]),64)
    def test_reference_allowlist_only_actual_managed_engine_and_framework(self):
        for path in ("Game_Data/Managed/UnityEngine.dll","root/Game_Data/Managed/UnityEngine.CoreModule.dll","Game_Data/Managed/mscorlib.dll","Game_Data/Managed/Unity.TextMeshPro.dll"):
            self.assertIsNotNone(a.reference_name(path))
        for path in ("Game_Data/Managed/Assembly-CSharp.dll","Game_Data/Managed/GameAssembly.dll","Game_Data/Plugins/UnityEngine.dll","outside/Managed/UnityEngine.dll","Game_Data/Managed/UnityEngine.exe"):
            self.assertIsNone(a.reference_name(path))
        self.assertRaises(ValueError,a.reference_name,"../Game_Data/Managed/UnityEngine.dll")
    def test_unavailable_does_not_accept_unexpected_compiler_errors(self):
        self.assertTrue(a.unavailable({"success":False,"diagnostic_codes":["0246"]}))
        self.assertFalse(a.unavailable({"success":False,"diagnostic_codes":["0246","0012"]}))
        self.assertFalse(a.unavailable({"success":False,"diagnostic_codes":[]}))
        self.assertFalse(a.unavailable({"success":True,"diagnostic_codes":[]}))
    def test_reference_extraction_bytes_and_refusal(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);z=root/"fixture.zip"
            with zipfile.ZipFile(z,"w") as w:
                for name,data in (("mscorlib.dll",b"framework"),("UnityEngine.dll",b"native"),("Assembly-CSharp.dll",b"game")):
                    w.writestr("Game_Data/Managed/"+name,data)
            row={"size":z.stat().st_size,"sha256":hashlib.sha256(z.read_bytes()).hexdigest()}
            refs=a.extract_references(z,row,root/"refs")
            self.assertEqual({p.name:p.read_bytes() for p in refs},{"mscorlib.dll":b"framework","UnityEngine.dll":b"native"})
            self.assertRaises(ValueError,a.extract_references,z,{**row,"sha256":"0"*64},root/"bad")

if __name__=="__main__":unittest.main()
