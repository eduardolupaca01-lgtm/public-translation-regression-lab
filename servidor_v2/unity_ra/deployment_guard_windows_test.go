//go:build windows

package unityra

import (
 "os"
 "testing"
)
func TestRA03WindowsRunningGameGuard(t *testing.T){
 exe,e:=os.Executable();if e!=nil{t.Fatal(e)}
 if e=gameClosed(exe);e==nil||e.Error()!="GAME_PROCESS_RUNNING"{t.Fatalf("current running executable not blocked: %v",e)}
}
