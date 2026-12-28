//go:build windows

package main

import (
    "bytes"
    _ "embed"
    "encoding/json"
    "fmt"
    "os"
    "path/filepath"
    "strings"
    "unsafe"
)

//go:embed construct28.bin
var constructLauncherBytes []byte

const constructRevision = "construct3-native-v01"
const constructEntry = "Construct IA.exe"
const constructReceipt = ".ia-construct-install-v1"

type constructPlan struct { app string; revision int; objects, layouts, sheets int }

func constructProbe(game string) (constructPlan,error) {
    fail:=fmt.Errorf("IA_CONSTRUCT_PERFIL_NO_VERIFICADO")
    if strings.HasSuffix(strings.ToLower(filepath.Base(game)), " ia.exe") || tyranoNativePE(game)!=nil {return constructPlan{},fail}
    root:=filepath.Dir(game)
    result:=constructPlan{}
    for _,rel:=range []string{"www",".","resources/app"} {
        app:=filepath.Join(root,filepath.FromSlash(rel))
        if !kiriSafeDir(app)||!kiriSafeDir(filepath.Join(app,"scripts"))||(rel=="resources/app"&&!kiriSafeDir(filepath.Dir(app))){continue}
        read:=func(n string,max int64)([]byte,error){
            p:=filepath.Join(app,filepath.FromSlash(n));if !chimeRegular(p){return nil,fail};s,e:=os.Stat(p);if e!=nil||s.Size()<1||s.Size()>max{return nil,fail};return os.ReadFile(p)
        }
        rt,e:=read("scripts/c3runtime.js",64<<20);if e!=nil||bytes.Count(rt,[]byte("this._rendererText.SetText(this._text)"))!=1||!bytes.Contains(rt,[]byte("C3_ExpressionFuncs"))||bytes.Contains(rt,[]byte("__iaConstructV1.text")){continue}
        ref,e:=read("scripts/objRefTable.js",8<<20);if e!=nil||!bytes.Contains(ref,[]byte("C3_GetObjectRefTable")){continue}
        html,e:=read("index.html",2<<20);if e!=nil||!bytes.Contains(html,[]byte("scripts/main.js")){continue}
        j,e:=read("data.json",64<<20);if e!=nil{continue}
        var data struct{Project []json.RawMessage `json:"project"`}
        if json.Unmarshal(j,&data)!=nil||len(data.Project)<45{continue}
        var objects,layouts,sheets []json.RawMessage
        if json.Unmarshal(data.Project[3],&objects)!=nil||json.Unmarshal(data.Project[5],&layouts)!=nil||json.Unmarshal(data.Project[6],&sheets)!=nil||len(objects)==0||len(layouts)==0{continue}
        rev:=0;if len(data.Project)>51{_ = json.Unmarshal(data.Project[51],&rev)}
        if result.app!=""{return constructPlan{},fmt.Errorf("IA_CONSTRUCT_PERFILES_AMBIGUOS")}
        result=constructPlan{rel,rev,len(objects),len(layouts),len(sheets)}
    }
    if result.app==""{return result,fail};return result,nil
}
func constructSide(game string,create bool)(string,error){
    p:=filepath.Dir(game)
    for _,n:=range []string{"IA Traductora",".local","CONSTRUCT"}{
        p=filepath.Join(p,n);if create{if e:=os.Mkdir(p,0700);e!=nil&&!os.IsExist(e){return "",e}}
        if !kiriSafeDir(p){return "",fmt.Errorf("IA_CONSTRUCT_DESTINO_INVALIDO")}
    }
    return p,nil
}
func constructInstall(game string)(string,error){
    p,e:=constructProbe(game);if e!=nil{return "",e}
    if e=kiriClosed(game);e!=nil{return "",fmt.Errorf("IA_CONSTRUCT_JUEGO_ABIERTO")}
    if len(constructLauncherBytes)<1024||!bytes.HasPrefix(constructLauncherBytes,[]byte("MZ")){return "",fmt.Errorf("IA_CONSTRUCT_WORKER_FALTA")}
    root:=filepath.Dir(game);entry:=filepath.Join(root,constructEntry);marker:=filepath.Join(root,constructReceipt)
    app:=filepath.Join(root,filepath.FromSlash(p.app));if _,e=os.Lstat(filepath.Join(app,"ia-construct-ui.js"));!os.IsNotExist(e){return "",fmt.Errorf("IA_CONSTRUCT_ARCHIVO_EXISTENTE")}
    pins,e:=chimePayloadPins();if e!=nil{return "",e}
    rec:=map[string]any{"schema":"ia-construct-native-v1","revision":constructRevision,"motor":28,"game":filepath.Base(game),"app":p.app,"launcher_sha256":chimeSHA(constructLauncherBytes),"game_sha256":chimeFileHash(game),"opus":pins}
    for k,n:=range map[string]string{"data_sha256":"data.json","runtime_sha256":"scripts/c3runtime.js","html_sha256":"index.html","refs_sha256":"scripts/objRefTable.js"}{rec[k]=chimeFileHash(filepath.Join(app,filepath.FromSlash(n)));if rec[k]==""{return "",fmt.Errorf("IA_CONSTRUCT_HASH")}}
    if rec["game_sha256"]==""{return "",fmt.Errorf("IA_CONSTRUCT_HASH")}
    expected,e:=json.Marshal(rec);if e!=nil{return "",e}
    installed:=false
    if _,e=os.Lstat(entry);e==nil{
        if !chimeRegular(entry)||!chimeRegular(marker)||chimeFileHash(entry)!=rec["launcher_sha256"]||chimeFileHash(marker)!=chimeSHA(expected){return "",fmt.Errorf("IA_CONSTRUCT_INSTALACION_ANTERIOR_CONSERVADA")}
        installed=true
    }else if !os.IsNotExist(e){return "",e}else if _,err:=os.Lstat(marker);!os.IsNotExist(err){return "",fmt.Errorf("IA_CONSTRUCT_RECIBO_EXISTENTE")}
    side,e:=constructSide(game,true);if e!=nil{return "",e}
    self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
    if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
    if !installed{
        if e=kiriClosed(game);e!=nil{return "",fmt.Errorf("IA_CONSTRUCT_JUEGO_ABIERTO")}
        if e=cnEscribe(entry,constructLauncherBytes);e!=nil{return "",e}
        if e=cnEscribe(marker,expected);e!=nil{if chimeFileHash(entry)==rec["launcher_sha256"]{_ = os.Remove(entry)};return "",e}
    }
    return entry,nil
}
func constructSummary(p constructPlan)string{return fmt.Sprintf("Construct 3 · revisión código %d · %d objetos · %d layouts · %d hojas de eventos · EXE original · render Text/SpriteFont",p.revision,p.objects,p.layouts,p.sheets)}
func constructReport(game string)string{
    p,e:=constructProbe(game);s:="\r\n[IA_CONSTRUCT] "
    if e!=nil{s+=iaSafeInstallCode(e.Error())}else{s+=constructSummary(p)}
    side,e:=constructSide(game,false);if e!=nil{return s}
    if b,e:=godotRead(filepath.Join(side,"status.json"),65536);e==nil&&json.Valid(b){s+="\r\n[IA_CONSTRUCT_NATIVE] "+string(b)}
    return s
}
func constructStart(ui *iaUI){
    if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
    q:="Cierra el juego. Se instalará Construct IA.exe y OPUS local. La traducción cambia solo los puntos de renderizado mientras el juego está abierto, restaura sus scripts al cerrar y conserva partidas y recursos. ¿Continuar?"
    yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · CONSTRUCT"))),0x24|0x100);if yes!=6{return}
    game:=ui.nexasFile;ui.busy=true;iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando motor Construct y OPUS local...")
    go func(){
        result,out:="IA_CONSTRUCT_FALLO",""
        defer func(){if recover()!=nil{result="IA_CONSTRUCT_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
        var e error;out,e=constructInstall(game);if e==nil{result="IA_CONSTRUCT_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
    }()
}
