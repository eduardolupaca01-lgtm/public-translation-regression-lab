import sys,tempfile,json,subprocess,threading,unittest,hashlib,zipfile,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from tyrano_native_runtime import Archive,catalog,native_target,NativeQueue
import tyrano_native_runtime as runtime

def make_asar(path,files):
    index={};payload=b""
    for n,data in sorted(files.items()):
        nodes=index;parts=n.split("/")
        for part in parts[:-1]:nodes=nodes.setdefault(part,{"files":{}})["files"]
        nodes[parts[-1]]={"offset":str(len(payload)),"size":len(data)}
        payload+=data
    raw=json.dumps({"files":index}).encode();pad=b"\0"*((-len(raw))%4)
    path.write_bytes(struct.pack("<IIII",4,8+len(raw)+len(pad),4+len(raw)+len(pad),len(raw))+raw+pad+payload)

class TestNative(unittest.TestCase):
    def test_readonly_archive_catalog(self):
        files={"data/scenario/first.ks":b'Hello world.\n[glink text="Choose" target="*a"]\n[button graphic="button/save.png" target="*b"]\n',
               "data/image/button/save.png":b'fixture'}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for name,profile in (("game.exe","nw-exe"),("app.asar","electron-asar")):
                p=root/name
                if profile=="nw-exe":
                    p.write_bytes(b"synthetic PE prefix")
                    with zipfile.ZipFile(p,"a") as z:
                        for n,b in files.items():z.writestr(n,b)
                else:make_asar(p,files)
                before=hashlib.sha256(p.read_bytes()).digest()
                a=Archive(root,name,profile)
                rows,refs,choices=catalog(a,threading.Event());a.close()
                self.assertIn(("en","Choose"),rows);self.assertIn(("en","Hello world."),rows)
                self.assertEqual(refs,{"data/image/button/save.png"})
                self.assertEqual(choices,1)
                self.assertEqual(before,hashlib.sha256(p.read_bytes()).digest())
            self.assertEqual(sorted(x.name for x in root.iterdir()),["app.asar","game.exe"])
    def test_voice_catalog_scope_and_literal_name(self):
        macro="[macro name=a_wse][if exp=x][wse][s_wait time=1][cm][else][p][endif][endmacro]\n[macro name=at_wse][if exp=x][wse][s_wait time=1][cm][else][p][endif][endmacro]"
        files={"data/scenario/macro.ks":macro.encode(),"data/scenario/scene/first.ks":("Alex「The garden is beautiful today.」[a_wse]\n[emb exp=sf.name]「The bus is arriving.」[at_wse]\n[iscript]\n「This must not be extracted.」[a_wse]\n[endscript]\n[emb exp=sf.other]「An unverified expression.」[a_wse]").encode()}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();path=root/"app.asar";make_asar(path,files)
            a=Archive(root,"app.asar","electron-asar")
            try:
                self.assertTrue(runtime.voice_profile(a))
                meta={};rows,_,_=catalog(a,threading.Event(),voice=True,meta=meta)
                self.assertIn(("en","Alex「The garden is beautiful today.」"),rows)
                self.assertIn(("en","「The bus is arriving.」"),rows)
                self.assertEqual(meta["voice_catalog"],2)
                self.assertNotIn(("en","「This must not be extracted.」"),rows)
                self.assertNotIn(("en","「An unverified expression.」"),rows)
                a.profile="nw-exe";self.assertFalse(runtime.voice_profile(a))
            finally:a.close()
    def test_voice_model_receives_only_body_and_reuses_cache(self):
        from IATraductora import TranslationMemory,Service
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            tr=runtime.Translator.__new__(runtime.Translator);tr.memory=TranslationMemory(Path(tmp));tr.voice_enabled=True
            received=[]
            def fake(_self,lang,texts):
                received.extend(texts)
                out=[]
                for s in texts:
                    t="El jardín es hermoso hoy."
                    tr.memory.put(runtime.cache_key(lang,s),lang,s,t)
                    out.append({"translated":t})
                return out
            source="Alex「The garden is beautiful today.」"
            try:
                with patch.object(Service,"translate_batch",fake):
                    out=tr.translate_batch("en",[source])[0]["translated"]
                    self.assertEqual(received,["The garden is beautiful today."])
                    self.assertEqual(out,"Alex「El jardín es hermoso hoy.」")
                    nq=NativeQueue(tr,threading.Event())
                    key=("en","「The garden is beautiful today.」")
                    nq.add([key],live=True)
                    self.assertEqual(nq.snapshot([key]),[["en",key[1],"「El jardín es hermoso hoy.」"]])
                    self.assertEqual(len(received),1)
                self.assertIsNone(runtime.voice_parts("Alex「Unbalanced quote"))
                self.assertIsNone(runtime.voice_parts("[emb exp=sf.name]「A line.」"))
            finally:tr.close()
    def test_cached_live_bypasses_warm_and_inference(self):
        from IATraductora import TranslationMemory
        class Fake:
            def translate_batch(self,*args):raise AssertionError("cached text entered inference")
        with tempfile.TemporaryDirectory() as tmp:
            obj=Fake();obj.memory=TranslationMemory(Path(tmp))
            try:
                source="The garden is very beautiful today."
                translated="El jardín está muy hermoso hoy."
                digest=hashlib.sha256(("en\0"+source).encode()).hexdigest()
                self.assertTrue(obj.memory.put(digest,"en",source,translated))
                nq=NativeQueue(obj,threading.Event())
                nq.add([("en","We must prepare all the other lines first.")])
                nq.add([("en",source)],live=True)
                self.assertEqual(nq.snapshot([("en",source)]),[["en",source,translated]])
                self.assertNotIn(("en",source),nq.pending)
                second=NativeQueue(obj,threading.Event());second.preload()
                self.assertEqual(second.snapshot([("en",source)]),[["en",source,translated]])
            finally:obj.memory.close()
    def test_native_target(self):
        self.assertTrue(native_target("app://./index.html","nw-exe"))
        self.assertTrue(native_target("file:///C:/Test/resources/app.asar/index.html","electron-asar"))
        self.assertFalse(native_target("https://example.com/index.html","nw-exe"))
        self.assertFalse(native_target("file:///C:/Other/index.html","electron-asar"))
    def test_es5_native_hook(self):
        script=(Path(runtime.__file__).parent/"tyrano_native_adapter.js").read_text("utf8")
        harness=r"""
const vm=require('vm');
const fake={body:null,readyState:'loading',addEventListener(){},querySelectorAll(){return []},getElementById(){return null}};
let drawn=[],timerId=0;
let kag={stat:{current_scenario:'first.ks'},ftag:{current_order_index:1,master_tag:{glink:{start(pm){drawn.push(pm)}}}}};
let ctx={document:fake,TYRANO:{kag},setInterval(){},setTimeout(){return ++timerId},clearTimeout(){},console};
ctx.window=ctx;vm.createContext(ctx);
vm.runInContext(SCRIPT,ctx);
let pm={text:'Continue',target:'*choice',storage:'first.ks'};
kag.ftag.master_tag.glink.start(pm);
if(drawn.length!==0)throw Error('premature');
const q=ctx.__iaNativeTyrano.drain();
if(q.requests.length!==1)throw Error('no request');
ctx.__iaNativeTyrano.receive([['en','Continue','Continuar']]);
if(drawn.length!==1||drawn[0].text!=='Continuar'||drawn[0].target!=='*choice'||pm.text!=='Continue')throw Error('native fields changed');
console.log('NATIVE_TAG_REPLACEMENT_OK');
"""
        subprocess.run(["node","-e","const SCRIPT="+json.dumps(script)+";"+harness],check=True)
if __name__=="__main__":unittest.main()
