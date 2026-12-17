//go:build windows

package main

// SoftPAL IA.exe preserves original resources and substitutes verified
// dialogue buffers only during native drawing.
import (
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "fmt"
    "os"
    "os/exec"
    "path/filepath"
    "strconv"
    "time"
    "runtime"
    "strings"
    "syscall"
    "unsafe"
)

type receipt struct {
    Schema string `json:"schema"`
    State string `json:"state"`
    PatchPolicy string `json:"patch_policy"`
    GameEXE string `json:"game_exe"`
    GameSHA string `json:"game_sha256"`
    OriginalScript string `json:"original_script_sha256"`
    OriginalText string `json:"original_text_sha256"`
    NewScript string `json:"new_script_sha256"`
    NewText string `json:"new_text_sha256"`
    LauncherSHA string `json:"launcher_sha256"`
    Translated int `json:"translated"`
    Skipped int `json:"skipped"`
}
const (
    WS_POPUP=0x80000000
    WS_EX_TOPMOST=0x00000008
    WS_EX_LAYERED=0x00080000
    WS_EX_TOOLWINDOW=0x00000080
    WS_EX_TRANSPARENT=0x00000020
    WS_EX_NOACTIVATE=0x08000000
    WM_PAINT=0x000F
    WM_TIMER=0x0113
    WM_HOTKEY=0x0312
    WM_CLOSE=0x0010
    WM_DESTROY=0x0002
    WM_NCHITTEST=0x0084
    SW_HIDE=0
    SW_SHOW=5
    SWP_NOACTIVATE=0x0010
    SWP_SHOWWINDOW=0x0040
    TRANSPARENT=1
    DT_NOPREFIX=0x0800
    DT_CENTER=0x0001
    DT_VCENTER=0x0004
    DT_SINGLELINE=0x0020
    DT_WORDBREAK=0x0010
    HTTRANSPARENT= -1
)
var user32=syscall.NewLazyDLL("user32.dll")
var gdi32=syscall.NewLazyDLL("gdi32.dll")
var kernel32=syscall.NewLazyDLL("kernel32.dll")
var (
    registerClass=user32.NewProc("RegisterClassExW")
    createWindow=user32.NewProc("CreateWindowExW")
    defWndProc=user32.NewProc("DefWindowProcW")
    getMessage=user32.NewProc("GetMessageW")
    dispatch=user32.NewProc("DispatchMessageW")
    translateMessage=user32.NewProc("TranslateMessage")
    postMessage=user32.NewProc("PostMessageW")
    postQuit=user32.NewProc("PostQuitMessage")
    registerHotkey=user32.NewProc("RegisterHotKey")
    unregisterHotkey=user32.NewProc("UnregisterHotKey")
    setTimer=user32.NewProc("SetTimer")
    killTimer=user32.NewProc("KillTimer")
    enumWindows=user32.NewProc("EnumWindows")
    getWindowPID=user32.NewProc("GetWindowThreadProcessId")
    isWindowVisible=user32.NewProc("IsWindowVisible")
    isIconic=user32.NewProc("IsIconic")
    getClientRect=user32.NewProc("GetClientRect")
    clientToScreen=user32.NewProc("ClientToScreen")
    setWindowPos=user32.NewProc("SetWindowPos")
    showWindow=user32.NewProc("ShowWindow")
    invalidateRect=user32.NewProc("InvalidateRect")
    setLayered=user32.NewProc("SetLayeredWindowAttributes")
    beginPaint=user32.NewProc("BeginPaint")
    endPaint=user32.NewProc("EndPaint")
    fillRect=user32.NewProc("FillRect")
    drawText=user32.NewProc("DrawTextW")
    setBkMode=gdi32.NewProc("SetBkMode")
    setTextColor=gdi32.NewProc("SetTextColor")
    createBrush=gdi32.NewProc("CreateSolidBrush")
    deleteObject=gdi32.NewProc("DeleteObject")
    getModule=kernel32.NewProc("GetModuleHandleW")
    messageBox=user32.NewProc("MessageBoxW")
)
var overlayHWND uintptr
var gameHWND uintptr
var gamePID uint32
var detail bool
var translations int
var applied int
var ignored int
var scanned int
var total int
var phase string="Listo"
var cacheIssue string
var gameFolderID string
var sideDir string
var sourceGame string
var mutexName string


