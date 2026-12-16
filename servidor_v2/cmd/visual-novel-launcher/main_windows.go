//go:build windows

package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const (
	receiptName = ".ia-visual-novel-install-v1"
	bridgeSchema = "ia-traductora-bridge-v1"
	startupSchema = "ia-traductora-startup-v1"
)

type receipt struct {
	GameEXE string `json:"GameEXE"`
	LauncherSHA256 string `json:"LauncherSHA256"`
	ContentRoot string `json:"ContentRoot"`
}

type startup struct {
	Schema string `json:"schema"`
	Code string `json:"code"`
}

type bridge struct {
	Schema string `json:"schema"`
	Token string `json:"token"`
	Port int `json:"port"`
	PID int `json:"pid"`
	StartUnix int64 `json:"start_unix"`
}

func fail(message string) {
	title,_:=syscall.UTF16PtrFromString("IA Traductora · Visual Novel")
	body,_:=syscall.UTF16PtrFromString(message)
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(body)),uintptr(unsafe.Pointer(title)),0x10)
}

func regular(path string, max int64) ([]byte,error) {
	info,err:=os.Lstat(path)
	if err!=nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink!=0 || info.Size()<=0 || info.Size()>max {
		return nil,errors.New("ARCHIVO_AUSENTE_O_INVALIDO")
	}
	return os.ReadFile(path)
}

func present(path string, max int64) bool {
    info, err := os.Lstat(path)
    return err == nil && info.Mode().IsRegular() && info.Mode()&os.ModeSymlink == 0 && info.Size() > 0 && info.Size() <= max
}

func digest(path string) string {
	raw,err:=os.ReadFile(path)
	if err!=nil{return ""}
	sum:=sha256.Sum256(raw)
	return hex.EncodeToString(sum[:])
}

func resolveContentRoot(root, relative string) (string,error) {
	if relative=="" || relative=="." { return root,nil }
	if filepath.IsAbs(relative) { return "",errors.New("RUTA_CONTENIDO_INVALIDA") }
	clean:=filepath.Clean(filepath.FromSlash(relative))
	if clean=="." || clean==".." || strings.HasPrefix(clean,".."+string(filepath.Separator)) {
		return "",errors.New("RUTA_CONTENIDO_INVALIDA")
	}
	candidate:=filepath.Join(root,clean)
	rel,err:=filepath.Rel(root,candidate)
	if err!=nil || rel==".." || strings.HasPrefix(rel,".."+string(filepath.Separator)) {
		return "",errors.New("RUTA_CONTENIDO_INVALIDA")
	}
	current:=root
	for _,part:=range strings.Split(clean,string(filepath.Separator)) {
		current=filepath.Join(current,part)
		info,e:=os.Lstat(current)
		if e!=nil || !info.IsDir() || info.Mode()&os.ModeSymlink!=0 {
			return "",errors.New("RUTA_CONTENIDO_INVALIDA")
		}
	}
	return candidate,nil
}

func validBridge(root string) bool {
	raw,err:=regular(filepath.Join(root,"data","IATraductora","bridge.json"),4096)
	if err!=nil{return false}
	var b bridge
	if json.Unmarshal(raw,&b)!=nil || b.Schema!=bridgeSchema || len(b.Token)!=64 || b.Port<1 || b.Port>65535 || b.PID<=0 || b.StartUnix<=0{return false}
	decoded,err:=hex.DecodeString(b.Token)
	return err==nil && len(decoded)==32
}

