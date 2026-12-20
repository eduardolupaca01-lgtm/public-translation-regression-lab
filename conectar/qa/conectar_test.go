// Copied only into an ephemeral build tree. It uses the actual v4 installer.
package main

import (
    "os"
    "path/filepath"
    "testing"
)

func TestConectarProfile(t *testing.T) {
    root := os.Getenv("CN_DATA")
    pkg,e := readPackage(os.Getenv("CN_SERVER"))
    if e!=nil { t.Fatal(e) }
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
