package main

// TYRANO is a separate profile. Read the package statically, never run the
// original executable, and publish an isolated local desktop copy.
import (
 "archive/zip"
 "bytes"
 "debug/pe"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "io/fs"
 "net"
 "os"
 "path/filepath"
 "path"
 "strings"
)

const tyranoSchema="ia-tyrano-desktop-v1"
const tyranoPlayer="TYRANO IA.exe"
const tyranoMaxTotal=uint64(16)*1024*1024*1024
const tyranoMaxFile=uint64(2)*1024*1024*1024
const tyranoMaxFiles=40000
type tyranoEntry struct{name string; size uint64; file *zip.File; disk string; info os.FileInfo}
type tyranoPlan struct{source,mode string;entries []tyranoEntry;total uint64;scenes int;opened *os.File;before os.FileInfo}
func(p *tyranoPlan)close(){if p.opened!=nil{p.opened.Close()}}
func tyranoErr(s string)error{return errors.New("IA_TYRANO_"+s)}
var tyranoRoots=map[string]bool{"tyrano":true,"data":true,"assets":true,"js":true,"css":true,"images":true,"img":true,"fonts":true,"plugins":true}
var tyranoExtraExtensions=map[string]bool{".ks":true,".html":true,".htm":true,".xml":true,".csv":true,".anm":true,".atlas":true,".fnt":true,".cur":true,".apng":true,".vtt":true,".tjs":true,".map":true,".m4v":true,".flac":true,".dat":true}
func tyranoAllowed(name string)bool{
 if !webEmbedSafeName(name){return false}
 if name=="index.html"||name=="package.json"||name=="favicon.ico"{return true}
 root,_,ok:=strings.Cut(name,"/");if !ok||!tyranoRoots[root]{return false}
 for _,part:=range strings.Split(name,"/"){if strings.HasPrefix(part,"."){return false}}
 ext:=strings.ToLower(path.Ext(name))
 return webAssetExtensions[ext]||tyranoExtraExtensions[ext]
}
func (p *tyranoPlan)add(e tyranoEntry,seen map[string]bool)error{
 if !tyranoAllowed(e.name){return tyranoErr("RECURSO_NO_ADMITIDO")}
 k:=strings.ToLower(e.name)
 if seen[k]||e.size>tyranoMaxFile||len(p.entries)>=tyranoMaxFiles||e.size>tyranoMaxTotal-p.total{return tyranoErr("PAQUETE_LIMITES_O_DUPLICADO")}
 seen[k]=true;p.total+=e.size;p.entries=append(p.entries,e)
 if strings.HasPrefix(e.name,"data/scenario/")&&strings.HasSuffix(strings.ToLower(e.name),".ks")&&e.size>0{p.scenes++}
 return nil
}
func (e tyranoEntry)open()(io.ReadCloser,error){if e.file!=nil{return e.file.Open()};st,err:=os.Lstat(e.disk);if err!=nil||!vxaceSameReplaceFile(st,e.info)||!vxaceCloneOrdinaryPath(e.disk){return nil,tyranoErr("ORIGEN_CAMBIADO")};return os.Open(e.disk)}
func(p *tyranoPlan)small(name string,max uint64)([]byte,error){
 for _,e:=range p.entries{if e.name==name{if e.size==0||e.size>max{return nil,tyranoErr("RECURSO_INVALIDO")};r,err:=e.open();if err!=nil{return nil,err};defer r.Close();b,err:=io.ReadAll(io.LimitReader(r,int64(max)+1));if err!=nil||uint64(len(b))!=e.size{return nil,tyranoErr("RECURSO_INVALIDO")};return b,nil}}
 return nil,tyranoErr("RECURSOS_INCOMPLETOS")
}
func(p *tyranoPlan)verify()error{
 raw,e:=p.small("index.html",1024*1024);if e!=nil{return e}
 html:=bytes.ToLower(raw)
 if !bytes.Contains(html,[]byte("<head"))||!bytes.Contains(html,[]byte("tyrano/"))||bytes.Contains(html,[]byte("<base")){return tyranoErr("INDEX_NO_VERIFICADO")}
 if _,e=p.small("tyrano/tyrano.js",16*1024*1024);e!=nil{return e}
 if p.scenes==0{return tyranoErr("ESCENAS_NO_ENCONTRADAS")}
 if p.mode!="carpeta"{
  b,e:=p.small("package.json",1024*1024);if e!=nil{return e}
  var manifest struct{Main string};if json.Unmarshal(b,&manifest)!=nil||strings.TrimPrefix(manifest.Main,"./")!="index.html"{return tyranoErr("MANIFIESTO_NW_NO_ADMITIDO")}
 }
 // Reject a file colliding with a directory (including alternate case).
 names:=map[string]string{};dirs:=map[string]string{}
 for _,entry:=range p.entries{
  name:=entry.name;k:=strings.ToLower(name)
  if _,ok:=dirs[k];ok{return tyranoErr("RUTA_DUPLICADA")};names[k]=name
  for d:=path.Dir(name);d!=".";d=path.Dir(d){
   k=strings.ToLower(d);if _,ok:=names[k];ok{return tyranoErr("RUTA_DUPLICADA")}
   if prev,ok:=dirs[k];ok&&prev!=d{return tyranoErr("RUTA_DUPLICADA")};dirs[k]=d
  }
 }
 return nil
}
func tyranoDetect(source string)(p *tyranoPlan,err error){
 source,err=filepath.Abs(source);if err!=nil||!ordinary(source)||!vxaceCloneOrdinaryPath(source)||vxaceCloneCheckAncestors(filepath.Dir(source))!=nil{return nil,tyranoErr("RUTA_INVALIDA")}
 p=&tyranoPlan{source:source};plan:=p;defer func(){if err!=nil{plan.close()}}()
 seen:=map[string]bool{}
 if strings.EqualFold(filepath.Base(source),"index.html"){
  p.mode="carpeta";root:=filepath.Dir(source)
  // Only the declared application resources enter the clone. No saves,
  // executables, DLLs, hidden state or external paths are copied.
  for _,name:=range []string{"index.html","package.json","favicon.ico"}{
   f:=filepath.Join(root,name);st,e:=os.Lstat(f);if os.IsNotExist(e)&&name!="index.html"{continue};if e!=nil||!st.Mode().IsRegular()||!vxaceCloneOrdinaryPath(f){return nil,tyranoErr("RUTA_INVALIDA")}
   if err=p.add(tyranoEntry{name:name,size:uint64(st.Size()),disk:f,info:st},seen);err!=nil{return nil,err}
  }
  for sub:=range tyranoRoots{
   dir:=filepath.Join(root,sub);if _,e:=os.Lstat(dir);os.IsNotExist(e){continue}
   err=filepath.WalkDir(dir,func(f string,d fs.DirEntry,e error)error{
    if e!=nil||!vxaceCloneOrdinaryPath(f){return tyranoErr("RUTA_INVALIDA")}
    st,e:=os.Lstat(f);if e!=nil||st.Mode()&os.ModeSymlink!=0{return tyranoErr("RUTA_INVALIDA")}
    rel,e:=filepath.Rel(root,f);if e!=nil||!webEmbedSafeName(filepath.ToSlash(rel)){return tyranoErr("RUTA_INVALIDA")}
    if st.IsDir(){if strings.HasPrefix(d.Name(),"."){return filepath.SkipDir};return nil}
    if !st.Mode().IsRegular(){return tyranoErr("RUTA_INVALIDA")}
    return p.add(tyranoEntry{name:filepath.ToSlash(rel),size:uint64(st.Size()),disk:f,info:st},seen)
   });if err!=nil{return nil,err}
  }
 }else{
  ext:=strings.ToLower(filepath.Ext(source));if ext!=".exe"&&ext!=".nw"&&ext!=".zip"{return nil,tyranoErr("FORMATO_NO_ADMITIDO")}
  p.mode="paquete-nw";if ext==".exe"{p.mode="nw-exe"}
  f,e:=os.Open(source);if e!=nil{return nil,tyranoErr("NO_LEIBLE")};p.opened=f
  st,e:=f.Stat();if e!=nil||st.Size()<32||uint64(st.Size())>tyranoMaxTotal{return nil,tyranoErr("PAQUETE_LIMITES")};p.before=st
  floor:=int64(0)
  if ext==".exe"{
   // Go's ZIP reader handles the appended archive offset. Require all
   // members after the PE image, never interpret native resources as ZIP.
   image,e:=pe.NewFile(f);if e!=nil{return nil,tyranoErr("EXE_NO_VERIFICADO")}
   if image.OptionalHeader==nil||image.Characteristics&2==0||(image.Machine!=pe.IMAGE_FILE_MACHINE_I386&&image.Machine!=pe.IMAGE_FILE_MACHINE_AMD64){image.Close();return nil,tyranoErr("EXE_NO_VERIFICADO")}
   for _,s:=range image.Sections{end:=int64(s.Offset)+int64(s.Size);if end>floor{floor=end}}
   image.Close()
   if floor<=0||floor>=st.Size(){return nil,tyranoErr("EXE_SIN_PAQUETE_NW")}
  }
  z,e:=zip.NewReader(f,st.Size());if e!=nil{return nil,tyranoErr("ZIP_NO_VERIFICADO")}
  if len(z.File)>tyranoMaxFiles{return nil,tyranoErr("PAQUETE_LIMITES")}
  dirs:=map[string]bool{}
  for _,member:=range z.File{
   name:=strings.TrimSuffix(member.Name,"/")
   if !webEmbedSafeName(name)||member.Flags&1!=0{return nil,tyranoErr("ZIP_RUTA_O_CIFRADO")}
   if member.FileInfo().IsDir(){key:=strings.ToLower(name);if dirs[key]{return nil,tyranoErr("RUTA_DUPLICADA")};dirs[key]=true;continue}
   if !member.Mode().IsRegular()||(member.Method!=zip.Store&&member.Method!=zip.Deflate){return nil,tyranoErr("ZIP_RECURSO_NO_ADMITIDO")}
   off,e:=member.DataOffset();if e!=nil||off<floor||off>st.Size()||member.CompressedSize64>uint64(st.Size()-off){return nil,tyranoErr("ZIP_OFFSET_INVALIDO")}
   if err=p.add(tyranoEntry{name:name,size:member.UncompressedSize64,file:member},seen);err!=nil{return nil,err}
  }
 }
 err=p.verify();if err!=nil{return nil,err};return p,nil
}
func(p *tyranoPlan)summary()string{return fmt.Sprintf("TYRANO | perfil tyrano-nw-web-v1 | %s | recursos=%d | escenas=%d",p.mode,len(p.entries),p.scenes)}
func(p *tyranoPlan)extract(dest string)error{
 for _,entry:=range p.entries{
  to:=filepath.Join(dest,filepath.FromSlash(entry.name))
  if e:=os.MkdirAll(filepath.Dir(to),0700);e!=nil{return e}
  r,e:=entry.open();if e!=nil{return e}
  out,e:=os.OpenFile(to,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{r.Close();return e}
  // Read to EOF to validate ZIP CRC and enforce declared size.
  n,e:=io.Copy(out,io.LimitReader(r,int64(entry.size)+1));re:=r.Close();oe:=out.Close()
  if e!=nil||re!=nil||oe!=nil||n!=int64(entry.size){return tyranoErr("EXTRACCION_INVALIDA")}
  if entry.disk!=""{st,e:=os.Lstat(entry.disk);if e!=nil||!vxaceSameReplaceFile(st,entry.info){return tyranoErr("ORIGEN_CAMBIADO")}}
 }
 if p.opened!=nil{st,e:=os.Lstat(p.source);if e!=nil||!vxaceSameReplaceFile(st,p.before){return tyranoErr("ORIGEN_CAMBIADO")}}
 return nil
}
func tyranoInstall(source,parent string,pkg *packageReader)(string,error){
 p,e:=tyranoDetect(source);if e!=nil{return "",e};defer p.close()
 if pkg==nil{return "",tyranoErr("HOST_NO_INCLUIDO")}
 for _,n:=range webHostFiles{if pkg.files["webhost/"+n]==nil{return "",tyranoErr("HOST_NO_INCLUIDO")}}
 parent,e=filepath.Abs(parent);if e!=nil||vxaceCloneCheckAncestors(parent)!=nil{return "",tyranoErr("DESTINO_INVALIDO")}
 origin:=filepath.Dir(p.source)
 rel,e:=filepath.Rel(strings.ToLower(origin),strings.ToLower(parent))
 if e==nil&&rel!="."&&rel!=".."&&!strings.HasPrefix(rel,".."+string(filepath.Separator)){return "",tyranoErr("DESTINO_DENTRO_DEL_ORIGEN")}
 // A sibling under the source parent is fine for an NW package, but
 // never place a new copy inside an extracted application's directory.
 if rel=="."&&p.mode=="carpeta"{return "",tyranoErr("DESTINO_DENTRO_DEL_ORIGEN")}
 if e=vxaceCheckDiskSpace(parent,p.total+2*1024*1024*1024);e!=nil{return "",e}
 dest,e:=os.MkdirTemp(parent,"Juego-IA-TYRANO-");if e!=nil{return "",tyranoErr("DESTINO_INVALIDO")}
 complete:=false;defer func(){if !complete{os.RemoveAll(dest)}}()
 marker:=filepath.Join(dest,webCopyMarker);if e=createNew(marker,[]byte("Copia incompleta TYRANO. No ejecutar."));e!=nil{return "",e}
 if e=p.extract(dest);e!=nil{return "",e}
 side,e:=iaPrepareAndPublishSidecar(dest,pkg);if e!=nil{return "",e}
 if e=iaCheckEngine(side,pkg);e!=nil{return "",e}
 engine:=filepath.Join(side,".local","Rpg","engine")
 hostSHA:=map[string]string{};engineSHA:=map[string]string{}
 for _,n:=range iaSortedFiles(pkg){if n=="IATraductora.exe"||strings.HasPrefix(n,"models/")||strings.HasPrefix(n,"webhost/"){engineSHA[n]=pkg.manifest.Files[n]}}
 for _,name:=range webHostFiles{
  target:=name
  if name==webPlayer{target=tyranoPlayer}else if name==webPlayer+".config"{target=tyranoPlayer+".config"}
  hostSHA[target]=pkg.manifest.Files["webhost/"+name]
  if name==webPlayer{continue}
  to:=filepath.Join(dest,target);if e=vxaceCloneFile(filepath.Join(engine,"webhost",name),to);e!=nil{return "",e}
  h,e:=digestFile(to);if e!=nil||h!=hostSHA[target]{return "",tyranoErr("HOST_SHA_INVALIDO")}
 }
 l,e:=net.Listen("tcp4","127.0.0.1:0");if e!=nil{return "",tyranoErr("PUERTO_NO_DISPONIBLE")};port:=l.Addr().(*net.TCPAddr).Port;l.Close()
 sha,e:=digestFile(filepath.Join(dest,"index.html"));if e!=nil{return "",e}
 receipt:=webReceipt{tyranoSchema,port,sha,engineSHA,hostSHA}
 b,e:=json.MarshalIndent(receipt,"","  ");if e!=nil{return "",e}
 if e=createNew(filepath.Join(dest,webCopyReceipt),b);e!=nil{return "",e}
 launcher:=filepath.Join(dest,tyranoPlayer);if e=vxaceCloneFile(filepath.Join(engine,"webhost",webPlayer),launcher);e!=nil{return "",e}
 h,e:=digestFile(launcher);if e!=nil||h!=hostSHA[tyranoPlayer]{return "",tyranoErr("HOST_SHA_INVALIDO")}
 if e=os.Remove(marker);e!=nil{return "",tyranoErr("PUBLICACION_FALLO")}
 complete=true;return launcher,nil
}