func main() {
	self,err:=os.Executable()
	if err!=nil{fail("No se pudo localizar Visual Novel IA.exe.");return}
	root:=filepath.Dir(self)
	raw,err:=regular(filepath.Join(root,receiptName),16<<10)
	if err!=nil{fail("No existe un recibo válido. Vuelve a instalar desde el Servidor.");return}
	var r receipt
	if json.Unmarshal(raw,&r)!=nil || filepath.Base(r.GameEXE)!=r.GameEXE || strings.EqualFold(r.GameEXE,filepath.Base(self)) || !strings.EqualFold(filepath.Ext(r.GameEXE),".exe") || len(r.LauncherSHA256)!=64 || digest(self)!=r.LauncherSHA256 {
		fail("El lanzador no coincide con la instalación verificada. Vuelve a instalar desde el Servidor.")
		return
	}
	contentRoot,contentErr:=resolveContentRoot(root,r.ContentRoot)
	if contentErr!=nil { fail("La carpeta del motor ya no coincide con la instalación verificada."); return }
	game:=filepath.Join(root,r.GameEXE)
	if !present(game,1<<30){fail("No se encuentra el ejecutable original del juego.");return}
	engine:=filepath.Join(root,"IA Traductora",".local","VisualNovel","engine")
	worker:=filepath.Join(engine,"IATraductora.exe")
	if !present(worker,256<<20){fail("Falta el traductor de Visual Novel.");return}
	for _,name:=range []string{
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
	} {
		if !present(filepath.Join(engine,filepath.FromSlash(name)),256<<20){fail("Los modelos OPUS están incompletos. Consulta Estado IA Traductora en el Servidor.");return}
	}
	diag:=filepath.Join(engine,"worker.status")
	_ = os.Remove(diag)
	logPath:=filepath.Join(engine,"worker.log")
	logFile,err:=os.OpenFile(logPath,os.O_CREATE|os.O_APPEND|os.O_WRONLY,0600)
	if err!=nil{fail("No se pudo abrir el diagnóstico del trabajador.");return}
	defer logFile.Close()
	workerCmd:=exec.Command(worker,"--visual-novel-root",root,"--parent-pid",itoa(os.Getpid()),"--diagnostic-file",diag)
	workerCmd.Dir=root
	workerCmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
	workerCmd.Stdout=logFile
	workerCmd.Stderr=logFile
	if err=workerCmd.Start();err!=nil{fail("No se pudo iniciar la IA Traductora.");return}
	workerDone:=make(chan error,1)
	go func(){workerDone<-workerCmd.Wait()}()
	deadline:=time.Now().Add(600*time.Second)
	ready:=false
	for time.Now().Before(deadline) {
		select {
		case <-workerDone:
			fail("El trabajador OPUS terminó antes de publicar la sesión. Abre Estado IA Traductora en el Servidor y copia el diagnóstico.")
			return
		default:
		}
		if raw,readErr:=os.ReadFile(diag);readErr==nil {
			var s startup
			if json.Unmarshal(raw,&s)==nil && s.Schema==startupSchema {
				if s.Code=="IA_VISUAL_NOVEL_SESSION_READY" && validBridge(contentRoot){ready=true;break}
				if strings.HasPrefix(s.Code,"IA_") && s.Code!="IA_VISUAL_NOVEL_WORKER_VALIDADO" {
					fail("La IA Traductora no pudo iniciar: "+s.Code+". Consulta el diagnóstico en el Servidor.")
					_ = workerCmd.Process.Kill()
					return
				}
			}
		}
		time.Sleep(250*time.Millisecond)
	}
	if !ready {
		_ = workerCmd.Process.Kill()
		fail("OPUS no publicó una sesión válida dentro del tiempo de espera. Consulta Estado IA Traductora en el Servidor.")
		return
	}
	gameCmd:=exec.Command(game)
	gameCmd.Dir=root
	gameCmd.SysProcAttr=&syscall.SysProcAttr{CreationFlags:0x00000010}
	if err=gameCmd.Start();err!=nil{fail("La IA está lista, pero no se pudo abrir el juego original.");return}
	_ = gameCmd.Wait()
}

func itoa(v int) string {
	if v==0{return "0"}
	var b [24]byte
	i:=len(b)
	for v>0{i--;b[i]=byte('0'+v%10);v/=10}
	return string(b[i:])
}
