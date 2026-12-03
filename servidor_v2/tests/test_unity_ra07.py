import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
import os
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import unity_ra_release as r
from pack import build, MODELS, SUFFIX
from verify_unity_ra07_audit import integration_audit, DENIED
import contextlib
import io

class TestRA07Release(unittest.TestCase):
    def test_empty_catalog_cannot_release(self):
        self.assertEqual(r.read_catalog(),[])
        self.assertEqual(r.validate_release({}, {}, pins=[]),0)
        with self.assertRaisesRegex(RuntimeError,"RELEASE_CERTIFICATION_INCOMPLETE"):
            r.validate_release({}, {}, True,pins=[])
    def test_packer_final_gate_before_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for n in ("bootstrap.exe","worker.exe","plugin.js"):(root/n).write_bytes(b"fixture")
            for model in MODELS:
                m=root/"models"/model;m.mkdir(parents=True)
                for n in (*SUFFIX,"OPUS_LICENSE.txt"):(m/n).write_bytes(b"fixture")
            out=root/"Servidor.exe"
            with self.assertRaisesRegex(RuntimeError,"RELEASE_CERTIFICATION_INCOMPLETE"):
                build(root/"bootstrap.exe",root/"worker.exe",root/"plugin.js",root/"models",out,require_unity_ra=True)
            self.assertFalse(out.exists())
    def test_record_binding_and_negative_evidence(self):
        # Synthetic records test the validator only. They never enter the
        # embedded release catalog and are never packaged or distributed.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archive=root/"qa.zip"
            with zipfile.ZipFile(archive,"w") as z:z.writestr("BepInEx/plugins/UnityRA/UnityRA.Mono.dll",b"test")
            p={"ID":"qa","Version":"2021.3.1f1","Backend":"Mono","Arch":"x64",
               "Loader":"bepinex5-mono","ArchiveSHA256":r.sha_file(archive),"AcceptanceSHA256":""}
            checks={"IATraductora.exe":"a"*64}
            for l in ("ja","en"):
                for n in ("model.bin","source.spm","target.spm","config.json","OPUS_LICENSE.txt"):checks["models/opus_"+l+"_es/"+n]="a"*64
            e={"schema":"unity-ra-real-acceptance-v1","profile":"qa","version":p["Version"],"backend":"Mono","arch":"x64","loader":p["Loader"],
               "archive_sha256":p["ArchiveSHA256"],"plugin_sha256":hashlib.sha256(b"test").hexdigest(),"fixture_sha256":"b"*64,
               "engine_sha256":checks,"run_url":"https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/1",
               "host":"windows-server-2022","checks":{k:True for k in r.CHECKS},"review":"reviewed-real-player"}
            def save():
                raw=json.dumps(e).encode();(root/"qa.json").write_bytes(raw);p["AcceptanceSHA256"]=hashlib.sha256(raw).hexdigest()
            save()
            r.validate_evidence(p,archive,checks,root)
            with self.assertRaisesRegex(RuntimeError,"ACCEPTANCE_ENGINE_CHANGED"):
                r.validate_evidence(p,archive,{**checks,"IATraductora.exe":"c"*64},root)
            e["checks"]["native_choices"]=False;save()
            with self.assertRaisesRegex(RuntimeError,"ACCEPTANCE_CHECKS"):
                r.validate_evidence(p,archive,checks,root)
            e["checks"]["native_choices"]=True;save()
            e["host"]="synthetic";save()
            with self.assertRaisesRegex(RuntimeError,"ACCEPTANCE_HOST"):
                r.validate_evidence(p,archive,checks,root)
            p["AcceptanceSHA256"]="0"*64
            with self.assertRaisesRegex(RuntimeError,"ACCEPTANCE_SHA"):
                r.validate_evidence(p,archive,checks,root)

