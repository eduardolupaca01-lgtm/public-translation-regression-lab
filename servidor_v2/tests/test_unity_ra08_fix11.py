import hashlib
import json
import os
import sys
import zipfile
import io
import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra

def fixture(root, plugin="UnityRA.Mono.dll", proxy="winhttp.dll", extra="BepInEx/patchers/UnityRA.Boot.dll"):
    root=Path(root);game=root/"Fixture.exe";game.write_bytes(b"synthetic fixture, not a runnable game")
    side=root/"IA Traductora";(side/"payload").mkdir(parents=True)
    engine=side/"engine";engine.mkdir()
    names=[proxy,"BepInEx/plugins/UnityRA/"+plugin]
    if extra:names.append(extra)
    files=[]
    for index,name in enumerate(names):
        raw=("test-only "+name).encode();staged=side/"payload"/("%04d.bin"%index);staged.write_bytes(raw)
        target=root.joinpath(*name.split("/"));target.parent.mkdir(parents=True,exist_ok=True);os.link(staged,target)
        files.append({"Name":name,"Size":len(raw),"SHA256":ra.digest(raw)})
    game_sha=ra.digest(game.read_bytes())
    dep={"Schema":"unity-ra-deployment-v1","Profile":"ra11-fixture","ArchiveSHA256":"a"*64,
         "EXE":game.name,"GameSHA256":game_sha,"Files":files}
    raw=ra.canonical(dep);(side/"deployment.json").write_bytes(raw)
    plan=ra.canonical({"schema":ra.PLAN_SCHEMA,"game_sha256":game_sha,"inventory_state":"surveyed",
          "startup_seconds":25,"candidates":0,"skipped":0,"limited":False,"units":[]})
    (side/"preparation-v1.json").write_bytes(plan)
    assets=["IATraductora.exe"]+[f"models/opus_{lang}_es/{n}" for lang in ("en","ja")
             for n in ("model.bin","config.json","source.spm","target.spm","OPUS_LICENSE.txt","shared_vocabulary.json")]
    manifest={}
    for name in assets:
        p=engine.joinpath(*name.split("/"));p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(("test-only "+name).encode());manifest[name]=ra.digest(p.read_bytes())
    (side/"translation-owner-v1.json").write_bytes(ra.canonical({
       "schema":ra.OWNER_SCHEMA,"game_sha256":game_sha,"profile":dep["Profile"],
       "deployment_sha256":ra.digest(raw),"plan_sha256":ra.digest(plan),"engine_sha256":manifest}))
    return game,side,engine

class Fix11InstallationContracts(unittest.TestCase):
    def test_actual_mono_boot_filename_is_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            game,side,engine=fixture(td)
            result=ra.verified_installation(game,engine)
            self.assertEqual(result[0],side.resolve())
            self.assertEqual(result[-1],[])

    def test_alternative_single_mono_proxy_is_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            game,side,engine=fixture(td,proxy="version.dll")
            self.assertEqual(ra.verified_installation(game,engine)[-1],[])

    def test_foreign_patcher_is_not_authorized(self):
        for name in ("BepInEx/patchers/Foreign.dll","BepInEx/patchers/UnityRA.Boot.dll/other",
                     "BepInEx/patchers/unityra.boot.dll","BepInEx/patchers/UnityRA.Boot.dll.exe"):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as td:
                game,side,engine=fixture(td,extra=name)
                with self.assertRaisesRegex(ValueError,"IA_UNITY_RA_DEPLOYMENT_FILES"):
                    ra.verified_installation(game,engine)

    def test_boot_patcher_and_alternative_proxy_are_mono_only(self):
        for proxy,extra in (("winhttp.dll","BepInEx/patchers/UnityRA.Boot.dll"),("version.dll",None)):
            with self.subTest(proxy=proxy),tempfile.TemporaryDirectory() as td:
                game,side,engine=fixture(td,plugin="UnityRA.IL2CPP.dll",proxy=proxy,extra=extra)
                with self.assertRaisesRegex(ValueError,"IA_UNITY_RA_DEPLOYMENT_BACKEND_MISMATCH"):
                    ra.verified_installation(game,engine)

    def test_both_proxies_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            game,side,engine=fixture(td,extra="version.dll")
            with self.assertRaisesRegex(ValueError,"IA_UNITY_RA_DEPLOYMENT_NOT_ACTIVE"):
                ra.verified_installation(game,engine)

    def test_patcher_same_bytes_is_not_owned_without_hardlink(self):
        with tempfile.TemporaryDirectory() as td:
            game,side,engine=fixture(td)
            p=game.parent/"BepInEx/patchers/UnityRA.Boot.dll";raw=p.read_bytes();p.unlink();p.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,"IA_UNITY_RA_DEPLOYMENT_NOT_ACTIVE"):
                ra.verified_installation(game,engine)

    def test_patcher_tamper_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            game,side,engine=fixture(td)
            (game.parent/"BepInEx/patchers/UnityRA.Boot.dll").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"IA_UNITY_RA_DEPLOYMENT_NOT_ACTIVE"):
                ra.verified_installation(game,engine)

    def test_owner_and_plan_checks_are_not_relaxed(self):
        with tempfile.TemporaryDirectory() as td:
            game,side,engine=fixture(td)
            (side/"preparation-v1.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError,"IA_UNITY_RA_PLAN_SHA_MISMATCH"):
                ra.verified_installation(game,engine)


class Fix11PackagedAdapterContracts(unittest.TestCase):
    def package(self,root,boot=True,bad_hash=False):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
        data=io.BytesIO()
        with zipfile.ZipFile(data,"w") as z:
            names=["winhttp.dll","doorstop_config.ini","BepInEx/core/BepInEx.dll","BepInEx/plugins/UnityRA/UnityRA.Mono.dll"]
            if boot:names.append("BepInEx/patchers/UnityRA.Boot.dll")
            for name in names:z.writestr(name,b"synthetic named entry")
        raw=data.getvalue();p=Path(root)/"package.exe"
        with zipfile.ZipFile(p,"w") as z:
            z.writestr("unity-ra/ra08-mono-x64.zip",raw)
            z.writestr("manifest.json",json.dumps({"files":{"unity-ra/ra08-mono-x64.zip":"0"*64 if bad_hash else ra.digest(raw)}}))
        return p
    def test_native_lab_contains_boot_file(self):
        with tempfile.TemporaryDirectory() as td:
            p=self.package(td)
            import probe_unity_ra07_package as probe
            payload,digest=probe.adapter_payload(p,True)
            self.assertIn("BepInEx/patchers/UnityRA.Boot.dll",payload)
            self.assertEqual(len(payload),5)
    def test_native_lab_refuses_missing_patch_or_bad_hash(self):
        for boot,corrupt,code in ((False,False,"REAL_ADAPTER_INCOMPLETE"),(True,True,"REAL_ADAPTER_HASH")):
            with self.subTest(code=code),tempfile.TemporaryDirectory() as td:
                p=self.package(td,boot,corrupt)
                import probe_unity_ra07_package as probe
                with self.assertRaisesRegex(RuntimeError,code):probe.adapter_payload(p,True)
    def test_native_lab_does_not_silently_use_sentinels(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"empty.zip"
            with zipfile.ZipFile(p,"w"):pass
            sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
            import probe_unity_ra07_package as probe
            with self.assertRaisesRegex(RuntimeError,"REAL_ADAPTER_MISSING"):probe.adapter_payload(p,True)

if __name__=="__main__":unittest.main()
