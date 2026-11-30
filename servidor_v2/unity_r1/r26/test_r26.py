import base64,copy,json,struct,tempfile,unittest
from pathlib import Path
import frozen_bridge as b
import il2cpp_catalog as c

class BridgeContracts(unittest.TestCase):
    def fixture(self):
        raw={"catalog":b"catalog","menu":b"menu translated","quest":b"quest"}
        proof={"schema":"unity-r26-frozen-hashes-v1","installed_sha256":{k:b.sha(v) for k,v in raw.items()},
            "original_menu_sha256":b.sha(b"menu"),"worker_sha256":"a"*64,"cached_reinstall_twice":True}
        doc={"schema":"unity-r26-bridge-v1","run":"123","commit":"a"*40,"profile":"dfu-2019.4.40f1-cve2025",
            "gui_pass":True,"preview_sha256":"b"*64,"proof":proof,"plans":{k:{} for k in raw}}
        return raw,doc
    def test_exact_resource_bytes(self):
        raw,doc=self.fixture()
        self.assertEqual(b.validate_document(doc,"123","a"*40),doc)
        self.assertEqual(b.require_payloads(doc["proof"],raw,b"menu"),raw)
        self.assertRaises(ValueError,b.require_payloads,doc["proof"],{**raw,"quest":b"changed"},b"menu")
        self.assertRaises(ValueError,b.require_payloads,doc["proof"],raw,b"wrong")
    def test_bridge_provenance_and_extra_fields(self):
        _,doc=self.fixture()
        self.assertRaises(ValueError,b.validate_document,doc,"124","a"*40)
        for bad in ({**doc,"gui_pass":False},{**doc,"extra":"private"},{**doc,"plans":{"menu":{}}}):
            self.assertRaises(ValueError,b.validate_document,bad,"123","a"*40)
    def test_duplicate_json_and_bound(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"x.json";path.write_text('{"a":1,"a":2}')
            self.assertRaises(ValueError,b.load,path)
            path.write_bytes(b"x"*(b.MAX_JSON+1));self.assertRaises(ValueError,b.load,path)
    def test_observed_catalog_keys_and_not_substring(self):
        key=b"Buttons_en";other=b"UI Misc_en_extra"
        data=struct.pack("<I",len(key))+key+struct.pack("<I",len(other))+other
        raw=json.dumps({"m_KeyDataString":base64.b64encode(data).decode(),"m_InternalIds":[
            "{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/localization-string-tables-english(en)_assets_all.bundle"]}).encode()
        result=c.catalog_evidence(raw,{"Buttons_en","UI Misc_en"})
        self.assertEqual(result["source_addresses_observed"],["Buttons_en"])
        self.assertEqual(len(result["localization_bundle_ids"]),1)
    def test_catalog_rejects_invalid_data(self):
        for raw in (b"{}",b'{"m_InternalIds":[],"m_KeyDataString":"?"}',b'{"m_InternalIds":[2],"m_KeyDataString":"QQ=="}'):
            self.assertRaises(ValueError,c.catalog_evidence,raw,c.EXPECTED)
    def test_unityfs_bounds(self):
        header=b"UnityFS\0"+struct.pack(">I",6)+b"5.x.x\0"+b"2020.3.12f1\0"+struct.pack(">QIII",1024,50,100,0)
        self.assertEqual(c.bundle_header(header,1024)["engine_revision"],"2020.3.12f1")
        self.assertRaises(ValueError,c.bundle_header,header,1023)
        self.assertRaises(ValueError,c.bundle_header,b"not unity",1024)
if __name__=="__main__":unittest.main()