type point struct{X,Y int32}
type rect struct{Left,Top,Right,Bottom int32}
type windowClass struct{
    Size uint32;Style uint32;Proc uintptr;ClassExtra int32;WindowExtra int32;
    Instance uintptr;Icon uintptr;Cursor uintptr;Background uintptr;
    MenuName *uint16;ClassName *uint16;IconSmall uintptr
}
type msg struct{
    Window uintptr;Message uint32;Padding uint32;WParam uintptr;LParam uintptr;
    Time uint32;X,Y int32;Private uint32
}
type paintStruct struct {
    DC uintptr
    Erase int32
    Paint rect
    Restore int32
    IncUpdate int32
    Reserved [32]byte
}
func utf16(s string)*uint16 {return syscall.StringToUTF16Ptr(s)}
func hashFile(path string,max int64)(string,error){
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||info.Size()==0||info.Size()>max{
        return "",fmt.Errorf("IA_SOFTPAL_ARCHIVO_NO_VERIFICADO")
    }
    b,e:=os.ReadFile(path)
    if e!=nil{return "",e}
    h:=sha256.Sum256(b)
    return hex.EncodeToString(h[:]),nil
}
func verify(root string)(receipt,string,error){
    var rc receipt
    raw,e:=os.ReadFile(filepath.Join(root,".ia-softpal-install-v1"))
    if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||
        rc.Schema!="ia-softpal-install-v1"||(rc.State!="ready"&&rc.State!="installed")||
        rc.GameEXE==""||filepath.Base(rc.GameEXE)!=rc.GameEXE||
        (rc.State=="installed"&&rc.Translated<1)||(rc.State=="ready"&&rc.Translated!=0) {
        return rc,"",fmt.Errorf("IA_SOFTPAL_INSTALACION_NO_VERIFICADA")
    }
    game:=filepath.Join(root,rc.GameEXE)
    for _,it:=range []struct{file string;expected string;limit int64}{
        {game,rc.GameSHA,64<<20},
        {filepath.Join(root,"data","script.src"),rc.NewScript,32<<20},
        {filepath.Join(root,"data","TEXT.DAT"),rc.NewText,32<<20},
    }{
        actual,e:=hashFile(it.file,it.limit)
        if e!=nil||len(it.expected)!=64||actual!=it.expected{
            return rc,"",fmt.Errorf("IA_SOFTPAL_ARCHIVOS_CAMBIADOS")
        }
    }
    executable,e:=os.Executable()
    if e!=nil{return rc,"",e}
    actual,e:=hashFile(executable,32<<20)
    if e!=nil||actual!=rc.LauncherSHA{return rc,"",fmt.Errorf("IA_SOFTPAL_LANZADOR_MODIFICADO")}
    return rc,game,nil
}
func gameMutexName(root string)(string,error){
    absolute,err:=filepath.Abs(root)
    if err!=nil{return "",err}
    canonical,err:=filepath.EvalSymlinks(absolute)
    if err!=nil{return "",err}
    sum:=sha256.Sum256([]byte(strings.ToLower(canonical)))
    return "Local\\IA_SOFTPAL_GAME_"+hex.EncodeToString(sum[:])[:24],nil
}
func cacheMutexName(root string)(string,error){
    name,e:=gameMutexName(root)
    if e!=nil{return "",e}
    return strings.Replace(name,"IA_SOFTPAL_GAME_","IA_SOFTPAL_CACHE_",1),nil
}
func ownGameMutex(name string)(func(),error){
    h,_,_:=kernel32.NewProc("CreateMutexW").Call(
        0,0,uintptr(unsafe.Pointer(utf16(name))))
    if h==0{return nil,fmt.Errorf("IA_SOFTPAL_MUTEX_INVALIDO")}
    v,_,_:=kernel32.NewProc("WaitForSingleObject").Call(h,0)
    if v!=0&&v!=0x80{
        kernel32.NewProc("CloseHandle").Call(h)
        if v==258{return nil,fmt.Errorf("IA_SOFTPAL_JUEGO_YA_ABIERTO")}
        return nil,fmt.Errorf("IA_SOFTPAL_MUTEX_NO_DISPONIBLE")
    }
    return func(){
        kernel32.NewProc("ReleaseMutex").Call(h)
        kernel32.NewProc("CloseHandle").Call(h)
    },nil
}
func refreshDiagnostic(){
    if sideDir==""{return}
    // Only the in-game overlay reads this file; the Servidor installer
    // never displays raw OPUS progress in its installation status bar.
    path:=filepath.Join(sideDir,"batch","progress.json")
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||info.Size()>4096{return}
    raw,e:=os.ReadFile(path)
    if e!=nil{return}
    var data struct {
        Schema string `json:"schema"`
        Phase string `json:"phase"`
        Scanned int `json:"scanned"`
        Total int `json:"total"`
        Translated int `json:"translated"`
        Skipped int `json:"skipped"`
    }
    if json.Unmarshal(raw,&data)!=nil||data.Schema!="ia-softpal-progress-v1"||
        data.Scanned<0||data.Total<1||data.Scanned>data.Total||
        data.Translated<0||data.Skipped<0{return}
    scanned,total,translations,ignored=data.Scanned,data.Total,data.Translated,data.Skipped
    switch data.Phase {
    case "session-ended":phase="Sesión OPUS cerrada; caché guardada"
    default:phase="OPUS: creando caché para próximo inicio"
    }
}
func refreshWorkerStatus(){
    if sideDir==""{return}
    path:=filepath.Join(sideDir,"batch","worker.status")
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||info.Size()>1024{return}
    raw,e:=os.ReadFile(path)
    if e!=nil{return}
    var data struct {
        Schema string `json:"schema"`
        Code string `json:"code"`
    }
    if json.Unmarshal(raw,&data)!=nil||data.Schema!="ia-traductora-startup-v1"||
        !strings.HasPrefix(data.Code,"IA_SOFTPAL_")||len(data.Code)>90{return}
    switch data.Code {
    case "IA_SOFTPAL_PREPARANDO_OPUS":
        if scanned==0{phase="OPUS iniciando los modelos"}
    case "IA_SOFTPAL_PREPARACION_EN_CURSO":
        if scanned==0{phase="OPUS trabajando en otra sesión"}
    case "IA_SOFTPAL_SESION_FINALIZADA":
        phase="OPUS: caché guardada; sin procesos pendientes"
    case "IA_SOFTPAL_CACHE_LISTO":
        if scanned==0{phase="Traducciones de caché aplicadas"}
    default:
        // If translation fails, show the actual stable error code under F10,
        // never in the Servidor installer status bar.
        if strings.Contains(data.Code,"FALLO")||
            strings.Contains(data.Code,"ERROR")||
            strings.Contains(data.Code,"INVALID")||
            strings.Contains(data.Code,"SIN_TRADUCCIONES"){
            phase=data.Code
        }
    }
}
func softpalLog()(*os.File,error){
    path:=filepath.Join(sideDir,"batch","worker.log")
    if info,err:=os.Lstat(path);err==nil{
        if !info.Mode().IsRegular()||info.Size()>8<<20 {
            return nil,fmt.Errorf("IA_SOFTPAL_LOG_AJENO")
        }
    }else if !os.IsNotExist(err){return nil,fmt.Errorf("IA_SOFTPAL_LOG_INVALIDO")}
    log,e:=os.OpenFile(path,os.O_WRONLY|os.O_APPEND|os.O_CREATE,0600)
    if e!=nil{return nil,fmt.Errorf("IA_SOFTPAL_LOG_INVALIDO")}
    return log,nil
}
func softpalWorkerExe()(string,error){
    executable:=filepath.Join(sideDir,"engine","IATraductora.exe")
    info,e:=os.Lstat(executable)
    if e!=nil||!info.Mode().IsRegular()||info.Size()<1024{
        return "",fmt.Errorf("IA_SOFTPAL_TRABAJADOR_NO_INSTALADO")
    }
    return executable,nil
}
func iaSafeSoftpalCode(value string)string{
    if strings.HasPrefix(value,"IA_SOFTPAL_")&&len(value)<=90{
        for _,r:=range value{
            if (r<'A'||r>'Z')&&(r<'0'||r>'9')&&r!='_'{return "IA_SOFTPAL_CACHE_ERROR"}
        }
        return value
    }
    return "IA_SOFTPAL_CACHE_ERROR"
}
func softpalCacheFailure(status string)string{
    info,e:=os.Lstat(status)
    if e!=nil||!info.Mode().IsRegular()||info.Size()>1024{return ""}
    blob,e:=os.ReadFile(status)
    if e!=nil{return ""}
    var record struct{
        Schema string `json:"schema"`
        Code string `json:"code"`
    }
    if json.Unmarshal(blob,&record)!=nil||
        record.Schema!="ia-traductora-startup-v1"||
        !strings.HasPrefix(record.Code,"IA_SOFTPAL_")||
        len(record.Code)>90{return ""}
    for _,r:=range record.Code {
        if (r<'A'||r>'Z')&&(r<'0'||r>'9')&&r!='_'{return ""}
    }
    return record.Code
}
func writeSoftpalCacheCode(code string){
    if !strings.HasPrefix(code,"IA_SOFTPAL_")||len(code)>90{return}
    status:=filepath.Join(sideDir,"batch","cache.status")
    payload,_:=json.Marshal(map[string]string{
        "schema":"ia-traductora-startup-v1","code":code,
    })
    temp:=status+".tmp"
    if info,e:=os.Lstat(status);e==nil{
        if !info.Mode().IsRegular()||info.Size()>4096{return}
        if os.Remove(status)!=nil{return}
    }else if !os.IsNotExist(e){return}
    if e:=os.WriteFile(temp,payload,0600);e==nil{
        _=os.Rename(temp,status)
    }
}
func applyExistingCache(root string,required bool,baseline bool)error{
    batch:=filepath.Join(sideDir,"batch")
    status:=filepath.Join(batch,"cache.status")
    resultPath:=filepath.Join(batch,"cache.result.json")
    for _,path:=range []string{status,resultPath}{
        if info,e:=os.Lstat(path);e==nil{
            if !info.Mode().IsRegular()||info.Size()>4096{
                return fmt.Errorf("IA_SOFTPAL_CACHE_ESTADO_AJENO")
            }
            if e:=os.Remove(path);e!=nil{
                return fmt.Errorf("IA_SOFTPAL_CACHE_ESTADO_NO_REINICIADO")
            }
        }else if !os.IsNotExist(e){
            return fmt.Errorf("IA_SOFTPAL_CACHE_ESTADO_INVALIDO")
        }
    }
    filename:=filepath.Join(sideDir,"cache","translation-memory-v2.sqlite3")
    info,e:=os.Lstat(filename)
    if os.IsNotExist(e)&&!baseline{
        if required{
            writeSoftpalCacheCode("IA_SOFTPAL_CACHE_NO_ENCONTRADA_AL_CERRAR")
            return fmt.Errorf("IA_SOFTPAL_CACHE_NO_ENCONTRADA_AL_CERRAR")
        }
        return nil
    }
    if !baseline&&(e!=nil||!info.Mode().IsRegular()||info.Size()>32<<20){
        writeSoftpalCacheCode("IA_SOFTPAL_CACHE_INVALIDA")
        return fmt.Errorf("IA_SOFTPAL_CACHE_INVALIDA")
    }
    cacheName,e:=cacheMutexName(root)
    if e!=nil{writeSoftpalCacheCode("IA_SOFTPAL_CACHE_MUTEX_INVALIDO");return fmt.Errorf("IA_SOFTPAL_CACHE_MUTEX_INVALIDO")}
    releaseCache,e:=ownGameMutex(cacheName)
    if e!=nil{
        writeSoftpalCacheCode("IA_SOFTPAL_CACHE_EN_CURSO")
        return fmt.Errorf("IA_SOFTPAL_CACHE_EN_CURSO")
    }
    defer releaseCache()
    worker,e:=softpalWorkerExe()
    if e!=nil{writeSoftpalCacheCode("IA_SOFTPAL_TRABAJADOR_NO_INSTALADO");return e}
    log,e:=softpalLog()
    if e!=nil{writeSoftpalCacheCode("IA_SOFTPAL_LOG_INVALIDO");return e}
    args:=[]string{"--softpal-cache-root",root,"--diagnostic-file",status}
    if baseline{args=append(args,"--softpal-baseline")}
    cmd:=softpalWorkerCommand(worker,args...)
    cmd.Stdout,cmd.Stderr=log,log
    job,e:=startSoftpalJob(cmd,log)
    if e!=nil{writeSoftpalCacheCode("IA_SOFTPAL_CACHE_NO_INICIA");return fmt.Errorf("IA_SOFTPAL_CACHE_NO_INICIA")}
    completed:=job.finish(30*time.Second)
    if !completed{
        writeSoftpalCacheCode("IA_SOFTPAL_CACHE_TIEMPO_AGOTADO")
        return fmt.Errorf("IA_SOFTPAL_CACHE_TIEMPO_AGOTADO")
    }
    if job.exitErr!=nil{
        if code:=softpalCacheFailure(status);code!=""{
            return fmt.Errorf("%s",code)
        }
        writeSoftpalCacheCode("IA_SOFTPAL_CACHE_ERROR")
        return fmt.Errorf("IA_SOFTPAL_CACHE_ERROR")
    }
    code:=softpalCacheFailure(status)
    if code!="IA_SOFTPAL_CACHE_LISTO"{
        writeSoftpalCacheCode("IA_SOFTPAL_CACHE_DIAGNOSTICO_FALTANTE")
        return fmt.Errorf("IA_SOFTPAL_CACHE_DIAGNOSTICO_FALTANTE")
    }
    raw,e:=os.ReadFile(resultPath)
    if e!=nil||len(raw)>4096{
        writeSoftpalCacheCode("IA_SOFTPAL_CACHE_RESULTADO_FALTANTE")
        return fmt.Errorf("IA_SOFTPAL_CACHE_RESULTADO_FALTANTE")
    }
    var report struct{
        Schema string `json:"schema"`
        Applied int `json:"applied"`
        CacheRows int `json:"cache_rows"`
        Entries int `json:"entries"`
        Reason string `json:"reason"`
    }
    if json.Unmarshal(raw,&report)!=nil||
        report.Schema!="ia-softpal-cache-result-v1"||
        report.Applied<0||report.CacheRows<0||report.Entries<1||
        report.Applied>report.Entries||len(report.Reason)>64{
        writeSoftpalCacheCode("IA_SOFTPAL_CACHE_RESULTADO_INVALIDO")
        return fmt.Errorf("IA_SOFTPAL_CACHE_RESULTADO_INVALIDO")
    }
    if baseline{
        rc,_,err:=verify(root)
        if err!=nil{return err}
        if rc.State!="ready"||rc.Translated!=0||report.Applied!=0||report.Reason!="baseline"{
            return fmt.Errorf("IA_SOFTPAL_BASELINE_NO_VERIFICADA")
        }
        return nil
    }
    if report.Applied==0&&(required||report.CacheRows>0){
        code:="IA_SOFTPAL_CACHE_SIN_TRADUCCIONES_APLICABLES"
        if report.CacheRows==0{code="IA_SOFTPAL_CACHE_MEMORIA_VACIA"}
        writeSoftpalCacheCode(code)
        return fmt.Errorf("%s",code)
    }
    if report.Applied>0{
        rc,_,err:=verify(root)
        if err!=nil{return err}
        if rc.State!="installed"||rc.Translated!=report.Applied{
            writeSoftpalCacheCode("IA_SOFTPAL_CACHE_RECIBO_NO_COINCIDE")
            return fmt.Errorf("IA_SOFTPAL_CACHE_RECIBO_NO_COINCIDE")
        }
    }
    return nil
}
func softpalClearStaleWorkerState()error{
    batch:=filepath.Join(sideDir,"batch")
    for _,name:=range []string{"progress.json","worker.status","live.request.json","live.result.json","live.status.json","cache.status"}{
        file:=filepath.Join(batch,name)
        info,e:=os.Lstat(file)
        if os.IsNotExist(e){continue}
        if e!=nil||!info.Mode().IsRegular()||info.Size()>8192 {
            return fmt.Errorf("IA_SOFTPAL_DIAGNOSTICO_AJENO")
        }
        if e:=os.Remove(file);e!=nil{return fmt.Errorf("IA_SOFTPAL_DIAGNOSTICO_NO_REINICIADO")}
    }
    return nil
}
func startPreparation(root string,pid int,name string)(*softpalJob,error){
    worker,e:=softpalWorkerExe()
    if e!=nil{return nil,e}
    // The initial run clears session state once. A worker restart keeps the
    // active request, ready translations, diagnostic counters and SQLite.
    log,e:=softpalLog()
    if e!=nil{return nil,e}
    cmd:=softpalWorkerCommand(worker,"--softpal-prepare-root",root,
        "--softpal-game-pid",strconv.Itoa(pid),"--softpal-mutex",name,"--softpal-live",
        "--diagnostic-file",filepath.Join(sideDir,"batch","worker.status"))
    cmd.Stdout,cmd.Stderr=log,log
    job,e:=startSoftpalJob(cmd,log)
    if e!=nil{return nil,fmt.Errorf("IA_SOFTPAL_OPUS_NO_INICIA")}
    phase="OPUS: traducción del diálogo actual"
    return job,nil
}
// A cold install learns at most 64 entries and waits at most 45 seconds.
// The game never opens while the primer or its cache writer is active.
func primeSoftpal(root string)error{
    worker,e:=softpalWorkerExe()
    if e!=nil{return e}
    if e:=softpalClearStaleWorkerState();e!=nil{return e}
    log,e:=softpalLog()
    if e!=nil{return e}
    cmd:=softpalWorkerCommand(worker,"--softpal-prepare-root",root,
        "--softpal-prime","--softpal-mutex",mutexName,
        "--diagnostic-file",filepath.Join(sideDir,"batch","worker.status"))
    cmd.Stdout,cmd.Stderr=log,log
    job,e:=startSoftpalJob(cmd,log)
    if e!=nil{return fmt.Errorf("IA_SOFTPAL_PRIMER_LOTE_NO_INICIA")}
    if !job.finish(45*time.Second){return fmt.Errorf("IA_SOFTPAL_PRIMER_LOTE_TIEMPO_AGOTADO")}
    if job.exitErr!=nil{return fmt.Errorf("IA_SOFTPAL_PRIMER_LOTE_FALLO")}
    return nil
}

