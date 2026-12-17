//go:build windows

package main

import (
 "encoding/json"
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "syscall"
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
 ui.catStatus=iaControl(h,"STATIC","Motor 12 · CatSystem2 · preparación local OPUS",0,230,664,773,39,0)
 ui.catPrepare=iaControl(h,"BUTTON","Preparar traducción completa",0,230,710,375,36,iaCmdCatPrepare)
 ui.catRestore=iaControl(h,"BUTTON","Restaurar original",0,617,710,395,36,iaCmdCatRestore)
 iaCatLog(ui,"[IA_CATSYSTEM2] Motor 12. CatSystem2 IA.exe prepara un paquete KIF adicional antes de abrir el juego. Los archivos originales y partidas no se modifican. La preparación completa puede demorar; no se traduce en vivo.")
 iaUser32.NewProc("SetTimer").Call(h,0x5246,1500,0)
 iaRefreshCat(ui)
}
func iaCatLog(ui *iaUI,s string){
 if ui.catLogText!=""{ui.catLogText+="\r\n"};ui.catLogText+=s
 if ui.catLogs!=0{iaSet(ui.catLogs,ui.catLogText);iaSendMessage.Call(ui.catLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.catLogs,0x00B7,0,0)}
}
func iaRefreshCat(ui *iaUI){
 if ui==nil{return}
 for _,v:=range []struct{h uintptr;ready bool}{{ui.catBrowse,true},{ui.catInstall,ui.catReady&&!ui.catInstalled},{ui.catCheck,ui.catFile!=""},{ui.catPrepare,ui.catInstalled},{ui.catRestore,ui.catInstalled}}{
  if v.h==0{continue};enabled:=uintptr(0)
  if ui.catActive&&v.ready&&(!ui.busy||v.h==ui.catCheck||(v.h==ui.catPrepare&&ui.catPreparing)){enabled=1}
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
 _,e=catVerifyInstall(profile.Root);ui.catInstalled=e==nil
 iaSet(ui.catInput,p);iaCatLog(ui,"[IA_CATSYSTEM2_DETECTADO] "+profile.summary())
 if !profile.Verified{iaSet(ui.catStatus,"CatSystem2 detectado, pero la edición no está certificada. No se instalará.")}
 if profile.Verified&&!ui.catInstalled{iaSet(ui.catStatus,"Edición reconocida. Lista para instalar el traductor.")}
 if ui.catInstalled{iaSet(ui.catStatus,"Instalado. Abre CatSystem2 IA.exe o prepara la traducción completa.")}
 iaRefreshCat(ui)
}
func iaCatReport(ui *iaUI)string{
 if ui.catFile==""{return ui.catLogText}
 if !ui.catInstalled{return ui.catLogText}
 return ui.catLogText+"\r\n"+catDiagnostic(filepath.Dir(ui.catFile))
}
func iaCatStatus(ui *iaUI){
 if ui.catFile==""{return}
 iaSet(ui.catLogs,iaCatReport(ui))
}
func iaCatTick(ui *iaUI){
 if ui==nil||!ui.catActive||!ui.catInstalled||ui.catFile==""{return}
 root:=filepath.Dir(ui.catFile)
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(catSide),"status.json"),64<<10)
 if e!=nil{return}
 var r struct{Schema,State string;Scanned int `json:"scanned_scenes"`;Scenes int `json:"scenes"`;Applied int `json:"applied"`;New int `json:"new_segments"`;Pending int `json:"pending"`}
 if json.Unmarshal(raw,&r)!=nil||r.Schema!="ia-catsystem2-status-v1"{return}
 if r.State=="preparing"{iaSet(ui.catStatus,fmt.Sprintf("OPUS: escenas %d/%d · nuevas %d · listas %d · pendientes %d",r.Scanned,r.Scenes,r.New,r.Applied,r.Pending))}
}
func iaCatStart(ui *iaUI,action string){
 if !ui.catActive||ui.catFile==""{return}
 if ui.busy{
  if action=="prepare"&&ui.catPreparing{
   flag:=filepath.Join(filepath.Dir(ui.catFile),filepath.FromSlash(catSide),"pause.request")
   if e:=bgiWriteExclusive(flag,[]byte("IA_CATSYSTEM2_PAUSE_V1"),0600);e==nil{iaSet(ui.catStatus,"Pausando OPUS después del lote actual...")}else{iaCatLog(ui,"[IA_CATSYSTEM2_PAUSA_NO_DISPONIBLE]")}
  };return
 }
 if action=="install"&&(!ui.catReady||ui.catInstalled){return}
 if action!="install"&&!ui.catInstalled{return}
 question:="Instalar IA Traductora y CatSystem2 IA.exe en esta copia cerrada. No cambiará los archivos del juego. ¿Continuar?"
 if action=="prepare"{question="Preparar todos los diálogos compatibles antes de jugar. Puede tardar horas según el equipo. La memoria SQLite se conserva y los recursos originales no cambian. Cierra el juego. ¿Continuar?"}
 if action=="restore"{question="Quitar únicamente el paquete español verificado que creó IA Traductora. Se conservan las partidas, el traductor y la memoria. Cierra el juego. ¿Continuar?"}
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · CatSystem2"))),0x24|0x100)
 if yes!=6{return}
 ui.busy=true;ui.catPreparing=action=="prepare";iaRefreshCat(ui);iaSet(ui.catStatus,"Operación CatSystem2 en curso...")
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
   if e==nil{if action=="prepare"{result="IA_CATSYSTEM2_PREPARADO"}else{result="IA_CATSYSTEM2_RESTAURADO"}}
  }
  if e!=nil{result=iaSafeInstallCode(e.Error());if result=="IA_ERROR_NO_CLASIFICADO"{result="IA_CATSYSTEM2_WORKER_FALLO"}}
 }()
}
func iaCatFinish(ui *iaUI){
 ui.mu.Lock();r:=ui.catResult;ui.catResult="";ui.mu.Unlock()
 ui.busy=false;ui.catPreparing=false;_,e:=catVerifyInstall(filepath.Dir(ui.catFile));ui.catInstalled=e==nil
 iaCatLog(ui,"["+r+"]");iaRefreshCat(ui);iaCatStatus(ui)
 switch r{
 case "IA_CATSYSTEM2_INSTALADO":iaSet(ui.catStatus,"Instalación lista. Abre CatSystem2 IA.exe o prepara la traducción completa.")
 case "IA_CATSYSTEM2_PREPARADO":iaSet(ui.catStatus,"Preparación finalizada o pausada. Consulta el número de diálogos aplicados.")
 case "IA_CATSYSTEM2_RESTAURADO":iaSet(ui.catStatus,"Juego original restaurado. Memoria y partidas conservadas.")
 default:iaSet(ui.catStatus,"Operación detenida. Copia el diagnóstico para revisar el motivo.")
 }
}
