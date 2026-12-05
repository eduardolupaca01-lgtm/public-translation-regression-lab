//go:build windows

package main

import (
    "os"
    "os/exec"
    "path/filepath"
    "syscall"
    "unsafe"
    srpgra "servidor-v2/srpg_ra"
)
func message(text string,flags uintptr)uintptr{
    a,_:=syscall.UTF16PtrFromString("IA Traductora - SRPG")
    b,_:=syscall.UTF16PtrFromString(text)
    v,_,_:=syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(b)),uintptr(unsafe.Pointer(a)),flags)
    return v
}
func main(){
    self,e:=os.Executable();if e!=nil{return}
    game:=filepath.Dir(self);mode:="play"
    live:=false
    if srpgra.InPlaceInstalled(game){
        r,err:=srpgra.ReadInPlace(game);if err!=nil{message(err.Error(),0x10);return}
        if r.LauncherName==srpgra.LiveLauncher{
            if _,err=srpgra.VerifyLiveLaunch(game);err!=nil{message(err.Error(),0x10);return};live=true;mode="live"
        }else if _,err=srpgra.VerifyInPlace(game,true);err!=nil{message(err.Error(),0x10);return}
    }else if srpgra.IsPackedInstalled(game){
        if _,e=srpgra.VerifyPacked(game,true);e!=nil{message(e.Error(),0x10);return}
    }else{
        if _,e=srpgra.Verify(game);e!=nil{message(e.Error(),0x10);return}
        if e=srpgra.VerifyLooseLauncher(game);e!=nil{message(e.Error(),0x10);return}
    }
    if !live{
    answer:=message("¿Preparar traducciones antes de jugar?\n\nSi: preparar hasta 25 segundos antes de abrir.\nNo: jugar con la memoria preparada.\nCancelar: no abrir el juego.\n\nSe abre el game.exe original. En SDTS los nuevos textos se aplican antes de abrir o despues de cerrar el juego, no sobre el archivo abierto.",0x123)
    if answer==2||answer==0{return};if answer==7{mode="now"}else if answer!=6{return}
    }
    c:=exec.Command(filepath.Join(srpgra.State(game),"engine","IATraductora.exe"),"--srpg-ra-root",game,mode)
    c.Dir=game;c.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
    if e=c.Run();e!=nil{
        if live{
            if exit,ok:=e.(*exec.ExitError);ok{
                switch exit.ExitCode(){
                case 3:message("SRPG sigue guardando la memoria o hay otra sesion activa. Consulta Estado IA Traductora.",0x30);return
                case 4:message("Cierra el juego anterior antes de abrir SRPG IA.",0x30);return
                }
            }
            message("No se pudo iniciar o finalizar SRPG. Consulta Estado IA Traductora para el diagnostico.",0x10)
        }else{message("SRPG_WORKER_FAILED. Consulta Estado IA Traductora.",0x10)}
    }
}
