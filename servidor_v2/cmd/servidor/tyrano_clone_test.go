package main
import("archive/zip";"bytes";"encoding/json";"os";"path/filepath";"runtime";"testing";"time";"os/exec";"net/http";"regexp";"strconv";"io")
func tyranoFixture(t *testing.T,name string,prefix []byte,extra string)string{
 t.Helper()
 file:=filepath.Join(t.TempDir(),name);f,e:=os.Create(file);if e!=nil{t.Fatal(e)}
 if _,e=f.Write(prefix);e!=nil{t.Fatal(e)}
 z:=zip.NewWriter(f)
 // Exercise standard NW appended ZIP offsets, relative to the overlay.
 for _,row:=range [][2]string{
 {"index.html",`<html><head><script src="tyrano/tyrano.js"></script></head><body></body></html>`},
 {"package.json",`{"main":"index.html","name":"fixture"}`},
 {"tyrano/tyrano.js","/* synthetic engine marker */"},
 {"data/scenario/first.ks","Hello there.\n[glink text=\"Choose a path\" target=\"*route\"]\n*route\n"},
 {"data/system/Config.tjs","; config fixture"},
 }{w,e:=z.Create(row[0]);if e!=nil{t.Fatal(e)};if _,e=w.Write([]byte(row[1]));e!=nil{t.Fatal(e)}}
 if extra!=""{w,e:=z.Create(extra);if e!=nil{t.Fatal(e)};if _,e=w.Write([]byte("test"));e!=nil{t.Fatal(e)}}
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

func TestTYRANOPackagedAssets(t *testing.T){
 packagePath:=os.Getenv("IA_TYRANO_PACKAGE");if packagePath==""{t.Skip("requires integrated delivery package")}
 pkg,e:=readPackage(packagePath);if e!=nil{t.Fatal(e)};defer pkg.Close()
 source:=tyranoFixture(t,"package.nw",nil,"")
 before,e:=os.ReadFile(source);if e!=nil{t.Fatal(e)}
 launcher,e:=tyranoInstall(source,t.TempDir(),pkg);if e!=nil{t.Fatal(e)}
 if filepath.Base(launcher)!=tyranoPlayer{t.Fatal("wrong player")}
 root:=filepath.Dir(launcher);raw,e:=os.ReadFile(filepath.Join(root,webCopyReceipt));if e!=nil{t.Fatal(e)}
 var r webReceipt;if json.Unmarshal(raw,&r)!=nil||r.Schema!=tyranoSchema{t.Fatal("wrong receipt")}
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
