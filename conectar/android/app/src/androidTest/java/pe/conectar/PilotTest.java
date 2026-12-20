package pe.conectar;

import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.util.Base64;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;
public class PilotTest extends Instrumentation {
    private Bundle args;
    public void onCreate(Bundle b){super.onCreate(b);args=b;start();}
    private static void check(boolean ok) throws Exception {if(!ok)throw new Exception("bad response");}
    public void onStart(){
        Bundle result=new Bundle();
        try{
            Intent intent=new Intent(getTargetContext(),Home.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            Home home=(Home)startActivitySync(intent);
            waitForIdleSync();
            check(home!=null && home.getWindow().getDecorView().isShown());
            // Blank, pre-pairing UI on a fresh emulator. Never record a session or a QR.
            runOnMainSync(()->{
                android.view.View view=home.findViewById(android.R.id.content);
                android.graphics.Bitmap image=android.graphics.Bitmap.createBitmap(view.getWidth(),view.getHeight(),android.graphics.Bitmap.Config.ARGB_8888);
                view.draw(new android.graphics.Canvas(image));
                try(java.io.OutputStream file=home.openFileOutput("inicio.png",0)){
                    image.compress(android.graphics.Bitmap.CompressFormat.PNG,100,file);
                }catch(Exception e){throw new AssertionError(e);}
            });
            String qr=new String(Base64.decode(args.getString("pilot"),Base64.DEFAULT),StandardCharsets.UTF_8);
            JSONObject tampered=new JSONObject(qr).put("pin",new String(new char[64]).replace((char)0,'0'));
            boolean blocked=false;
            try(Link invalid=new Link(tampered.toString())){invalid.open();}catch(Exception e){blocked=true;}
            check(blocked);
            try(Link l=new Link(qr)){
                check("demo".equals(l.open().getString("engine")));
                check(l.exchange(new JSONObject().put("op","start")).getBoolean("ok"));
                check(l.exchange(new JSONObject().put("op","frame")).getString("jpeg").length()>100);
                check(l.exchange(new JSONObject().put("op","input").put("key","f10")).getBoolean("ok"));
                l.close();
                check("demo".equals(l.open().getString("engine")));
                check(l.exchange(new JSONObject().put("op","status")).getString("diag").equals("f10"));
                check(l.exchange(new JSONObject().put("op","close")).getBoolean("ok"));
                String backup=l.exchange(new JSONObject().put("op","export")).getString("data");
                check(l.exchange(new JSONObject().put("op","import").put("data",backup)).has("notice"));
            }
            result.putString("result","PILOT_ANDROID_OK");finish(-1,result);
        }catch(Throwable e){
            result.putString("result","FAILED "+android.util.Log.getStackTraceString(e));finish(0,result);
        }
    }
}
