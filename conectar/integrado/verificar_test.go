package main
import("archive/zip";"encoding/binary";"os";"path/filepath";"os/exec";"testing";"strings";"time";"context";"syscall")
func TestIntegrado20(t *testing.T){
 testWolfEvidence(t)
 pkg,e:=readPackage(os.Getenv("CN_FINAL"));if e!=nil{t.Fatal(e)};defer pkg.Close()
 if len(iaEngineMenuLayout())!=20||len(iaEngineMenuLabels)!=20{t.Fatal("MENU")}
 for _,opt:=range iaEngineMenuLayout(){if s,ok:=iaNavigationCaption(opt.Command);!ok||s!=opt.Label{t.Fatal("BOTON",opt.Label,s)}}
 for _,i:=range []int{0,1,3,4,17,18,19}{
  d:=t.TempDir();if i==17{d=filepath.Join(d,"WOLF_日本語");if e:=os.Mkdir(d,0700);e!=nil{t.Fatal(e)}};game:=filepath.Join(d,"Muestra prueba.exe")
  data,e:=os.ReadFile(filepath.Join(os.Getenv("SystemRoot"),"System32","whoami.exe"));if e!=nil{t.Fatal(e)}
  put:=func(p,s string){q:=filepath.Join(d,p);os.MkdirAll(filepath.Dir(q),0700);if e:=os.WriteFile(q,[]byte(s),0600);e!=nil{t.Fatal(e)}}
  if i>=17{data,e=os.ReadFile(os.Getenv("CN_MUESTRA"));if e!=nil{t.Fatal(e)}}
  if i==17{data=append(data,[]byte("WOLF RPG Editor")...);put("Data/BasicData/CommonEvent.dat",wolfNeutralCommon())}
  if i==18{put("data/data.rbpack","BKNPAK\x00\x01");put("data/bakinengine.dll","neutral");put("data/common.dll","neutral")}
  if i==19{put("nw.dll","neutral");put("package.json",`{"name":"neutral","main":"index.html"}`);put("index.html","<html></html>")}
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
    put("IA Traductora/.local/WOLF/wolf-layout.txt","unicode")
    put("IA Traductora/.local/WOLF/memoria-prueba.sqlite","cache previo")
    put("IA Traductora/.local/WOLF/juego/Save/SaveData01.sav","partida privada")
    put("IA Traductora/.local/WOLF/juego/.ia-copia-3",prior.Huella)
    put("IA Traductora/.local/WOLF/juego/"+prior.Juego,string(data))
    put("Save/SaveData01.sav","partida de prueba")
    put(filepath.Base(dest),string(cnBytes(prior)))
    put(filepath.Base(cnReceipt(game,i)),string(cnRecord(prior)))
    if !cnPrevious(dest,cnSide(game,i),cnReceipt(game,i),entradaIA{Juego:prior.Juego,Huella:prior.Huella,Motor:prior.Motor,Aux:hash(lecturaIA),Perfil:"lectura2"}){t.Fatal("MIGRACION")}
   }
   loc,e:=cnInstala(game,i,pkg);if e!=nil||loc!=dest{t.Fatal("NUEVO",i,e)}
   if _,e=cnInstala(game,i,pkg);e!=nil{t.Fatal("REINSTALAR",i,e)}
   if i==18{
    side:=cnSide(game,i)
    if cnExists(filepath.Join(side,".ia-instalando-bakin")){t.Fatal("MARCADOR_PENDIENTE")}
    entries,_:=filepath.Glob(filepath.Join(filepath.Dir(side),".instalar-Bakin-*"));if len(entries)!=0{t.Fatal("TEMPORALES")}
    x:=entradaIA{Juego:filepath.Base(game),Huella:hash(data),Motor:nombresIA[i],Aux:hash(lecturaIA),Perfil:"lectura2"}
    // Reanudar una publicación interrumpida después de escribir los modelos.
    if e=os.Remove(dest);e!=nil{t.Fatal(e)}
    if e=cnEscribe(filepath.Join(side,".ia-instalando-bakin"),cnRecord(x));e!=nil{t.Fatal(e)}
    if _,e=cnInstala(game,i,pkg);e!=nil||cnHuella(dest)!=hash(cnBytes(x))||cnExists(filepath.Join(side,".ia-instalando-bakin")){t.Fatal("REANUDAR",e)}
    t.Log("BAKIN_PUBLICACION_DIRECTA_PRIMER_INTENTO_Y_REANUDACION_OK")
    // Comprobar la ruta de actualización que conserva el caché y no duplica los modelos.
    old:=x;old.Aux=hash([]byte("trabajador anterior"))
    put("IA Traductora/.local/Bakin/engine/IATraductora.exe","trabajador anterior")
    put(filepath.Base(dest),string(cnBytes(old)));put(filepath.Base(cnReceipt(game,i)),string(cnRecord(old)))
    put("IA Traductora/.local/Bakin/memoria-prueba.sqlite","cache previo")
    model:=filepath.Join(side,"engine","models","opus_en_es","model.bin");modelinfo,e:=os.Stat(model);if e!=nil{t.Fatal(e)}
    if _,e=cnInstala(game,i,pkg);e!=nil{t.Fatal("ACTUALIZAR_BAKIN",e)}
    after,e:=os.Stat(model);if e!=nil||!after.ModTime().Equal(modelinfo.ModTime())||cnHuella(filepath.Join(side,"memoria-prueba.sqlite"))!=hash([]byte("cache previo"))||cnExists(filepath.Join(side,".actualizando-bakin")){t.Fatal("CONSERVAR_MODELOS_Y_MEMORIA")}
    t.Log("BAKIN_ACTUALIZA_REUTILIZA_MODELOS_CONSERVA_MEMORIA_OK")
   }
   if i==17{
    files:=[]string{filepath.Join(cnSide(game,i),"session.json")}
    if len(files)!=1||cnHuella(files[0])!=hash([]byte("sesion anterior"))||cnHuella(filepath.Join(d,"Save","SaveData01.sav"))!=hash([]byte("partida de prueba")){t.Fatal("RESPALDO")}
    if cnHuella(filepath.Join(cnSide(game,i),"wolf-layout.txt"))!=hash([]byte("unicode")){t.Fatal("CONFIG_WOLF_MIGRACION")}
    side:=cnSide(game,i)
    if cnHuella(filepath.Join(side,"memoria-prueba.sqlite"))!=hash([]byte("cache previo"))||cnHuella(filepath.Join(side,"juego","Save","SaveData01.sav"))!=hash([]byte("partida privada")){t.Fatal("DATOS_WOLF")}
    if cnExists(filepath.Join(side,".actualizando-wolf"))||cnExists(filepath.Join(side,".ia-instalando-wolf")){t.Fatal("PUBLICACION_WOLF")}
    x:=entradaIA{Juego:filepath.Base(game),Huella:hash(data),Motor:nombresIA[i],Aux:hash(lecturaIA),Perfil:"lectura2"}
    if e=os.Remove(dest);e!=nil{t.Fatal(e)}
    if e=cnEscribe(filepath.Join(side,".ia-instalando-wolf"),cnRecord(x));e!=nil{t.Fatal(e)}
    if _,e=cnInstala(game,i,pkg);e!=nil||cnHuella(dest)!=hash(cnBytes(x))||cnExists(filepath.Join(side,".ia-instalando-wolf")){t.Fatal("REANUDAR_WOLF",e)}
    // This fixture is seeded before the neutral demo writes its synthetic map.
    if e=os.RemoveAll(filepath.Join(side,"juego"));e!=nil{t.Fatal(e)}
    t.Log("WOLF_PUBLICACION_DIRECTA_REANUDACION_Y_PARTIDA_PRESERVADA")
   }
   cmd:=exec.Command(os.Getenv("CN_PYTHON"),os.Getenv("CN_QA"),dest,cnSlug[i])
   cmd.Stdout=os.Stdout;cmd.Stderr=os.Stderr
   if e=cmd.Run();e!=nil{t.Fatal("PANEL",i,e)}
   report:=cnReport(&iaUI{cnPage:i,nexasFile:game})
   for _,k:=range []string{"INSTALADO","LIVE","OPUS","WORKER","SESION","RESUMEN"}{if !strings.Contains(report,cnCode(i)+"_"+k+"]"){t.Fatal(k,report)}}
   if strings.Contains(report,"DIBUJO")||strings.Contains(report,"presentación=superpuesta"){t.Fatal("CAPA")}
   if i==18&&!strings.Contains(report,"_NATIVO]"){t.Fatal("SIN_CONFIRMACION",report)}
   if i!=18&&!strings.Contains(report,"_RECURSOS]"){t.Fatal("RECURSOS",report)}
  }
  if cnHuella(game)!=hash(data){t.Fatal("CAMBIO")}
  t.Log("VERIFICADO",nombresIA[i])
 }
}

