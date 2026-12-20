package main
import("os";"path/filepath";"os/exec";"testing";"strings";"time";"context")
func TestIntegrado20(t *testing.T){
 pkg,e:=readPackage(os.Getenv("CN_FINAL"));if e!=nil{t.Fatal(e)};defer pkg.Close()
 if len(iaEngineMenuLayout())!=20||len(iaEngineMenuLabels)!=20{t.Fatal("MENU")}
 for _,opt:=range iaEngineMenuLayout(){if s,ok:=iaNavigationCaption(opt.Command);!ok||s!=opt.Label{t.Fatal("BOTON",opt.Label,s)}}
 for _,i:=range []int{0,1,3,4,17,18,19}{
  d:=t.TempDir();game:=filepath.Join(d,"Muestra prueba.exe")
  data,e:=os.ReadFile(filepath.Join(os.Getenv("SystemRoot"),"System32","whoami.exe"));if e!=nil{t.Fatal(e)}
  put:=func(p,s string){q:=filepath.Join(d,p);os.MkdirAll(filepath.Dir(q),0700);if e:=os.WriteFile(q,[]byte(s),0600);e!=nil{t.Fatal(e)}}
  if i>=17{data,e=os.ReadFile(os.Getenv("CN_MUESTRA"));if e!=nil{t.Fatal(e)}}
  if i==17{data=append(data,[]byte("WOLF RPG Editor")...);put("Data.wolf","read-only")}
  if i==18{put("data/data.rbpack","BKNPAK\x00\x01");put("data/bakinengine.dll","neutral")}
  if i==19{put("nw.dll","neutral");put("package.json","{}");put("index.html","<html></html>")}
  put(filepath.Base(game),string(data));dest:=filepath.Join(d,nombresIA[i]+" IA.exe")
  if i<17{
   if !strings.HasPrefix(cnEntrada(game,i,false,false),"IA_ENTRADA_LISTA"){t.Fatal("ENTRADA",i)}
   ctx,cancel:=context.WithTimeout(context.Background(),25*time.Second)
   e=exec.CommandContext(ctx,dest).Run();cancel();if e!=nil{t.Fatal(i,e)}
   if cnEntrada(game,i,false,true)!="IA_ENTRADA_RETIRADA"{t.Fatal("QUITAR")}
   put(filepath.Base(dest),"existente")
   if cnEntrada(game,i,false,false)!="IA_ENTRADA_EXISTENTE_CONSERVADA"||cnHuella(dest)!=hash([]byte("existente")){t.Fatal("COLISION")}
  }else{
   for k:=17;k<20;k++{if (cnDetecta(game,k)!="")!=(k==i){t.Fatal("IDENTIDAD",i,k)}}
   if i==17{
    prior:=entradaIA{Juego:filepath.Base(game),Huella:hash(data),Motor:nombresIA[i],Aux:hash([]byte("lector anterior")),Perfil:"lectura2"}
    put("IA Traductora/.local/WOLF/engine/IATraductora.exe","lector anterior")
    put("IA Traductora/.local/WOLF/session.json","sesion anterior")
    put("Save/SaveData01.sav","partida de prueba")
    put(filepath.Base(dest),string(cnBytes(prior)))
    put(filepath.Base(cnReceipt(game,i)),string(cnRecord(prior)))
    if !cnPrevious(dest,cnSide(game,i),cnReceipt(game,i),entradaIA{Juego:prior.Juego,Huella:prior.Huella,Motor:prior.Motor,Aux:hash(lecturaIA),Perfil:"lectura2"}){t.Fatal("MIGRACION")}
   }
   loc,e:=cnInstala(game,i,pkg);if e!=nil||loc!=dest{t.Fatal("NUEVO",i,e)}
   if _,e=cnInstala(game,i,pkg);e!=nil{t.Fatal("REINSTALAR",i,e)}
   if i==17{
    files,_:=filepath.Glob(filepath.Join(filepath.Dir(cnSide(game,i)),"anterior-WOLF-*","session.json"))
    if len(files)!=1||cnHuella(files[0])!=hash([]byte("sesion anterior"))||cnHuella(filepath.Join(d,"Save","SaveData01.sav"))!=hash([]byte("partida de prueba")){t.Fatal("RESPALDO")}
    t.Log("MIGRACION_V2_CONSERVA_PARTIDA")
   }
   cmd:=exec.Command(os.Getenv("CN_PYTHON"),os.Getenv("CN_QA"),dest,cnSlug[i])
   cmd.Stdout=os.Stdout;cmd.Stderr=os.Stderr
   if e=cmd.Run();e!=nil{t.Fatal("PANEL",i,e)}
   report:=cnReport(&iaUI{cnPage:i,nexasFile:game})
   for _,k:=range []string{"INSTALADO","LIVE","OPUS","WORKER","SESION","DIBUJO"}{if !strings.Contains(report,cnCode(i)+"_"+k+"]"){t.Fatal(k,report)}}
   if i==18{
    side:=filepath.Join(cnSide(game,i),"engine");ctx,cancel:=context.WithTimeout(context.Background(),120*time.Second)
    cmd:=exec.CommandContext(ctx,filepath.Join(side,"IATraductora.exe"),"--prueba");cmd.Dir=side;e=cmd.Run();cancel()
    b,_:=os.ReadFile(filepath.Join(side,"estado.txt"));if e!=nil||!strings.Contains(string(b),"PRUEBA_OCR_OPUS_OK"){t.Fatal("PRUEBA_VISUAL",e,string(b))}
    t.Log("PRUEBA_OCR_OPUS_OK")
   }
  }
  if cnHuella(game)!=hash(data){t.Fatal("CAMBIO")}
  t.Log("VERIFICADO",nombresIA[i])
 }
}
