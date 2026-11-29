package main

import(
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
)

// Explicit experimental launch only. The ordinary Godot installer does
// not activate legacy profiles. Check the payload against Servidor's
// actual package, not a self-asserted manifest, before executing worker.
func godotPlayLegacy(selected string,p *packageReader)error{
 if runtime.GOOS!="windows"{return godotErr("LEGACY_REQUIERE_WINDOWS")}
 d,e:=detectGodot(selected);if e!=nil{return e};if !godotLegacyCandidate(d){return godotErr("PERFIL_NO_HABILITADO")}
 side:=filepath.Join(d.Root,godotSide)
 if !godotAbsent(filepath.Join(d.Root,".ia-godot-install.lock")){return godotErr("OPERACION_BLOQUEADA")}
 m,e:=godotOwnerAt(side);if e!=nil{return e}
 if m.Bridge!=hash(godotBridgeLegacy12)||m.Override!=hash([]byte(godotLegacyOverride)){return godotErr("ADAPTADOR_NO_VERIFICADO")}
 if e=godotIdle(side);e!=nil{return e}
 target,e:=godotTargetFor(d);if e!=nil{return e};if !godotSameTarget(m.Target,target){return godotErr("JUEGO_ORIGINAL_DISTINTO")}
 for path,digest:=range map[string]string{filepath.Join(d.Root,"override.cfg"):m.Override,filepath.Join(d.Root,godotHook,"bridge.gd"):m.Bridge}{
  raw,e:=godotRead(path,256<<10);if e!=nil||hash(raw)!=digest{return godotErr("BRIDGE_AJENO")}
 }
 want,e:=godotPayload(p);if e!=nil{return e}
 if e=godotVerifyEngine(side,m,want);e!=nil{return e}
 exe:=filepath.Join(side,"engine","IATraductora.exe")
 cmd:=exec.Command(exe,"--godot-root",d.Root,"--godot-legacy-launch",filepath.Base(d.Launcher),"--diagnostic-file",filepath.Join(side,"worker-startup.json"))
 cmd.Dir=d.Root;cmd.Stdout=os.Stdout;cmd.Stderr=os.Stderr
 if e=cmd.Run();e!=nil{return godotErr("LEGACY_MOTOR_O_JUEGO_FALLO")}
 return nil
}
