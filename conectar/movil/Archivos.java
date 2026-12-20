package com.winlator;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.zip.*;
import me.zhanghai.android.libarchive.Archive;
import me.zhanghai.android.libarchive.ArchiveEntry;
final class Archivos {
 static final String[] nombres={"RenPy IA","RPG IA","Jugar-IA","Godot IA","Unity IA","Flash IA","SRPG IA","SIGLUS IA","Visual Novel IA","BGI IA","SoftPAL IA","CatSystem2 IA","QLIE IA","MAGES IA","REALLIVE IA","TYRANO IA","NeXAS IA","WOLF RPG IA","RPG Bakin IA","JavaScript IA"};
 static final long G=1L<<30;
 static final long SAVE=128L<<20;
 static void exige(boolean ok,String msg)throws IOException{if(!ok)throw new IOException(msg);}
 static int motor(String n){
  for(int i=0;i<nombres.length;i++)if((nombres[i]+".exe").equalsIgnoreCase(n))return i;
  return -1;
 }
 static String ruta(String raw)throws IOException{
  exige(raw!=null && raw.length()<1024,"Ruta no compatible");
  String n=raw.replace('\\','/').replaceFirst("/$","");
  String[] parts=n.split("/",-1);
  exige(parts.length<=32,"Demasiadas carpetas");
  for(String p:parts)exige(!p.isEmpty()&&!p.endsWith(".")&&!p.endsWith(" ")&&!p.matches(".*[\\x00-\\x1f:*?\"<>|].*")&&!p.matches("(?i)(con|prn|aux|nul|com\\d|lpt\\d)(\\..*)?"),"Ruta insegura");
  return n;
 }
 static File dentro(File dir,String path)throws IOException{
  File f=new File(dir,ruta(path));
  exige(f.getCanonicalPath().equals(f.getAbsolutePath())&&f.getCanonicalPath().startsWith(dir.getCanonicalPath()+"/"),"Enlace no permitido");
  return f;
 }
 static void borra(File f)throws IOException{
  if(Files.isDirectory(f.toPath(),LinkOption.NOFOLLOW_LINKS)){
   File[] l=f.listFiles();if(l!=null)for(File q:l)borra(q);
  }
  Files.deleteIfExists(f.toPath());
 }
 static long copia(InputStream in,OutputStream out,long max)throws IOException{
  byte[] b=new byte[65536];long z=0;int n;
  while((n=in.read(b))!=-1){z+=n;exige(z<=max,"Se superó el límite de tamaño");out.write(b,0,n);}
  return z;
 }
 static void pe(File f)throws IOException{
  try(RandomAccessFile r=new RandomAccessFile(f,"r")){
   exige(r.length()>128&&r.readUnsignedShort()==0x4d5a,"No es un EXE de Windows");
   r.seek(60);int offset=Integer.reverseBytes(r.readInt());exige(offset>=64&&offset<r.length()-24,"Cabecera PE inválida");
   r.seek(offset);exige(r.readInt()==0x50450000,"Firma PE inválida");
   int cpu=Short.toUnsignedInt(Short.reverseBytes(r.readShort()));
   exige(cpu==332||cpu==34404,"El EXE no es x86 ni x64");
  }
 }
 static String extrae(List<File> partes, File dir)throws Exception{
  exige(dir.mkdir(),"No hay espacio para el juego");
  List<String> entries=new ArrayList<>();Set<String> seen=new HashSet<>();
  byte[][] names=new byte[partes.size()][];
  for(int i=0;i<names.length;i++)names[i]=partes.get(i).getAbsolutePath().getBytes(StandardCharsets.UTF_8);
  long a=Archive.readNew(),total=0;
  try{
   Archive.readSupportFormatZip(a);Archive.readSupportFormatRar(a);Archive.readSupportFormatRar5(a);
   if(names.length==1)Archive.readOpenFileName(a,names[0],131072);
   else Archive.readOpenFileNames(a,names,131072);
   long e; ByteBuffer b=ByteBuffer.allocateDirect(131072);
   while((e=Archive.readNextHeader(a))!=0){
    String decoded=ArchiveEntry.pathnameUtf8(e);if(decoded==null)decoded=StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(ArchiveEntry.pathname(e))).toString();String n=ruta(decoded);File f=dentro(dir,n);
    exige(seen.size()<120000&&seen.add(n.toLowerCase(Locale.ROOT)),"Ruta duplicada o demasiados archivos");
    exige(ArchiveEntry.symlink(e)==null&&ArchiveEntry.hardlink(e)==null,"No se aceptan enlaces");
    if(ArchiveEntry.filetype(e)==ArchiveEntry.AE_IFDIR){Files.createDirectories(f.toPath());continue;}
    long z=ArchiveEntry.size(e);
    exige(ArchiveEntry.filetype(e)==ArchiveEntry.AE_IFREG&&z>=0&&z<24*G&&total+z<=32*G,"Tamaño o tipo no admitido");
    total+=z;exige(dir.getUsableSpace()>z+128*1024*1024,"Espacio insuficiente");
    Files.createDirectories(f.getParentFile().toPath());
    try(java.nio.channels.FileChannel out=java.nio.channels.FileChannel.open(f.toPath(),StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)){
     for(;;){b.clear();Archive.readData(a,b);b.flip();if(!b.hasRemaining())break;
      exige(out.position()+b.remaining()<=z,"Tamaño inesperado");while(b.hasRemaining())out.write(b);}
     exige(out.position()==z,"Faltan datos del archivo");
    }
    if(motor(f.getName())>=0){pe(f);entries.add(n);}
   }
  }finally{Archive.free(a);}
  exige(entries.size()==1,entries.isEmpty()?"Falta el IA.exe. Instala la IA en Windows y comprime la carpeta completa.":"Importa un solo juego por archivo.");
  exige(entries.get(0).split("/").length<=8,"Acorta la ruta del lanzador");
  return entries.get(0);
 }
 static boolean slot(String n){
  return n.matches("(?i)(?:(?:game/)?(?:save|saves|savedata|save_data|www/save|data/save)/)?(?:save|file|slot|global|auto|quick|persistent|common|[0-9])[-a-z0-9_ .]{0,95}\\.(?:sav|save|rvdata2?|rpgsave|rmmzsave|rxdata|lsd|slt)")
      || n.matches("(?i)(?:save|savedata|data/save)/(?:save|file|slot|auto|quick)[-_0-9]{1,32}\\.dat")
      || n.matches("(?i)game/saves/(?:persistent|[-a-z0-9_ .]{1,100}\\.save)");
 }
 static void exporta(File root,OutputStream target,int motor)throws Exception{
  try(ZipOutputStream zip=new ZipOutputStream(new BufferedOutputStream(target))){
   zip.putNextEntry(new ZipEntry("perfil-"+motor));zip.closeEntry();
   int count=0;long total=0;
   for(String folder:new String[]{"","game/saves","save","saves","savedata","save_data","www/save","data/save","Save","SaveData","SAVEDATA","Data/Save"}){
    File d=folder.isEmpty()?root:dentro(root,folder);
    File[] l=d.listFiles();if(l==null)continue;
    for(File p:l){String n=(folder.isEmpty()?"":folder+"/")+p.getName();
     if(!slot(n)||!Files.isRegularFile(p.toPath(),LinkOption.NOFOLLOW_LINKS))continue;
     exige(++count<=1024,"Demasiadas partidas");
     zip.putNextEntry(new ZipEntry(n));
     try(InputStream in=new FileInputStream(dentro(root,n))){total+=copia(in,zip,SAVE-total);}zip.closeEntry();
    }
   }
   exige(count>0,"Sin partidas locales reconocidas. Se conservan los datos del contenedor.");
  }
 }
 static void importa(File root,InputStream source,int motor,File temp)throws Exception{
  File nuevo=new File(temp,"nuevo");exige(nuevo.mkdirs(),"No se puede preparar la restauración");
  ArrayList<String> names=new ArrayList<>();long z=0;
  try(ZipInputStream in=new ZipInputStream(new BufferedInputStream(source))){
   ZipEntry e=in.getNextEntry();exige(e!=null&&e.getName().equals("perfil-"+motor)&&in.read()==-1,"Motor de partida diferente");
   while((e=in.getNextEntry())!=null){
    String n=ruta(e.getName());exige(slot(n)&&names.size()<1024&&!names.contains(n),"Partida no admitida");
    File target=dentro(root,n);exige(target.getParentFile().isDirectory()&&(!target.exists()||target.isFile()),"Ruta de guardado diferente. Guarda una vez en esta versión.");
    File f=dentro(nuevo,n);Files.createDirectories(f.getParentFile().toPath());
    try(OutputStream out=Files.newOutputStream(f.toPath(),StandardOpenOption.CREATE_NEW)){z+=copia(in,out,SAVE-z);}names.add(n);
   }
  }
  exige(!names.isEmpty(),"Copia vacía");
  File undo=new File(temp,"anterior");List<String> applied=new ArrayList<>();
  try{
   for(String n:names){
    File f=dentro(root,n),bak=dentro(undo,n);
    if(f.exists()){Files.createDirectories(bak.getParentFile().toPath());Files.copy(f.toPath(),bak.toPath());}
    Files.move(dentro(nuevo,n).toPath(),f.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
    applied.add(n);
   }
  }catch(Exception err){
   for(String n:applied){File f=dentro(root,n),bak=dentro(undo,n);
    if(bak.exists())Files.copy(bak.toPath(),f.toPath(),StandardCopyOption.REPLACE_EXISTING);else Files.deleteIfExists(f.toPath());}
   throw err;
  }
 }
}
