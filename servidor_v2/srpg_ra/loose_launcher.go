package srpgra

import (
    "os"
    "path/filepath"
    "strings"
)

// RA01 installations retain their own receipt; the launcher has a distinct
// ownership marker. Existing plugin/model contracts are unchanged.
func looseLauncherReceipt(game string)string{return filepath.Join(State(game),"launcher.sha256")}
func InstallLooseLauncher(game string,a Asset)error{
    if _,e:=Verify(game);e!=nil{return e}
    release,e:=lock(game);if e!=nil{return e};defer release()
    marker:=looseLauncherReceipt(game)
    if b,e:=readSmall(marker,128);e==nil{
        if strings.TrimSpace(string(b))!=a.SHA{return Err("LAUNCHER_VERSION_CHANGED")}
    }else if _,e=os.Lstat(marker);!os.IsNotExist(e){return Err("LAUNCHER_RECEIPT")}
    if e=extract(filepath.Join(game,Launcher),a);e!=nil{return e}
    if _,e=os.Lstat(marker);os.IsNotExist(e){
        if e=writeExclusive(marker,[]byte(a.SHA+"\n"));e!=nil{_ = os.Remove(filepath.Join(game,Launcher));return e}
    }
    return nil
}
func VerifyLooseLauncher(game string)error{
    b,e:=readSmall(looseLauncherReceipt(game),128);if e!=nil{return e}
    want:=strings.TrimSpace(string(b))
    h,e:=digest(filepath.Join(game,Launcher));if e!=nil||!validHash(want)||h!=want{return Err("LAUNCHER_HASH")}
    return nil
}
func RestoreLooseLauncher(game string)error{
    if _,e:=os.Lstat(filepath.Join(game,Launcher));os.IsNotExist(e){return Restore(game)}
    if e:=VerifyLooseLauncher(game);e!=nil{return e}
    if e:=Restore(game);e!=nil{return e}
    if e:=os.Remove(filepath.Join(game,Launcher));e!=nil{return Err("RESTORE_LAUNCHER")}
    return nil
}
