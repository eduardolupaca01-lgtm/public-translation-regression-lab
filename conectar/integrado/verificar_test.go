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
   loc,e:=cnInstala(game,i,pkg);if e!=nil||loc!=dest{t.Fatal("NUEVO",i,e)}
   if i==18{
    side:=filepath.Join(d,"IA Traductora "+nombresIA[i]);ctx,cancel:=context.WithTimeout(context.Background(),120*time.Second)
    cmd:=exec.CommandContext(ctx,filepath.Join(side,"Lectura.exe"),"--prueba");cmd.Dir=side;e=cmd.Run();cancel()
    b,_:=os.ReadFile(filepath.Join(side,"estado.txt"));if e!=nil||!strings.Contains(string(b),"PRUEBA_OCR_OPUS_OK"){t.Fatal("PRUEBA_VISUAL",e,string(b))}
    t.Log("PRUEBA_OCR_OPUS_OK")
   }
  }
  if cnHuella(game)!=hash(data){t.Fatal("CAMBIO")}
  t.Log("VERIFICADO",nombresIA[i])
 }
}
