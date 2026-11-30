import contextlib,io,json,os,subprocess,sys,tempfile,threading,time,unittest,zipfile
from pathlib import Path
from fixtures import make_game,tiny_package,write_pe,write_serialized
from player import inspect,verify_owner,digest,pe,relative_parts
from installer import install,restore,reactivate,verify_installed,operation_lock,sidecar,FILES,MANIFEST,RECEIPT,model_identity,build_package
from unity_runtime import run_session

def installed(root,backend="mono",steam=False,arch="x64"):
    exe,approval=make_game(root/"game",backend=backend,arch=arch,steam=steam)
    package,pins=tiny_package(root/"build")
    return exe,approval,package,pins
def activate(exe,approval,package,pins):
    return install(exe,package,pins["package_sha256"],pins["manifest_sha256"],approval)
def original_hashes(root):
    return {f.relative_to(root).as_posix():digest(f) for f in root.rglob("*") if f.is_file() and "IA Traductora" not in f.relative_to(root).parts}

class PlayerTests(unittest.TestCase):
    def test_legacy_and_modern_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i,(version,backend,arch,fmt) in enumerate([("3.5.7f1","mono","x86",9),("5.6.7f1","mono","x64",17),("2018.4.36f1","il2cpp","x64",17),("2022.3.62f1","mono","x64",22),("6000.0.62f1","il2cpp","x64",22)]):
                with self.subTest(version=version):
                    exe,approval=make_game(root/str(i),version=version,backend=backend,arch=arch,fmt=fmt)
                    info=inspect(exe)
                    self.assertEqual((info["backend"],info["arch"],info["version"]),(backend,arch,version))
                    self.assertFalse(info["native_certified"])
                    verify_owner(exe,exe.parent/"unity-translation-owner.json",approval)
    def test_store_detection_keeps_native_launch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"steamapps"/"common"/"Game"
            exe,approval=make_game(root,steam=True)
            self.assertTrue(inspect(exe)["steam"]);self.assertEqual(inspect(exe)["route"],"store-native-owner-adapter-required")
            before=original_hashes(root);verify_owner(exe,root/"unity-translation-owner.json",approval)
            self.assertEqual(original_hashes(root),before);self.assertFalse((root/"steam_appid.txt").exists())
    def test_protected_and_unknown_il2cpp_hold(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval=make_game(Path(d)/"g",backend="il2cpp")
            meta=exe.parent/"Game_Data/il2cpp_data/Metadata/global-metadata.dat"
            meta.write_bytes(b"unknown-protected")
            self.assertEqual(inspect(exe)["route"],"hold")
            self.assertRaises(ValueError,verify_owner,exe,exe.parent/"unity-translation-owner.json",approval)
            meta.write_bytes(b"\xaf\x1b\xb1\xfa"+(29).to_bytes(4,"little"))
            (exe.parent/"EasyAntiCheat").mkdir()
            self.assertEqual(inspect(exe)["route"],"hold")
    def test_unity_66_real_metadata_header_profile(self):
        with tempfile.TemporaryDirectory() as d:
            for arch in ("x86","x64"):
                exe,_=make_game(Path(d)/arch,backend="il2cpp",arch=arch,version="6000.6.0f1",fmt=22)
                meta=exe.parent/"Game_Data/il2cpp_data/Metadata/global-metadata.dat"
                def metadata(v):
                    meta.write_bytes(b"\xaf\x1b\xb1\xfa"+v.to_bytes(4,"little")+b"\0"*128)
                metadata(108)
                info=inspect(exe)
                self.assertEqual((info["version"],info["arch"],info["backend"]),("6000.6.0f1",arch,"il2cpp"))
                self.assertFalse(info["native_certified"])
                metadata(109)
                self.assertEqual(inspect(exe)["route"],"hold")
                metadata(108)
                write_serialized(exe.parent/"Game_Data/globalgamemanagers","2022.3.62f1",22)
                self.assertEqual(inspect(exe)["route"],"hold")
                write_serialized(exe.parent/"Game_Data/globalgamemanagers","6000.6.0f1",22)
                meta.write_bytes(b"encrypted-or-unknown")
                self.assertEqual(inspect(exe)["route"],"hold")
    def test_r23_legacy_embedded_mono_requires_matching_runtime(self):
        with tempfile.TemporaryDirectory() as d:
            for i,(version,arch,location) in enumerate((
                ("2017.4.6f1","x86","Game_Data/Mono/EmbedRuntime/mono.dll"),
                ("2017.4.6f1","x64","Game_Data/Mono/EmbedRuntime/mono.dll"),
                ("2018.1.7f1","x86","Mono/EmbedRuntime/mono.dll"),
                ("2018.1.0f1","x64","Mono/EmbedRuntime/mono.dll"))):
                exe,_=make_game(Path(d)/str(i),backend="mono",arch=arch,version=version)
                original=exe.parent/"MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll"
                original.unlink()
                target=write_pe(exe.parent/location,arch)
                info=inspect(exe)
                self.assertEqual((info["version"],info["arch"],info["backend"]),(version,arch,"mono"))
                self.assertFalse(info["native_certified"])
                write_pe(target,"x86" if arch=="x64" else "x64")
                self.assertEqual(inspect(exe)["route"],"hold")
                target.write_bytes(b"not-a-native-runtime")
                self.assertEqual(inspect(exe)["route"],"hold")
    def test_r23_il2cpp_65_metadata_106_version_guard(self):
        with tempfile.TemporaryDirectory() as d:
            for arch in ("x86","x64"):
                exe,_=make_game(Path(d)/arch,backend="il2cpp",arch=arch,version="6000.5.0f1",fmt=22)
                meta=exe.parent/"Game_Data/il2cpp_data/Metadata/global-metadata.dat"
                def metadata(v):meta.write_bytes(b"\xaf\x1b\xb1\xfa"+v.to_bytes(4,"little")+b"\0"*128)
                metadata(106)
                self.assertEqual(inspect(exe)["backend"],"il2cpp")
                self.assertFalse(inspect(exe)["native_certified"])
                metadata(107)
                self.assertEqual(inspect(exe)["route"],"hold")
                metadata(108)
                self.assertEqual(inspect(exe)["route"],"hold")
                metadata(106)
                write_serialized(exe.parent/"Game_Data/globalgamemanagers","6000.6.0f1",22)
                self.assertEqual(inspect(exe)["route"],"hold")
                write_serialized(exe.parent/"Game_Data/globalgamemanagers","2022.3.62f1",22)
                self.assertEqual(inspect(exe)["route"],"hold")
                write_serialized(exe.parent/"Game_Data/globalgamemanagers","6000.5.0f1",22)
                write_pe(exe.parent/"Mono/EmbedRuntime/mono.dll",arch)
                self.assertEqual(inspect(exe)["route"],"hold")
    def test_missing_version_is_held_even_when_mono_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            exe,_=make_game(Path(d)/"g")
            (exe.parent/"Game_Data/globalgamemanagers").write_bytes(b"unrecognized-version")
            info=inspect(exe)
            self.assertEqual(info["backend"],"mono")
            self.assertIsNone(info["version"])
            self.assertEqual(info["route"],"hold")
    def test_mixed_and_version_conflict_hold(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval=make_game(Path(d)/"g")
            write_serialized(exe.parent/"Game_Data/resources.assets","6000.0.62f1",22)
            self.assertIn("version-conflict",inspect(exe)["reasons"]);self.assertEqual(inspect(exe)["route"],"hold")
            write_pe(exe.parent/"GameAssembly.dll");self.assertEqual(inspect(exe)["backend"],"ambiguous")
    def test_invalid_pe_and_reserved_path(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad.exe";p.write_bytes(b"MZ"+b"\0"*100)
            self.assertRaises(ValueError,pe,p)
            for name in ("../x","C:/x","a\\b","a/NUL.txt","a/trailing."):
                self.assertRaises(ValueError,relative_parts,name)

class InstallerTests(unittest.TestCase):
    def test_install_restore_reactivate_without_original_writes(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d),backend="il2cpp",steam=True)
            root=exe.parent;before=original_hashes(root)
            self.assertEqual(activate(exe,approval,package,pins),"installed")
            self.assertEqual(activate(exe,approval,package,pins),"already-installed")
            runtime,_=verify_installed(exe,approval,pins["manifest_sha256"])
            self.assertEqual({p.relative_to(runtime).as_posix() for p in runtime.rglob("*") if p.is_file()},FILES|{MANIFEST,RECEIPT})
            cache=sidecar(root)/"unity-r2.sqlite3";cache.write_bytes(b"cache-sentinel")
            self.assertEqual(restore(root,pins["manifest_sha256"],approval),"restored")
            self.assertFalse(runtime.exists());self.assertEqual(cache.read_bytes(),b"cache-sentinel")
            self.assertEqual(reactivate(exe,pins["manifest_sha256"],approval,pins["package_sha256"]),"reactivated")
            self.assertEqual(original_hashes(root),before)
    def test_modified_original_rejects_before_writing(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d));exe.write_bytes(exe.read_bytes()+b"updated")
            self.assertRaises(ValueError,activate,exe,approval,package,pins)
            self.assertFalse((exe.parent/"IA Traductora").exists())
    def test_forged_receipt_and_package_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d))
            self.assertRaises(ValueError,activate,exe,"0"*64,package,pins)
            bad=dict(pins);bad["package_sha256"]="0"*64
            self.assertRaises(ValueError,activate,exe,approval,package,bad)
            self.assertFalse((exe.parent/"IA Traductora").exists())
    def test_extra_archive_entry_refused_no_publication(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d))
            with zipfile.ZipFile(package,"a") as z:z.writestr("../outside",b"wrong")
            pins["package_sha256"]=digest(package)
            self.assertRaises(ValueError,activate,exe,approval,package,pins)
            self.assertFalse((sidecar(exe.parent)/"r8-runtime").exists())
            self.assertFalse((exe.parent/"outside").exists())
    def test_tampered_installed_bytes_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d));activate(exe,approval,package,pins)
            runtime,_=verify_installed(exe,approval,pins["manifest_sha256"])
            file=runtime/"models/opus_en_es/model.bin";file.write_bytes(b"modified")
            self.assertRaises(ValueError,verify_installed,exe,approval,pins["manifest_sha256"])
            self.assertRaises(ValueError,restore,exe.parent,pins["manifest_sha256"],approval)
            self.assertTrue(runtime.exists());self.assertEqual(file.read_bytes(),b"modified")
    def test_extra_owned_file_prevents_restore(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d));activate(exe,approval,package,pins)
            runtime,_=verify_installed(exe,approval,pins["manifest_sha256"])
            p=runtime/"user-note.txt";p.write_bytes(b"keep")
            self.assertRaises(ValueError,restore,exe.parent,pins["manifest_sha256"],approval)
            self.assertEqual(p.read_bytes(),b"keep")
    def test_model_cache_identity_survives_worker_rebuild(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe,approval,package,pins=installed(root);activate(exe,approval,package,pins)
            runtime,_=verify_installed(exe,approval,pins["manifest_sha256"])
            original=model_identity(runtime)
            self.assertEqual(restore(exe.parent,pins["manifest_sha256"],approval),"restored")
            worker=root/"build"/"UnityRuntime.exe";worker.write_bytes(worker.read_bytes()+b"new worker")
            package2=root/"build"/"runtime2.zip"
            pins2=build_package(worker,root/"build"/"engine",package2)
            self.assertNotEqual(pins2["manifest_sha256"],pins["manifest_sha256"])
            activate(exe,approval,package2,pins2)
            runtime2,_=verify_installed(exe,approval,pins2["manifest_sha256"])
            self.assertEqual(model_identity(runtime2),original)
    def test_lock_rejects_concurrent_and_releases(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d));activate(exe,approval,package,pins)
            side=sidecar(exe.parent)
            # Separate process: exercise actual OS file-lock semantics on both platforms.
            script="from pathlib import Path\nfrom installer import operation_lock\nimport sys\nwith operation_lock(Path(sys.argv[1])):\n print('ready',flush=True)\n sys.stdin.readline()\n"
            env=dict(os.environ);env["PYTHONPATH"]=str(Path(__file__).parent)
            p=subprocess.Popen([sys.executable,"-c",script,str(side)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
            try:
                self.assertEqual(p.stdout.readline().strip(),"ready")
                self.assertRaises(RuntimeError,restore,exe.parent,pins["manifest_sha256"],approval)
                p.stdin.close();self.assertEqual(p.wait(timeout=10),0)
                self.assertEqual(restore(exe.parent,pins["manifest_sha256"],approval),"restored")
            finally:
                if p.poll() is None:p.kill();p.wait(timeout=10)
                for stream in (p.stdin,p.stdout,p.stderr):
                    if stream and not stream.closed:stream.close()

class SessionTests(unittest.TestCase):
    def test_owned_pipe_lifetime_and_persistent_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d));activate(exe,approval,package,pins)
            side=sidecar(exe.parent)
            class Fake:
                def infer(self,lang,text):return "Abre la puerta."
            for attempt in range(2):
                output=io.StringIO()
                self.assertEqual(run_session(exe,approval,pins["manifest_sha256"],io.StringIO("IA_UNITY_START_V1\n"),output,lambda path:Fake()),0)
                message=json.loads(output.getvalue());self.assertEqual(message["schema"],"ia-unity-mailbox-v1")
                self.assertEqual(len(message["token"]),64)
            self.assertTrue((side/"unity-r2.sqlite3").is_file())
            self.assertEqual(restore(exe.parent,pins["manifest_sha256"],approval),"restored")
    def test_invalid_pipe_no_neural_load(self):
        with tempfile.TemporaryDirectory() as d:
            exe,approval,package,pins=installed(Path(d));activate(exe,approval,package,pins)
            calls=[]
            self.assertRaises(ValueError,run_session,exe,approval,pins["manifest_sha256"],io.StringIO(""),io.StringIO(),lambda path:calls.append(path))
            self.assertEqual(calls,[])

if __name__=="__main__":unittest.main()
