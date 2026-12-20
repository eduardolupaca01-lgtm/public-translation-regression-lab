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
   result.putString("result","LOCAL_OK_20_ZIP_RAR_PARTIDAS");finish(-1,result);
  }catch(Throwable e){result.putString("result","FAILED "+Log.getStackTraceString(e));finish(0,result);}
 }
}
