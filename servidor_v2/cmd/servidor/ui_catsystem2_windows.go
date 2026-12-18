//go:build windows

package main

import (
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "syscall"
 "time"
 "strings"
 "unsafe"
)

func iaCreateCatControls(ui *iaUI){
 h:=ui.hwnd
 ui.catInfo=iaControl(h,"STATIC","1. Selecciona el EXE principal del juego CatSystem2 cerrado:",0,230,187,780,34,0)
 ui.catInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.catBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdCatBrowse)
 ui.catInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdCatInstall)
 ui.catCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdCatStatus)
 ui.catLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.catStatus=iaControl(h,"STATIC","Motor 12 · CatSystem2 · traducción OPUS dentro del juego",0,230,664,773,39,0)
 ui.catRestore=iaControl(h,"BUTTON","Restaurar CatSystem2",0,501,710,274,36,iaCmdCatRestore)
 iaCatLog(ui,"[IA_CATSYSTEM2] Motor 12. Instala o actualiza IA Traductora. Abre CatSystem2 IA.exe: el juego abre normalmente y OPUS traduce en segundo plano por escenas y diálogos. Sin espera inicial ni subtítulos externos. Archivos originales y partidas conservados. F10 muestra el diagnóstico. Perfil kif-scene-v3.")
 iaRefreshCat(ui)
}
func iaCatLog(ui *iaUI,s string){
 if ui.catLogText!=""{ui.catLogText+="\r\n"};ui.catLogText+=s
 if ui.catLogs!=0{iaSet(ui.catLogs,ui.catLogText);iaSendMessage.Call(ui.catLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.catLogs,0x00B7,0,0)}
}
func iaRefreshCat(ui *iaUI){
 if ui==nil{return}
 for _,v:=range []struct{h uintptr;ready bool}{{ui.catBrowse,true},{ui.catInstall,ui.catReady},{ui.catCheck,ui.catFile!=""},{ui.catRestore,ui.catInstalled}}{
  if v.h==0{continue};enabled:=uintptr(0)
  if ui.catActive&&v.ready&&!ui.busy{enabled=1}
  iaEnableWindow.Call(v.h,enabled);iaInvalidateRect.Call(v.h,0,1)
 }
}
func iaCatSelect(ui *iaUI){
 if !ui.catActive||ui.busy{return}
 p,e:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona el EXE principal de una copia cerrada de CatSystem2")
 if e!=nil||p==""{return}
 ui.catFile="";ui.catReady=false;ui.catInstalled=false;iaSet(ui.catInput,"")
 profile,e:=detectCatSystem2(p)
 if e!=nil{iaCatLog(ui,"["+iaSafeInstallCode(e.Error())+"]");iaSet(ui.catStatus,"Motor o archivos no reconocidos.");iaRefreshCat(ui);return}
 ui.catFile=profile.Executable;ui.catReady=profile.Verified
 rc,e:=catVerifyInstall(profile.Root);ui.catInstalled=e==nil
 if ui.catInstalled{ui.catReady=rc.Profile!=catProfile}
 iaSet(ui.catInput,p);iaCatLog(ui,"[IA_CATSYSTEM2_DETECTADO] "+profile.summary())
 if !profile.Verified{iaSet(ui.catStatus,"CatSystem2 detectado, pero la edición no está certificada. No se instalará.")}
 if profile.Verified&&!ui.catInstalled{iaSet(ui.catStatus,"Edición reconocida. Lista para instalar el traductor.")}
 if ui.catInstalled{if ui.catReady{iaSet(ui.catStatus,"Actualización disponible. Se conservará la memoria OPUS.")}else{iaSet(ui.catStatus,"Motor 12 · CatSystem2 · traducción OPUS dentro del juego")}}
 iaRefreshCat(ui)
}
func iaCatReport(ui *iaUI)string{
 if ui.catFile==""{return ui.catLogText}
 if !ui.catInstalled{return ui.catLogText}
 seen:=map[string]bool{};var lines []string
 for _,line:=range strings.Split(strings.ReplaceAll(ui.catLogText,"\r\n","\n"),"\n"){
  if seen[line]||line==""{continue};seen[line]=true;lines=append(lines,line)
 }
 return strings.Join(lines,"\r\n")+"\r\n"+catDiagnostic(filepath.Dir(ui.catFile))
}
func iaCatStatus(ui *iaUI){
 if ui.catFile==""{return}
 iaSet(ui.catLogs,iaCatReport(ui))
}
func iaCatStart(ui *iaUI,action string){
 if !ui.catActive||ui.catFile==""{return}
 if ui.busy||action!="install"&&action!="restore"{return}
 if action=="install"&&!ui.catReady{return}
 if action!="install"&&!ui.catInstalled{return}
 question:="Instalar IA Traductora y CatSystem2 IA.exe en esta copia cerrada. No cambiará los archivos del juego. ¿Continuar?"
 if action=="install"&&ui.catInstalled{question="Actualizar CatSystem2 IA.exe y OPUS en esta copia cerrada. Se conservará la memoria local. ¿Continuar?"}
 if action=="restore"{question="Quitar únicamente el paquete español verificado que creó IA Traductora. Se conservan las partidas, el traductor y la memoria. Cierra el juego. ¿Continuar?"}
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · CatSystem2"))),0x24|0x100)
 if yes!=6{return}
 ui.busy=true;iaRefreshCat(ui);iaSet(ui.catStatus,"Operación CatSystem2 en curso...")
 game:=ui.catFile
 go func(){
  result:="IA_CATSYSTEM2_OPERACION_FALLO"
  defer func(){if recover()!=nil{result="IA_CATSYSTEM2_OPERACION_FALLO"};ui.mu.Lock();ui.catResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMCatDone,0,0)}()
  var e error
  if action=="install"{
   var exe string;exe,e=os.Executable();if e==nil{var pkg *packageReader;pkg,e=readPackage(exe);if e==nil{defer pkg.Close();e=catInstallPackage(game,pkg)}}
   if e==nil{result="IA_CATSYSTEM2_INSTALADO"}
  }else{
   root:=filepath.Dir(game)
   var rc catReceipt;rc,e=catVerifyInstall(root)
   if e==nil{
    for name,want:=range rc.EngineFiles{
     if filepath.IsAbs(name)||filepath.Clean(filepath.FromSlash(name))!=filepath.FromSlash(name){e=fmt.Errorf("IA_CATSYSTEM2_ASSET_INVALIDO");break}
     data,x:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(catSide+"/engine/"+name)),512<<20);if x!=nil||hash(data)!=want{e=fmt.Errorf("IA_CATSYSTEM2_ASSET_CAMBIADO");break}
    }
   }
   if e==nil{
    side:=filepath.Join(root,filepath.FromSlash(catSide));worker:=filepath.Join(side,"engine","IATraductora.exe")
    cmd:=exec.Command(worker,"--catsystem2-root",root,"--catsystem2-action",action,"--diagnostic-file",filepath.Join(side,"worker.json"));cmd.Dir=root
    cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000};e=cmd.Run()
   }
   if e==nil{result="IA_CATSYSTEM2_RESTAURADO"}
  }
  if e!=nil{result=iaSafeInstallCode(e.Error());if result=="IA_ERROR_NO_CLASIFICADO"{result="IA_CATSYSTEM2_WORKER_FALLO"}}
 }()
}
func iaCatFinish(ui *iaUI){
 ui.mu.Lock();r:=ui.catResult;ui.catResult="";ui.mu.Unlock()
 ui.busy=false;rc,e:=catVerifyInstall(filepath.Dir(ui.catFile));ui.catInstalled=e==nil;ui.catReady=!ui.catInstalled||rc.Profile!=catProfile
 iaCatLog(ui,"["+r+"]");iaRefreshCat(ui);iaCatStatus(ui)
 switch r{
 case "IA_CATSYSTEM2_INSTALADO":iaSet(ui.catStatus,"Instalación lista. Abre CatSystem2 IA.exe; F10: diagnóstico.")
 case "IA_CATSYSTEM2_RESTAURADO":iaSet(ui.catStatus,"Juego original restaurado. Memoria y partidas conservadas.")
 default:iaSet(ui.catStatus,"Operación detenida. Copia el diagnóstico para revisar el motivo.")
 }
}

func iaCatCopyDiagnostic(ui *iaUI,hwnd uintptr)error{
 report:=iaCatReport(ui);iaSet(ui.catLogs,report)
 var e error
 for i:=0;i<4;i++{
  e=iaCopyDiagnostics(hwnd,report)
  if e==nil||e.Error()!="IA_PORTAPAPELES_OCUPADO"{return e}
  time.Sleep(40*time.Millisecond)
 }
 return e
}
