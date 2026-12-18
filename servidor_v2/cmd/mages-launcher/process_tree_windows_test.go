//go:build windows && amd64

package main

import (
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "strconv"
 "strings"
 "syscall"
 "testing"
 "time"
 "unsafe"
)

// The neutral fixture reproduces a detached game launched by its original
// launcher. Both assert that they start normally (not under a debugger).
func TestMAGESFixtureProcess(t *testing.T){
 role:=os.Getenv("IA_MAGES_FIXTURE_ROLE")
 if role==""{t.Skip("subprocess fixture only")}
 if result,_,_:=kernel32.NewProc("IsDebuggerPresent").Call();result!=0{t.Fatal("normal launcher/game unexpectedly started under debugger")}
 switch role{
 case "parent","short","wrong":
  game:=os.Getenv("IA_MAGES_FIXTURE_CHILD")
  if role=="wrong"{game=os.Getenv("IA_MAGES_FIXTURE_WRONG")}
  cmd:=exec.Command(game,"-test.run=^TestMAGESFixtureProcess$")
  for _,v:=range os.Environ(){if !strings.HasPrefix(strings.ToUpper(v),"IA_MAGES_FIXTURE_ROLE="){cmd.Env=append(cmd.Env,v)}}
  childRole:="child";if role=="short"{childRole="short-child"}
  cmd.Env=append(cmd.Env,"IA_MAGES_FIXTURE_ROLE="+childRole,"IA_MAGES_FIXTURE_PARENT_PID="+fmt.Sprint(os.Getpid()))
  cmd.SysProcAttr=&syscall.SysProcAttr{CreationFlags:0x00000008|0x00000200}
  if e:=cmd.Start();e!=nil{t.Fatal(e)}
  if e:=cmd.Process.Release();e!=nil{t.Fatal(e)}
  // Keep parent alive briefly so ancestry is observable; the child itself
  // still outlives the parent, as in QProcess::startDetached.
  time.Sleep(150*time.Millisecond)
 case "child","short-child":
  pid,e:=strconv.Atoi(os.Getenv("IA_MAGES_FIXTURE_PARENT_PID"));if e!=nil{t.Fatal(e)}
  h:=openProcess(uint32(pid),0x00100000)
  if h!=0{
   result,_,_:=kernel32.NewProc("WaitForSingleObject").Call(h,10000);closeHandle(h)
   if result!=0{t.Fatalf("parent did not exit: %d",result)}
  }
  if role=="short-child"{time.Sleep(250*time.Millisecond);return}
  if e:=os.WriteFile(os.Getenv("IA_MAGES_FIXTURE_READY"),[]byte("ready"),0600);e!=nil{t.Fatal(e)}
  time.Sleep(1200*time.Millisecond)
  if e:=os.WriteFile(os.Getenv("IA_MAGES_FIXTURE_MARK"),[]byte("child completed"),0600);e!=nil{t.Fatal(e)}
 case "cancel":
 default:t.Fatal("unknown fixture role")
 }
}

func TestMAGESOriginalLauncherNormal(t *testing.T){
 root:=t.TempDir()
 self,e:=os.Executable();if e!=nil{t.Fatal(e)}
 b,e:=os.ReadFile(self);if e!=nil{t.Fatal(e)}
 launcher:=filepath.Join(root,"Launcher.exe");game:=filepath.Join(root,"Game.exe")
 wrongDir:=filepath.Join(root,"other");if e=os.Mkdir(wrongDir,0700);e!=nil{t.Fatal(e)}
 wrong:=filepath.Join(wrongDir,"Game.exe")
 for _,p:=range []string{launcher,game,wrong}{if e=os.WriteFile(p,b,0700);e!=nil{t.Fatal(e)}}
 t.Setenv("IA_MAGES_FIXTURE_CHILD",game);t.Setenv("IA_MAGES_FIXTURE_WRONG",wrong)
 for _,role:=range []string{"parent","cancel","short","wrong"}{
  t.Run(role,func(t *testing.T){
   t.Setenv("IA_MAGES_FIXTURE_ROLE",role)
   mark:=filepath.Join(root,role+"-complete");readyMark:=filepath.Join(root,role+"-ready")
   t.Setenv("IA_MAGES_FIXTURE_MARK",mark);t.Setenv("IA_MAGES_FIXTURE_READY",readyMark)
   var launcherPID,gamePID uint32
   launcherExited,gameExited,windowReady:=false,false,false
   visible:=func(_ uint32)bool{_,e:=os.Stat(readyMark);return e==nil}
   cb:=launchCallbacks{
    started:func(pid uint32){launcherPID=pid},
    detected:func(g gameProcess){
     gamePID=g.pid
     if gamePID==launcherPID{t.Error("launcher incorrectly identified as game")}
     if !regularSameFile(processImage(g.handle),game){t.Error("wrong executable accepted")}
    },
    ready:func(g gameProcess){
     if !visible(g.pid)||!launcherExited{t.Error("connected before normal detached game was ready")}
     windowReady=true
     var debugged int32
     ok,_,_:=kernel32.NewProc("CheckRemoteDebuggerPresent").Call(g.handle,uintptr(unsafe.Pointer(&debugged)))
     // Query-limited handles can be denied by some Windows versions; the
     // child's own IsDebuggerPresent assertion above is the primary check.
     if ok!=0&&debugged!=0{t.Error("child debugged before ready callback")}
    },
    gameExit:func(code string){gameExited=true;if code!="0x00000000"{t.Errorf("unexpected game exit %s",code)}},
    launcherExit:func(code string){launcherExited=true;if code!="0x00000000"{t.Errorf("unexpected launcher exit %s",code)}},
    idle:func(){},
   }
   e:=observeOriginalLauncher(launcher,[]string{"-test.run=^TestMAGESFixtureProcess$"},root,game,digest(game),2*time.Second,100*time.Millisecond,visible,cb)
   if e!=nil{t.Fatal(e)}
   if !launcherExited{t.Fatal("missing launcher exit")}
   switch role{
   case "parent":
    if gamePID==0||!gameExited||!windowReady{t.Fatalf("lost detached game: pid=%d exited=%t ready=%t",gamePID,gameExited,windowReady)}
    if b,e:=os.ReadFile(mark);e!=nil||string(b)!="child completed"{t.Fatalf("game did not finish normally: %v",e)}
   case "short":
    if gamePID==0||!gameExited||windowReady{t.Fatalf("premature game exit not identified: pid=%d exited=%t ready=%t",gamePID,gameExited,windowReady)}
   default:
    if gamePID!=0||windowReady||gameExited{t.Fatal("cancel/wrong path incorrectly identified as game")}
   }
  })
 }
}