func TestIntegrado20Publicar(t *testing.T){
 d:=t.TempDir();src:=filepath.Join(d,".instalar");dst:=filepath.Join(d,"Bakin")
 if err:=os.Mkdir(src,0700);err!=nil{t.Fatal(err)}
 if err:=os.WriteFile(filepath.Join(src,"test"),[]byte("neutral"),0600);err!=nil{t.Fatal(err)}
 calls:=0;waits:=0
 transient:=func(a,b string)error{calls++;if calls<3{return syscall.Errno(32)};return cnMoveOnce(a,b)}
 if err:=cnMoveRetryWith(src,dst,transient,func(time.Duration){waits++});err!=nil||calls!=3||waits!=2{t.Fatal(err,calls,waits)}
 if !ordinary(filepath.Join(dst,"test"))||cnExists(src){t.Fatal("PUBLICACION")}
 if err:=os.Mkdir(src,0700);err!=nil{t.Fatal(err)}
 if err:=cnMoveRetryWith(src,dst,transient,func(time.Duration){});err==nil||calls!=3||!godotDir(src){t.Fatal("COLISION")}
 t.Log("PUBLICACION_PRIMER_INTENTO_REINTENTA_BLOQUEO_SIN_SOBREESCRIBIR")
}


func TestIntegrado20JavaDetect(t *testing.T){
 d:=t.TempDir()
 game:=filepath.Join(d,"NeutralJava.exe")
 // cnJavaDetect reads the JAR contract; it never executes the launcher.
 if e:=os.WriteFile(game,[]byte("neutral"),0600);e!=nil{t.Fatal(e)}
 jar:=filepath.Join(d,"NeutralJava.jar")
 f,e:=os.Create(jar);if e!=nil{t.Fatal(e)}
 w:=zip.NewWriter(f)
 for name,contents:=range map[string]string{"META-INF/MANIFEST.MF":"Manifest-Version: 1.0\r\nMain-Class: neutral.Sample\r\n","com/badlogic/gdx/graphics/g2d/GlyphLayout.class":"\xca\xfe\xba\xbe\x00"}{
  a,e:=w.Create(name);if e!=nil{t.Fatal(e)};if _,e=a.Write([]byte(contents));e!=nil{t.Fatal(e)}
 }
 if e=w.Close();e!=nil{t.Fatal(e)};f.Close()
 if !cnJavaDetect(game){t.Fatal("JAR_NO_DETECTADO")}
 if e=os.Remove(jar);e!=nil{t.Fatal(e)}
 if cnJavaDetect(game){t.Fatal("FALSO_POSITIVO")}
 t.Log("JAVA_LIBGDX_DETECTOR_OK")
}