class TestRA07AuditExitCode(unittest.TestCase):
    def run_fixture(self, positive_code=0, negative_code=1, negative_error=DENIED,
                    positive_error="", negative_stdout="", overrides=None):
        # Real child processes (not mock return values); no game/model files.
        report={"schema":"unity-ra-package-audit-v1","mode":"integration-only",
                "verified_files":31,"shared_engine_files":17,"mono_profiles":0,
                "il2cpp_profiles":0,"unity_enabled":False}
        report.update(overrides or {})
        source=(
            "import sys\n"
            "strict='--unity-ra-require-certified' in sys.argv\n"
            "if strict:\n"
            f"    print({negative_stdout!r},end='')\n"
            f"    print({negative_error!r},file=sys.stderr)\n"
            f"    sys.exit({negative_code})\n"
            f"print({json.dumps(report)!r})\n"
            f"print({positive_error!r},file=sys.stderr,end='')\n"
            f"sys.exit({positive_code})\n"
        )
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result=integration_audit([sys.executable,"-c",source],Path("fixture.exe"))
        return result,output.getvalue()

    def test_expected_denial_is_success_and_logged(self):
        result,output=self.run_fixture()
        self.assertFalse(result["unity_enabled"])
        self.assertIn("RA07_POSITIVE_PACKAGE_AUDIT_PASS",output)
        self.assertIn("RA07_EXPECTED_RELEASE_DENIAL_PASS "+DENIED,output)

    def test_unexpected_failure_not_accepted_as_expected_denial(self):
        for kwargs in (
            {"negative_code":2}, {"negative_error":"IA_UNITY_RA_PACKAGE_INVALID"},
            {"negative_error":""}, {"negative_stdout":"unexpected"},
            {"negative_error":DENIED+"\nother failure"},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(RuntimeError,"NEGATIVE_AUDIT_UNEXPECTED"):
                self.run_fixture(**kwargs)

    def test_unexpected_success_rejected(self):
        with self.assertRaisesRegex(RuntimeError,"FALSE_RELEASE"):
            self.run_fixture(negative_code=0,negative_error="")

    def test_positive_audit_must_pass_first(self):
        for kwargs in (
            {"positive_code":1,"positive_error":"IA_UNITY_RA_AUDIT_ENTRY_SHA"},
            {"positive_error":"unexpected"},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(RuntimeError,"POSITIVE_AUDIT_FAILED"):
                self.run_fixture(**kwargs)

    def test_catalog_and_count_types(self):
        for overrides,code in (
            ({"unity_enabled":True},"CATALOG_EXPECTATION"),
            ({"mono_profiles":False},"CATALOG_EXPECTATION"),
            ({"mode":"certified-catalog-package"},"CATALOG_EXPECTATION"),
            ({"shared_engine_files":True},"AUDIT_COUNTS"),
            ({"verified_files":5},"AUDIT_COUNTS"),
        ):
            with self.subTest(overrides=overrides),self.assertRaisesRegex(RuntimeError,code):
                self.run_fixture(overrides=overrides)


class TestRA07InstallationPaths(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="ra07 long path ")
        self.addCleanup(self.tmp.cleanup)
        # A physical base, as used by the real packaged worker laboratory.
        self.root=Path(self.tmp.name).resolve(strict=True)/"laboratorio 日本語"
        self.root.mkdir()
        self.game=self.root/"Game.exe"
        self.game.write_bytes(b"fixture, not executable")
        self.side=self.root/"UnityRA"
        self.side.mkdir()
        self.engine=self.side/"engine"
        self.engine.mkdir()
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
        import unity_ra_runtime as ra
        self.ra=ra

    def test_canonical_paths_and_physical_identity(self):
        self.assertEqual(self.ra.installation_paths(self.game,self.engine),
                         (self.game.resolve(),self.side.resolve(),self.engine.resolve()))
        other=self.root/"another engine"
        other.mkdir()
        with self.assertRaisesRegex(ValueError,"INSTALLATION_ENGINE_MISMATCH"):
            self.ra.installation_paths(self.game,other)

    def test_missing_paths_have_specific_codes(self):
        with self.assertRaisesRegex(ValueError,"INSTALLATION_GAME_PATH"):
            self.ra.installation_paths(self.root/"missing.exe",self.engine)
        with self.assertRaisesRegex(ValueError,"INSTALLATION_WORKER_PATH"):
            self.ra.installation_paths(self.game,self.root/"missing")
        self.engine.rmdir()
        with self.assertRaisesRegex(ValueError,"INSTALLATION_EXPECTED_ENGINE_PATH"):
            self.ra.installation_paths(self.game,self.engine)
        self.side.rmdir()
        with self.assertRaisesRegex(ValueError,"INSTALLATION_SIDECAR_PATH"):
            self.ra.installation_paths(self.game,self.engine)

    def test_reject_directory_link_even_if_same_identity(self):
        alias=self.root/"engine-link"
        try:
            alias.symlink_to(self.engine,target_is_directory=True)
        except (OSError,NotImplementedError):
            if os.name!="nt":
                raise
            # A junction does not require Windows developer mode.
            import subprocess
            p=subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(alias),str(self.engine)],
                             capture_output=True,check=False)
            self.assertEqual(p.returncode,0,"junction fixture could not be created")
        try:
            self.assertTrue(os.path.samefile(alias,self.engine))
            with self.assertRaisesRegex(ValueError,"INSTALLATION_WORKER_PATH"):
                self.ra.installation_paths(self.game,alias)
        finally:
            if alias.is_symlink():
                alias.unlink()
            elif alias.exists():
                alias.rmdir()

    @unittest.skipUnless(os.name=="nt","Windows path aliases")
    def test_windows_extended_and_short_names(self):
        import ctypes
        long_engine=self.engine.resolve(strict=True)
        extended=Path("\\\\?\\"+str(long_engine))
        self.assertNotEqual(extended,long_engine)
        self.assertTrue(os.path.samefile(extended,long_engine))
        self.assertEqual(self.ra.installation_paths(self.game,extended)[2],long_engine)
        # Short names are optional on NTFS. If one exists, test it too.
        buf=ctypes.create_unicode_buffer(32768)
        size=ctypes.windll.kernel32.GetShortPathNameW(str(self.root),buf,len(buf))
        if size and size<len(buf) and Path(buf.value)!=self.root:
            short_game=Path(buf.value)/self.game.name
            self.assertTrue(os.path.samefile(short_game,self.game))
            self.assertEqual(self.ra.installation_paths(short_game,long_engine)[0],self.game.resolve())


