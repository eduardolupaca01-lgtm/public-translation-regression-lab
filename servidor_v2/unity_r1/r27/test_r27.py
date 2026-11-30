import base64,json,struct,tempfile,unittest,zlib
from types import SimpleNamespace
from registry_v1 import read_registry,write_registry,MARKER,TERMINUS
from pathlib import Path
from catalog_graph import Catalog,local_bundle,object_at,updated_local_catalog
from bundle_crc import crc,align
import labels

def pack(*v):return struct.pack("<"+"i"*len(v),*v)
def b64(v):return base64.b64encode(v).decode()
def text(s):
    raw=s.encode("ascii");return b"\0"+pack(len(raw))+raw
def options(crc=123,size=100):
    a=b"Unity.ResourceManager";c=b"UnityEngine.ResourceManagement.ResourceProviders.AssetBundleRequestOptions"
    j=json.dumps({"m_Crc":crc,"m_BundleSize":size,"m_Hash":"same","m_UseUWRForLocalBundles":False}).encode("utf-16-le")
    return bytes((7,len(a)))+a+bytes((len(c),))+c+pack(len(j))+j
def fixture():
    names=["Buttons_en","dep","bundle","other"]
    key=bytearray(pack(len(names)));bucket=bytearray(pack(len(names)))
    for n,idx in zip(names,((0,),(1,),(1,),(2,))):
        bucket.extend(pack(len(key),len(idx),*idx));key.extend(text(n))
    extra=options()+options(456,200)
    # Table -> dependency bucket -> actual local bundle. Separate unrelated bundle.
    entries=pack(3,0,0,1,0,-1,0,0,1,1,-1,0,0,2,1,2,1,-1,0,len(options()),3,1)
    doc={"m_InternalIds":["assets/buttons.asset","{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/localization-string-tables-english(en)_assets_all.bundle","local-other"],
        "m_ProviderIds":["BundledAssetProvider","AssetBundleProvider"],
        "m_resourceTypes":[{"m_ClassName":"UnityEngine.Localization.Tables.StringTable"},{"m_ClassName":"IAssetBundleResource"}],
        "m_KeyDataString":b64(key),"m_BucketDataString":b64(bucket),"m_EntryDataString":b64(entries),"m_ExtraDataString":b64(extra)}
    return json.dumps(doc).encode()

