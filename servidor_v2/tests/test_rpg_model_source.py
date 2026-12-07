"""Model source retrieval: generated fixtures only; no models or secrets."""
import hashlib, io, json, struct, sys, tempfile, unittest, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from extract_verified_rpg_models import APPROVED_ARCHIVE, MAGIC, REQUIRED, extract, locate_archive
def digest(data):return hashlib.sha256(data).hexdigest()
class SourceArchiveTests(unittest.TestCase):
    def test_root_and_nested_artifact_layout(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            archive=root/APPROVED_ARCHIVE
            archive.write_bytes(b"fixture archive")
            self.assertEqual(locate_archive(root),archive.resolve())
            nested=root/"_temp";nested.mkdir()
            target=nested/APPROVED_ARCHIVE;archive.rename(target)
            (root/"repo"/"docs").mkdir(parents=True)
            (root/"repo"/"docs"/"readme.md").write_text("neutral fixture")
            self.assertEqual(locate_archive(root),target.resolve())
            archive.write_bytes(b"second fixture")
            with self.assertRaisesRegex(RuntimeError,"RPG_APPROVED_ARCHIVE_AMBIGUOUS"):locate_archive(root)
            archive.unlink();target.unlink()
            with self.assertRaisesRegex(RuntimeError,"RPG_APPROVED_ARCHIVE_MISSING"):locate_archive(root)
            target.touch()
            with self.assertRaisesRegex(RuntimeError,"RPG_APPROVED_ARCHIVE_INVALID"):locate_archive(root)
    def test_unrelated_archive_and_directory_links_not_selected(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as foreign:
            root=Path(d)
            (root/"unrelated.7z").write_bytes(b"other")
            target=Path(foreign)/APPROVED_ARCHIVE;target.write_bytes(b"foreign")
            try:(root/"link").symlink_to(foreign,target_is_directory=True)
            except (OSError,NotImplementedError):pass
            with self.assertRaisesRegex(RuntimeError,"RPG_APPROVED_ARCHIVE_MISSING"):locate_archive(root)
    def test_exact_footer_and_independent_model_pins(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);package=root/"fixture.exe";dest=root/"engine"
            models={name:("authored fixture "+name).encode() for name in REQUIRED}
            manifest={"schema":"ia-traductora-package-v1","files":{name:digest(value) for name,value in models.items()}}
            payload=io.BytesIO()
            with zipfile.ZipFile(payload,"w") as z:
                for name,value in models.items():z.writestr(name,value)
                z.writestr("manifest.json",json.dumps(manifest))
                z.writestr("IATraductora.exe",b"never extract or execute")
                z.writestr("irrelevant.txt",b"never extract")
            raw=payload.getvalue()
            binary=b"MZ fixture"+raw+struct.pack("<Q",len(raw))+hashlib.sha256(raw).digest()+MAGIC
            package.write_bytes(binary)
            pin={"schema":"rpg-model-pins-v1","package_sha256":digest(binary),"files":{name:{"sha256":digest(value),"size":len(value)} for name,value in models.items()}}
            extract(package,dest,pin)
            self.assertEqual({p.relative_to(dest).as_posix():p.read_bytes() for p in dest.rglob("*") if p.is_file()},models)
            tampered=root/"tampered.exe";tampered.write_bytes(binary+b"x")
            with self.assertRaisesRegex(RuntimeError,"RPG_SOURCE_PACKAGE_SHA"):extract(tampered,root/"bad",pin)
            self.assertFalse((root/"bad").exists())
            first=next(iter(models));pin["files"][first]["sha256"]="0"*64
            with self.assertRaisesRegex(RuntimeError,"RPG_MODEL_MANIFEST_MISMATCH"):extract(package,root/"bad-pin",pin)
            self.assertFalse((root/"bad-pin").exists())
if __name__=="__main__":unittest.main()
