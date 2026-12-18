//go:build windows && amd64

package main

import (
 "encoding/binary"
 "fmt"
 "strconv"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "testing"
 "time"
)

// Safe neutral fixture: the launcher creates a detached child then exits.
// This reproduces the QProcess lifetime without distributing the game.
func TestMAGESFixtureProcess(t *testing.T){
 switch os.Getenv("IA_MAGES_FIXTURE_ROLE"){
 case "parent":
  game:=os.Getenv("IA_MAGES_FIXTURE_CHILD")
  cmd:=exec.Command(game,"-test.run=^TestMAGESFixtureProcess$")
  for _,v:=range os.Environ(){if !strings.HasPrefix(strings.ToUpper(v),"IA_MAGES_FIXTURE_ROLE="){cmd.Env=append(cmd.Env,v)}}
  cmd.Env=append(cmd.Env,"IA_MAGES_FIXTURE_ROLE=child","IA_MAGES_FIXTURE_PARENT_PID="+fmt.Sprint(os.Getpid()))
  cmd.SysProcAttr=&syscall.SysProcAttr{CreationFlags:0x00000008|0x00000200}
  if e:=cmd.Start();e!=nil{t.Fatal(e)}
  if e:=cmd.Process.Release();e!=nil{t.Fatal(e)}
 case "child":
  // Deliberately keep the child alive after its parent has exited.
  pid,e:=strconv.Atoi(os.Getenv("IA_MAGES_FIXTURE_PARENT_PID"));if e!=nil{t.Fatal(e)}
  h,_,_:=kernel32.NewProc("OpenProcess").Call(0x00100000,0,uintptr(pid))
  if h!=0{
   result,_,_:=kernel32.NewProc("WaitForSingleObject").Call(h,10000);closeHandle(h)
   if result!=0{t.Fatalf("parent did not exit: %d",result)}
  }
  time.Sleep(150*time.Millisecond)
  if e:=os.WriteFile(os.Getenv("IA_MAGES_FIXTURE_MARK"),[]byte("child completed"),0600);e!=nil{t.Fatal(e)}
 case "cancel":
  // Closing the original launcher without pressing Start Game is normal.
 default:
  t.Skip("subprocess fixture only")
 }
}
func TestMAGESOriginalLauncherTree(t *testing.T){
 root:=t.TempDir()
 self,e:=os.Executable();if e!=nil{t.Fatal(e)}
 b,e:=os.ReadFile(self);if e!=nil{t.Fatal(e)}
 launcher:=filepath.Join(root,"Launcher.exe");game:=filepath.Join(root,"Game.exe");mark:=filepath.Join(root,"complete")
 for _,p:=range []string{launcher,game}{if e=os.WriteFile(p,b,0700);e!=nil{t.Fatal(e)}}
 t.Setenv("IA_MAGES_FIXTURE_CHILD",game);t.Setenv("IA_MAGES_FIXTURE_MARK",mark)
 for _,role:=range []string{"parent","cancel"}{
  t.Run(role,func(t *testing.T){
   t.Setenv("IA_MAGES_FIXTURE_ROLE",role)
   runtime.LockOSThread();defer runtime.UnlockOSThread()
   var launcherPID,gamePID uint32
   launcherExited,gameExited,childAfterParent:=false,false,false
   states:=map[uint32]*initialBreaks{}
   e:=superviseDebugTree(launcher,[]string{"-test.run=^TestMAGESFixtureProcess$"},root,200*time.Millisecond,
    func(pid uint32){launcherPID=pid},
    func(e debugEvent)uintptr{
     if e.Code==3{
      states[e.PID]=&initialBreaks{}
      if verifiedGameEvent(e,game,digest(game)){
       if e.PID==launcherPID{t.Error("launcher incorrectly identified as game")}
       gamePID=e.PID
      }
     }
     if e.Code==1{if b:=states[e.PID];b!=nil{return b.exception(binary.LittleEndian.Uint32(e.Data[:4]))};return unhandledEvent}
     if e.Code==5{
      if e.PID==launcherPID{launcherExited=true}
      if gamePID!=0&&e.PID==gamePID{gameExited=true;childAfterParent=launcherExited;if binary.LittleEndian.Uint32(e.Data[:4])!=0{t.Error("fixture game failed")}}
      delete(states,e.PID)
     }
     return continueEvent
    },func(){})
   if e!=nil{t.Fatal(e)}
   if !launcherExited{t.Fatal("launcher exit was not delivered")}
   if role=="parent"{
    if gamePID==0||!gameExited||!childAfterParent{t.Fatalf("lost detached child: pid=%d exited=%t parentFirst=%t",gamePID,gameExited,childAfterParent)}
    if b,e:=os.ReadFile(mark);e!=nil||string(b)!="child completed"{t.Fatalf("game did not finish normally: %v",e)}
   }else if gamePID!=0{t.Fatal("cancel started a game")}
  })
 }
}
func TestMAGESInitialBreakpointsArePerProcess(t *testing.T){
 a,b:=initialBreaks{},initialBreaks{}
 for _,x:=range []*initialBreaks{&a,&b}{
  if x.exception(0x80000003)!=continueEvent||x.exception(0x80000003)!=unhandledEvent{t.Fatal("incorrect native breakpoint policy")}
  if x.exception(0x4000001f)!=continueEvent||x.exception(0x4000001f)!=unhandledEvent{t.Fatal("incorrect wow breakpoint policy")}
  if x.exception(0xc0000005)!=unhandledEvent{t.Fatal("swallowed a real exception")}
 }
}
