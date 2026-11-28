package main

// Ren'Py-only staged publication. Based on the RPG MV create-only fallback,
// without changing the shared RPG installer. A directory rename denied by
// Windows does not imply that individual new files cannot be created.
import (
 "crypto/sha256"
 "encoding/hex"
 "errors"
 "io"
 "os"
 "path/filepath"
 "reflect"
 "sort"
 "strings"
 "syscall"
)

func renpyPublicationBlocked(e error)bool{
 if errors.Is(e,os.ErrPermission){return true}
 var n syscall.Errno
 return errors.As(e,&n)&&(n==5||n==32||n==33)
}

func renpyCurrentPayload(m renpyReceipt,d renpyDetection,want map[string]string)bool{
 client,boot:=renpyAssets(d.Profile)
 return m.Profile==d.Profile&&m.GameRel==d.GameRel&&m.Client==hash(client)&&m.Boot==hash(boot)&&reflect.DeepEqual(m.Engine,want)
}

// Create descendants one at a time; never follow an existing unsafe path.
func renpyMakePublicationDirs(root,relative string)error{
 if !renpyDir(root){return errors.New("IA_RENPY_DESTINO_INSEGURO")}
 current:=root
 for _,part:=range strings.Split(filepath.Clean(relative),string(filepath.Separator)){
  if part==""||part=="."{continue}
  if part==".."||strings.Contains(part,":"){return errors.New("IA_RENPY_DESTINO_INSEGURO")}
  current=filepath.Join(current,part)
  if e:=os.Mkdir(current,0700);e!=nil&&!os.IsExist(e){return e}
  if !renpyDir(current){return errors.New("IA_RENPY_DESTINO_INSEGURO")}
 }
 return nil
}

// Reuse only an exact existing file. A failed copy removes only the ordinary
// file created by this invocation, not files which appeared concurrently.
func renpyCopyPublicationFile(src,dst,want string)(err error){
 if !renpyFile(src)||!renpyDir(filepath.Dir(dst)){return errors.New("IA_RENPY_PUBLICACION_RUTA_INSEGURA")}
 if _,e:=os.Lstat(dst);e==nil{
  if !renpyFile(dst){return errors.New("IA_RENPY_PUBLICACION_ARCHIVO_AJENO")}
  h,e:=digestFile(dst);if e!=nil||h!=want{return errors.New("IA_RENPY_PUBLICACION_ARCHIVO_DISTINTO")}
  return nil
 }else if !os.IsNotExist(e){return e}
 in,e:=os.Open(src);if e!=nil{return e};defer in.Close()
 out,e:=os.OpenFile(dst,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return e}
 created,e:=out.Stat()
 if e!=nil{out.Close();return e}
 success:=false
 defer func(){
  if !success{
   if st,e:=os.Lstat(dst);e==nil&&os.SameFile(created,st)&&renpyFile(dst){_ =os.Remove(dst)}
  }
 }()
 h:=sha256.New()
 _,copyErr:=io.CopyBuffer(io.MultiWriter(out,h),in,make([]byte,256*1024))
 syncErr:=out.Sync();closeErr:=out.Close()
 if copyErr!=nil{return copyErr}
 if syncErr!=nil{return syncErr}
 if closeErr!=nil{return closeErr}
 if hex.EncodeToString(h.Sum(nil))!=want{return errors.New("IA_RENPY_PUBLICACION_SHA_NO_COINCIDE")}
 if !renpyFile(dst){return errors.New("IA_RENPY_PUBLICACION_RUTA_INSEGURA")}
 final,e:=digestFile(dst);if e!=nil{return e};if final!=want{return errors.New("IA_RENPY_PUBLICACION_SHA_NO_COINCIDE")}
 success=true;return nil
}

type renpyPublicationEntry struct{rel,sha string}

