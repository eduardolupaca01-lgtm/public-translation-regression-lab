package pe.conectar;

import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.media.*;
import android.os.*;
import android.util.Base64;
import android.view.*;
import android.widget.*;
import com.google.zxing.integration.android.IntentIntegrator;
import com.google.zxing.integration.android.IntentResult;
import org.json.JSONObject;
import java.io.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

public final class Home extends Activity {
    private static final int BG=0xff08162b, CARD=0xff152c4a, FG=0xffeff6ff, MUTED=0xffadc4df, HI=0xff64efd1, BLUE=0xff1662c8;
    private volatile Link link;
    private volatile boolean playing, online, saves;
    private volatile String page="Conexión";
    private String title="",engine="",machine="",status="Sin vincular",diagnosis="Sin lecturas",latency="";
    private LinearLayout body;
    private TextView subtitle,stats;
    private ImageView view;
    private byte[] backup;
    private final BlockingQueue<JSONObject> commands=new ArrayBlockingQueue<>(32);
    private final AtomicBoolean drawing=new AtomicBoolean();
    private AudioTrack track;

    int dp(int p){return Math.round(p*getResources().getDisplayMetrics().density);}
    LinearLayout row(boolean vertical){
        LinearLayout l=new LinearLayout(this);l.setOrientation(vertical?LinearLayout.VERTICAL:LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);return l;
    }
    GradientDrawable tint(int color,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));return d;
    }
    TextView text(String label,int size,int color){
        TextView t=new TextView(this);t.setText(label);t.setTextSize(size);t.setTextColor(color);
        t.setPadding(0,dp(6),0,dp(6));if(size>=20)t.setTypeface(Typeface.DEFAULT_BOLD);return t;
    }
    TextView button(String name,boolean primary,Runnable action){
        TextView t=text(name,14,FG);t.setGravity(Gravity.CENTER);t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setBackground(tint(primary?BLUE:CARD,13));t.setMinHeight(dp(48));
        t.setOnClickListener(v->action.run());t.setFocusable(true);return t;
    }
    void slot(LinearLayout box,View child){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,-2,1);
        p.setMargins(dp(2),dp(3),dp(2),dp(3));box.addView(child,p);
    }
    void add(View child){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=dp(12);body.addView(child,p);
    }
    void toast(String msg){runOnUiThread(()->Toast.makeText(this,msg,Toast.LENGTH_LONG).show());}
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        getWindow().setFlags(WindowManager.LayoutParams.FLAG_SECURE,WindowManager.LayoutParams.FLAG_SECURE);
        render();
    }
    @Override public void onConfigurationChanged(Configuration cfg){super.onConfigurationChanged(cfg);render();}
    void render(){
        LinearLayout root=row(true);root.setBackgroundColor(BG);
        root.setOnApplyWindowInsetsListener((v,i)->{v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());return i;});
        setContentView(root);root.requestApplyInsets();
        if(playing){
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            view=new ImageView(this);view.setScaleType(ImageView.ScaleType.FIT_CENTER);
            view.setBackgroundColor(Color.BLACK);
            root.addView(view,new LinearLayout.LayoutParams(-1,0,1));
            view.setOnTouchListener((v,e)->{
                if(e.getAction()==MotionEvent.ACTION_UP && view.getDrawable()!=null){
                    RectF r=new RectF(view.getDrawable().getBounds());view.getImageMatrix().mapRect(r);
                    if(r.contains(e.getX(),e.getY())) put("input",e.getEventTime()-e.getDownTime()>450?"rightClick":"click",
                          (e.getX()-r.left)/r.width(),(e.getY()-r.top)/r.height());
                }return true;
            });
            LinearLayout controls=row(false);
            String[] names={"←","↑","↓","→","OK","Atrás","F10","Salir"};
            String[] keys={"left","up","down","right","ok","back","f10","exit"};
            for(int i=0;i<keys.length;i++){
                final String k=keys[i];
                slot(controls,button(names[i],k.equals("ok"),()->{if(k.equals("exit"))leave();else put("input",k,0,0);}));
            }
            root.addView(controls);subtitle=text(status,12,HI);subtitle.setGravity(Gravity.CENTER);root.addView(subtitle,new LinearLayout.LayoutParams(-1,-2));
            return;
        }
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        view=null;
        ScrollView sc=new ScrollView(this);body=row(true);body.setPadding(dp(22),dp(22),dp(22),dp(14));sc.addView(body);
        root.addView(sc,new LinearLayout.LayoutParams(-1,0,1));
        add(text("CONECTAR     /     WI-FI LOCAL",13,HI));
        add(text(page,30,FG));
        subtitle=text(status,15,online?HI:MUTED);add(subtitle);
        stats=null;
        if(page.equals("Conexión")){
            if(link==null){
                add(text("Juega desde tu teléfono",22,FG));
                add(text("En la PC abre Conectar, elige el juego y activa la conexión. Escanea el QR desde la misma red Wi-Fi.",16,MUTED));
                add(button("Escanear código QR",true,()->new IntentIntegrator(this).setDesiredBarcodeFormats(IntentIntegrator.QR_CODE).setPrompt("Vincula tu PC").setBeepEnabled(false).setBarcodeImageEnabled(false).initiateScan()));
                add(text("Tu PC ejecuta el juego y la traducción. Mantén el equipo encendido.",14,MUTED));
            }else{
                add(text(machine,22,FG));add(text("Al desconectar, el juego continúa en Windows.",15,MUTED));
                add(button("Desvincular este teléfono",false,this::reset));
            }
        }else if(!online){add(text("Vincula tu PC desde Conexión para continuar.",16,MUTED));}
        else{
            LinearLayout info=row(true);info.setBackground(tint(CARD,17));info.setPadding(dp(16),dp(14),dp(16),dp(14));
            info.addView(text(engine,13,HI));info.addView(text(title,21,FG));info.addView(text(machine,14,MUTED));add(info);
            if(page.equals("Juegos")){
                add(button("Iniciar o continuar",true,()->put("start","",0,0)));
                add(text("Toca para hacer clic. Mantén pulsado para abrir el menú contextual. Usa F10 para ver el diagnóstico del juego.",15,MUTED));
                add(button("Solicitar cierre en la PC",false,()->put("close","",0,0)));
            }else if(page.equals("Partidas")){
                if(!saves)add(text("Guarda desde el propio juego en Windows. Este perfil aún no permite copiar partidas. Si es tu primer guardado, vuelve a vincular después de cerrar el juego.",16,MUTED));
                else{
                add(text("Guarda desde el menú del juego y ciérralo antes de copiar. El respaldo incluye todas las ranuras locales compatibles de este perfil.",15,MUTED));
                add(button("Exportar copia cifrada",true,()->put("export","",0,0)));
                add(button("Importar y revisar en la PC",false,()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"),52)));
                add(text("Conserva la clave de esta cuenta de Windows. La recuperación requiere el mismo perfil y confirmación en la PC.",14,MUTED));
                }
            }else{
                stats=text(diagnosis+"\n"+latency,16,MUTED);add(stats);
                add(button("Actualizar diagnóstico",true,()->put("status","",0,0)));
                add(button("Copiar diagnóstico",false,()->((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("Conectar",stats.getText()))));
            }
        }
        LinearLayout bar=row(false);
        for(String s:new String[]{"Juegos","Partidas","Conexión","Estado"})
            slot(bar,button(s,page.equals(s),()->{page=s;render();}));
        root.addView(bar);
    }
    void leave(){playing=false;commands.clear();put("detach","",0,0);render();}
    void reset(){
        Link prev=link;link=null;online=false;playing=false;backup=null;commands.clear();
        if(prev!=null)new Thread(prev::close).start();
        title=engine=machine="";status="Sin vincular";page="Conexión";render();
    }
    void put(String op,String key,double x,double y){
        if(!online)return;
        try{commands.offer(new JSONObject().put("op",op).put("key",key).put("x",x).put("y",y));}catch(Exception ignored){}
    }
    @Override public void onBackPressed(){if(playing)leave();else if(!page.equals("Conexión")){page="Conexión";render();}else super.onBackPressed();}
    @Override public boolean onKeyDown(int code,KeyEvent e){
        if(playing){
            String k=null;
            switch(code){
                case KeyEvent.KEYCODE_DPAD_LEFT:k="left";break;
                case KeyEvent.KEYCODE_DPAD_UP:k="up";break;
                case KeyEvent.KEYCODE_DPAD_DOWN:k="down";break;
                case KeyEvent.KEYCODE_DPAD_RIGHT:k="right";break;
                case KeyEvent.KEYCODE_BUTTON_A:case KeyEvent.KEYCODE_ENTER:k="ok";break;
                case KeyEvent.KEYCODE_BUTTON_B:k="back";break;
                case KeyEvent.KEYCODE_F10:k="f10";break;
            }
            if(k!=null){put("input",k,0,0);return true;}
        }return super.onKeyDown(code,e);
    }
    @Override protected void onStop(){if(playing)leave();super.onStop();}
    @Override protected void onDestroy(){Link old=link;link=null;if(old!=null)new Thread(old::close).start();super.onDestroy();}
    @Override protected void onActivityResult(int req,int result,Intent data){
        super.onActivityResult(req,result,data);
        if(result!=RESULT_OK||data==null)return;
        if(req==51||req==52){
            final Link current=link;
            new Thread(()->{
                try{
                    if(req==51){
                        try(OutputStream os=getContentResolver().openOutputStream(data.getData(),"wt")){
                            os.write(backup);
                        }
                        backup=null;toast("Copia exportada");
                    }else{
                        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
                        try(InputStream is=getContentResolver().openInputStream(data.getData())){
                            byte[] buf=new byte[32768];int n;
                            while((n=is.read(buf))>0){if(bytes.size()+n>17*1024*1024)throw new IOException();bytes.write(buf,0,n);}
                        }
                        if(current!=link||!online||!commands.offer(new JSONObject().put("op","import").put("data",Base64.encodeToString(bytes.toByteArray(),Base64.NO_WRAP))))throw new IOException();
                        toast("Revisa la solicitud en Windows");
                    }
                }catch(Exception e){toast("No se completó la transferencia");}
            }).start();return;
        }
        IntentResult found=IntentIntegrator.parseActivityResult(req,result,data);
        if(found==null||found.getContents()==null)return;
        try{
            final Link current=new Link(found.getContents());link=current;status="Verificando equipo…";render();
            new Thread(()->loop(current),"conectar").start();
        }catch(Exception e){toast("QR de Conectar no válido");}
    }
    void loop(Link l){
        int retries=0;
        while(link==l){
            try{
                JSONObject hi=l.open();
                if(link!=l){l.close();return;}
                online=true;
                runOnUiThread(()->{if(link==l){saves=hi.optBoolean("saves",false);machine=hi.optString("pc");title=hi.optString("title");engine=hi.optString("engine");status="Conectado · "+machine;if(page.equals("Conexión"))page="Juegos";render();}});
                while(link==l){
                    JSONObject q=commands.poll(playing?12:1700,TimeUnit.MILLISECONDS);
                    if(q==null)q=new JSONObject().put("op",playing?"frame":"status");
                    long start=SystemClock.elapsedRealtime();
                    JSONObject r=l.exchange(q);
                    if(link!=l)break;
                    retries=0;
                    long elapsed=SystemClock.elapsedRealtime()-start;
                    String op=q.optString("op");
                    if(r.has("error")){
                        if(op.equals("frame")){Thread.sleep(300);runOnUiThread(()->{if(playing)subtitle.setText(r.optString("error"));});}
                        else toast(r.optString("error").replace('_',' '));
                        continue;
                    }
                    if(op.equals("start"))runOnUiThread(()->{if(link==l){playing=true;render();}});
                    if(r.has("notice"))toast(r.optString("notice"));
                    if(r.has("data")&&op.equals("export")){
                        backup=Base64.decode(r.getString("data"),Base64.DEFAULT);
                        runOnUiThread(()->{if(link==l)startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/octet-stream").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"Conectar-"+System.currentTimeMillis()+".cns"),51);});
                    }
                    if(r.has("diag"))runOnUiThread(()->{
                        diagnosis=r.optString("diag");
                        if(stats!=null)stats.setText(diagnosis+"\n"+latency);
                    });
                    if(playing&&r.has("jpeg")){
                        if(r.has("pcm"))audio(Base64.decode(r.getString("pcm"),Base64.DEFAULT));
                        if(drawing.compareAndSet(false,true)){
                            byte[] raw=Base64.decode(r.getString("jpeg"),Base64.DEFAULT);
                            final Bitmap frame=BitmapFactory.decodeByteArray(raw,0,raw.length);
                            runOnUiThread(()->{
                                if(link==l&&view!=null&&playing){view.setImageBitmap(frame);latency="Trama de ida y vuelta · "+elapsed+" ms";subtitle.setText(latency);}
                                drawing.set(false);
                            });
                        }
                    }else if(!playing)mute();
                }
            }catch(Exception e){
                if(link!=l)break;
                online=false;commands.clear();mute();l.close();
                if(++retries>6){runOnUiThread(()->{if(l==link){reset();toast("Vuelve a generar el QR en la PC");}});break;}
                runOnUiThread(()->{if(l==link){status="Reconectando…";subtitle.setText(status);}});
                SystemClock.sleep(1400);
            }
        }
        mute();l.close();
    }
    synchronized void mute(){if(track!=null){track.release();track=null;}}
    synchronized void audio(byte[] buf){
        if(buf.length==0)return;
        try{
            if(track==null){
                int n=AudioTrack.getMinBufferSize(48000,AudioFormat.CHANNEL_OUT_STEREO,AudioFormat.ENCODING_PCM_16BIT);
                track=new AudioTrack(AudioManager.STREAM_MUSIC,48000,AudioFormat.CHANNEL_OUT_STEREO,AudioFormat.ENCODING_PCM_16BIT,Math.max(48000,n),AudioTrack.MODE_STREAM);
                track.play();
            }
            track.write(buf,0,buf.length,AudioTrack.WRITE_NON_BLOCKING);
        }catch(Exception e){mute();}
    }
}