class R27Contracts(unittest.TestCase):
    def test_exact_table_dependency_and_crc_options(self):
        c=Catalog(fixture());m=c.table("Buttons_en")
        self.assertEqual(m["bundle_entry"],1);self.assertEqual(m["options"]["crc"],123)
        self.assertEqual(m["internal_id"],"assets/buttons.asset")
        with self.assertRaises(ValueError):c.table("Buttons")
    def test_catalog_rebuild_preserves_other_options_and_graph(self):
        raw=fixture();c=Catalog(raw)
        revised=Catalog(updated_local_catalog(raw,{1:(123456,987654321)}))
        self.assertEqual(revised.table("Buttons_en")["options"]["crc"],987654321)
        self.assertEqual(revised.options(2)["crc"],456)
        self.assertEqual(revised.options(2)["size"],200)
        self.assertEqual(c.keys,revised.keys);self.assertEqual(c.buckets,revised.buckets)
        with self.assertRaises(ValueError):updated_local_catalog(raw,{1:(100,0)})
    def test_remote_and_bad_entry_fail(self):
        with self.assertRaises(ValueError):local_bundle("https://example.org/test.bundle")
        d=json.loads(fixture());d["m_EntryDataString"]=b64(pack(1,999,0,-1,0,-1,0,0))
        with self.assertRaises(ValueError):Catalog(json.dumps(d).encode())
    def test_local_catalog_windows_and_literal_valid_names(self):
        root="{UnityEngine.AddressableAssets.Addressables.RuntimePath}/"
        self.assertEqual(local_bundle(root+r"StandaloneWindows64\localization+shared[en].bundle"),"StandaloneWindows64/localization+shared[en].bundle")
        self.assertEqual(local_bundle(root+"StandaloneWindows64/recursos_á.bundle"),"StandaloneWindows64/recursos_á.bundle")
        for bad in (r"..\foreign.bundle",r"C:\foreign.bundle",r"\foreign.bundle","//foreign.bundle","%2e%2e/foreign.bundle","CON.bundle","folder//file.bundle","folder/{OtherRoot}.bundle","folder/not-a-file.txt"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):local_bundle(root+bad)
    def test_typed_key_bounds(self):
        with self.assertRaises(ValueError):object_at(b"\0"+pack(999)+b"x",0)
        self.assertEqual(object_at(text("Buttons_en"),0)[1],"Buttons_en")
    def test_actual_uncompressed_unityfs_crc(self):
        data=b"serialized-data-only"
        meta=b"\0"*16+struct.pack(">IIIH",1,len(data),len(data),0)+struct.pack(">I",0)
        header=b"UnityFS\0"+struct.pack(">I",7)+b"5.x.x\0"+b"2020.3.12f1\0"
        size=align(len(header)+20)+len(meta)+len(data)
        header+=struct.pack(">QIII",size,len(meta),len(meta),0x40)
        raw=header.ljust(align(len(header)),b"\0")+meta+data
        self.assertEqual(crc(raw),zlib.crc32(data)&0xffffffff)
        with self.assertRaises(ValueError):crc(raw[:-1])
    def test_registry_v1_consumes_reference_sequence_and_preserves_bytes(self):
        def node(name,kind,children=()):
            return SimpleNamespace(m_Name=name,m_Type=kind,m_Children=list(children),m_MetaFlag=0)
        typ=node("type","ReferencedManagedType")
        data=node("data","ReferencedObjectData")
        ref=node("00000000","ReferencedObject",(typ,data))
        version=node("version","int")
        registry=node("references","ManagedReferencesRegistry",(version,ref))
        payload=node("value","int")
        def string(s):
            raw=s.encode("utf8");return pack(len(raw))+raw+b"\0"*((-len(raw))%4)
        def triple(t):return b"".join(string(x) for x in t)
        original=pack(1)+triple(("Known","NS","ASM"))+pack(42)+triple(TERMINUS)
        class Reader:
            def __init__(self,raw):self.raw=raw;self.Position=0
            def read_bytes(self,n):
                if self.Position+n>len(self.raw):raise ValueError("truncated")
                b=self.raw[self.Position:self.Position+n];self.Position+=n;return b
            def read_int(self):return struct.unpack("<i",self.read_bytes(4))[0]
            def align_stream(self):self.read_bytes((-self.Position)%4)
        def read(n,r,c):
            if n is typ:
                out={}
                for key in ("class","ns","asm"):
                    out[key]=r.read_bytes(r.read_int()).decode();r.align_stream()
                return out
            if n is version or n is payload:return r.read_int()
            raise AssertionError("unexpected tree")
        resolved=[]
        def resolve(v,asset):
            resolved.append(v["type"]["class"])
            if v["type"]["class"]!="Known":raise ValueError("unknown-reference")
            return payload
        config=SimpleNamespace(assetsfile=None,as_dict=True)
        r=Reader(original+pack(99))
        value=read_registry(registry,r,config,read,resolve)
        self.assertEqual(value,{MARKER:original})
        self.assertEqual(resolved,["Known"])
        self.assertEqual(r.read_int(),99)
        class Writer:
            Position=0
            def write_bytes(self,v):self.result=v
        writer=Writer()
        write_registry(value,registry,writer,config,None)
        self.assertEqual(writer.result,original)
        with self.assertRaises(ValueError):read_registry(registry,Reader(original[:-4]),config,read,resolve)
        with self.assertRaises(ValueError):read_registry(registry,Reader(pack(1)+triple(("Bad","NS","ASM"))+pack(42)+triple(TERMINUS)),config,read,resolve)
    def test_unresolved_and_duplicate_rows_are_never_translation_candidates(self):
        from tables import inspect_rows
        rows=[{"m_Id":1,"m_Localized":"New Game","m_Metadata":None},
              {"m_Id":2,"m_Localized":"Exit","m_Metadata":None},
              {"m_Id":2,"m_Localized":"Continue","m_Metadata":None},
              {"m_Id":3,"m_Localized":"Settings","m_Metadata":None}]
        before=json.dumps(rows,sort_keys=True)
        ok,held=inspect_rows("Buttons_en",rows,{1:"new",2:"exit"},{"table":"Buttons_en"})
        self.assertEqual([r["id"] for r in ok],[1])
        self.assertEqual([r["reasons"] for r in held],[["duplicate-id"],["duplicate-id"],["missing-shared-key"]])
        self.assertEqual(json.dumps(rows,sort_keys=True),before)
        with self.assertRaises(ValueError):inspect_rows("Buttons_en",[{"m_Id":1,"m_Localized":None}],{}, {})
    def test_label_eligibility_and_semantics(self):
        row={"table":"Buttons_en","bundle":"known","asset":"a","path_id":1,"id":42,"key":"NewGame","source":"New Game"}
        self.assertEqual(labels.validate_label(row),row)
        self.assertEqual(labels.answer(row,"Nueva partida"),"Nueva partida")
        for s in ("New Game","Nueva {partida}","Salir","Nueva partida 2"):
            with self.assertRaises(ValueError):labels.answer(row,s)
        with self.assertRaises(ValueError):labels.validate_label({**row,"table":"Actors_en"})
    def test_plan_provenance_and_exact_ids(self):
        row={"table":"Buttons_en","bundle":"known","asset":"a","path_id":1,"id":42,"key":"NewGame","source":"New Game"}
        rows=[row,{**row,"id":43,"key":"Exit","source":"Exit"}]
        doc={"schema":labels.SCHEMA,"run":"123","commit":"abc","archive_sha256":labels.ARCHIVE_PIN,
            "catalog_sha256":labels.CATALOG_PIN,"labels":rows}
        labels.validate_discovery(doc,"123","abc")
        plan={"schema":labels.PLAN_SCHEMA,"discovery_sha256":labels.sha(labels.encode(doc)),"model_sha256":"a"*64,
            "rows":[{**rows[0],"answer":"Nueva partida"},{**rows[1],"answer":"Salir"}],"neural_calls":2,"cache_reopen_calls":0}
        labels.validate_plan(plan,doc)
        with self.assertRaises(ValueError):labels.validate_plan({**plan,"cache_reopen_calls":1},doc)
        with self.assertRaises(ValueError):labels.validate_discovery(doc,"124","abc")
if __name__=="__main__":unittest.main()
