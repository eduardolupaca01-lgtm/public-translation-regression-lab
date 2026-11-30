package main

import (
 "bytes"
 "path"
 "strings"
 "unicode/utf8"
)

// The scanner uses virtual names only as read-only PCK inventory keys.
// Never map local:// resources or colon-bearing names to OS paths.
func godotVirtualAliasProtected(name string)bool{
 lower:=strings.ToLower(name)
 lower=strings.TrimPrefix(lower,"local://")
 if i:=strings.IndexByte(lower,':');i>=0{lower=lower[:i]}
 if lower=="override.cfg"||lower=="project.godot"||lower=="project.binary"||lower=="engine.cfg"||lower=="engine.cfb"||
  lower==strings.ToLower(godotHook)||strings.HasPrefix(lower,strings.ToLower(godotHook)+"/")||
  lower==strings.ToLower(godotSide)||strings.HasPrefix(lower,strings.ToLower(godotSide)+"/"){return true}
 leaf:=path.Base(lower)
 return godotManagedResource(lower)||strings.HasSuffix(leaf,".gdextension")||strings.HasSuffix(leaf,".gdnlib")||strings.HasSuffix(leaf,".gdns")||strings.HasSuffix(leaf,".dll")
}

func godotVirtualPath(raw []byte)(string,error){
 raw=bytes.TrimRight(raw,"\x00")
 if !utf8.Valid(raw){return "",godotErr("PCK_RUTA_INVALIDA_UTF8")}
 if bytes.IndexByte(raw,0)>=0{return "",godotErr("PCK_RUTA_INVALIDA_NUL")}
 name:=string(raw)
 explicitRes:=strings.HasPrefix(name,"res://")
 local:=strings.HasPrefix(name,"local://")
 if explicitRes{name=strings.TrimPrefix(name,"res://")}else if local{name=strings.TrimPrefix(name,"local://")}
 if name==""||strings.HasPrefix(name,"/")||strings.HasPrefix(name,"\\"){return "",godotErr("PCK_RUTA_INVALIDA_ABSOLUTA_O_VACIA")}
 for _,r:=range name{if r<32||r==127{return "",godotErr("PCK_RUTA_INVALIDA_CONTROL")}}
 name=strings.ReplaceAll(name,"\\","/")
 if strings.HasSuffix(name,"/"){return "",godotErr("PCK_RUTA_INVALIDA_DIRECTORIO")}
 if strings.Contains(name,":/"){return "",godotErr("PCK_RUTA_INVALIDA_ESQUEMA")}
 parts:=strings.Split(name,"/")
 out:=make([]string,0,len(parts))
 for i,part:=range parts{
  if part==".."{return "",godotErr("PCK_RUTA_INVALIDA_TRAVERSAL")}
  if part==""||part=="."{continue}
  if c:=strings.IndexByte(part,':');c>=0{
   // A virtual leaf such as "Chapter: 1.json" is not a protocol.
   // Reject drive-relative names, directory colons and trailing colons.
   if !explicitRes||local||i!=len(parts)-1||c<2||strings.HasSuffix(part,":"){return "",godotErr("PCK_RUTA_INVALIDA_ESQUEMA")}
  }
  out=append(out,part)
 }
 if len(out)==0{return "",godotErr("PCK_RUTA_INVALIDA_VACIA")}
 name=strings.Join(out,"/")
 if local||strings.ContainsRune(name,':'){
  if godotVirtualAliasProtected(name){return "",godotErr("PCK_COLISION_PROPIEDAD")}
 }
 if local{return "local://"+name,nil}
 return name,nil
}
