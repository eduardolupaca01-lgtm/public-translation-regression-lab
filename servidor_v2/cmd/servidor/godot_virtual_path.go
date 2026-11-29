package main

import (
 "bytes"
 "strings"
 "unicode/utf8"
)
func godotVirtualPath(raw []byte)(string,error){
 raw=bytes.TrimRight(raw,"\x00")
 if !utf8.Valid(raw){return "",godotErr("PCK_RUTA_INVALIDA_UTF8")}
 if bytes.IndexByte(raw,0)>=0{return "",godotErr("PCK_RUTA_INVALIDA_NUL")}
 name:=strings.TrimPrefix(string(raw),"res://")
 if name==""||strings.HasPrefix(name,"/")||strings.HasPrefix(name,"\\"){return "",godotErr("PCK_RUTA_INVALIDA_ABSOLUTA_O_VACIA")}
 if strings.Contains(name,":"){return "",godotErr("PCK_RUTA_INVALIDA_ESQUEMA")}
 for _,r:=range name{if r<32||r==127{return "",godotErr("PCK_RUTA_INVALIDA_CONTROL")}}
 name=strings.ReplaceAll(name,"\\","/")
 if strings.HasSuffix(name,"/"){return "",godotErr("PCK_RUTA_INVALIDA_DIRECTORIO")}
 parts:=strings.Split(name,"/")
 out:=make([]string,0,len(parts))
 for _,part:=range parts{
  if part==".."{return "",godotErr("PCK_RUTA_INVALIDA_TRAVERSAL")}
  if part==""||part=="."{continue}
  out=append(out,part)
 }
 if len(out)==0{return "",godotErr("PCK_RUTA_INVALIDA_VACIA")}
 return strings.Join(out,"/"),nil
}
