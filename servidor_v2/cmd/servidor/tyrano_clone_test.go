package main
import("archive/zip";"bytes";"encoding/json";"os";"path/filepath";"runtime";"testing";"time";"os/exec";"net/http";"regexp";"strconv";"io";"strings";"encoding/binary";"unicode/utf16")
func tyranoFixture(t *testing.T,name string,prefix []byte,extras ...string)string{
 t.Helper()
 return tyranoManifestFixture(t,name,prefix,`{"main":"index.html","name":"fixture"}`,extras...)
}
func tyranoManifestFixture(t *testing.T,name string,prefix []byte,manifest string,extras ...string)string{
 t.Helper()
 file:=filepath.Join(t.TempDir(),name);f,e:=os.Create(file);if e!=nil{t.Fatal(e)}
 if _,e=f.Write(prefix);e!=nil{t.Fatal(e)}
 z:=zip.NewWriter(f)
 // Exercise standard NW appended ZIP offsets, relative to the overlay.
 for _,row:=range [][2]string{
 {"index.html",`<html><head><script src="tyrano/tyrano.js"></script></head><body></body></html>`},
 {"package.json",manifest},
 {"tyrano/tyrano.js","/* synthetic engine marker */"},
 {"data/scenario/first.ks","Hello there.\n[glink text=\"Choose a path\" target=\"*route\"]\n*route\n"},
 {"data/system/Config.tjs","; config fixture"},
 }{w,e:=z.Create(row[0]);if e!=nil{t.Fatal(e)};if _,e=w.Write([]byte(row[1]));e!=nil{t.Fatal(e)}}
 for _,extra:=range extras{if extra==""{continue};w,e:=z.Create(extra);if e!=nil{t.Fatal(e)};if _,e=w.Write([]byte("test"));e!=nil{t.Fatal(e)}}
 if e=z.Close();e!=nil{t.Fatal(e)};if e=f.Close();e!=nil{t.Fatal(e)}
 return file
}
func TestTYRANOArchiveExtractionAndOriginal(t *testing.T){
 source:=tyranoFixture(t,"package.nw",nil,"")
 before,e:=os.ReadFile(source);if e!=nil{t.Fatal(e)}
 p,e:=tyranoDetect(source);if e!=nil{t.Fatal(e)};defer p.close()
 if p.mode!="paquete-nw"||p.scenes!=1{t.Fatal(p.summary())}
 to:=t.TempDir();if e=p.extract(to);e!=nil{t.Fatal(e)}
 scene,e:=os.ReadFile(filepath.Join(to,"data","scenario","first.ks"));if e!=nil||!bytes.Contains(scene,[]byte(`target="*route"`)){t.Fatal("scenario changed")}
 after,e:=os.ReadFile(source);if e!=nil||!bytes.Equal(before,after){t.Fatal("source changed")}
 loose,e:=tyranoDetect(filepath.Join(to,"index.html"));if e!=nil{t.Fatal(e)};defer loose.close()
 if loose.mode!="carpeta"{t.Fatal(loose.summary())}
}
func TestTYRANOWindowsPEOverlay(t *testing.T){
 if runtime.GOOS!="windows"{t.Skip("Windows PE fixture")}
 path,e:=os.Executable();if e!=nil{t.Fatal(e)}
 prefix,e:=os.ReadFile(path);if e!=nil{t.Fatal(e)}
 source:=tyranoFixture(t,"fixture.exe",prefix,"")
 p,e:=tyranoDetect(source);if e!=nil{t.Fatal(e)};defer p.close()
 if p.mode!="nw-exe"||p.scenes!=1{t.Fatal(p.summary())}
 if e=p.extract(t.TempDir());e!=nil{t.Fatal(e)}
}
func TestTYRANORejectTraversalDuplicatesNative(t *testing.T){
 for _,x:=range []string{"../outside.js","data/SCENARIO/first.ks","data/evil.exe","data/scenario/first.ks/other.js"}{
  source:=tyranoFixture(t,"bad.nw",nil,x)
  if p,e:=tyranoDetect(source);e==nil{p.close();t.Fatalf("unsafe accepted: %s",x)}
 }
 source:=tyranoFixture(t,"bad.exe",nil,"")
 if p,e:=tyranoDetect(source);e==nil{p.close();t.Fatal("non-PE accepted")}
}