// A valid stage has exactly the expected engine/client/receipt files plus
// the known memory files of a verified upgrade. Never adopt an arbitrary
// directory, rename foreign files into the installation, or delete them.
func renpyStageEntries(stage string,m renpyReceipt)([]renpyPublicationEntry,error){
 actual,e:=renpyReadReceipt(stage);if e!=nil{return nil,e}
 if !reflect.DeepEqual(actual,m){return nil,errors.New("IA_RENPY_ETAPA_IDENTIDAD_DISTINTA")}
 if e=renpyVerifySide(stage,m,m.Engine);e!=nil{return nil,e}
 files:=map[string]string{"client.py":m.Client}
 for n,h:=range m.Engine{
  if !safeFile(n){return nil,errors.New("IA_RENPY_ETAPA_RUTA_INVALIDA")}
  files[filepath.Join("engine",filepath.FromSlash(n))]=h
 }
 if m.Profile==renpyClassicProfile{
  files["classic-key.txt"]=m.ClassicKey
  files["classic_start.py"]=m.ClassicStart
  files["classic_entry.py"]=m.ClassicEntry
 }
 // The receipt is the immutable publication intent, copied first.
 for _,n:=range []string{"owner-v1.json","previous-owner-v1.json","memory-v1.sqlite3","memory-v1.sqlite3-wal","prepared-cache-v1.jsonl"}{
  path:=filepath.Join(stage,n)
  st,e:=os.Lstat(path)
  if os.IsNotExist(e)&&n!="owner-v1.json"{continue}
  if e!=nil{return nil,e}
  if !renpyFile(path){return nil,errors.New("IA_RENPY_ETAPA_RUTA_INVALIDA")}
  if (strings.HasSuffix(n,"owner-v1.json")&&st.Size()>65536)||(n=="prepared-cache-v1.jsonl"&&st.Size()>32*1024*1024){return nil,errors.New("IA_RENPY_ETAPA_RUTA_INVALIDA")}
  h,e:=digestFile(path);if e!=nil{return nil,e};files[n]=h
 }
 allowedDirs:=map[string]bool{".":true}
 for n:=range files{for parent:=filepath.Dir(n);parent!=".";parent=filepath.Dir(parent){allowedDirs[parent]=true}}
 e=filepath.WalkDir(stage,func(path string,d os.DirEntry,walkErr error)error{
  if walkErr!=nil{return walkErr}
  rel,e:=filepath.Rel(stage,path);if e!=nil{return e}
  if d.IsDir(){if !allowedDirs[rel]||!renpyDir(path){return errors.New("IA_RENPY_ETAPA_ARCHIVO_AJENO")};return nil}
  if _,ok:=files[rel];!ok||!renpyFile(path){return errors.New("IA_RENPY_ETAPA_ARCHIVO_AJENO")}
  return nil
 });if e!=nil{return nil,e}
 entries:=[]renpyPublicationEntry{{"owner-v1.json",files["owner-v1.json"]}}
 delete(files,"owner-v1.json")
 names:=make([]string,0,len(files));for n:=range files{names=append(names,n)};sort.Strings(names)
 for _,n:=range names{entries=append(entries,renpyPublicationEntry{n,files[n]})}
 return entries,nil
}

func renpyCleanupPublishedStage(stage string,entries []renpyPublicationEntry){
 // Don't recursively remove a reused staging directory. Remove only exact
 // verified files and then empty directories. A blocked handle may leave a
 // harmless staging directory; never delete unrelated content.
 dirs:=map[string]bool{stage:true}
 for i:=len(entries)-1;i>=0;i--{
  v:=entries[i];path:=filepath.Join(stage,v.rel)
  if renpyFile(path){if h,e:=digestFile(path);e==nil&&h==v.sha{_ =os.Remove(path)}}
  for parent:=filepath.Dir(path);parent!=stage;parent=filepath.Dir(parent){dirs[parent]=true}
 }
 names:=make([]string,0,len(dirs));for n:=range dirs{names=append(names,n)}
 sort.Slice(names,func(i,j int)bool{return len(names[i])>len(names[j])})
 for _,n:=range names{if renpyDir(n){_ =os.Remove(n)}}
}

