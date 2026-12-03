import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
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

if __name__=="__main__":unittest.main()
