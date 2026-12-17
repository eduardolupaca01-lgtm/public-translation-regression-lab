//go:build windows && 386

package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func bgiTestBridgeFiles(t *testing.T, token string, sessionPID int, started int64, handler http.HandlerFunc) (string,string) {
	t.Helper()
	server:=httptest.NewServer(handler)
	t.Cleanup(server.Close)
	_,portStr,_:=net.SplitHostPort(strings.TrimPrefix(server.URL,"http://"))
	_ = portStr
	root:=t.TempDir()
	statusPath:=filepath.Join(root,"worker.status")
	bridgePath:=filepath.Join(root,"bridge.json")
	status:=map[string]any{"schema":"ia-traductora-startup-v1","code":"IA_BGI_SESSION_READY"}
	session:=map[string]any{"schema":"ia-traductora-bridge-v1","token":token,"port":portFromURL(server.URL),"pid":sessionPID,"start_unix":started}
	for path,data:=range map[string]any{statusPath:status,bridgePath:session}{
		raw,err:=json.Marshal(data);if err!=nil{t.Fatal(err)}
		if err=os.WriteFile(path,raw,0600);err!=nil{t.Fatal(err)}
	}
	return statusPath,bridgePath
}

func portFromURL(raw string) int {
	_,port,_:=net.SplitHostPort(strings.TrimPrefix(raw,"http://"))
	n:=0
	for _,digit:=range port { n=n*10+int(digit-'0') }
	return n
}

func TestBGIWorkerBridgeAcceptsPyInstallerChildPID(t *testing.T){
	token:=strings.Repeat("a",64)
	statusPath,bridgePath:=bgiTestBridgeFiles(t,token,os.Getpid(),time.Now().Unix(),func(w http.ResponseWriter,r *http.Request){
		if r.URL.Path!="/status"||r.Header.Get("X-IA-Token")!=token { http.Error(w,"unauthorized",http.StatusForbidden);return }
		w.Header().Set("Content-Type","application/json")
		_,_=w.Write([]byte(`{"schema":"ia-traductora-bridge-v1","active":true}`))
	})
	// Simulate the PyInstaller --onefile bootstrap having a different PID.
	if err:=waitForWorker(statusPath,bridgePath,os.Getpid()+1000,time.Now().Add(-time.Second),2*time.Second);err!=nil{
		t.Fatalf("valid child worker was rejected because of its bootstrap PID: %v",err)
	}
}

func TestBGIRemovesStaleReadyStatusBeforeStartingWorker(t *testing.T){
	path:=filepath.Join(t.TempDir(),"worker.status")
	raw:=[]byte(`{"schema":"ia-traductora-startup-v1","code":"IA_BGI_SESSION_READY"}`)
	if err:=os.WriteFile(path,raw,0600);err!=nil{t.Fatal(err)}
	if err:=resetBGIStartupStatus(path);err!=nil{t.Fatal(err)}
	after,err:=os.ReadFile(path);if err!=nil{t.Fatal(err)}
	if string(after)!="IA_BGI_NO_INICIADO" {t.Fatalf("stale ready marker survived: %q",after)}
}

func TestBGIWorkerBridgeRejectsUnauthenticatedHTTP(t *testing.T){
	token:=strings.Repeat("b",64)
	statusPath,bridgePath:=bgiTestBridgeFiles(t,token,os.Getpid(),time.Now().Unix(),func(w http.ResponseWriter,r *http.Request){
		http.Error(w,"not this worker",http.StatusForbidden)
	})
	start:=time.Now()
	if err:=waitForWorker(statusPath,bridgePath,os.Getpid()+1,start,6*time.Second);err==nil||err.Error()!="IA_BGI_SESION_INVALIDA"{
		t.Fatalf("unauthenticated local service accepted: %v",err)
	}
}

func TestBGIWorkerBridgeRejectsStaleSession(t *testing.T){
	token:=strings.Repeat("c",64)
	statusPath,bridgePath:=bgiTestBridgeFiles(t,token,os.Getpid(),time.Now().Add(-time.Hour).Unix(),func(w http.ResponseWriter,r *http.Request){
		_,_=w.Write([]byte(`{"schema":"ia-traductora-bridge-v1","active":true}`))
	})
	if err:=validateBGIWorkerBridge(bridgePath,time.Now());err==nil{
		t.Fatal("previous session passed freshness validation")
	}
	_ = statusPath
}
