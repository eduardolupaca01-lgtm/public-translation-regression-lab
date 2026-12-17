//go:build windows
package main

import (
    "os"
    "fmt"
    "path/filepath"
    "strings"
    "testing"
)

func TestSoftpalCopyDiagnosticUsesOwnEngineSession(t *testing.T){
    root:=t.TempDir()
    ui:=&iaUI{softpalFile:filepath.Join(root,"ochibo_dl.exe"),
        softpalLogText:"[IA_SOFTPAL_DETECTADO] SoftPAL\r\n[IA_SOFTPAL_INSTALADO]"}
    batch:=filepath.Join(root,"IA Traductora",".local","SoftPAL","batch")
    if e:=os.MkdirAll(batch,0700);e!=nil{t.Fatal(e)}
    for name,source:=range map[string]string{
        "worker.status": `{"schema":"ia-traductora-startup-v1","code":"IA_SOFTPAL_SESION_FINALIZADA"}`,
        "cache.status": `{"schema":"ia-traductora-startup-v1","code":"IA_SOFTPAL_CACHE_NO_APLICADA"}`,
        "cache.result.json": `{"schema":"ia-softpal-cache-result-v1","applied":529,"cache_rows":765,"entries":8093,"reason":"applied"}`,
        "progress.json": `{"schema":"ia-softpal-progress-v1","phase":"session-ended","scanned":320,"total":8093,"translated":196,"skipped":124}`,
    }{
        if e:=os.WriteFile(filepath.Join(batch,name),[]byte(source),0600);e!=nil{t.Fatal(e)}
    }
    copied:=iaSoftpalCopyReport(ui)
    for _,want:=range []string{
        "[IA_SOFTPAL_INSTALADO]","IA_SOFTPAL_SESION_FINALIZADA",
        "IA_SOFTPAL_CACHE_NO_APLICADA","IA_SOFTPAL_CACHE_RESULTADO",
        "\"applied\":529","IA_SOFTPAL_PROGRESO",
        "\"scanned\":320",
    }{
        if !strings.Contains(copied,want){
            t.Fatalf("missing SoftPAL diagnostic %q",want)
        }
    }
    if strings.Contains(copied,"IA_TRADUCTORA_LISTA"){
        t.Fatal("SoftPAL copy unexpectedly used global RPG diagnostics")
    }
}

func TestSoftpalCopyDiagnosticDoesNotRepeatOldSnapshots(t *testing.T){
    ui:=&iaUI{softpalLogText:"[IA_SOFTPAL_INSTALADO]\r\n[IA_SOFTPAL_INSTALADO]\r\n[IA_SOFTPAL_LIVE] obsolete"}
    report:=iaSoftpalCopyReport(ui)
    if strings.Count(report,"[IA_SOFTPAL_INSTALADO]")!=1||strings.Contains(report,"obsolete"){
        t.Fatal("stale or duplicate diagnostics in clipboard")
    }
}

func TestSoftpalCopyDiagnosticRetriesClipboardBusy(t *testing.T){
    original:=iaCopyDiagnostics
    defer func(){iaCopyDiagnostics=original}()
    calls:=0
    iaCopyDiagnostics=func(_ uintptr,s string)error{
        calls++
        if s!="[IA_SOFTPAL_INSTALADO]"{t.Fatal("wrong clipboard snapshot")}
        if calls==1{return fmt.Errorf("IA_PORTAPAPELES_OCUPADO")}
        return nil
    }
    ui:=&iaUI{softpalLogText:"[IA_SOFTPAL_INSTALADO]"}
    if e:=iaSoftpalCopyCurrentDiagnostic(ui,0);e!=nil||calls!=2{t.Fatal("clipboard retry failed",e,calls)}
}