func TestTYRANOLegacyResourceInventory(t *testing.T){
 source:=tyranoFixture(t,"legacy.nw",nil,"icon.png","README.md","style.css","custom_ui/menu.html","data/model/old.unknownformat","tyrano/plugins/old/legacy.dat","legacy.assetbundle","__MACOSX/._index.html","data/Thumbs.db","data/save/slot.json","data/.gitkeep")
 before,e:=os.ReadFile(source);if e!=nil{t.Fatal(e)}
 p,e:=tyranoDetect(source);if e!=nil{t.Fatal(e)};defer p.close()
 if p.skipped!=4||p.opaque!=2{t.Fatal(p.summary())}
 dest:=t.TempDir();if e=p.extract(dest);e!=nil{t.Fatal(e)}
 raw,e:=p.assetManifest();if e!=nil{t.Fatal(e)}
 var m struct{Schema string;Assets []string}
 if json.Unmarshal(raw,&m)!=nil||m.Schema!="ia-tyrano-assets-v2"{t.Fatal("invalid manifest")}
 found:=map[string]bool{};for _,n:=range m.Assets{found[n]=true}
 for _,n:=range []string{"icon.png","README.md","style.css","custom_ui/menu.html","data/model/old.unknownformat","tyrano/plugins/old/legacy.dat","legacy.assetbundle","data/scenario/first.ks"}{
  if !found[n]{t.Fatal("missing manifest asset",n)}
  if _,e:=os.Stat(filepath.Join(dest,filepath.FromSlash(n)));e!=nil{t.Fatal(e)}
 }
 for _,n:=range []string{"index.html","package.json","__MACOSX/._index.html","data/Thumbs.db","data/save/slot.json","data/.gitkeep","tyrano-assets-v2.json"}{if found[n]{t.Fatal("unexpected inventory asset",n)}}
 for _,n:=range []string{"__MACOSX/._index.html","data/Thumbs.db","data/save/slot.json","data/.gitkeep"}{if _,e:=os.Stat(filepath.Join(dest,filepath.FromSlash(n)));!os.IsNotExist(e){t.Fatal("metadata or saves copied",n)}}
 after,e:=os.ReadFile(source);if e!=nil||!bytes.Equal(before,after){t.Fatal("source changed")}
 for _,n:=range []string{"data/native.node","data/evil.exe","IA Traductora/secret.js","tyrano-assets-v2.json"}{
  bad:=tyranoFixture(t,"bad.nw",nil,n);q,e:=tyranoDetect(bad)
  if e==nil{q.close();t.Fatal("unsafe accepted",n)}
  if e.Error()!="IA_TYRANO_RECURSO_NO_ADMITIDO"||tyranoResourceDetail(e)!="Recurso del paquete: "+strconv.Quote(n){t.Fatal("missing resource diagnostic",e,tyranoResourceDetail(e))}
 }
}
func TestTYRANOLegacyNWManifest(t *testing.T){
 utf16Manifest:=[]byte{0xff,0xfe}
 for _,w:=range utf16.Encode([]rune(`{"main":"index.html","name":"fixture"}`)){
  var unit [2]byte;binary.LittleEndian.PutUint16(unit[:],w);utf16Manifest=append(utf16Manifest,unit[:]...)
 }
 for _,tc:=range []struct{name,raw,mode string}{
  {"ordinary",`{"main":"index.html"}`,"index-local"},
  {"bom", "\xef\xbb\xbf"+`{"main":"./index.html"}`,"index-local"},
  {"utf16",string(utf16Manifest),"index-local"},
  {"old-trailing-comma",`{"main":"index.html","name":"fixture",}`,"legado-no-interpretado"},
  {"comments",`{/* old exporter */ "main":"index.html"}`,"legado-no-interpretado"},
  {"query",`{"main":"index.html?mode=game#start"}`,"opciones-de-inicio-ignoradas"},
  {"windows-relative",`{"main":".\\INDEX.HTML"}`,"index-local"},
  {"different-entry",`{"main":"startup.html"}`,"main-alternativo-ignorado"},
  {"missing-main",`{"name":"fixture"}`,"sin-main-utilizable"},
  {"non-string-main",`{"main":true}`,"sin-main-utilizable"},
  {"remote-main",`{"main":"https://example.invalid/start.html"}`,"main-alternativo-ignorado"},
  {"traversal-main",`{"main":"../../outside.html"}`,"main-alternativo-ignorado"},
 }{
  t.Run(tc.name,func(t *testing.T){
   source:=tyranoManifestFixture(t,"old.nw",nil,tc.raw)
   before,e:=os.ReadFile(source);if e!=nil{t.Fatal(e)}
   p,e:=tyranoDetect(source);if e!=nil{t.Fatal(e)};defer p.close()
   if p.manifestMode!=tc.mode||!strings.Contains(p.summary(),"inicio=index.html verificado"){t.Fatal(p.summary())}
   if strings.Contains(p.summary(),"example.invalid")||strings.Contains(p.summary(),"outside.html"){t.Fatal("manifest content leaked")}
   dest:=t.TempDir();if e=p.extract(dest);e!=nil{t.Fatal(e)}
   b,e:=os.ReadFile(filepath.Join(dest,"package.json"));if e!=nil||string(b)!=tc.raw{t.Fatal("manifest changed")}
   index,e:=os.ReadFile(filepath.Join(dest,"index.html"));if e!=nil||!bytes.Contains(index,[]byte("tyrano/tyrano.js")){t.Fatal("wrong entry")}
   inventory,e:=p.assetManifest();if e!=nil||bytes.Contains(inventory,[]byte("package.json")){t.Fatal("manifest served",e)}
   after,e:=os.ReadFile(source);if e!=nil||!bytes.Equal(before,after){t.Fatal("source changed")}
  })
 }
 // A manifest is never enough to recognize a package that lacks the
 // independently verified TYRANO web entry, engine and scenario.
 for _,missing:=range []string{"index.html","tyrano/tyrano.js","data/scenario/first.ks","package.json"}{
  t.Run("missing-"+missing,func(t *testing.T){
   name:=tyranoManifestFixture(t,"incomplete.nw",nil,`{"main":"index.html"}`)
   z,e:=zip.OpenReader(name);if e!=nil{t.Fatal(e)};defer z.Close()
   incomplete:=filepath.Join(t.TempDir(),"incomplete.nw");f,e:=os.Create(incomplete);if e!=nil{t.Fatal(e)}
   out:=zip.NewWriter(f)
   for _,member:=range z.File{if member.Name!=missing{if e=out.Copy(member);e!=nil{t.Fatal(e)}}}
   if e=out.Close();e!=nil{t.Fatal(e)};if e=f.Close();e!=nil{t.Fatal(e)}
   if p,e:=tyranoDetect(incomplete);e==nil{p.close();t.Fatal("missing resource accepted",missing)}
  })
 }
}
func TestTYRANOPackagedAssets(t *testing.T){
 packagePath:=os.Getenv("IA_TYRANO_PACKAGE");if packagePath==""{t.Skip("requires integrated delivery package")}
 pkg,e:=readPackage(packagePath);if e!=nil{t.Fatal(e)};defer pkg.Close()
 source:=tyranoManifestFixture(t,"package.nw",nil,"\xef\xbb\xbf"+`{"main":"./index.html?legacy=true","name":"fixture"}`,"icon.png","custom_ui/menu.html","legacy.assetbundle")
 before,e:=os.ReadFile(source);if e!=nil{t.Fatal(e)}
 launcher,e:=tyranoInstall(source,pkg);if e!=nil{t.Fatal(e)}
 if filepath.Base(launcher)!=tyranoPlayer{t.Fatal("wrong player")}
 originRoot:=filepath.Dir(source)
 if filepath.Dir(launcher)!=originRoot{t.Fatal("launcher outside original folder")}
 root:=tyranoPrivateRoot(originRoot);raw,e:=os.ReadFile(filepath.Join(root,webCopyReceipt));if e!=nil{t.Fatal(e)}
 if _,e:=tyranoVerifyInstall(originRoot);e!=nil{t.Fatal(e)}
 if other,e:=filepath.Glob(filepath.Join(originRoot,"Juego-IA-TYRANO-*"));e!=nil||len(other)!=0{t.Fatal("external game clone created",other)}
 if again,e:=tyranoInstall(source,pkg);e!=nil||again!=launcher{t.Fatal("reinstall failed",e)}
 if runtime.GOOS=="windows"{
  probe:=exec.Command(launcher,"--qa-tyrano-relay");probe.Dir=originRoot;probe.Env=append(os.Environ(),"IA_TYRANO_RELAY_QA=1")
  if out,e:=probe.CombinedOutput();e!=nil{t.Fatalf("public launcher relay: %v %s",e,out)}
 }

 var r tyranoWebReceipt;if json.Unmarshal(raw,&r)!=nil||r.Schema!=tyranoSchema{t.Fatal("wrong receipt")}
 if h,e:=digestFile(filepath.Join(root,tyranoAssetsFile));e!=nil||h!=r.AssetsSHA{t.Fatal("inventory hash mismatch")}
 for n,want:=range r.HostSHA{got,e:=digestFile(filepath.Join(root,n));if e!=nil||got!=want{t.Fatal("host hash",n)}}
 engine:=filepath.Join(root,"IA Traductora",".local","Rpg","engine")
 status:=filepath.Join(filepath.Dir(engine),"tyrano-probe.json")
 cmd:=exec.Command(filepath.Join(engine,"IATraductora.exe"),"--web-root",root,"--web-port",strconv.Itoa(r.Port),"--web-no-browser","--parent-pid",strconv.Itoa(os.Getpid()),"--diagnostic-file",status)
 cmd.Dir=root;if e=cmd.Start();e!=nil{t.Fatal(e)}
 done:=make(chan error,1);go func(){done<-cmd.Wait()}();defer func(){_ = cmd.Process.Kill()}()
 origin:="http://127.0.0.1:"+strconv.Itoa(r.Port);client:=&http.Client{Timeout:45*time.Second}
 var token string
 until:=time.Now().Add(180*time.Second)
 for time.Now().Before(until){
  response,err:=client.Get(origin+"/__ia/adapter.js")
  if err==nil{raw,err:=io.ReadAll(io.LimitReader(response.Body,1<<20));response.Body.Close();if err==nil{m:=regexp.MustCompile(`const token="([0-9a-f]{64})";`).FindSubmatch(raw);if len(m)==2{token=string(m[1]);break}}}
  time.Sleep(300*time.Millisecond)
 }
 if token==""{raw,_:=os.ReadFile(status);t.Fatalf("frozen TYRANO worker did not start: %s",raw)}
 for _,n:=range []string{"/icon.png","/custom_ui/menu.html","/legacy.assetbundle"}{
  q,e:=client.Get(origin+n);if e!=nil{t.Fatal(e)};b,e:=io.ReadAll(q.Body);q.Body.Close()
  if e!=nil||q.StatusCode!=200||string(b)!="test"{t.Fatal("missing legacy resource",n,q.StatusCode)}
  if n=="/legacy.assetbundle"&&q.Header.Get("Content-Type")!="application/octet-stream"{t.Fatal("opaque resource MIME")}
 }
 for _,n:=range []string{"/tyrano-assets-v2.json","/web-copy-v1.json","/package.json"}{q,e:=client.Get(origin+n);if e!=nil{t.Fatal(e)};q.Body.Close();if q.StatusCode!=404{t.Fatal("private resource",n)}}
 request,e:=http.NewRequest("POST",origin+"/__ia/translate_batch",bytes.NewBufferString(`{"source":"en","target":"es","texts":["Please open the window."]}`));if e!=nil{t.Fatal(e)}
 request.Header.Set("X-IA-Token",token);request.Header.Set("Origin",origin);request.Header.Set("Content-Type","application/json")
 response,e:=client.Do(request);if e!=nil{t.Fatal(e)}
 result,e:=io.ReadAll(io.LimitReader(response.Body,1<<20));response.Body.Close()
 var v struct{Results []struct{Translated string}};if e!=nil||response.StatusCode!=200||json.Unmarshal(result,&v)!=nil||len(v.Results)!=1||v.Results[0].Translated==""||v.Results[0].Translated=="Please open the window."{t.Fatalf("frozen OPUS result: %s",result)}
 stop,_:=http.NewRequest("POST",origin+"/__ia/stop",bytes.NewBufferString("{}"));stop.Header.Set("X-IA-Token",token);stop.Header.Set("Origin",origin)
 if response,e=client.Do(stop);e==nil{response.Body.Close()}else{t.Fatal(e)}
 select{case e=<-done:if e!=nil{t.Fatal(e)};case <-time.After(30*time.Second):t.Fatal("worker did not exit")}
 after,e:=os.ReadFile(source);if e!=nil||!bytes.Equal(before,after){t.Fatal("original package changed")}
 t.Log("IA_TYRANO_PACKAGED_OPUS_PASS")
}
