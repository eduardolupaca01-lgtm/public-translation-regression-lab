package main

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "errors"
 "io"
 "os"
 "path/filepath"
 "strings"
)
type receipt struct{
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 GameEXE string `json:"game_exe"`
 GameSHA string `json:"game_sha256"`
 LauncherSHA string `json:"launcher_sha256"`
 EngineFiles map[string]string `json:"engine_files"`
}
func digest(p string)(string,error){
 st,e:=os.Lstat(p);if e!=nil||!st.Mode().IsRegular()||st.Mode()&os.ModeSymlink!=0{return "",errors.New("IA_NEXAS_RUTA")}
 f,e:=os.Open(p);if e!=nil{return "",e};defer f.Close();h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return "",e};return hex.EncodeToString(h.Sum(nil)),nil
}
func verified(p,expected string)bool{q,e:=digest(p);return e==nil&&q==expected}
type launchPaths struct{root,side,engine,game,worker string;files map[string]string}
func verify() (launchPaths,error){
 own,e:=os.Executable();if e!=nil{return launchPaths{},e};root:=filepath.Dir(own)
 side:=filepath.Join(root,"IA Traductora",".local","NeXAS")
 engine:=filepath.Join(side,"engine")
 raw,e:=os.ReadFile(filepath.Join(root,".ia-nexas-install-v1"));var rc receipt
 if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-nexas-install-v1"||rc.Profile!="nexas-1.05-pac3-bin-v1"||filepath.Base(rc.GameEXE)!=rc.GameEXE||len(rc.EngineFiles)!=17{return launchPaths{},errors.New("IA_NEXAS_NO_INSTALADO")}
 game:=filepath.Join(root,rc.GameEXE)
 if rc.GameSHA!="5cbc0f205cb66ae09df2d2249e1e22b8d497c44026f91fa662d262cdbed4f35d"||!verified(game,rc.GameSHA)||!verified(own,rc.LauncherSHA)||!verified(filepath.Join(root,"Script.pac"),"8b78dc894b271991a16f32e64d22c9f3d613a351dd922f4c3a4b0d81aa80a5f8")||!verified(filepath.Join(root,"Config.pac"),"254fc008e0ac88196a0d342077039b84a27172ff318e12fc6b0d4bea9c94778e"){return launchPaths{},errors.New("IA_NEXAS_INSTALACION_CAMBIADA")}
 worker:=filepath.Join(engine,"IATraductora.exe")
 if rc.EngineFiles["IATraductora.exe"]==""{return launchPaths{},errors.New("IA_NEXAS_WORKER_AUSENTE")}
 return launchPaths{root,side,engine,game,worker,rc.EngineFiles},nil
}

func verifyEngine(paths launchPaths)error{
 for n,h:=range paths.files{
  rel:=filepath.Clean(filepath.FromSlash(n))
  if rel=="."||rel==".."||strings.HasPrefix(rel,".."+string(filepath.Separator))||filepath.IsAbs(rel)||!verified(filepath.Join(paths.engine,rel),h){return errors.New("IA_NEXAS_ASSET_CAMBIADO")}
 }
 return nil
}
