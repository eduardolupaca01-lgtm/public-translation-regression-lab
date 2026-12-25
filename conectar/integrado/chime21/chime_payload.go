package main

import(
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "io"
 "os"
 "path/filepath"
 "strings"
)
const chimeWorkerEntry="siglus/IATraductoraSiglus.exe"
func chimePayloadPath(engine,name string)string{
 if name==chimeWorkerEntry{return filepath.Join(engine,"IATraductoraSiglus.exe")}
 return filepath.Join(engine,filepath.FromSlash(name))
}
func chimePayloadPins()(map[string]string,error){
 var pins map[string]string
 if json.Unmarshal([]byte(chimePayloadJSON),&pins)!=nil||len(pins)<11||pins[chimeWorkerEntry]==""{return nil,chimeErr("PAYLOAD_PINS")}
 for n,h:=range pins{if n!=chimeWorkerEntry&&(!chimeNameOK(n)||(!strings.HasPrefix(n,"models/opus_en_es/")&&!strings.HasPrefix(n,"models/opus_ja_es/"))){return nil,chimeErr("PAYLOAD_PATH")};if len(h)!=64{return nil,chimeErr("PAYLOAD_HASH")}}
 for _,lang:=range []string{"en","ja"}{for _,f:=range []string{"model.bin","config.json","source.spm","target.spm"}{if pins["models/opus_"+lang+"_es/"+f]==""{return nil,chimeErr("PAYLOAD_MISSING")}}}
 return pins,nil
}
func chimeFileHash(path string)string{
 if !chimeRegular(path){return ""}
 f,e:=os.Open(path);if e!=nil{return ""};defer f.Close()
 st,e:=f.Stat();if e!=nil||st.Size()>512<<20{return ""}
 h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return ""};return hex.EncodeToString(h.Sum(nil))
}
func chimeEngineDir(side string)(string,error){
 engine:=filepath.Join(side,"engine")
 for _,d:=range []string{engine,filepath.Join(engine,"models"),filepath.Join(engine,"models","opus_en_es"),filepath.Join(engine,"models","opus_ja_es")}{
  s,e:=os.Lstat(d);if e!=nil||!s.IsDir()||s.Mode()&os.ModeSymlink!=0{return "",chimeErr("OPUS_ENGINE_PATH")}
 }
 return engine,nil
}
func chimeVerifyEngine(side string)(string,error){
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 engine,e:=chimeEngineDir(side);if e!=nil{return "",e}
 for n,h:=range pins{if chimeFileHash(chimePayloadPath(engine,n))!=h{return "",chimeErr("OPUS_ENGINE_HASH")}}
 return filepath.Join(engine,"IATraductoraSiglus.exe"),nil
}