func renpyCopyStage(stage,side string,m renpyReceipt,entries []renpyPublicationEntry)error{
 fresh:=false
 if _,e:=os.Lstat(side);os.IsNotExist(e){
  if e=os.Mkdir(side,0700);e!=nil{return renpyStageError("CREAR_DESTINO_MOTOR",e)}
  fresh=true
 }else if e!=nil{return e}
 if !renpyDir(side){return errors.New("IA_RENPY_DESTINO_INSEGURO")}
 if !fresh{
  owner,e:=renpyReadReceiptMetadata(side)
  if e!=nil||!reflect.DeepEqual(owner,m){return errors.New("IA_RENPY_DESTINO_AJENO_NO_MODIFICADO")}
  if e=renpyCheckSessions(side);e!=nil{return e}
 }
 for i,v:=range entries{
  if e:=renpyMakePublicationDirs(side,filepath.Dir(v.rel));e!=nil{return renpyStageError("CREAR_CARPETA_MOTOR",e)}
  e:=renpyCopyPublicationFile(filepath.Join(stage,v.rel),filepath.Join(side,v.rel),v.sha)
  if e!=nil{
   // If even the ownership intent could not be written, remove only our
   // still-empty new directory. An incomplete owned copy is resumable.
   if fresh&&i==0&&renpyDir(side){_ =os.Remove(side)}
   return renpyStageError("COPIAR_MOTOR",e)
  }
 }
 actual,e:=renpyReadReceipt(side);if e!=nil{return e}
 if !reflect.DeepEqual(actual,m){return errors.New("IA_RENPY_PUBLICACION_IDENTIDAD_DISTINTA")}
 if e=renpyVerifySide(side,m,m.Engine);e!=nil{return e}
 renpyCleanupPublishedStage(stage,entries)
 return nil
}

func renpyPublishVerifiedStage(stage,side string,m renpyReceipt,move func(string,string)error)error{
 entries,e:=renpyStageEntries(stage,m);if e!=nil{return e}
 _,e=os.Lstat(side)
 if os.IsNotExist(e){
  e=move(stage,side)
  if e==nil{
   actual,e:=renpyReadReceipt(side);if e!=nil{return e}
   if !reflect.DeepEqual(actual,m){return errors.New("IA_RENPY_PUBLICACION_IDENTIDAD_DISTINTA")}
   return renpyVerifySide(side,m,m.Engine)
  }
  if !renpyPublicationBlocked(e){return e}
  // Windows denied the directory rename; copy into a new owned directory
  // instead. Do not weaken ACLs, share modes, or security software.
 }else if e!=nil{return e}
 return renpyCopyStage(stage,side,m,entries)
}

func renpyFindPublicationStage(d renpyDetection,want map[string]string,match *renpyReceipt)(string,renpyReceipt,error){
 var found string;var receipt renpyReceipt
 entries,e:=os.ReadDir(d.Root);if e!=nil{return "",receipt,e}
 for _,v:=range entries{
  if !v.IsDir()||!strings.HasPrefix(v.Name(),".ia-renpy-stage-"){continue}
  stage:=filepath.Join(d.Root,v.Name())
  m,e:=renpyReadReceipt(stage);if e!=nil||!renpyCurrentPayload(m,d,want){continue}
  if match!=nil&&!reflect.DeepEqual(*match,m){continue}
  if _,e=renpyStageEntries(stage,m);e!=nil{continue}
  if found!=""{return "",receipt,errors.New("IA_RENPY_VARIAS_ETAPAS_VERIFICADAS")}
  found=stage;receipt=m
 }
 return found,receipt,nil
}

func renpyPreparePublication(d renpyDetection,p *packageReader,want map[string]string,match *renpyReceipt)(string,renpyReceipt,error){
 stage,m,e:=renpyFindPublicationStage(d,want,match)
 if e!=nil||stage!=""{return stage,m,e}
 // A classic nonce must never be regenerated for a partially copied stage.
 if match!=nil&&d.Profile==renpyClassicProfile{return "",m,errors.New("IA_RENPY_ETAPA_CLASICA_NO_ENCONTRADA")}
 stage,e=os.MkdirTemp(d.Root,".ia-renpy-stage-");if e!=nil{return "",m,e}
 complete:=false
 defer func(){if !complete{_ =os.RemoveAll(stage)}}()
 if e=renpyExtract(stage,p,want,d);e!=nil{return "",m,e}
 m,e=renpyReadReceipt(stage);if e!=nil{return "",m,e}
 if match!=nil&&!reflect.DeepEqual(*match,m){return "",m,errors.New("IA_RENPY_ETAPA_IDENTIDAD_DISTINTA")}
 if _,e=renpyStageEntries(stage,m);e!=nil{return "",m,e}
 complete=true
 return stage,m,nil
}
