"""Neutral fixtures: real JVM/protocol, exact libGDX render signatures, no game assets."""
import argparse,base64,hashlib,json,os,shutil,subprocess,tempfile,time,zipfile
from pathlib import Path
from java_probe import inspect_game,manifest,catalog,GLYPH,LABEL,TYPING,TEXTRA
SOURCES={
'com/badlogic/gdx/graphics/Color.java':'package com.badlogic.gdx.graphics; public class Color { public float a=1; }',
'com/badlogic/gdx/graphics/g2d/BitmapFont.java':'package com.badlogic.gdx.graphics.g2d; public class BitmapFont {}',
'com/badlogic/gdx/graphics/g2d/Batch.java':'package com.badlogic.gdx.graphics.g2d; public interface Batch {}',
'com/badlogic/gdx/graphics/g2d/GlyphLayout.java':'''package com.badlogic.gdx.graphics.g2d;
import com.badlogic.gdx.graphics.Color;
public class GlyphLayout {
 public String rendered=""; public int endSeen;
 public void setText(BitmapFont f,CharSequence s){setText(f,s,0,s.length(),null,0,0,true,null);}
 public void setText(BitmapFont f,CharSequence s,int start,int end,Color c,float w,int align,boolean wrap,String truncate){
  rendered=s.subSequence(start,end).toString();endSeen=end;
 }
}''',
'com/badlogic/gdx/scenes/scene2d/ui/Label.java':'''package com.badlogic.gdx.scenes.scene2d.ui;
import com.badlogic.gdx.graphics.g2d.*;
public class Label {
 private String value; public final GlyphLayout layout=new GlyphLayout();boolean dirty=true;
 public Label(String v){value=v;}
 public CharSequence getText(){return value;}
 public void setText(CharSequence v){value=v.toString();dirty=true;}
 public void invalidateHierarchy(){dirty=true;}
 public void draw(Batch b,float a){if(dirty){layout.setText(new BitmapFont(),value);dirty=false;}}
}''',
 'com/badlogic/gdx/scenes/scene2d/ui/TextButton.java':'''package com.badlogic.gdx.scenes.scene2d.ui;
public class TextButton { public Object getParent(){return null;} public boolean isVisible(){return true;} }''',
'com/badlogic/gdx/scenes/scene2d/ui/TextField.java':'''package com.badlogic.gdx.scenes.scene2d.ui;
import com.badlogic.gdx.graphics.g2d.*;
public class TextField {
 public static String text(){GlyphLayout g=new GlyphLayout();g.setText(new BitmapFont(),"Continue");return g.rendered;}
}''',
'com/github/tommyettinger/textra/TextraLabel.java':'''package com.github.tommyettinger.textra;
import com.badlogic.gdx.graphics.g2d.Batch;
public class TextraLabel {
 public String storedText, rendered="";
 public Object parent; public boolean visible=true;
 public final com.badlogic.gdx.graphics.Color color=new com.badlogic.gdx.graphics.Color();
 public Object getParent(){return parent;}
 public Object getStage(){return parent;}
 public boolean isVisible(){return visible;}
 public com.badlogic.gdx.graphics.Color getColor(){return color;}
 public TextraLabel(String s){storedText=s;}
 public void setText(String s){storedText=s;}
 public void draw(Batch b,float alpha){rendered=storedText;}
}''',
'com/github/tommyettinger/textra/TypingLabel.java':'''package com.github.tommyettinger.textra;
import com.badlogic.gdx.graphics.g2d.Batch;
public class TypingLabel extends TextraLabel {
 private final StringBuilder original=new StringBuilder();
 private boolean ended;
 public TypingLabel(String s){super("");setText(s,true,false);}
 public StringBuilder getOriginalText(){return original;}
 public void setText(String s,boolean save,boolean restart){
   if(save){original.setLength(0);original.append(s);}
   storedText=s;if(restart)restart(original);
 }
 public void restart(CharSequence source){String v=source.toString();original.setLength(0);original.append(v);setText(v,false,false);ended=false;}
 public boolean hasEnded(){return ended;}
 public boolean isSkipping(){return false;}
 public void skipToTheEnd(boolean ignoreEvents,boolean ignoreEffects){ended=true;}
 public void draw(Batch b,float alpha){rendered=storedText;}
}''',
'neutral/Sample.java':'''package neutral;
import javax.swing.*;
import com.badlogic.gdx.graphics.g2d.*;
import com.badlogic.gdx.scenes.scene2d.ui.*;
import com.github.tommyettinger.textra.*;
public class Sample {
 public static class MockScene {
  public boolean enabled;
  public MockScene(boolean enabled){this.enabled=enabled;}
  public boolean isActive(){return enabled;}
  public void setActive(){enabled=true;}
  public boolean isVisible(){return true;}
  public Object getParent(){return null;}
 }
 public static void main(String[] a)throws Exception {
  final Label label=new Label("Continue");
  final Label dialogue=new Label(""); dialogue.setText("The library is open; please come in.");
  final TypingLabel typing=new TypingLabel("Welcome to the library!");
  final TextraLabel extra=new TextraLabel("Fight");
  if(a.length>0&&a[0].equals("--window")){
   SwingUtilities.invokeAndWait(()->{
    JFrame f=new JFrame("JavaNativeSample");f.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
    JLabel visible=new JLabel("Continue",SwingConstants.CENTER);f.add(visible);f.setSize(480,280);f.setLocationRelativeTo(null);f.setVisible(true);f.toFront();f.requestFocus();
    new Timer(40,e->{label.draw(null,1);dialogue.draw(null,1);typing.draw(null,1);extra.draw(null,1);visible.setText(label.layout.rendered+" / "+typing.rendered+" / "+extra.rendered);}).start();
   });return;
  }
  String expected=a.length>0&&a[0].equals("original")?"Continue":"Continuar";
  // Hundreds of inactive scenes and transparent labels must not
  // enqueue hidden strings, even if the game calls their draw method.
  MockScene hidden=new MockScene(false);
  for(int i=0;i<260;i++){
    TypingLabel off=new TypingLabel("Invisible scene paragraph number "+i+".");
    off.parent=hidden;off.restart(off.getOriginalText());off.draw(null,1);
  }
  TextraLabel transparent=new TextraLabel("Transparent hidden option");
  transparent.draw(null,0);
  TextraLabel faded=new TextraLabel("Transparent actor option");
  faded.color.a=0;faded.draw(null,1);
  TextraLabel invisible=new TextraLabel("Invisible actor option");
  invisible.visible=false;invisible.draw(null,1);
  typing.parent=new MockScene(true);extra.parent=new TextButton();
  label.draw(null,1);
  for(int i=0;i<200&&!expected.equals(label.layout.rendered);i++){Thread.sleep(30);label.draw(null,1);}
  if(!expected.equals(label.layout.rendered)||!label.getText().equals("Continue"))throw new AssertionError("label="+label.layout.rendered);
  GlyphLayout direct=new GlyphLayout();direct.setText(new BitmapFont(),"Please open the door.");
  if(!expected.equals("Continue")){
   for(int i=0;i<200&&!direct.rendered.equals("Por favor, abre la puerta.");i++){Thread.sleep(30);direct.setText(new BitmapFont(),"Please open the door.");}
   if(!direct.rendered.equals("Por favor, abre la puerta.")||direct.endSeen!=direct.rendered.length())throw new AssertionError("direct="+direct.rendered);
   for(int i=0;i<200&&!dialogue.layout.rendered.equals("La biblioteca está abierta; por favor, entra.");i++){Thread.sleep(30);dialogue.draw(null,1);}
   if(!dialogue.getText().equals("The library is open; please come in.")||!dialogue.layout.rendered.equals("La biblioteca está abierta; por favor, entra."))throw new AssertionError("dialogue="+dialogue.layout.rendered);
   // Separate render path: does not call GlyphLayout at all.
   typing.skipToTheEnd(true,false);
   for(int i=0;i<160;i++){typing.draw(null,1);extra.draw(null,1);if(typing.rendered.equals("¡Bienvenido a la biblioteca!")&&extra.rendered.equals("Luchar"))break;Thread.sleep(30);}
   if(!typing.rendered.equals("¡Bienvenido a la biblioteca!")||!extra.rendered.equals("Luchar")||!typing.hasEnded())throw new AssertionError("textra="+typing.rendered+" / "+extra.rendered);
   typing.restart(typing.getOriginalText());typing.draw(null,1);
   if(!typing.rendered.equals("¡Bienvenido a la biblioteca!"))throw new AssertionError("textra restart");
   direct.setText(new BitmapFont(),"Continue",1,4,null,0,0,true,null);
   if(!direct.rendered.equals("ont")||!TextField.text().equals("Continue"))throw new AssertionError("partial/input");
  }
  Thread.sleep(150);
  System.out.println("JAVA_GLYPHS_LABEL_REFRESH_ORIGINAL_INPUTS_OK "+expected);
 }
}'''
}
def java_tool(name,args):
    tool=shutil.which(name)
    if tool:return [tool,*args]
    module={'javac':'jdk.compiler/com.sun.tools.javac.Main','jar':'jdk.jartool/sun.tools.jar.Main'}[name]
    return ['java','-m',module,*args]
