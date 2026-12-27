package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"testing"
)

func tyranoASARFixture(t *testing.T, files map[string]string) []byte {
	t.Helper()
	root:=map[string]any{}
	var payload bytes.Buffer
	names:=make([]string,0,len(files))
	for n:=range files{names=append(names,n)}
	sort.Strings(names)
	for _,n:=range names {
		parts:=strings.Split(n,"/")
		parent:=root
		for _,part:=range parts[:len(parts)-1]{
			if parent[part]==nil{parent[part]=map[string]any{"files":map[string]any{}}}
			parent=parent[part].(map[string]any)["files"].(map[string]any)
		}
		body:=files[n]
		parent[parts[len(parts)-1]]=map[string]any{"size":len(body),"offset":strconv.Itoa(payload.Len())}
		payload.WriteString(body)
	}
	raw,e:=json.Marshal(map[string]any{"files":root});if e!=nil{t.Fatal(e)}
	return tyranoASARPack(raw,payload.Bytes())
}
func tyranoASARPack(raw,payload []byte)[]byte{
	pad:=(4-len(raw)%4)%4
	h:=make([]byte,16+len(raw)+pad)
	binary.LittleEndian.PutUint32(h[0:4],4)
	binary.LittleEndian.PutUint32(h[4:8],uint32(8+len(raw)+pad))
	binary.LittleEndian.PutUint32(h[8:12],uint32(4+len(raw)+pad))
	binary.LittleEndian.PutUint32(h[12:16],uint32(len(raw)))
	copy(h[16:],raw)
	return append(h,payload...)
}
func tyranoASARFixtureFiles()map[string]string{
	return map[string]string{
		"index.html":`<html><head><script src="tyrano/tyrano.js"></script></head></html>`,
		"package.json":`{"name":"synthetic","main":"main.js"}`,
		"main.js":"native host must not be copied",
		"node_modules/synthetic/native.node":"native host must not be copied",
		"tyrano/tyrano.js":"/* fixture */",
		"data/scenario/first.ks":"Good morning.\n[glink text=\"Continue\" target=\"*route\"]\n",
		"data/image/button/save.png":"SYNTHETIC",
	}
}
func TestTYRANOASARPackedRenderer(t *testing.T){
	data:=tyranoASARFixture(t,tyranoASARFixtureFiles())
	dir:=t.TempDir()
	file:=filepath.Join(dir,"app.asar")
	if e:=os.WriteFile(file,data,0600);e!=nil{t.Fatal(e)}
	p:=&tyranoPlan{source:filepath.Join(dir,"game.exe")}
	if e:=tyranoASARRendererPlan(p,file);e!=nil{p.close();t.Fatal(e)}
	defer p.close()
	if p.mode!="electron-asar"||p.scenes!=1||p.skipped!=2{t.Fatal(p.summary())}
	dest:=t.TempDir()
	if e:=p.extract(dest);e!=nil{t.Fatal(e)}
	for name,body:=range tyranoASARFixtureFiles(){
		raw,e:=os.ReadFile(filepath.Join(dest,filepath.FromSlash(name)))
		if name=="main.js"||strings.HasPrefix(name,"node_modules/"){
			if !os.IsNotExist(e){t.Fatal("native host copied",name)}
		}else if e!=nil||string(raw)!=body{t.Fatal("resource mismatch",name,e)}
	}
	after,e:=os.ReadFile(file);if e!=nil||!bytes.Equal(after,data){t.Fatal("source changed")}
	if _,e:=tyranoSourceSHA(p);e!=nil{t.Fatal("ASAR fingerprint",e)}
}
func TestTYRANOASARRejectInvalidResources(t *testing.T){
	for _,raw:=range []string{
		`{"files":{"../out":{"size":1,"offset":"0"}}}`,
		`{"files":{"x":{"size":1,"offset":"10240"}}}`,
		`{"files":{"x":{"size":1,"offset":"0"},"y":{"size":1,"offset":"0"}}}`,
		`{"files":{"x":{"size":1,"offset":"0"},"x":{"size":1,"offset":"0"}}}`,
		`{"files":{"x":{"link":"../external"}}}`,
		`{"files":{"x":{"size":1,"unpacked":true}}}`,
		`{"files":{"x.exe":{"size":1,"offset":"0"}}}`,
		`{"files":{"a":{"size":1,"offset":"0"},"A":{"size":1,"offset":"1"}}}`,
	}{
		data:=tyranoASARPack([]byte(raw),[]byte("xx"))
		p:=&tyranoPlan{}
		if e:=tyranoASARInventory(p,bytes.NewReader(data),uint64(len(data)));e==nil{t.Fatal("invalid ASAR accepted",raw)}
	}
}
func TestTYRANOASARSiblingPE(t *testing.T){
	if runtime.GOOS!="windows"{t.Skip("Windows PE fixture")}
	dir:=t.TempDir();exe:=filepath.Join(dir,"game.exe")
	self,e:=os.Executable();if e!=nil{t.Fatal(e)}
	raw,e:=os.ReadFile(self);if e!=nil{t.Fatal(e)}
	if e=os.WriteFile(exe,raw,0600);e!=nil{t.Fatal(e)}
	if e=os.Mkdir(filepath.Join(dir,"resources"),0700);e!=nil{t.Fatal(e)}
	if e=os.WriteFile(filepath.Join(dir,"resources","app.asar"),tyranoASARFixture(t,tyranoASARFixtureFiles()),0600);e!=nil{t.Fatal(e)}
	p,e:=tyranoDetect(exe);if e!=nil{t.Fatal(e)}
	defer p.close()
	if p.mode!="electron-asar"||p.source!=exe{t.Fatal(p.summary())}
}

func TestTYRANONWLegacyNPMMetadata(t *testing.T){
	source:=tyranoFixture(t,"package.nw",nil,"node_modules/example/node_modules/.bin/tool","node_modules/example/.travis.yml")
	p,e:=tyranoDetect(source);if e!=nil{t.Fatal(e)}
	defer p.close()
	if p.skipped!=2{t.Fatal(p.summary())}
	inv,e:=p.assetManifest();if e!=nil||bytes.Contains(inv,[]byte("/.bin/"))||bytes.Contains(inv,[]byte(".travis.yml")){t.Fatal("host metadata admitted",e)}
}
