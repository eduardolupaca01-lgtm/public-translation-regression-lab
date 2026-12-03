package main

import (
 "errors"
 "io"
 "os"
 "servidor-v2/unity_ra"
)

func raEngineSources(p *packageReader)([]unityra.EngineSource,error){
 if p==nil{return nil,errors.New("PREPARATION_PACKAGE_UNAVAILABLE")}
 var out []unityra.EngineSource
 for name,item:=range p.files{
  if !unityra.IsEngineAssetName(name){continue}
  if item==nil||!item.Mode().IsRegular()||item.UncompressedSize64>900<<20{return nil,errors.New("PREPARATION_ENGINE_ENTRY_INVALID")}
  entry:=item
  out=append(out,unityra.EngineSource{Name:name,SHA256:p.manifest.Files[name],Size:int64(item.UncompressedSize64),Open:func()(io.ReadCloser,error){return entry.Open()}})
 }
 if e:=unityra.ValidateEngineSources(out);e!=nil{return nil,e}
 return out,nil
}
func raPreparedInstall(exe string,pin unityra.ProfilePin)error{
 self,e:=os.Executable();if e!=nil{return errors.New("SERVIDOR_EXE_UNAVAILABLE")}
 pkg,e:=readPackage(self);if e!=nil{return errors.New("SERVIDOR_PACKAGE_UNAVAILABLE")};defer pkg.Close()
 return raInstallFromPackage(exe,pkg,pin)
}
func raAdapterFromPackage(pkg *packageReader,pin unityra.ProfilePin)(*unityra.AdapterPackage,error){
 if pkg==nil{return nil,errors.New("PACKAGE_UNAVAILABLE")}
 name:=unityra.ArchiveName(pin)
 if pkg.manifest.Files[name]!=pin.ArchiveSHA256||pkg.files[name]==nil{return nil,errors.New("ADAPTER_NOT_PACKAGED")}
 raw,e:=readZip(pkg.files[name],128<<20);if e!=nil{return nil,errors.New("ADAPTER_READ_FAILED")}
 return unityra.VerifyAdapter(pin,raw)
}
func raInstallFromPackage(exe string,pkg *packageReader,pin unityra.ProfilePin)error{
 a,e:=raAdapterFromPackage(pkg,pin);if e!=nil{return e}
 sources,e:=raEngineSources(pkg);if e!=nil{return e}
 return unityra.InstallPrepared(exe,a,sources)
}