type sessionRecord struct{
    Schema string `json:"schema"`
    State string `json:"state"`
    Mode string `json:"mode"`
    CopyID string `json:"copy"`
    Applied int `json:"applied_at_start"`
    ScriptSHA string `json:"script_sha256"`
    TextSHA string `json:"text_sha256"`
    ExitCode string `json:"exit_code"`
    DurationMS int64 `json:"duration_ms"`
    PostClose string `json:"post_close"`
}
func readSoftpalSession()sessionRecord{
    var rec sessionRecord
    path:=filepath.Join(sideDir,"batch","game.session.json")
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||info.Size()>4096{return rec}
    raw,e:=os.ReadFile(path)
    if e!=nil||json.Unmarshal(raw,&rec)!=nil||rec.Schema!="ia-softpal-game-session-v1"{
        return sessionRecord{}
    }
    return rec
}
func saveSoftpalSession(rec sessionRecord)error{return saveSoftpalSessionNamed(rec,"game.session.json")}
func saveSoftpalSessionNamed(rec sessionRecord,name string)error{
    path:=filepath.Join(sideDir,"batch",name)
    if info,e:=os.Lstat(path);e==nil{
        if !info.Mode().IsRegular()||info.Size()>4096{return fmt.Errorf("IA_SOFTPAL_SESION_AJENA")}
    }else if !os.IsNotExist(e){return e}
    payload,e:=json.Marshal(rec)
    if e!=nil{return e}
    file,e:=os.CreateTemp(filepath.Dir(path),".ia-session-*.tmp")
    if e!=nil{return e}
    tmp:=file.Name()
    defer os.Remove(tmp)
    if _,e=file.Write(payload);e!=nil{file.Close();return e}
    if e=file.Sync();e!=nil{file.Close();return e}
    if e=file.Close();e!=nil{return e}
    return os.Rename(tmp,path)
}
func softpalExitCode(cmd *exec.Cmd)string{
    if cmd.ProcessState==nil{return "unknown"}
    return fmt.Sprintf("0x%08X",uint32(cmd.ProcessState.ExitCode()))
}
func needsSoftpalBaseline(previous sessionRecord,rc receipt)bool{
    return previous.Schema=="ia-softpal-game-session-v1"&&previous.State=="exited"&&
        previous.ExitCode!=""&&previous.ExitCode!="0x00000000"&&
        previous.CopyID==gameFolderID&&previous.ScriptSHA==rc.NewScript&&previous.TextSHA==rc.NewText
}

