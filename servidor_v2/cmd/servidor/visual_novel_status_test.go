package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestVisualNovelStatusDistinguishesNotInstalled(t *testing.T) {
	root:=t.TempDir()
	report,err:=visualNovelInspectInstall(root)
	if err!=nil{t.Fatal(err)}
	if report.Installed||report.Code!="IA_VISUAL_NOVEL_NO_INSTALADA"{t.Fatalf("unexpected report: %+v",report)}
}

func TestVisualNovelStatusDetectsModifiedLoaderReadOnly(t *testing.T) {
	root:=t.TempDir()
	original:=[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>x</body></html>`)
	if err:=os.WriteFile(filepath.Join(root,"index.html"),original,0600);err!=nil{t.Fatal(err)}
	bridge:=[]byte(`(function (root) { var schema="ia-visual-novel-live-v1"; })(window);`)
	if err:=visualNovelInstallSidecar(root,bridge);err!=nil{t.Fatal(err)}
	if err:=os.WriteFile(filepath.Join(root,"index.html"),[]byte("user edit"),0600);err!=nil{t.Fatal(err)}
	report,err:=visualNovelInspectInstall(root)
	if err!=nil{t.Fatal(err)}
	if report.Code!="IA_VISUAL_NOVEL_LOADER_MODIFICADO"{t.Fatalf("unexpected report: %+v",report)}
	got,_:=os.ReadFile(filepath.Join(root,"index.html"))
	if string(got)!="user edit"{t.Fatal("status inspection modified loader")}
}

func TestVisualNovelStatusReportsWorkerNotInstalled(t *testing.T) {
	root:=t.TempDir()
	original:=[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>x</body></html>`)
	if err:=os.MkdirAll(filepath.Join(root,"data"),0700);err!=nil{t.Fatal(err)}
	if err:=os.WriteFile(filepath.Join(root,"index.html"),original,0600);err!=nil{t.Fatal(err)}
	bridge:=[]byte(`(function (root) { var schema="ia-visual-novel-live-v1"; })(window);`)
	if err:=visualNovelInstallSidecar(root,bridge);err!=nil{t.Fatal(err)}
	report,err:=visualNovelInspectInstall(root)
	if err!=nil{t.Fatal(err)}
	if report.Code!="IA_VISUAL_NOVEL_WORKER_NO_INSTALADO"{t.Fatalf("unexpected report: %+v",report)}
}

func TestVisualNovelSessionSchemaIsExplicit(t *testing.T) {
	session:=visualNovelBridgeSession{Schema:"ia-traductora-bridge-v1",Token:"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",Port:43127,PID:42,StartUnix:1}
	raw,err:=json.Marshal(session);if err!=nil{t.Fatal(err)}
	var decoded visualNovelBridgeSession
	if err:=json.Unmarshal(raw,&decoded);err!=nil{t.Fatal(err)}
	if decoded.Schema!=session.Schema||decoded.Token!=session.Token||decoded.Port!=session.Port{t.Fatal("session schema roundtrip failed")}
}
