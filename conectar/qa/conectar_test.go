// Copied only into an ephemeral build tree. It uses the actual v4 installer.
package main

import (
    "os"
    "path/filepath"
    "testing"
    "archive/zip"
    "encoding/binary"
    "encoding/json"
    "io"
    "crypto/sha256"
    "fmt"
    "os/exec"
)

func TestConectarProfile(t *testing.T) {
    root := os.Getenv("CN_DATA")
    // Run package validation in the published binary with its exact embedded Unity pins.
    // The Go test build does not embed the generated Unity RA archives.
    binaryPath:=os.Getenv("CN_SERVER")
    sum,e:=digestFile(binaryPath)
    if e!=nil||sum!="371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8"{t.Fatal("base")}
    if e=exec.Command(binaryPath,"--unity-ra-package-audit","--package",binaryPath).Run();e!=nil{t.Fatal("audit",e)}
    t.Log("REFERENCE_PACKAGE_AUDIT_OK")
    f,e:=os.Open(binaryPath)
    if e!=nil{t.Fatal(e)}
    st,e:=f.Stat();if e!=nil{t.Fatal(e)}
    footer:=make([]byte,56)
    if _,e=f.ReadAt(footer,st.Size()-56);e!=nil||string(footer[40:])!=packageMagic{t.Fatal("footer")}
    size:=int64(binary.LittleEndian.Uint64(footer[:8]))
    if size<1024||size>maxArchive||size>st.Size()-56{t.Fatal("size")}
    section:=io.NewSectionReader(f,st.Size()-56-size,size)
    h:=sha256.New()
    if _,e=io.Copy(h,section);e!=nil||string(h.Sum(nil))!=string(footer[8:40]){t.Fatal("archive")}
    zr,e:=zip.NewReader(section,size)
    if e!=nil{t.Fatal(e)}
    pkg:=&packageReader{f:f,archive:zr,files:map[string]*zip.File{}}
    for _,item:=range zr.File{
        if !safeFile(item.Name)||pkg.files[item.Name]!=nil{t.Fatal("entry")}
        pkg.files[item.Name]=item
    }
    raw,e:=readZip(pkg.files["manifest.json"],256*1024)
    if e!=nil||json.Unmarshal(raw,&pkg.manifest)!=nil||pkg.manifest.Schema!=packageSchema||len(pkg.manifest.Files)!=len(pkg.files)-1{t.Fatal("manifest")}
    for name,item:=range pkg.files{
        if name=="manifest.json"{continue}
        r,e:=item.Open();if e!=nil{t.Fatal(e)}
        h.Reset();_,e=io.Copy(h,r);r.Close()
        if e!=nil||fmt.Sprintf("%x",h.Sum(nil))!=pkg.manifest.Files[name]{t.Fatal("hash")}
    }
    t.Log("VERIFIED_MANIFEST",len(pkg.manifest.Files))
    defer pkg.Close()
    for n,s:=range map[string]string{
        "index.html":`<html><head><meta charset="utf-8"><script src="tyrano/tyrano.js"></script></head><body style="background:#082541;color:#fff;font:36px Arial;padding:70px"><h1>Conectar</h1><p id="dialog"></p><p id="choice"></p></body></html>`,
        "data/scenario/first.ks":"Hello there.\n[glink text=\"Choose a path\" target=\"*route\"]\n*route\n",
        "tyrano/tyrano.js":`window.TYRANO={kag:{stat:{current_scenario:"first.ks"},ftag:{current_order_index:0,master_tag:{
           text:{start:function(p){document.getElementById("dialog").textContent=p.val;}},
           glink:{start:function(p){if(p.target==="*route")document.getElementById("choice").textContent=p.text;}}
        }}}};
        window.addEventListener("load",function(){
          localStorage.setItem("neutral-test","slot-one");
          const bag=window.TYRANO.kag.ftag.master_tag;
          let n=0;const t=setInterval(function(){
            bag.text.start({val:"Hello there."});
            bag.glink.start({text:"Choose a path",target:"*route"});
            if(++n===8)clearInterval(t);
          },1800);
        });`,
    }{
        f:=filepath.Join(root,filepath.FromSlash(n))
        if e:=os.MkdirAll(filepath.Dir(f),0700);e!=nil{t.Fatal(e)}
        if e:=os.WriteFile(f,[]byte(s),0600);e!=nil{t.Fatal(e)}
    }
    launcher,e:=tyranoInstall(filepath.Join(root,"index.html"),pkg)
    if e!=nil { t.Fatal(e) }
    if _,e=tyranoVerifyInstall(root);e!=nil{t.Fatal(e)}
    if filepath.Base(launcher)!="TYRANO IA.exe"{t.Fatal("launcher")}
    t.Log("TYRANO_INSTALL_VERIFY_OK")
}