func findGame(hwnd,unused uintptr)uintptr{
    var pid uint32
    getWindowPID.Call(hwnd,uintptr(unsafe.Pointer(&pid)))
    if pid!=gamePID{return 1}
    yes,_,_:=isWindowVisible.Call(hwnd)
    if yes==0{return 1}
    var bounds rect
    user32.NewProc("GetWindowRect").Call(hwnd,uintptr(unsafe.Pointer(&bounds)))
    if bounds.Right-bounds.Left<300||bounds.Bottom-bounds.Top<200{return 1}
    gameHWND=hwnd
    return 0
}
func position() {
    if overlayHWND==0{return}
    gameHWND=0
    enumWindows.Call(syscall.NewCallback(findGame),0)
    foreground,_,_:=user32.NewProc("GetForegroundWindow").Call()
    if gameHWND==0||foreground!=gameHWND{showWindow.Call(overlayHWND,SW_HIDE);return}
    minimized,_,_:=isIconic.Call(gameHWND)
    if minimized!=0{showWindow.Call(overlayHWND,SW_HIDE);return}
    var client rect
    var pt point
    if ok,_,_:=getClientRect.Call(gameHWND,uintptr(unsafe.Pointer(&client)));ok==0{return}
    clientToScreen.Call(gameHWND,uintptr(unsafe.Pointer(&pt)))
    w,h:=220,30
    if detail{w=470;h=194}
    x,y:=int(pt.X)+int(client.Right)-w-10,int(pt.Y)+10
    if x<int(pt.X){x=int(pt.X)}
    setWindowPos.Call(overlayHWND,uintptr(^uintptr(0)),uintptr(x),uintptr(y),uintptr(w),uintptr(h),SWP_SHOWWINDOW|SWP_NOACTIVATE)
}
func wndProc(hwnd uintptr,message uint32,wp,lp uintptr)uintptr{
    switch message{
    case WM_HOTKEY:
        if wp==1{detail=!detail;position();invalidateRect.Call(hwnd,0,1);return 0}
    case WM_TIMER:
        if live==nil{refreshDiagnostic()}
        refreshWorkerStatus()
        position()

        invalidateRect.Call(hwnd,0,1)
        return 0
    case WM_NCHITTEST:
        // Status/F10 must never intercept game clicks or controls.
        return ^uintptr(0) // HTTRANSPARENT
    case WM_PAINT:
        var ps paintStruct
        dc,_,_:=beginPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
        if dc==0{return 0}
        var r rect
        getClientRect.Call(hwnd,uintptr(unsafe.Pointer(&r)))
        brush,_,_:=createBrush.Call(0x1f1008)
        fillRect.Call(dc,uintptr(unsafe.Pointer(&r)),brush)
        deleteObject.Call(brush)
        setBkMode.Call(dc,TRANSPARENT)
        setTextColor.Call(dc,0x00F1F5F9)
        text:="IA Traductora | SoftPAL | F10"
        flags:=uintptr(DT_CENTER|DT_VCENTER|DT_SINGLELINE|DT_NOPREFIX)
        if detail{
            text=fmt.Sprintf("IA Traductora | SoftPAL | F10\nCopia: %s · Español al abrir: %d\n%s\nOPUS: %d/%d · aceptadas: %d · omitidas: %d",gameFolderID,applied,phase,scanned,total,translations,ignored)
            if cacheIssue!="" {
                text+="\nCaché inicial: "+cacheIssue
            }
            if live!=nil{
                text=fmt.Sprintf("IA Traductora | SoftPAL | F10 · draw-call-v3\nCopia: %s · Archivos originales\n%s\nBúferes verificados: %d · Capturas: %d\nTraducciones: %d · Dibujados: %d · Restaurados: %d\nSin resultado: %d · No compatibles: %d\nYa válidas: %d · En espera: %d\nListas: %d · Reinicios OPUS: %d",gameFolderID,live.status,live.bound,live.captured,live.translated,live.shown,live.restored,live.failed,live.unsupported,live.preserved,live.deferred,live.readyHits,live.restarts)
            }
            flags=DT_WORDBREAK|DT_NOPREFIX
            r.Left+=8;r.Top+=8
        }
        drawText.Call(dc,uintptr(unsafe.Pointer(utf16(text))),^uintptr(0),uintptr(unsafe.Pointer(&r)),flags)
        endPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
        return 0
    case WM_CLOSE:
        user32.NewProc("DestroyWindow").Call(hwnd)
        return 0
    case WM_DESTROY:
        unregisterHotkey.Call(hwnd,1)
        unregisterHotkey.Call(hwnd,2)
        killTimer.Call(hwnd,1)
        postQuit.Call(0)
        return 0
    }
    result,_,_:=defWndProc.Call(hwnd,uintptr(message),wp,lp)
    return result
}
func run()error{
    // Windows mutexes are owned by an operating-system thread, not a Go
    // goroutine. Pin BEFORE acquiring and release on that SAME thread.
    runtime.LockOSThread()
    defer runtime.UnlockOSThread()
    exe,e:=os.Executable()
    if e!=nil{return e}
    root:=filepath.Dir(exe)
    // The launcher itself must not keep the game directory as its current
    // working directory after the game exits; every game/worker path below
    // is absolute and the child game receives Dir=root explicitly.
    if e:=os.Chdir(os.TempDir());e!=nil{
        return fmt.Errorf("IA_SOFTPAL_TEMPORAL_NO_DISPONIBLE")
    }
    mutexName,e=gameMutexName(root)
    if e!=nil{return fmt.Errorf("IA_SOFTPAL_MUTEX_INVALIDO")}
    gameFolderID=strings.TrimPrefix(mutexName,"Local\\IA_SOFTPAL_GAME_")
    if len(gameFolderID)>12{gameFolderID=gameFolderID[:12]}
    releaseMutex,e:=ownGameMutex(mutexName)
    if e!=nil{return e}
    var worker *softpalJob
    defer func(){
        if worker!=nil{worker.finish(8*time.Second)}
        releaseMutex()
    }()
    rc,game,e:=verify(root)
    if e!=nil{return e}
    sideDir=filepath.Join(root,"IA Traductora",".local","SoftPAL")
    sourceGame=game
    // The prior bounded patch still produced a confirmed access violation.
    // Restore an old installed patch ONCE, then never publish translated game
    // resources again. A ready receipt must match both original checksums.
    if rc.State=="installed"{
        if e:=applyExistingCache(root,false,true);e!=nil{return e}
    }
    rc,game,e=verify(root)
    if e!=nil{return e}
    if rc.State!="ready"||rc.Translated!=0||rc.NewScript!=rc.OriginalScript||rc.NewText!=rc.OriginalText{
        return fmt.Errorf("IA_SOFTPAL_ORIGINAL_NO_VERIFICADO")
    }
    if e:=softpalClearStaleWorkerState();e!=nil{return e}
    if e:=clearLiveReady(filepath.Join(sideDir,"batch"));e!=nil{return e}
    total=rc.Skipped
    phase="Original intacto; OPUS en vivo"
    // Never delay the game waiting for thousands of translations.
    child:=exec.Command(game)
    child.Dir=root
    nativeMode:=rc.GameSHA==liveGameSHA
    // DEBUG_ONLY_THIS_PROCESS: debug the exact child only (never other apps).
    if nativeMode{child.SysProcAttr=&syscall.SysProcAttr{CreationFlags:0x2}}
    if e:=child.Start();e!=nil{
        return fmt.Errorf("IA_SOFTPAL_JUEGO_NO_INICIA: %w",e)
    }
    gamePID=uint32(child.Process.Pid)
    started:=time.Now()
    rec:=sessionRecord{Schema:"ia-softpal-game-session-v1",State:"running",Mode:"original-no-profile",
        CopyID:gameFolderID,Applied:0,ScriptSHA:rc.NewScript,TextSHA:rc.NewText}
    if nativeMode{rec.Mode="native-dialogue"}
    if e:=saveSoftpalSession(rec);e!=nil{cacheIssue="IA_SOFTPAL_SESION_DIAGNOSTICO_FALLO"}
    live=openSoftpalLive(root,rc,gamePID)
    defer live.close()
    live.diagnostic()
    if nativeMode&&live.handle!=0{
        launch:=func()(*softpalJob,error){return startPreparation(root,child.Process.Pid,mutexName)}
        if w,err:=launch();err==nil{
            worker=w
        }else{
            phase=err.Error();live.status="OPUS no disponible; diálogo original"
        }
        live.workerRunning=func()bool{return worker!=nil&&worker.alive()}
        nextRestart:=time.Now().Add(time.Second)
        live.maintainWorker=func(){
            if live.workerRunning()||time.Now().Before(nextRestart)||live.restarts>=3{return}
            if worker!=nil{
                live.lastWorkerCode=readLiveWorkerCode(filepath.Join(sideDir,"batch","worker.status"))
                worker.finish(100*time.Millisecond)
                worker=nil
            }
            live.restarts++
            nextRestart=time.Now().Add(3*time.Second)
            if w,err:=launch();err==nil{
                worker=w
                live.status="OPUS reiniciado; memoria conservada"
            }else{
                live.status="OPUS no disponible; juego sin bloqueo de traducción"
            }
            live.diagnostic()
        }
    }
    instance,_,_:=getModule.Call(0)
    name:=utf16("IA_SOFTPAL_OVERLAY_V1")
    class:=windowClass{Size:uint32(unsafe.Sizeof(windowClass{})),
        Proc:syscall.NewCallback(wndProc),Instance:instance,ClassName:name}
    if ok,_,_:=registerClass.Call(uintptr(unsafe.Pointer(&class)));ok!=0{
        overlayHWND,_,_=createWindow.Call(
            WS_EX_TOPMOST|WS_EX_LAYERED|WS_EX_TRANSPARENT|WS_EX_TOOLWINDOW|WS_EX_NOACTIVATE,
            uintptr(unsafe.Pointer(name)),uintptr(unsafe.Pointer(utf16("IA Traductora SoftPAL"))),
            WS_POPUP,0,0,220,30,0,0,instance,0)
    }
    // A failed overlay never bypasses the common process-exit path.
    if overlayHWND!=0{
        setLayered.Call(overlayHWND,0,230,2)
        registerHotkey.Call(overlayHWND,1,0,0x79)
        setTimer.Call(overlayHWND,1,150,0)
    }
    var gameErr error
    if nativeMode{
        debugger:=nativeDebugger{l:live,threads:map[uint32]bool{},pending:map[uint32]nativePending{}}
        // Keep the verified draw adapter active even if OPUS initially
        // fails. Ready responses work without waiting and the monitor may
        // recover its owned worker while the game continues.
        if err:=debugger.run(gamePID);err!=nil{
            live.status=err.Error()
            live.diagnostic()
            // Terminate only the child if its debugger cannot safely resume.
            _=child.Process.Kill()
            kernel32.NewProc("DebugActiveProcessStop").Call(uintptr(gamePID))
            gameErr=err
        }
        if err:=child.Wait();err!=nil{gameErr=err}
        if overlayHWND!=0{user32.NewProc("DestroyWindow").Call(overlayHWND)}
    }else{
        gameDone:=make(chan error,1)
        go func(){
            err:=child.Wait()
            if overlayHWND!=0{postMessage.Call(overlayHWND,WM_CLOSE,0,0)}
            gameDone<-err
        }()
        if overlayHWND!=0{
            var m msg
            for{
                result,_,_:=getMessage.Call(uintptr(unsafe.Pointer(&m)),0,0,0)
                if int32(result)<=0{break}
                translateMessage.Call(uintptr(unsafe.Pointer(&m)))
                dispatch.Call(uintptr(unsafe.Pointer(&m)))
            }
        }
        gameErr=<-gameDone
    }
    rec.State="exited"
    rec.ExitCode=softpalExitCode(child)
    rec.DurationMS=time.Since(started).Milliseconds()
    rec.PostClose="pending"
    _=saveSoftpalSession(rec)
    // No post-close publication: SQLite is durable, the game stays original.
    if worker!=nil&&!worker.finish(8*time.Second){
        writeSoftpalCacheCode("IA_SOFTPAL_WORKER_CIERRE_INCOMPLETO")
    }
    rec.PostClose="native-no-publication"
    if gameErr!=nil||rec.ExitCode!="0x00000000"{
        rec.PostClose="game-exited-abnormally"
        _=saveSoftpalSessionNamed(rec,"game.last-error.json")
        writeSoftpalCacheCode("IA_SOFTPAL_JUEGO_SALIDA_ANORMAL")
    }
    scriptAfter,scriptErr:=hashFile(filepath.Join(root,"data","script.src"),32<<20)
    textAfter,textErr:=hashFile(filepath.Join(root,"data","TEXT.DAT"),32<<20)
    if scriptErr==nil&&textErr==nil&&scriptAfter==rc.OriginalScript&&textAfter==rc.OriginalText{
        live.nativeFiles="verified-unchanged-at-exit"
    }else{live.nativeFiles="changed-or-unreadable-at-exit"}
    live.diagnostic()
    _=saveSoftpalSession(rec)
    return nil
}
func main(){
    if e:=run();e!=nil{
        message:=e.Error()
        if !strings.HasPrefix(message,"IA_SOFTPAL_"){message="IA_SOFTPAL_LANZADOR_FALLO"}
        messageBox.Call(0,uintptr(unsafe.Pointer(utf16(message))),
            uintptr(unsafe.Pointer(utf16("SoftPAL IA Traductora"))),0x10)
        os.Exit(1)
    }
}
