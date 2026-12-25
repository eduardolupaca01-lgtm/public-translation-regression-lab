from __future__ import annotations
import hashlib,json,sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from integrar_unity_417 import ID,MEMBER,OLD_IDS,revised_archive,catalog_from

def sha(b):return hashlib.sha256(b).hexdigest()
class Preservation(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)
        self.base=self.root/"latest20.exe"
        self.legacy={f"unity-ra/{n}.zip":("adapter:"+n).encode() for n in OLD_IDS}
        self.legacy.update({"IATraductora.exe":b"current-quality-worker","models/opus_en_es/model.bin":b"original-model","siglus/IATraductoraSiglus.exe":b"latest-siglus","json-runtime/IATraductora.exe":b"latest-json"})
        self.catalog=[{"ID":n,"ArchiveSHA256":sha(self.legacy[f"unity-ra/{n}.zip"]),"Arch":"x86"} for n in sorted(OLD_IDS)]
        self.new=self.root/"r17.zip";self.new.write_bytes(b"genuine-adapter-fixture")
        self.pin={"ID":ID,"ArchiveSHA256":sha(self.new.read_bytes())}
        self.out=self.root/"merged.zip"
    def source(self,wrong=False):
        hashes={n:sha(b) for n,b in self.legacy.items()}
        if wrong:hashes["IATraductora.exe"]="0"*64
        with zipfile.ZipFile(self.base,"w") as z:
            for n,b in self.legacy.items():z.writestr(n,b)
            z.writestr("manifest.json",json.dumps({"schema":"ia-traductora-package-v1","files":hashes}))
    def test_preserves_all_existing_payload_members(self):
        self.source()
        worker=revised_archive(self.base,self.out,self.new,self.pin,self.catalog)
        self.assertEqual(worker,sha(self.legacy["IATraductora.exe"]))
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(set(z.namelist()),set(self.legacy)|{"manifest.json",MEMBER})
            for n,b in self.legacy.items():self.assertEqual(z.read(n),b)
            self.assertEqual(z.read(MEMBER),self.new.read_bytes())
    def test_rejects_changed_previous_worker(self):
        self.source(wrong=True)
        with self.assertRaisesRegex(ValueError,"BASE_MEMBER_HASH"):
            revised_archive(self.base,self.out,self.new,self.pin,self.catalog)
    def test_rejects_unpinned_new_archive(self):
        self.source();self.pin["ArchiveSHA256"]="0"*64
        with self.assertRaisesRegex(ValueError,"NEW_ARCHIVE_HASH"):
            revised_archive(self.base,self.out,self.new,self.pin,self.catalog)
    def test_requires_all_previous_ten_profiles(self):
        payload=json.dumps(self.catalog,sort_keys=True,separators=(",",":")).encode()
        self.assertEqual(len(catalog_from(b"MZ"+payload)),10)
        bad=json.dumps(self.catalog[:-1],sort_keys=True,separators=(",",":")).encode()
        with self.assertRaisesRegex(ValueError,"BASE_CATALOG"):catalog_from(b"MZ"+bad)

if __name__=="__main__":unittest.main()