func TestIntegrado20JavaNative(t *testing.T){
 pkg,e:=readPackage(os.Getenv("CN_FINAL"));if e!=nil{t.Fatal(e)};defer pkg.Close()
 d:=t.TempDir()
 for _,n:=range []string{"NeutralJava.exe","NeutralJava.jar"}{
  b,e:=os.ReadFile(filepath.Join(os.Getenv("CN_JAVA_FIXTURE"),n));if e!=nil{t.Fatal(e)}
  if e=os.WriteFile(filepath.Join(d,n),b,0600);e!=nil{t.Fatal(e)}
 }
 game:=filepath.Join(d,"NeutralJava.exe")
 if !strings.Contains(cnDetecta(game,19),"Java · JVM/libGDX"){t.Fatal("JAVA_DETECTA",cnDetecta(game,19))}
 launcher,e:=cnInstala(game,19,pkg);if e!=nil{t.Fatal(e)}
 // Simulate interruption after receipt publication, before the launcher.
 side:=cnSide(game,19)
 receipt,e:=os.ReadFile(cnReceipt(game,19));if e!=nil{t.Fatal(e)}
 marker:=filepath.Join(side,".ia-instalando-javascript")
 if e=os.WriteFile(marker,receipt,0600);e!=nil{t.Fatal(e)}
 memory:=filepath.Join(side,"memoria-prueba")
 if e=os.WriteFile(memory,[]byte("preservar"),0600);e!=nil{t.Fatal(e)}
 if e=os.Remove(launcher);e!=nil{t.Fatal(e)}
 if _,e=cnInstala(game,19,pkg);e!=nil{t.Fatal("JAVA_REANUDAR",e)}
 if cnExists(marker)||!cnExists(launcher){t.Fatal("JAVA_RECIBO_REANUDADO")}
 if b,e:=os.ReadFile(memory);e!=nil||string(b)!="preservar"{t.Fatal("JAVA_MEMORIA_CONSERVADA",e)}
 cmd:=exec.Command(os.Getenv("CN_PYTHON"),filepath.Join(filepath.Dir(os.Getenv("CN_QA")),"test_java_windows.py"),launcher)
 cmd.Stdout=os.Stdout;cmd.Stderr=os.Stderr
 if e=cmd.Run();e!=nil{t.Fatal("JAVA_F10",e)}
 report:=cnReport(&iaUI{cnPage:19,nexasFile:game})
 if !strings.Contains(report,"IA_JAVASCRIPT_NATIVO]")||!strings.Contains(report,"Java/libGDX"){t.Fatal("JAVA_REPORTE",report)}
}



