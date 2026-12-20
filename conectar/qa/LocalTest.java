package com.winlator;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;
import android.graphics.*;
import java.nio.file.*;
import java.io.*;
import java.util.*;
import java.util.zip.*;
import static com.winlator.Archivos.*;
public final class LocalTest extends Instrumentation {
 public void onCreate(Bundle b){super.onCreate(b);start();}
 public void onStart(){
  Bundle result=new Bundle();
  try{
   Biblioteca app=(Biblioteca)startActivitySync(new Intent(getTargetContext(),Biblioteca.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
   waitForIdleSync();
   exige(app!=null&&app.getWindow().getDecorView().isShown(),"INICIO");
   runOnMainSync(()->{
    android.view.View v=app.findViewById(android.R.id.content);Bitmap b=Bitmap.createBitmap(v.getWidth(),v.getHeight(),Bitmap.Config.ARGB_8888);
    v.draw(new Canvas(b));
    try(OutputStream f=app.openFileOutput("inicio.png",0)){b.compress(Bitmap.CompressFormat.PNG,100,f);}catch(Exception e){throw new RuntimeException(e);}
   });
   File dir=app.getFilesDir();
   for(int i=0;i<20;i++)exige(motor(nombres[i]+".exe")==i,"PERFIL");
   exige(motor("Servidor.exe")==-1&&motor("Game.exe")==-1,"OTRO_EXE");
   for(String s:new String[]{"../escape","/Windows/archivo","D:/archivo","juego/../x","x\\..\\a","a:stream","NUL.txt"}){
    try{ruta(s);throw new AssertionError(s);}catch(IOException expected){}
   }
   File link=new File(dir,"atajo");
   Files.createSymbolicLink(link.toPath(),app.getCacheDir().toPath());
   try{dentro(dir,"atajo/datos");throw new AssertionError("ENLACE");}catch(IOException expected){}
   Files.delete(link.toPath());
   File zip=new File(dir,"entrada.zip");byte[] b=new byte[256];b[0]=77;b[1]=90;b[60]=80;b[80]=80;b[81]=69;b[84]=100;b[85]=(byte)134;
   try(ZipOutputStream out=new ZipOutputStream(new FileOutputStream(zip))){
    out.putNextEntry(new ZipEntry("Título/RPG IA.exe"));out.write(b);out.closeEntry();
    out.putNextEntry(new ZipEntry("Título/save/file1.rpgsave"));out.write(7);out.closeEntry();
   }
   File game=new File(dir,"juego");
   String entry=extrae(Collections.singletonList(zip),game);
   exige(entry.equals("Título/RPG IA.exe"),"ZIP");
   File d=new File(game,"Título");File slot=new File(d,"save/file1.rpgsave");
   ByteArrayOutputStream data=new ByteArrayOutputStream();exporta(d,data,1);
   Files.write(slot.toPath(),new byte[]{9});
   try{importa(d,new ByteArrayInputStream(data.toByteArray()),7,new File(dir,"error"));throw new AssertionError("OTRO_MOTOR");}catch(IOException expected){}
   exige(Files.readAllBytes(slot.toPath())[0]==9,"CAMBIO");
   importa(d,new ByteArrayInputStream(data.toByteArray()),1,new File(dir,"temp"));
   exige(Files.readAllBytes(slot.toPath())[0]==7,"PARTIDA");
   File rar=new File(dir,"prueba.rar");
   try(InputStream src=getContext().getAssets().open("prueba.rar");OutputStream out=new FileOutputStream(rar)){copia(src,out,2048);}
   exige(extrae(Collections.singletonList(rar),new File(dir,"rar")).equals("RPG IA.exe"),"RAR");
   Set<String> agrupadas=new HashSet<>();Set<Integer> partes=new HashSet<>();
   partes.add(parte("Título.part02(1).rar",partes,2,agrupadas));
   try{parte("Otro.part01.rar",partes,2,new HashSet<>(agrupadas));throw new AssertionError("MEZCLA");}catch(IOException expected){}
   try{parte("Título.part02.rar",partes,2,agrupadas);throw new AssertionError("REPETIDA");}catch(IOException expected){}
   try{parte("Título.part03.rar",partes,2,agrupadas);throw new AssertionError("FALTA");}catch(IOException expected){}
   partes.add(parte("Título.part01(1).rar",partes,2,agrupadas));exige(partes.size()==2,"ORDEN");
   for(int i=0;i<nombres.length;i++){
    File fichero=new File(dir,"archivo-"+i+".zip");
    try(ZipOutputStream z=new ZipOutputStream(new FileOutputStream(fichero))){
     z.putNextEntry(new ZipEntry("Nuevo/"+nombres[i]+".exe"));z.write(b);z.closeEntry();
     z.putNextEntry(new ZipEntry("Nuevo/IA Traductora/.local/lectura.txt"));z.write(1);z.closeEntry();
    }
    File temp=new File(dir,"prueba-"+i);String ruta=extrae(Collections.singletonList(fichero),temp);
    exige(motor(new File(ruta).getName())==i&&new File(temp,"Nuevo/IA Traductora/.local/lectura.txt").exists(),"CARPETA_"+i);
   }
   File w=new File(dir,"Aventura 1.2"),w2=new File(dir,"Aventura v2.0"),otro=new File(dir,"Distinto");
   for(File carpeta:new File[]{w,w2,otro}){
    new File(carpeta,"Save").mkdirs();Files.write(new File(carpeta,"GamePro.exe").toPath(),b);
    Files.write(new File(carpeta,"Save/SaveData01.sav").toPath(),new byte[]{(byte)(carpeta==w?10:11)});
    Files.write(new File(carpeta,"Save/System.sav").toPath(),new byte[]{(byte)(carpeta==w?20:21)});
   }
   ByteArrayOutputStream bak=new ByteArrayOutputStream();exporta(w,bak,17);
   try{importa(otro,new ByteArrayInputStream(bak.toByteArray()),17,new File(dir,"rechazo"));throw new AssertionError("OTRO JUEGO");}catch(IOException expected){}
   exige(Files.readAllBytes(new File(otro,"Save/SaveData01.sav").toPath())[0]==11,"DATO");
   importa(w2,new ByteArrayInputStream(bak.toByteArray()),17,new File(dir,"restaurado"));
   exige(Files.readAllBytes(new File(w2,"Save/System.sav").toPath())[0]==20&&Files.readAllBytes(new File(w2,"Save/SaveData01.sav").toPath())[0]==10,"WOLF_VERSION");
   File live=new File(w2,"IA Traductora/.local/WOLF/live.json");live.getParentFile().mkdirs();
   Files.write(live.toPath(),"{\"revision\":\"lectura-v2\",\"motor\":18,\"shown\":2,\"f10\":3,\"text\":\"PRIVADO\"}".getBytes("UTF-8"));
   String info=diagnostico(new File(w2,"WOLF RPG IA.exe"));
   exige(info.contains("shown=2")&&info.contains("f10=3")&&!info.contains("PRIVADO"),"DIAGNOSTICO");
   exige(!diagnostico(new File(w2,"RPG Bakin IA.exe")).contains("shown=2"),"PERFIL");
   result.putString("extra","20_ZIP_RUTAS_OCULTAS_WOLF_VERSION_SYSTEM_TITULO_DIAGNOSTICO_PARTES");
   result.putString("result","LOCAL_OK_20_ZIP_RAR_PARTIDAS");finish(-1,result);
  }catch(Throwable e){result.putString("result","FAILED "+Log.getStackTraceString(e));finish(0,result);}
 }
}