class TestRA07PackagedLaboratory(unittest.TestCase):
    def test_real_loopback_http_status_lookup_and_token(self):
        # Exercise the exact client used by the packaged worker laboratory.
        # A real localhost server catches the import/function shadowing bug
        # without downloading models or waiting for the Windows build.
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        from probe_unity_ra07_package import local_http, ready, plan_units
        token="a"*64
        unit=plan_units()[0]
        received=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def send_json(self,code,payload):
                raw=json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Length",str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            def do_GET(self):
                received.append(self.path)
                if self.headers.get("X-IA-Token")!=token:
                    self.send_json(403,{"error":"denied"});return
                if self.path!="/status":
                    self.send_json(404,{});return
                self.send_json(200,{"state":"preparing","schema":"unity-ra-status-v1"})
            def do_POST(self):
                received.append(self.path)
                if self.headers.get("X-IA-Token")!=token:
                    self.send_json(403,{"error":"denied"});return
                raw=self.rfile.read(int(self.headers["Content-Length"]))
                body=json.loads(raw)
                expected={k:v for k,v in unit.items() if k not in ("priority","spanish")}
                if self.path!="/lookup" or body!=expected:
                    self.send_json(400,{"error":"body"});return
                self.send_json(200,{"state":"ready","origin":"opus","text":"<b>Buenos días.</b>"})
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            d={"port":server.server_port,"token":token}
            self.assertEqual(local_http(d,"/status")["state"],"preparing")
            self.assertEqual(ready(d,unit)["text"],"<b>Buenos días.</b>")
            with self.assertRaisesRegex(RuntimeError,"RA07_LOCAL_HTTP"):
                local_http(dict(d,token="b"*64),"/status")
            self.assertEqual(received,["/status","/lookup","/status"])
        finally:
            server.shutdown();server.server_close();thread.join(5)
            self.assertFalse(thread.is_alive())

    def test_shutdown_not_killing_live_worker_first(self):
        from probe_unity_ra07_package import shutdown_session
        import subprocess
        import sys
        # Real process handles. Parent accepts EOF; worker independently
        # waits for the parent's marker, simulating the RA lifecycle.
        with tempfile.TemporaryDirectory() as tmp:
            marker=Path(tmp)/"parent-closed"
            parent=subprocess.Popen([sys.executable,"-c",
                "import sys,pathlib;sys.stdin.buffer.read();pathlib.Path(sys.argv[1]).write_bytes(b'closed')",str(marker)],
                stdin=subprocess.PIPE)
            worker=subprocess.Popen([sys.executable,"-c",
                "import pathlib,sys,time;p=pathlib.Path(sys.argv[1]);deadline=time.monotonic()+10\n"
                "while not p.exists() and time.monotonic()<deadline:time.sleep(.02)\n"
                "sys.exit(0 if p.exists() else 9)",str(marker)])
            try:
                self.assertTrue(shutdown_session(parent,worker))
                self.assertEqual(parent.returncode,0)
                self.assertEqual(worker.returncode,0)
                self.assertTrue(marker.is_file())
            finally:
                for proc in (parent,worker):
                    if proc.poll() is None:proc.kill();proc.wait()
                if parent.stdin and not parent.stdin.closed:parent.stdin.close()

    def test_primary_error_survives_cleanup_error(self):
        from probe_unity_ra07_package import lab_directory
        from unittest.mock import patch
        import shutil
        with tempfile.TemporaryDirectory() as base:
            root=None
            try:
                with patch("probe_unity_ra07_package.shutil.rmtree",side_effect=PermissionError("locked")), \
                     patch("probe_unity_ra07_package.time.sleep"):
                    with self.assertRaisesRegex(RuntimeError,"original failure"):
                        with lab_directory(Path(base)) as root:
                            raise RuntimeError("original failure")
                    with self.assertRaisesRegex(RuntimeError,"RA07_LAB_CLEANUP_FAILED"):
                        with lab_directory(Path(base)):
                            pass
            finally:
                # The real cleanup is restored before removing test fixtures.
                for child in Path(base).iterdir():shutil.rmtree(child)

if __name__=="__main__":unittest.main()
