package com.winlator;
import android.app.AlertDialog;
import android.content.*;
import android.database.Cursor;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.provider.OpenableColumns;
import android.view.*;
import android.widget.*;
import androidx.appcompat.app.AppCompatActivity;
import com.winlator.container.*;
import com.winlator.xenvironment.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONObject;
import static com.winlator.Archivos.*;
public final class Biblioteca extends AppCompatActivity {
 private final ExecutorService hilo=Executors.newSingleThreadExecutor();
 private LinearLayout panel;
 private TextView aviso;
 private File raiz,activo;
 private boolean ocupado;
 private SharedPreferences db;
 private int px(int x){return Math.round(x*getResources().getDisplayMetrics().density);}
 private TextView texto(String s,int size,int color){
  TextView t=new TextView(this);t.setText(s);t.setTextSize(size);t.setTextColor(color);
  t.setPadding(0,px(9),0,px(9));panel.addView(t);return t;
 }
 private void boton(String s,boolean main,Runnable r){
  TextView b=texto(s,16,0xffffffff);b.setTypeface(Typeface.DEFAULT_BOLD);
  b.setGravity(Gravity.CENTER);b.setMinHeight(px(54));b.setPadding(px(10),px(12),px(10),px(12));
  GradientDrawable g=new GradientDrawable();g.setCornerRadius(px(12));g.setColor(main?0xff125bc8:0xff183357);
  b.setBackground(g);LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=px(10);b.setLayoutParams(p);
  b.setOnClickListener(v->{if(!ocupado)r.run();});
 }
 private void confirma(String s,Runnable r){new AlertDialog.Builder(this).setTitle("Conectar").setMessage(s).setPositiveButton("Continuar",(d,i)->r.run()).setNegativeButton("Cancelar",null).show();}
 protected void onCreate(Bundle state){
  super.onCreate(state);
  if(getSupportActionBar()!=null)getSupportActionBar().hide();
  getWindow().setStatusBarColor(0xff08192f);getWindow().setNavigationBarColor(0xff08192f);
  db=getSharedPreferences("juegos",0);raiz=new File(getFilesDir(),"biblioteca");raiz.mkdirs();
  ScrollView sc=new ScrollView(this);sc.setBackgroundColor(0xff08192f);panel=new LinearLayout(this);panel.setOrientation(1);
  panel.setPadding(px(24),px(24),px(24),px(36));sc.addView(panel);setContentView(sc);inicio("Elige la carpeta completa comprimida con su IA.exe.");
  if(state==null&&!Intent.ACTION_MAIN.equals(getIntent().getAction()))recibe(getIntent());
 }
 private boolean nativo(){
  return Build.SUPPORTED_ABIS.length>0&&Build.SUPPORTED_ABIS[0].equals("arm64-v8a")&&android.os.Process.is64Bit();
 }
 private void inicio(String mensaje){
  panel.removeAllViews();texto("●   MODO LOCAL   /   PRUEBAS",12,0xff63e8d3);
  texto("Conectar",35,Color.WHITE).setTypeface(Typeface.DEFAULT_BOLD);
  texto(nativo()?"Juega en este dispositivo con el Servidor cerrado.":"Modo biblioteca. Este dispositivo admite importación y copias. Para jugar necesitas Android ARM64.",16,0xffc2d4f0);
  boton("＋  Importar ZIP o RAR",true,()->elige(1));
  aviso=texto(mensaje,14,0xff85dfe0);
  texto("Mis juegos",20,Color.WHITE).setTypeface(Typeface.DEFAULT_BOLD);
  int total=0;
  for(String id:db.getAll().keySet()){
   if(!id.matches("[0-9a-f-]{36}"))continue;
   try{
    File exe=dentro(new File(raiz,id),db.getString(id,""));
    if(!exe.isFile()||motor(exe.getName())<0)continue;
    total++;
    String title=exe.getParentFile().getName();if(title.equals(id))title="Juego "+id.substring(0,5);
    texto(title,16,0xffc2d4f0);
    boton("▷   "+exe.getName(),true,()->confirma("Se ejecutará código de Windows en tu teléfono. Usa solo juegos de confianza. La traducción y el rendimiento dependen del motor y del dispositivo.",()->inicia(exe)));
    boton("Partidas y diagnóstico",false,()->opciones(exe));
   }catch(Exception ignored){}
  }
  if(total==0)texto("Aquí aparecerán tus lanzadores. Si hay varias partes RAR, selecciónalas todas juntas.",15,0xffa9bdd8);
  boton("Acerca de Conectar",false,()->new AlertDialog.Builder(this).setTitle("Conectar · edición local").setMessage("Android 8+ · juego local en ARM64\nWinlator 11.3 modificado · LGPL 2.1\nWine · Box64 · Mesa · DXVK · libarchive\nFuentes y cambios en dev/conectar-piloto-20261220, conectar/movil. La licencia está incluida en assets/Winlator-LICENSE.txt.\n\nCompatible con 20 nombres de entrada. Detectar el EXE no confirma que se ejecute o traduzca.").setPositiveButton("Cerrar",null).show());
 }
 private void opciones(File f){
  activo=f;
  new AlertDialog.Builder(this).setTitle(f.getName()).setItems(new String[]{"Exportar partidas","Importar partidas de otra versión","Copiar diagnóstico","Recuperar respaldo previo","Quitar esta copia"},(d,i)->{
   if(i==0)elige(2);else if(i==1)confirma("Usa una copia del mismo título y motor. Se sustituirán los archivos del mismo nombre. Exporta primero tu progreso.",()->elige(3));
   else if(i==2){String info="Conectar local · API "+Build.VERSION.SDK_INT+" · "+Build.SUPPORTED_ABIS[0]+"\n"+f.getName()+" · perfil "+(motor(f.getName())+1)+"\n"+db.getString("estado"+id(f),"Sin inicio registrado")+"\nPara comprobar OPUS pulsa F10 dentro del juego si lo admite."+diagnostico(f);
    ((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("Conectar",info));aviso.setText(info);}
   else if(i==3)confirma("Se restaurarán los archivos del respaldo automático más reciente de esta copia.",()->tarea(()->{
    File copia=new File(getFilesDir(),id(f)+".prev.zip");exige(copia.isFile(),"Aún no hay respaldo previo para esta copia.");
    try(InputStream in=new FileInputStream(copia)){importa(f.getParentFile(),in,motor(f.getName()),new File(getFilesDir(),"recuperacion/"+UUID.randomUUID()));}
    return "Respaldo recuperado."; }));
   else confirma("Se quitará esta versión con sus partidas de la carpeta del juego. Exporta antes de continuar.",()->tarea(()->{
    String id=id(f);borra(new File(raiz,id));db.edit().remove(id).commit();return "Copia retirada."; }));
  }).show();
 }
 private String id(File f){return raiz.toPath().relativize(f.toPath()).getName(0).toString();}
 private void elige(int code){
  Intent i=new Intent(code==2?Intent.ACTION_CREATE_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(code==2?"application/zip":"*/*");
  if(code==2)i.putExtra(Intent.EXTRA_TITLE,"Partidas-"+activo.getName().replace(".exe","")+".zip");
  if(code==1)i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
  startActivityForResult(i,code);
 }
 protected void onActivityResult(int code,int result,Intent data){
  super.onActivityResult(code,result,data);if(result!=RESULT_OK||data==null)return;
  if(code==1){recibe(data);return;}
  File f=activo;Uri u=data.getData();if(f==null||u==null||!"content".equals(u.getScheme()))return;
  tarea(()->{if(code==2){try(OutputStream out=getContentResolver().openOutputStream(u,"wt")){exporta(f.getParentFile(),out,motor(f.getName()));}return "Partidas exportadas.";}
   File prev=new File(getFilesDir(),id(f)+".prev.zip"),temp=new File(getFilesDir(),"recuperacion/"+UUID.randomUUID());
   try(InputStream in=getContentResolver().openInputStream(u)){importa(f.getParentFile(),in,motor(f.getName()),temp,prev);}
   try{borra(temp);}catch(IOException ignored){}
   return "Partidas importadas. Comprueba la carga dentro del juego.";});
 }
 private void tarea(Callable<String> task){
  if(ocupado)return;ocupado=true;aviso.setText("Procesando archivos locales…");getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
  hilo.submit(()->{String mensaje;
   try{mensaje=task.call();}catch(Exception|LinkageError ex){mensaje=ex.getClass()==IOException.class?ex.getMessage():"No se pudo procesar el archivo ("+ex.getClass().getSimpleName()+"). Comprueba las partes, el espacio y que no esté cifrado.";}
   String finalMsg=mensaje;runOnUiThread(()->{ocupado=false;if(isDestroyed())return;getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);inicio(finalMsg);});});
 }
 private void recibe(Intent data){
  List<Uri> list=new ArrayList<>();ClipData clip=data.getClipData();
  if(clip!=null){for(int i=0;i<clip.getItemCount()&&i<65;i++)list.add(clip.getItemAt(i).getUri());}
  else if(data.getData()!=null)list.add(data.getData());
  else if(Intent.ACTION_SEND_MULTIPLE.equals(data.getAction())){ArrayList<Uri> q=data.getParcelableArrayListExtra(Intent.EXTRA_STREAM);if(q!=null)list.addAll(q);}
  else list.add(data.getParcelableExtra(Intent.EXTRA_STREAM));
  if(list.isEmpty()||list.size()>64)return;
  for(Uri u:list)if(u==null||!"content".equals(u.getScheme()))return;
  confirma("Se importarán "+list.size()+" archivos al almacenamiento de Conectar. Conserva todas las partes. El juego solo se abre cuando pulses su IA.exe.",()->tarea(()->{
   String key=UUID.randomUUID().toString();File temp=new File(getCacheDir(),key),dest=new File(raiz,key);
   exige(temp.mkdir(),"No se puede preparar la importación");
   try{
    Set<String> juegos=new HashSet<>();TreeMap<Integer,File> orden=new TreeMap<>();long free=Math.min(24*G,temp.getUsableSpace()-256*1024*1024);
    for(Uri u:list){
     int n=1;
     if(list.size()>1)try(Cursor c=getContentResolver().query(u,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
      exige(c!=null&&c.moveToFirst(),"Parte sin nombre");n=parte(c.getString(0),orden.keySet(),list.size(),juegos);}
     exige(n>=1&&n<=list.size()&&!orden.containsKey(n),"Faltan partes RAR o hay duplicadas");
     File part=new File(temp,"juego.part"+n+".rar");orden.put(n,part);
     try(InputStream in=getContentResolver().openInputStream(u);OutputStream out=new FileOutputStream(part)){free-=copia(in,out,free);}
    }
    String entry=extrae(new ArrayList<>(orden.values()),dest);
    exige(db.edit().putString(key,entry).commit(),"No se pudo registrar la copia");
    String estado;
    try{estado=comprobarJuego(dentro(dest,entry));}
    catch(Exception e){estado=e instanceof IOException?e.getMessage():"Recibo del juego incompleto.";}
    db.edit().putString("estado"+key,estado).apply();
    return "Importado · "+new File(entry).getName()+"\n"+estado;
   }catch(Exception|LinkageError e){borra(dest);throw e;}finally{borra(temp);}
  }));
 }
 private void inicia(File exe){
  if(!nativo()){aviso.setText("No se inició el EXE. Wine y Box64 necesitan Android de 64 bits ARM. Este equipo usa "+Build.SUPPORTED_ABIS[0]+".");return;}
  activo=exe;ocupado=true;aviso.setText("Verificando el juego y su IA…");
  hilo.submit(()->{
   try{comprobarJuego(exe);runOnUiThread(()->{if(!isDestroyed())preparaWindows();});}
   catch(Exception e){
    String detalle=e instanceof IOException?e.getMessage():"No se pudo verificar el recibo del IA.exe.";
    db.edit().putString("estado"+id(exe),detalle).apply();
    runOnUiThread(()->{ocupado=false;if(!isDestroyed())aviso.setText(detalle);});
   }
  });
 }
 private void preparaWindows(){
  aviso.setText("Preparando Windows local…");
  RootFS fs=RootFS.find(this);
  if(!fs.isValid()||fs.getVersion()<RootFSInstaller.LATEST_VERSION)RootFSInstaller.install(this);else preparado(true);
 }
 public void preparado(boolean ok){
  if(!ok||activo==null||isDestroyed()){fallo();return;}
  try{
   pe(activo);String key=id(activo);String drive="D:"+new File(raiz,key).getAbsolutePath();
   ContainerManager manager=new ContainerManager(this);
   Container c=manager.getContainerById(db.getInt("c"+key,0));
   if(c!=null){c.setDrives(drive);c.saveData();jugar(c);return;}
   manager.createContainerAsync(new JSONObject().put("name","Conectar "+key.substring(0,8)).put("drives",drive),this::jugar);
  }catch(Exception|LinkageError err){fallo();}
 }
 private void fallo(){ocupado=false;aviso.setText("No se pudo preparar Windows local. Comprueba ARM64 y el espacio disponible.");if(activo!=null)db.edit().putString("estado"+id(activo),"Fallo al preparar el entorno local").apply();}
 private void jugar(Container c){
  if(c==null||isDestroyed()){fallo();return;}
  db.edit().putInt("c"+id(activo),c.id).putString("estado"+id(activo),"Inicio solicitado a Wine · OPUS sin confirmar").commit();
  ocupado=false;aviso.setText("Inicio solicitado · comprueba F10 en el juego.");
  startActivity(new Intent(this,XServerDisplayActivity.class).putExtra("container_id",c.id).putExtra("exec_path",activo.getAbsolutePath()));
 }
}