def build_fixture(folder):
    src=folder/'src';out=folder/'classes';src.mkdir(parents=True,exist_ok=True);out.mkdir()
    files=[]
    for name,txt in SOURCES.items():
        p=src/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(txt,encoding='utf8');files.append(str(p))
    subprocess.run(java_tool('javac',(['--release','8'] if shutil.which('javac') else ['-source','8','-target','8'])+['-encoding','UTF-8','-d',str(out),*files]),check=True)
    jar=folder/'NeutralJava.jar'
    subprocess.run(java_tool('jar',['cfe',str(jar),'neutral.Sample','-C',str(out),'.']),check=True)
    with zipfile.ZipFile(jar,'a') as z:
        z.writestr('i18n/strings.properties','continue=Continue\nwelcome=Welcome to the library.\n')
        z.writestr('scripts/encounters.json',json.dumps([{'text':'Please open the door.','name':'Alex','id':'internal'}]))
    game=folder/'NeutralJava.exe';game.write_bytes(b'neutral')
    return game,jar
def test(agent,folder,internal=False):
    game,jar=build_fixture(folder);before=hashlib.sha256(jar.read_bytes()).hexdigest()
    profile,why=inspect_game(game);assert profile and not why,(profile,why)
    assert set(profile['verified'])=={GLYPH,LABEL,TYPING,TEXTRA}
    assert set(catalog(profile))=={('choice','Continue'),('dialogue','Welcome to the library.'),('dialogue','Please open the door.')}
    for reject in (False,True):
        side=folder/('session rejected' if reject else 'session active');side.mkdir()
        (side/'ia-session-v3').touch()
        raw=manifest(profile)
        if reject:raw=raw.replace(profile['verified'][GLYPH][1].encode(),b'0'*64)
        (side/'java-manifest').write_bytes(raw)
        if not reject:
            with (side/'java-presentation-cache').open('w',encoding='ascii') as cache:
                for src,dst in [('Continue','Continuar'),('Fight','Luchar')]:
                    cache.write(base64.b64encode(src.encode()).decode()+'\t'+base64.b64encode(dst.encode()).decode()+'\n')
        env=os.environ.copy();env['IA_JAVA_SESSION']=str(side)
        env['JAVA_TOOL_OPTIONS']='"-javaagent:'+str(agent.resolve())+'"'
        if internal:env['JAVA_TOOL_OPTIONS']+=' --add-exports=java.base/jdk.internal.org.objectweb.asm=ALL-UNNAMED'
        p=subprocess.Popen(['java','-jar',str(jar.resolve()),*(['original'] if reject else [])],cwd=folder,env=env)
        ack=set();requests=set();priorities={};offsets={}
        answers={'Continue':'Continuar','Please open the door.':'Por favor, abre la puerta.','The library is open; please come in.':'La biblioteca está abierta; por favor, entra.','Welcome to the library!':'¡Bienvenido a la biblioteca!','Fight':'Luchar'}
        try:
            t=time.monotonic()+25
            while time.monotonic()<t:
                for name in ('foreground-requests','requests'):
                    path=side/name
                    if not path.is_file():continue
                    with path.open('rb') as f:
                        f.seek(offsets.get(name,0));block=f.read()
                    for line in block.split(b'\n')[:-1]:
                        offsets[name]=offsets.get(name,0)+len(line)+1;a=line.decode('ascii').split('\t')
                        if len(a)==4 and a[0] in ('F','V','Q','B'):
                            text=base64.b64decode(a[3]).decode();requests.add(text);priorities[text]=a[0]
                            if text in answers:
                                dst=base64.b64encode(answers[text].encode()).decode()
                                with (side/'answers').open('a',encoding='ascii',newline='\r\n') as f:f.write(a[1]+'\t'+a[3]+'\t'+dst+'\n')
                        elif len(a)==2 and a[0]=='A':ack.add(a[1])
                if p.poll() is not None:
                    # ACK writer is asynchronous; wait for the output already flushed by Java.
                    break
                time.sleep(.025)
            assert p.wait(timeout=4)==0,(requests,ack,{f.name:f.read_text(encoding="utf8",errors="replace")[:2000] for f in side.iterdir() if f.is_file() and f.name.startswith("bridge-")})
            if reject:
                assert not (side/'bridge-pid').exists()
                assert (side/'bridge-error').read_text()=='JAVA_HUELLA_CLASE_DISTINTA'
            else:
                assert not any(t.startswith(('Invisible scene','Transparent hidden','Transparent actor','Invisible actor')) for t in requests), "Hidden scene polluted foreground"
                assert set(answers)<=requests and priorities['The library is open; please come in.']=='F' and priorities['Continue']=='V' and priorities['Fight']=='B' and len(ack)>=5 and (side/'bridge-pid').is_file(),(requests,ack)
                assert (side/'bridge-contract').read_text() in ('LIBGDX_GLYPH_LAYOUT','LIBGDX_TEXTRA')
                assert 'TYPING_LABEL' in (side/'bridge-hooks').read_text() and 'TEXTRA_LABEL' in (side/'bridge-hooks').read_text()
                assert 'LABEL_REFRESH' in (side/'bridge-hooks').read_text()
        finally:
            if p.poll() is None:p.kill();p.wait()
            (side/'ia-session-v3').unlink()
    assert hashlib.sha256(jar.read_bytes()).hexdigest()==before
    print('JAVA_CONTRATO_CATALOGO_HUELLA_RECHAZO_Y_ORIGINAL_INTACTO_OK',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('agent',type=Path);p.add_argument('--fixture',type=Path);p.add_argument('--internal',action='store_true');args=p.parse_args()
    if args.fixture:
        args.fixture.mkdir(parents=True,exist_ok=True);test(args.agent,args.fixture,args.internal)
    else:
        with tempfile.TemporaryDirectory(prefix='java-fixture-') as d:test(args.agent,Path(d),args.internal)