func wolfNeutralCommon()string{return "\x00W\x00\x00OLUFC\x00\x90\x00\x00\x00\x00\x90"}
func TestIntegrado20WolfEvidence(t *testing.T){testWolfEvidence(t)}
func testWolfEvidence(t *testing.T){
 d:=t.TempDir();game:=filepath.Join(d,"Neutral.exe")
 data,e:=os.ReadFile(filepath.Join(os.Getenv("SystemRoot"),"System32","whoami.exe"));if e!=nil{t.Fatal(e)}
 if cnWolfMarker(data){t.Fatal("FIXTURE_HAS_WOLF_MARKER")}
 put:=func(n,v string){p:=filepath.Join(d,n);if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{t.Fatal(e)};if e:=os.WriteFile(p,[]byte(v),0600);e!=nil{t.Fatal(e)}}
 put("Neutral.exe",string(data))
 put("Data/BasicData/CommonEvent.dat",wolfNeutralCommon())
 if cnDetecta(game,17)!=""{t.Fatal("WOLF_SINGLE_EVIDENCE")}
 put("Data/MapData/Scene.mps",strings.Repeat("\x00",10)+"WOLFM\x00"+ "\x55\x00\x00\x00\x64\x00\x00\x00\x66")
 if !strings.Contains(cnDetecta(game,17),"candidato sin marcador"){t.Fatal("WOLF_STRUCTURAL_FALLBACK",cnDetecta(game,17))}
 put("Data/MapData/Scene.mps","not a WOLF map")
 if cnDetecta(game,17)!=""{t.Fatal("WOLF_UNKNOWN_FORMAT")}
 wide:="";for _,c:=range "WOLF RPG Editor"{wide+=string(c)+"\x00"}
 put("Neutral.exe",string(data)+wide)
 if !cnWolfMarker([]byte(wide))||cnDetecta(game,17)==""{t.Fatal("WOLF_UTF16_MARKER")}
 put("Data/BasicData/CommonEvent.dat","neutral")
 if cnDetecta(game,17)!=""{t.Fatal("WOLF_INVALID_COMMON_FIXTURE_ACCEPTED")}
 if !cnWolfExecutableMarker(game){t.Fatal("WOLF_CANDIDATE_MARKER_LOST")}
 if _,e:=cnInstala(game,17,nil);e==nil||e.Error()!="IA_WOLF_RECURSOS_NO_VERIFICADOS"{t.Fatal("WOLF_MARKER_ONLY_INSTALLATION_NOT_BLOCKED",e)}
 if _,e:=os.Stat(filepath.Join(d,"IA Traductora"));!os.IsNotExist(e){t.Fatal("WOLF_MARKER_ONLY_UNEXPECTED_COPY")}
 t.Log("WOLF_CANDIDATE_NO_INSTALL_OK")
 put("Data/BasicData/CommonEvent.dat",wolfNeutralCommon())
 put("Neutral.exe",string(data)+"WOLF RPG Editor")
 for k:=17;k<20;k++{if (cnDetecta(game,k)!="")!=(k==17){t.Fatal("WOLF_INSTALL_FIXTURE_IDENTITY",k)}}
 put("Neutral.exe",string(data)+wide)
 t.Log("WOLF_INSTALL_FIXTURE_VALIDATED")
 // Independently generated archive headers: no real game or protected data.
 os.Remove(filepath.Join(d,"Data/BasicData/CommonEvent.dat"))
 pack:=make([]byte,256);copy(pack,[]byte("DX\x08\x00"));binary.LittleEndian.PutUint32(pack[4:8],32);binary.LittleEndian.PutUint64(pack[8:16],64);binary.LittleEndian.PutUint64(pack[16:24],128)
 put("Data/BasicData.data",string(pack))
 if cnDetecta(game,17)!=""{t.Fatal("WOLF_DX8_SINGLE_PACK")}
 if !strings.Contains(cnWolfRejectedDiagnostic(game),"paquetes .data presentes=1 | cabeceras DX8=1"){t.Fatal("WOLF_DX8_SINGLE_METADATA")}
 put("Data/MapData.data","DX\x08\x00")
 if cnDetecta(game,17)!=""{t.Fatal("WOLF_DX8_TRUNCATED")}
 if !strings.Contains(cnWolfRejectedDiagnostic(game),"paquetes .data presentes=2 | cabeceras DX8=1"){t.Fatal("WOLF_DX8_TRUNCATED_METADATA")}
 put("Data/MapData.data",string(pack))
 if cnDetecta(game,17)!=cnWolfAlternateNotice{t.Fatal("WOLF_DX8_ALTERNATE",cnDetecta(game,17))}
 if !strings.Contains(cnWolfRejectedDiagnostic(game),"paquetes .data presentes=2 | cabeceras DX8=2"){t.Fatal("WOLF_DX8_PAIR_METADATA")}
 if _,e:=cnInstala(game,17,nil);e==nil||e.Error()!="IA_WOLF_PAQUETE_ALTERNATIVO_SIN_RECURSOS"{t.Fatal("WOLF_DX8_NOT_BLOCKED",e)}
 if _,e:=os.Stat(filepath.Join(d,"IA Traductora"));!os.IsNotExist(e){t.Fatal("WOLF_DX8_UNEXPECTED_COPY")}
 put("Neutral.exe",string(data))
 if cnDetecta(game,17)!=""{t.Fatal("WOLF_DX8_NO_INDEPENDENT_MARKER")}
 t.Log("WOLF_DX8_ALTERNATE_DIAGNOSTIC_OK")
 t.Log("WOLF_STRUCTURAL_DETECTION_OK")
}


