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
