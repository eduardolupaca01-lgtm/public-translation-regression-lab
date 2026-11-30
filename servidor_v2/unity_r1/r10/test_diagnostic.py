import tempfile,unittest,sys,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from fixtures import make_game,tiny_package
from installer import install,sidecar
from diagnostic import diagnostic

def hashes(root):
    from player import digest
    return {p.relative_to(root).as_posix():digest(p) for p in root.rglob("*") if p.is_file()}
class DiagnosticTests(unittest.TestCase):
    def test_profiles_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i,(backend,arch,version,steam) in enumerate([("mono","x86","3.5.7f1",False),("mono","x64","2022.3.62f1",False),("il2cpp","x64","6000.0.62f1",True)]):
                exe,pin=make_game(root/str(i),backend=backend,arch=arch,version=version,steam=steam)
                before=hashes(exe.parent)
                v=diagnostic(exe)
                self.assertEqual((v["backend"],v["arch"],v["version"],v["steam"]),(backend,arch,version,steam))
                self.assertFalse(v["native_certified"]);self.assertFalse(v["install_enabled"])
                self.assertEqual(v["runtime"],"absent")
                self.assertEqual(hashes(exe.parent),before);self.assertFalse((exe.parent/"IA Traductora").exists())
    def test_installed_state_requires_independent_pins(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe,approval=make_game(root/"game")
            package,pins=tiny_package(root/"build")
            install(exe,package,pins["package_sha256"],pins["manifest_sha256"],approval)
            before=hashes(exe.parent)
            self.assertEqual(diagnostic(exe)["runtime"],"present-unverified")
            report=diagnostic(exe,approval,pins["manifest_sha256"])
            self.assertEqual(report["runtime"],"verified");self.assertFalse(report["install_enabled"])
            self.assertEqual(diagnostic(exe,"0"*64,pins["manifest_sha256"])["runtime"],"verification-failed")
            self.assertEqual(hashes(exe.parent),before)
    def test_protected_profile_never_installable(self):
        with tempfile.TemporaryDirectory() as d:
            exe,_=make_game(Path(d)/"g",backend="il2cpp",steam=True)
            (exe.parent/"EasyAntiCheat").mkdir()
            report=diagnostic(exe)
            self.assertEqual(report["route"],"hold");self.assertIn("protected-launch-indicator",report["reasons"])
            self.assertFalse(report["install_enabled"])
    def test_wrong_pins_and_bad_exe(self):
        with tempfile.TemporaryDirectory() as d:
            exe,_=make_game(Path(d)/"g")
            self.assertRaises(ValueError,diagnostic,exe,"0"*64,None)
            p=Path(d)/"bad.exe";p.write_bytes(b"not a player")
            self.assertRaises(ValueError,diagnostic,p)
if __name__=="__main__":unittest.main()
