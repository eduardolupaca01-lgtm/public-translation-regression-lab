//go:build windows

package main

import (
    "os"
    "path/filepath"
    "testing"
    "time"
)

func TestSoftpalJobObjectReleasesWindowsProcess(t *testing.T) {
    comspec:=os.Getenv("ComSpec")
    if comspec==""{t.Skip("Windows command processor unavailable")}
    log,e:=os.OpenFile(filepath.Join(t.TempDir(),"test-worker.log"),os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600)
    if e!=nil{t.Fatal(e)}
    cmd:=softpalWorkerCommand(comspec,"/c","exit","0")
    cmd.Stdout,cmd.Stderr=log,log
    job,e:=startSoftpalJob(cmd,log)
    if e!=nil{t.Fatalf("Windows Job Object failed to own suspended child process: %v",e)}
    if !job.finish(6*time.Second){t.Fatal("worker failed to exit promptly")}
    if job.exitErr!=nil{t.Fatalf("worker exited abnormally: %v",job.exitErr)}
    if job.job!=0{t.Fatal("Windows Job Object handle not released")}
}

func TestSoftpalJobStopsWorkerWhenGameCloses(t *testing.T) {
    comspec:=os.Getenv("ComSpec")
    if comspec==""{t.Skip("Windows command processor unavailable")}
    root:=t.TempDir()
    log,e:=os.OpenFile(filepath.Join(root,"softpal-worker.log"),os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600)
    if e!=nil{t.Fatal(e)}
    // A worker that is still alive after the game exits must be terminated.
    // It also must not hold an open process handle after finish().
    cmd:=softpalWorkerCommand(comspec,"/c","ping","-n","30","127.0.0.1")
    cmd.Stdout,cmd.Stderr=log,log
    job,e:=startSoftpalJob(cmd,log)
    if e!=nil{t.Fatalf("SoftPAL worker could not be bound to the launch Job Object: %v",e)}
    pid:=cmd.Process.Pid
    if pid<=0{t.Fatal("worker launch did not return a valid PID")}
    started:=time.Now()
    if job.finish(150*time.Millisecond){
        t.Fatal("unexpectedly completed the long-lived worker before shutdown")
    }
    if time.Since(started)>5*time.Second{
        t.Fatal("shutdown did not terminate the worker promptly")
    }
    if job.job!=0{t.Fatal("worker Job Object handle remained open")}
    handle,_,_:=kernel32.NewProc("OpenProcess").Call(
        processSynchronize,0,uintptr(pid))
    if handle!=0 {
        defer kernel32.NewProc("CloseHandle").Call(handle)
        signal,_,_:=kernel32.NewProc("WaitForSingleObject").Call(handle,0)
        if signal==258 {
            t.Fatal("IA Traductora worker remained alive after game shutdown")
        }
    }
}
