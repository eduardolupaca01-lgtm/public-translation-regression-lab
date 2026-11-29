package main

import (
 "errors"
 "os"
 "runtime"
 "syscall"
 "time"
)

// Only staged, owned data is published. Never overwrite a destination,
// remove a foreign file, disable antivirus, or retry arbitrary errors.
func godotPublishRename(src,dst string)error{
 return godotPublishRenameWith(src,dst,os.Rename,func(err error)bool{
  var code syscall.Errno
  return runtime.GOOS=="windows"&&errors.As(err,&code)&&(code==5||code==32||code==33)
 },time.Sleep)
}
func godotPublishRenameWith(src,dst string,rename func(string,string)error,transient func(error)bool,sleep func(time.Duration))error{
 for attempt:=0;attempt<6;attempt++{
  if !godotAbsent(dst){return godotErr("PUBLICAR_DESTINO_EXISTENTE")}
  err:=rename(src,dst)
  if err==nil{return nil}
  if attempt==5||!transient(err){return err}
  if _,e:=os.Lstat(src);e!=nil{return err}
  sleep(time.Duration(100*(attempt+1))*time.Millisecond)
 }
 return godotErr("PUBLICAR_REINTENTO_AGOTADO")
}