// Independently written neutral resources are processed by the compiled
// embedded worker. This checks the actual executable transport, not a
// native WOLF presentation, and never starts the fixture's PE.
func TestIntegrado20WolfDX8Preview(t *testing.T){
 d:=t.TempDir()
 game:=filepath.Join(d,"Neutral.exe")
 pe,e:=os.ReadFile(os.Getenv("CN_MUESTRA"));if e!=nil{t.Fatal(e)}
 pe=append(pe,[]byte("WOLF RPG Editor")...)
 if e=os.WriteFile(game,pe,0600);e!=nil{t.Fatal(e)}
 fixture:=filepath.Join(filepath.Dir(os.Getenv("CN_QA")),"test_wolf_dx8.py")
 cmd:=exec.Command(os.Getenv("CN_PYTHON"),"-B",fixture,"--fixture",d)
 if b,e:=cmd.CombinedOutput();e!=nil{t.Fatal("DX8_FIXTURE",e,string(b))}
 basic:=filepath.Join(d,"Data","BasicData.data");maps:=filepath.Join(d,"Data","MapData.data")
 bHash,mHash,gHash:=cnHuella(basic),cnHuella(maps),cnHuella(game)
 if !cnWolfDX8OpenCandidate(d)||cnDetecta(game,17)!=cnWolfAlternateNotice{t.Fatal("DX8_OPEN_METADATA")}
 report,e:=cnWolfPreviewReport(game)
 if e!=nil||report.Preview==nil||report.State!="resources_verified"||report.Preview.Resources!=3||report.Preview.Slots!=6||report.Preview.Indexed!=5||report.Presentation{t.Fatalf("DX8_COMPILED_PREVIEW %v %+v",e,report)}
 if cnHuella(basic)!=bHash||cnHuella(maps)!=mHash||cnHuella(game)!=gHash{t.Fatal("DX8_ORIGINAL_CHANGED")}
 if _,e:=cnInstala(game,17,nil);e==nil||e.Error()!="IA_WOLF_PAQUETE_ALTERNATIVO_SIN_RECURSOS"{t.Fatal("DX8_STILL_NOT_PLAY_PROVEN",e)}
 if _,e:=os.Stat(filepath.Join(d,"IA Traductora"));!os.IsNotExist(e){t.Fatal("DX8_COPY_CREATED")}
 // Unknown/closed profile never reaches the embedded worker.
 raw,e:=os.ReadFile(maps);if e!=nil{t.Fatal(e)}
 binary.LittleEndian.PutUint32(raw[44:48],0)
 if e=os.WriteFile(maps,raw,0600);e!=nil{t.Fatal(e)}
 if cnWolfDX8OpenCandidate(d){t.Fatal("DX8_CLOSED_ACCEPTED")}
 if _,e=cnWolfPreviewReport(game);e==nil||e.Error()!="DX8_PERFIL_NO_ABIERTO"{t.Fatal("DX8_CLOSED_PREVIEW",e)}
 t.Log("WOLF437_COMPILED_OPEN_DX8_PREVIEW_OK")
}
