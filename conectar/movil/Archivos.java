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
  // Android 8 puede presentar /data/user/0 como alias de /data/data.
  // Solo la base privada admite ese alias. Ningún componente importado puede ser un enlace.
  String rel=ruta(path);
  File base=dir.getCanonicalFile();
  exige(!Files.isSymbolicLink(dir.toPath()),"Enlace en la base de juego");
  File f=dir;
  for(String part:rel.split("/")){
   f=new File(f,part);
   exige(!Files.isSymbolicLink(f.toPath()),"Enlace dentro del juego");
  }
  File expected=new File(base,rel);
  exige(f.getCanonicalFile().equals(expected)&&expected.toPath().startsWith(base.toPath()),"Ruta fuera del juego");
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
 static String comprobarJuego(File exe)throws Exception{
  int idx=motor(exe.getName());exige(idx>=0,"Elige el IA.exe del juego");pe(exe);
  if(idx!=0&&idx!=1&&idx!=3&&idx!=4&&idx<17)return "Lanzador reconocido. Verifica el motor dentro del juego.";
  File base=exe.getParentFile();
  try(RandomAccessFile r=new RandomAccessFile(exe,"r")){
   r.seek(r.length()-12);int len=Integer.reverseBytes(r.readInt());byte[] magic=new byte[8];r.readFully(magic);
   if(!"IAGAME02".equals(new String(magic,StandardCharsets.US_ASCII)))return "Lanzador sin recibo interno compatible. Inicio sin confirmar.";
   exige(len>0&&len<=8192&&len+12<r.length(),"El recibo del IA.exe está incompleto");
   byte[] b=new byte[len];r.seek(r.length()-12-len);r.readFully(b);
   org.json.JSONObject rec=new org.json.JSONObject(new String(b,StandardCharsets.UTF_8));
   String file=rec.optString("Juego",""),perfil=rec.optString("Perfil","");
   exige((rec.optString("Motor","")+" IA").equalsIgnoreCase(nombres[idx]),"El recibo pertenece a otro motor.");
   exige(file.toLowerCase(Locale.ROOT).endsWith(".exe")&&file.indexOf('/')==-1&&file.indexOf('\\')==-1&&motor(file)==-1,"El recibo no apunta al EXE original.");
   File game=dentro(base,file);
   exige(game.isFile(),"Falta el EXE original. Importa la carpeta completa.");
   pe(game);exige(hash(game).equals(rec.optString("Huella","")),"Cambió el juego. Vuelve a instalar la IA en Windows para esta versión.");
   if(idx>=17){
    boolean v2="lectura2".equals(perfil);
    exige(v2||"lectura".equals(perfil),"Perfil de lectura desconocido.");
    String slug=new String[]{"WOLF","Bakin","JavaScript"}[idx-17];
    String dir=v2?"IA Traductora/.local/"+slug+"/engine/":"IA Traductora "+rec.getString("Motor")+"/";
    File worker=dentro(base,dir+(v2?"IATraductora.exe":"Lectura.exe"));
    exige(worker.isFile()&&hash(worker).equals(rec.optString("Aux","")),"Lector ausente o diferente. Incluye IA Traductora con sus carpetas ocultas.");
    for(String lang:new String[]{"en","ja"})for(String name:new String[]{"config.json","source.spm","target.spm","model.bin"}){
     File f=dentro(base,dir+"models/opus_"+lang+"_es/"+name);
     exige(f.isFile()&&f.length()>0,"Falta un archivo de OPUS "+lang+". Copia todos los modelos.");
    }
    return "Huellas del juego y lector verificadas. Recursos OPUS presentes. Sesión pendiente.";
   }
   return "EXE original verificado. Prueba la traducción dentro del juego.";
  }
 }
 static int parte(String nombre,Set<Integer> usadas,int cantidad,Set<String> juegos)throws IOException{
  java.util.regex.Matcher m=java.util.regex.Pattern.compile("(?i)(.+)\\.part(\\d{1,4})(?:\\s*\\(\\d+\\))?\\.rar").matcher(nombre==null?"":nombre);
  exige(m.matches(),"Elige todas las partes RAR de un solo juego");
  juegos.add(m.group(1).toLowerCase(Locale.ROOT));
  exige(juegos.size()==1,"Las partes RAR pertenecen a juegos distintos");
  int i=Integer.parseInt(m.group(2));
  exige(i>=1&&i<=cantidad&&!usadas.contains(i),"Faltan partes RAR o hay duplicadas");
  return i;
 }
 static String diagnostico(File exe){
  int idx=motor(exe.getName());
  if(idx<17)return "";
  String folder="IA Traductora/.local/"+new String[]{"WOLF","Bakin","JavaScript"}[idx-17]+"/";
  try{
   StringBuilder s=new StringBuilder();
   for(String part:new String[]{"session","live","opus","worker"}){
    File f=dentro(exe.getParentFile(),folder+part+".json");
    if(!Files.isRegularFile(f.toPath(),LinkOption.NOFOLLOW_LINKS))continue;
    ByteArrayOutputStream out=new ByteArrayOutputStream();
    try(InputStream in=new FileInputStream(f)){copia(in,out,8192);}
    org.json.JSONObject o=new org.json.JSONObject(out.toString("UTF-8"));
    if(!"lectura-v2".equals(o.optString("revision"))||idx+1!=o.optInt("motor"))continue;
    s.append("\n").append(part);
    for(String k:new String[]{"state","status","reason","last_error","duration_ms","window_ready","frames","ocr","ready","translated","shown","f10","f9","rejected","no_image","errors","messages","choices","matched","overlay_visible","panel_visible","native_replacements","exit_code","compressed_maps","speakers","choice_index","positioned","choice_shown","formatted","variables","last_ocr","last_translated","build","indexed","skipped","capture","f10_open"}){
     String val=o.optString(k,"");
     if(val.matches("[A-Za-z0-9_.-]{1,48}"))s.append(" ").append(k).append("=").append(val);
    }
   }
   return s.length()==0?"\nSin sesión v2 de este perfil.":s.toString();
  }catch(Exception e){return "\nInforme incompleto o no disponible.";}
 }
 static String extrae(List<File> partes, File dir)throws Exception{
  exige(dir.mkdir(),"No hay espacio para el juego");
  List<String> entries=new ArrayList<>();Set<String> seen=new HashSet<>();
  byte[][] names=new byte[partes.size()][];
  for(int i=0;i<names.length;i++)names[i]=partes.get(i).getAbsolutePath().getBytes(StandardCharsets.UTF_8);
  long a=Archive.readNew(),total=0;
  try{
   Archive.setCharset(a,StandardCharsets.UTF_8.name().getBytes(StandardCharsets.UTF_8));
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
 static boolean slot(String n,int motor){
  if(motor==17&&"Save/System.sav".equalsIgnoreCase(n))return true;
  return n.matches("(?i)(?:(?:game/)?(?:save|saves|savedata|save_data|www/save|data/save)/)?(?:save|file|slot|global|auto|quick|persistent|common|[0-9])[-a-z0-9_ .]{0,95}\\.(?:sav|save|rvdata2?|rpgsave|rmmzsave|rxdata|lsd|slt)")
      || n.matches("(?i)(?:save|savedata|data/save)/(?:save|file|slot|auto|quick)[-_0-9]{1,32}\\.dat")
      || n.matches("(?i)game/saves/(?:persistent|[-a-z0-9_ .]{1,100}\\.save)");
 }
 static String hash(File f)throws Exception{
  java.security.MessageDigest sha=java.security.MessageDigest.getInstance("SHA-256");
  try(InputStream in=new FileInputStream(f)){
   byte[] b=new byte[65536];int n;while((n=in.read(b))>0)sha.update(b,0,n);
  }
  StringBuilder h=new StringBuilder();for(byte v:sha.digest())h.append(String.format(Locale.ROOT,"%02x",v&255));return h.toString();
 }
 static String titulo(File root,int motor)throws IOException{
  String name=root.getName();List<String> games=new ArrayList<>();
  File[] all=root.listFiles();exige(all!=null,"Falta la carpeta del juego");
  for(File f:all){
   String n=f.getName().toLowerCase(Locale.ROOT);
   if(n.endsWith(".exe")&&motor(n)<0&&!n.matches(".*(unins|setup|config|crash|install|launcher|redist).*"))games.add(n.substring(0,n.length()-4));
  }
  if(games.size()==1&&!games.get(0).matches("game|gamepro|start|nw|player|index|main|app|app32|app64|siglusengine.*"))name=games.get(0);
  String key=name.toLowerCase(Locale.ROOT).replaceAll("(?i)[ _-]+(?:v(?:er(?:sion)?)?\\.?\\s*)?\\d+(?:[._]\\d+)+[a-z]?$","").trim();
  exige(!key.isEmpty()&&!key.matches("[0-9a-f-]{36}|data|game|www|juego|bin|windows|win64|win32"),"Comprime la carpeta con el nombre del juego para identificar sus partidas.");
  return motor+"-"+key;
 }
 static void exporta(File root,OutputStream target,int motor)throws Exception{
  org.json.JSONObject manifest=new org.json.JSONObject();
  org.json.JSONObject hashes=new org.json.JSONObject();
  manifest.put("formato",2).put("motor",motor).put("titulo",titulo(root,motor)).put("carpeta",root.getName()).put("fecha",System.currentTimeMillis()).put("archivos",hashes);
  try(ZipOutputStream zip=new ZipOutputStream(new BufferedOutputStream(target))){
   int count=0;long total=0;
   for(String folder:new String[]{"","game/saves","save","saves","savedata","save_data","www/save","data/save","Save","SaveData","SAVEDATA","Data/Save"}){
    File d=folder.isEmpty()?root:dentro(root,folder);
    File[] l=d.listFiles();if(l==null)continue;
    for(File p:l){String n=(folder.isEmpty()?"":folder+"/")+p.getName();
     if(!slot(n,motor)||!Files.isRegularFile(p.toPath(),LinkOption.NOFOLLOW_LINKS))continue;
     exige(++count<=1024&&p.length()<=SAVE-total,"Demasiadas partidas o tamaño excesivo");
     File f=dentro(root,n);String sha=hash(f);
     zip.putNextEntry(new ZipEntry(n));
     try(InputStream in=new FileInputStream(f)){total+=copia(in,zip,SAVE-total);}zip.closeEntry();
     exige(sha.equals(hash(f)),"Partida en uso. Cierra el juego.");hashes.put(n,sha);
    }
   }
   exige(count>0,"Sin partidas locales reconocidas. Se conservan los datos del contenedor.");
   zip.putNextEntry(new ZipEntry("conectar.json"));zip.write(manifest.toString().getBytes(StandardCharsets.UTF_8));zip.closeEntry();
  }
 }
 static void importa(File root,InputStream source,int motor,File temp)throws Exception{
  importa(root,source,motor,temp,null);
 }
 static void importa(File root,InputStream source,int motor,File temp,File previo)throws Exception{
  File nuevo=new File(temp,"nuevo");exige(nuevo.mkdirs(),"No se puede preparar la restauración");
  ArrayList<String> names=new ArrayList<>();long z=0;org.json.JSONObject m=null;
  try(ZipInputStream in=new ZipInputStream(new BufferedInputStream(source))){
   ZipEntry e;
   while((e=in.getNextEntry())!=null){
    String n=ruta(e.getName());
    if(n.equals("conectar.json")){
     exige(m==null,"Manifiesto repetido");ByteArrayOutputStream json=new ByteArrayOutputStream();
     copia(in,json,512*1024);m=new org.json.JSONObject(json.toString("UTF-8"));continue;
    }
    exige(slot(n,motor)&&names.size()<1024&&!names.contains(n),"Partida no admitida");
    File target=dentro(root,n);exige(target.getParentFile().isDirectory()&&(!target.exists()||target.isFile()),"Ruta de guardado diferente. Guarda una vez en esta versión.");
    File f=dentro(nuevo,n);Files.createDirectories(f.getParentFile().toPath());
    try(OutputStream out=Files.newOutputStream(f.toPath(),StandardOpenOption.CREATE_NEW)){z+=copia(in,out,SAVE-z);}names.add(n);
   }
  }
  exige(m!=null&&m.optInt("formato")==2&&m.optInt("motor")==motor&&titulo(root,motor).equals(m.optString("titulo")),"Juego, motor o formato diferente");
  org.json.JSONObject hashes=m.getJSONObject("archivos");
  exige(!names.isEmpty()&&hashes.length()==names.size(),"Manifiesto incompleto");
  for(String n:names)exige(hash(dentro(nuevo,n)).equals(hashes.optString(n)),"Copia alterada");
  // La recuperación anterior se preserva si falla la validación o la aplicación del nuevo ZIP.
  File backup=new File(temp,"recuperar.zip");
  if(previo!=null){
   try(OutputStream out=new FileOutputStream(backup)){exporta(root,out,motor);}
   catch(IOException err){
    if(!String.valueOf(err.getMessage()).startsWith("Sin partidas"))throw err;
    Files.deleteIfExists(backup.toPath());
   }
  }
  File undo=new File(temp,"anterior");List<String> applied=new ArrayList<>();
  try{
   for(String n:names){
    File f=dentro(root,n),bak=dentro(undo,n);
    if(f.exists()){Files.createDirectories(bak.getParentFile().toPath());Files.copy(f.toPath(),bak.toPath());}
    Files.move(dentro(nuevo,n).toPath(),f.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
    applied.add(n);
   }
   if(previo!=null&&backup.isFile())Files.move(backup.toPath(),previo.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
  }catch(Exception err){
   for(String n:applied){File f=dentro(root,n),bak=dentro(undo,n);
    if(bak.exists())Files.copy(bak.toPath(),f.toPath(),StandardCopyOption.REPLACE_EXISTING);else Files.deleteIfExists(f.toPath());}
   throw err;
  }
 }
}
