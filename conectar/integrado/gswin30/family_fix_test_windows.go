//go:build windows

package main

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/binary"
 "encoding/json"
 "io"
 "os"
 "path/filepath"
 "testing"
)

func TestNativeFamilyLargeHash(t *testing.T) {
 p:=filepath.Join(t.TempDir(),"large-resource.bin")
 const size=int64(513)<<20
 f,e:=os.Create(p);if e!=nil{t.Fatal(e)}
 if e=f.Truncate(size);e!=nil{f.Close();t.Fatal(e)}
 if _,e=f.WriteAt([]byte("family-check"),size-12);e!=nil{f.Close();t.Fatal(e)}
 if e=f.Close();e!=nil{t.Fatal(e)}
 f,e=os.Open(p);if e!=nil{t.Fatal(e)}
 h:=sha256.New();n,e:=io.Copy(h,f);f.Close();if e!=nil||n!=size{t.Fatalf("reference hash %v %d",e,n)}
 want:=hex.EncodeToString(h.Sum(nil))
 if got:=nativeFamilyHash(p);got!=want{t.Fatalf("large hash mismatch: %s",got)}
 if nativeFamilyHash(filepath.Dir(p))!=""||nativeFamilyHash(p+".missing")!=""{t.Fatal("non-file accepted")}
}

func TestNativeFamilyASAR(t *testing.T){
 root:=t.TempDir();resources:=filepath.Join(root,"resources");if e:=os.Mkdir(resources,0700);e!=nil{t.Fatal(e)}
 exe:=filepath.Join(root,"fixture.exe")
 me,e:=os.Executable();if e!=nil{t.Fatal(e)}
 source,e:=os.Open(me);if e!=nil{t.Fatal(e)};defer source.Close()
 out,e:=os.Create(exe);if e!=nil{t.Fatal(e)};_,e=io.Copy(out,source);out.Close();if e!=nil{t.Fatal(e)}
 for _,n:=range []string{"resources.pak","icudtl.dat"}{if e=os.WriteFile(filepath.Join(root,n),[]byte("fixture"),0600);e!=nil{t.Fatal(e)}}
 archive:=filepath.Join(resources,"app.asar")
 makeASAR:=func(lib string){
  files:=map[string]any{};src:=map[string]any{};bin:=map[string]any{}
  var body []byte
  add:=func(dst map[string]any,n,v string){dst[n]=map[string]any{"offset":itoaFamily(len(body)),"size":len(v)};body=append(body,[]byte(v)...)}
  add(files,"package.json",`{"main":"src/index.js"}`)
  add(src,"index.js",`const {BrowserWindow}=require("electron");window.loadFile("index.html")`)
  add(src,"index.html",`<script src="bin/pixi.js"></script>`)
  add(bin,"pixi.js",lib)
  src["bin"]=map[string]any{"files":bin};files["src"]=map[string]any{"files":src}
  j,e:=json.Marshal(map[string]any{"files":files});if e!=nil{t.Fatal(e)}
  pad:=(4-len(j)%4)%4;head:=make([]byte,16)
  binary.LittleEndian.PutUint32(head[0:4],4)
  binary.LittleEndian.PutUint32(head[4:8],uint32(8+len(j)+pad))
  binary.LittleEndian.PutUint32(head[8:12],uint32(4+len(j)+pad))
  binary.LittleEndian.PutUint32(head[12:16],uint32(len(j)))
  data:=append(head,j...);data=append(data,make([]byte,pad)...);data=append(data,body...)
  if e=os.WriteFile(archive,data,0600);e!=nil{t.Fatal(e)}
 }
 makeASAR("/* PIXIJS */ PIXI.Text = function(){};")
 plan,e:=jsTypedProbe(exe);if e!=nil||plan.kind!="electron-pixi-asar"{t.Fatalf("case variant rejected: %+v %v",plan,e)}
 makeASAR("/* not a rendering library */")
 if _,e=jsTypedProbe(exe);e==nil{t.Fatal("non-Pixi accepted")}
}
func itoaFamily(n int)string{
 if n==0{return "0"};p:=[]byte{};for n>0{p=append([]byte{byte(n%10)+'0'},p...);n/=10};return string(p)
}
