package ia.translate;

import java.io.*;
import java.lang.management.ManagementFactory;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

/** Translates data presented by libGDX, not game state or editable inputs. */
public final class Bridge {
    static final Map<String,Row> rows=new ConcurrentHashMap<>();
    static final Map<Integer,Row> byId=new ConcurrentHashMap<>();
    static final Map<Object,Extra> extras=Collections.synchronizedMap(new WeakHashMap<Object,Extra>());
    static final ThreadLocal<Boolean> applying=new ThreadLocal<>();
    static final AtomicInteger extraVisible=new AtomicInteger(),extraApplied=new AtomicInteger(),typingApplied=new AtomicInteger(),extraLate=new AtomicInteger();
    static final AtomicLong nextWait=new AtomicLong();
    static final Map<Class<?>,ExtraMethods> extraMethods=new ConcurrentHashMap<>();
    static class Extra {
        final String src; final boolean typing; String applied; boolean seen; boolean waited; boolean counted;
        Extra(String s,boolean t){src=s;typing=t;}
    }
    static class ExtraMethods {
        final Method set,restart,original,ended,skipping,paused,skip,listener,listenerSet,pause;
        final Field stored;
        ExtraMethods(Class<?> c,boolean typing)throws Exception{
            set=typing?c.getMethod("setText",String.class,boolean.class,boolean.class):c.getMethod("setText",String.class);
            restart=typing?c.getMethod("restart",CharSequence.class):null;
            original=typing?c.getMethod("getOriginalText"):null;
            ended=typing?c.getMethod("hasEnded"):null;
            skipping=typing?c.getMethod("isSkipping"):null;
            paused=typing?optional(c,"isPaused"):null;
            pause=typing?optional(c,"pause"):null;
            skip=typing?c.getMethod("skipToTheEnd",boolean.class,boolean.class):null;
            listener=typing?optional(c,"getTypingListener"):null;
            listenerSet=listener==null?null:optional(c,"setTypingListener",listener.getReturnType());
            stored=typing?null:c.getField("storedText");
        }
    }
    static Method optional(Class<?> c,String n,Class<?>... args){
        try{return c.getMethod(n,args);}catch(ReflectiveOperationException ex){return null;}
    }
    static final Map<Object,String> labels=Collections.synchronizedMap(new WeakHashMap<Object,String>());
    static final Queue<String> send=new ConcurrentLinkedQueue<>();
    static final Queue<String> foreground=new ConcurrentLinkedQueue<>();
    static final AtomicInteger seq=new AtomicInteger();
    static final AtomicBoolean ready=new AtomicBoolean();
    static final Set<String> hooks=Collections.synchronizedSet(new TreeSet<String>());
    static final Map<Class<?>,Method[]> methods=new ConcurrentHashMap<>();
    static volatile Path dir;
    static final int MAX=60000;
    static class Row {
        final int id;final String src; volatile String dst; final AtomicBoolean ack=new AtomicBoolean();final CountDownLatch answer=new CountDownLatch(1);
        Row(int i,String s){id=i;src=s;}
    }
    static void init(Path d)throws IOException {
        dir=d;note("bridge-boot","JAVA_PREMAIN");
        Thread t=new Thread(()->pump(),"IA-Traduccion-Java");t.setDaemon(true);t.start();
    }
    static void note(String key,String text){
        try{if(dir!=null)Files.write(dir.resolve(key),text.getBytes(StandardCharsets.UTF_8),StandardOpenOption.CREATE,StandardOpenOption.TRUNCATE_EXISTING);}catch(IOException ignored){}
    }
    static void hook(String cls){
        hooks.add(cls.endsWith("GlyphLayout")?"GLYPH_LAYOUT":cls.endsWith("TypingLabel")?"TYPING_LABEL":cls.endsWith("TextraLabel")?"TEXTRA_LABEL":"LABEL_REFRESH");
        note("bridge-hooks",hooks.toString());note("bridge-attach",Integer.toString(hooks.size()));
    }
    static void connected(){
        if(ready.compareAndSet(false,true)){
            String pid=ManagementFactory.getRuntimeMXBean().getName().split("@",2)[0];
            if(pid.matches("[0-9]+"))note("bridge-pid",pid);
            note("bridge-contract",hooks.contains("TYPING_LABEL")||hooks.contains("TEXTRA_LABEL")?"LIBGDX_TEXTRA":"LIBGDX_GLYPH_LAYOUT");
            send.add("READY\n");
        }
    }
    static boolean useful(String s){
        return (s.trim().length()>=2||s.matches("[\\p{IsHan}\\p{IsHiragana}\\p{IsKatakana}]"))&&s.length()<=2400&&s.indexOf('\0')<0&&s.matches("(?s).*\\p{L}.*")
            &&!s.matches("(?s)^(https?://|file:|[A-Za-z]:\\\\).*");
    }
    static String role(String s){
        return s.length()<=64&&!s.matches("(?s).*[.!?;。！？；\\r\\n].*")?"choice":"dialogue";
    }
    static Row request(String s){
        Row row=rows.get(s);
        if(row!=null||!useful(s)||rows.size()>=MAX)return row;
        Row fresh=new Row(seq.incrementAndGet(),s);
        row=rows.putIfAbsent(s,fresh);
        if(row!=null)return row;
        byId.put(fresh.id,fresh);
        String kind=role(s);
        foreground.add((kind.equals("dialogue")?"F":"V")+"\t"+fresh.id+"\t"+kind+"\t"+enc(s)+"\n");
        return fresh;
    }
    static boolean inputPath(){
        for(StackTraceElement f:Thread.currentThread().getStackTrace()){
            String cl=f.getClassName();
            if(cl.startsWith("com.badlogic.gdx.scenes.scene2d.ui.TextField")||cl.startsWith("com.badlogic.gdx.scenes.scene2d.ui.TextArea")||cl.equals("com.badlogic.gdx.scenes.scene2d.ui.TextInputDialog"))return true;
        }
        return false;
    }
    public static CharSequence render(CharSequence value,int start,int end){
        try{
            connected();
            if(value==null||start!=0||end!=value.length()||end<1||end>2400||inputPath())return value;
            Row row=request(value.toString());
            if(row==null||row.dst==null)return value;
            acknowledge(row);
            return row.dst;
        }catch(Throwable ignored){return value;}
    }
    public static int end(CharSequence next,CharSequence original,int originalEnd){return next==original?originalEnd:next.length();}
    public static void preload(CharSequence source){
        try{if(source!=null&&!inputPath())request(source.toString());}catch(Throwable ignored){}
    }
    public static void refreshLabel(Object label){
        try{
            if(label==null)return;
            Method[] pair=methods.get(label.getClass());if(pair==null){
                pair=new Method[]{label.getClass().getMethod("getText"),label.getClass().getMethod("invalidateHierarchy")};methods.put(label.getClass(),pair);
            }
            Object original=pair[0].invoke(label);if(original==null)return;
            String source=original.toString();Row row=request(source);
            if(row==null||row.dst==null)return;
            String key=source+"\0"+row.dst;
            if(!key.equals(labels.get(label))){
                // Invalidate the native cache just once per new translation; keep getText() intact.
                pair[1].invoke(label);labels.put(label,key);
            }
        }catch(Throwable ignored){}
    }
    static void acknowledge(Row row){
        if(row!=null&&row.ack.compareAndSet(false,true))send.add("A\t"+row.id+"\n");
    }
    static ExtraMethods access(Object label,boolean typing)throws Exception{
        ExtraMethods a=extraMethods.get(label.getClass());
        if(a==null){a=new ExtraMethods(label.getClass(),typing);extraMethods.put(label.getClass(),a);}
        return a;
    }
    static boolean active(Object label){
        // Constructors populate many labels. Only active/attached ones need immediate OPUS.
        try {
            Object stage=label.getClass().getMethod("getStage").invoke(label);
            if(stage!=null){
                Object actor=label;
                for(int i=0;actor!=null&&i<40;i++){
                    if(Boolean.FALSE.equals(actor.getClass().getMethod("isVisible").invoke(actor)))return false;
                    actor=actor.getClass().getMethod("getParent").invoke(actor);
                }
                return true;
            }
        }catch(ReflectiveOperationException ignored){}
        for(StackTraceElement frame:Thread.currentThread().getStackTrace())
            if(frame.getMethodName().equals("activate"))return true;
        return false;
    }
    static Extra state(Object label,String source,boolean typing){
        Extra prev=extras.get(label);
        if(prev!=null&&(source.equals(prev.src)||source.equals(prev.applied)))return prev;
        Extra e=new Extra(source,typing);extras.put(label,e);return e;
    }
    static Row visible(Extra e,boolean wait){
        Row row=request(e.src);
        if(row!=null&&wait&&!e.waited&&row.dst==null&&row.answer.getCount()>0){
            e.waited=true;
            // A label built earlier can now be the active scene. Promote its existing request.
            send.add("H\t"+row.id+"\n");
            long now=System.nanoTime(),until=nextWait.get();
            if(now>=until&&nextWait.compareAndSet(until,now+TimeUnit.MILLISECONDS.toNanos(700))){
                try{row.answer.await(450,TimeUnit.MILLISECONDS);}catch(InterruptedException ex){Thread.currentThread().interrupt();}
            }
        }
        return row;
    }
    public static String textraSet(Object label,String source,boolean save,boolean typing){
        // parseTokens calls setText(false,false) internally. Never translate again
        // after token offsets have been calculated.
        try{
            if(source==null||!save||Boolean.TRUE.equals(applying.get())||inputPath())return source;
            Extra e=state(label,source,typing);
            // A setter may be building an entire encounter off screen. Only use
            // a known result here; restart/draw issues the truly visible request.
            Row row=rows.get(e.src);
            if(row!=null&&row.dst!=null){e.applied=row.dst;return row.dst;}
            e.applied=null;return source;
        }catch(Throwable ignored){return source;}
    }
    public static CharSequence textraRestart(Object label,CharSequence source){
        try{
            if(source==null||Boolean.TRUE.equals(applying.get())||inputPath())return source;
            Extra e=state(label,source.toString(),true);
            Row row=active(label)?visible(e,true):rows.get(e.src);
            if(row!=null&&row.dst!=null){e.applied=row.dst;return row.dst;}
            return source;
        }catch(Throwable ignored){return source;}
    }
    public static void textraDraw(Object label,boolean typing){
        try{
            if(label==null||Boolean.TRUE.equals(applying.get())||inputPath())return;
            if(!typing){
                // Some TypingLabel builds invoke super.draw(); the typing hook owns it.
                if(optional(label.getClass(),"getOriginalText")!=null)return;
            }
            connected();
            ExtraMethods methods=access(label,typing);
            Object raw=typing?methods.original.invoke(label):methods.stored.get(label);
            if(raw==null)return;
            Extra e=state(label,raw.toString(),typing);
            if(!e.seen){e.seen=true;extraVisible.incrementAndGet();}
            Row row=visible(e,true);
            if(row==null||row.dst==null)return;
            if(!row.dst.equals(e.applied)){
                // Keep parser commands and event offsets. If an event-driven text
                // was already started, wait for its next natural restart instead
                // of replaying the event. Ordinary prose can refresh immediately.
                if(typing&&e.src.matches("(?is).*\\{(?:EVENT|VAR|IF|CALL|TRIGGER)(?:[=}]|\\s).*"))return;
                applying.set(Boolean.TRUE);
                try{
                    if(!typing)methods.set.invoke(label,row.dst);
                    else{
                        boolean ended=Boolean.TRUE.equals(methods.ended.invoke(label));
                        boolean skipping=Boolean.TRUE.equals(methods.skipping.invoke(label));
                        boolean paused=methods.paused!=null&&Boolean.TRUE.equals(methods.paused.invoke(label));
                        // Already-completed lines must not fire completion events again.
                        Object oldListener=methods.listener==null?null:methods.listener.invoke(label);
                        if((ended||skipping)&&oldListener!=null&&methods.listenerSet==null)return;
                        if((ended||skipping)&&methods.listenerSet!=null)methods.listenerSet.invoke(label,new Object[]{null});
                        try{
                            methods.restart.invoke(label,row.dst);
                            if(ended||skipping)methods.skip.invoke(label,true,false);
                            else if(paused&&methods.pause!=null)methods.pause.invoke(label);
                        }finally{
                            if((ended||skipping)&&methods.listenerSet!=null)methods.listenerSet.invoke(label,oldListener);
                        }
                    }
                    e.applied=row.dst;extraLate.incrementAndGet();
                }finally{applying.remove();}
            }
            // Count the native translated label once per source, at draw (not measurement).
            if(row.dst.equals(e.applied)){
                if(!e.counted){e.counted=true;extraApplied.incrementAndGet();if(typing)typingApplied.incrementAndGet();}
                acknowledge(row);
            }
        }catch(Throwable ignored){}
    }
    static String enc(String t){return Base64.getEncoder().encodeToString(t.getBytes(StandardCharsets.UTF_8));}
    static String dec(String t){return new String(Base64.getDecoder().decode(t),StandardCharsets.UTF_8);}
    static void answer(String line){
        try{
            if(line.endsWith("\r"))line=line.substring(0,line.length()-1);
            String[] a=line.split("\t",-1);if(a.length!=3)return;
            Row r=byId.get(Integer.parseInt(a[0]));if(r==null||!r.src.equals(dec(a[1])))return;
            String dst=dec(a[2]);
            if(!dst.equals(r.src)&&!dst.trim().isEmpty()&&dst.length()<=4800&&dst.indexOf('\0')<0)r.dst=dst;
            r.answer.countDown();
        }catch(RuntimeException ignored){}
    }
    static void flush(Queue<String> queue,String file){
        StringBuilder buf=new StringBuilder();String row;
        while(buf.length()<256*1024&&(row=queue.poll())!=null)buf.append(row);
        if(buf.length()>0){
            try{Files.write(dir.resolve(file),buf.toString().getBytes(StandardCharsets.US_ASCII),StandardOpenOption.CREATE,StandardOpenOption.APPEND);}
            catch(IOException ex){queue.add(buf.toString());}
        }
    }
    static void pump(){
        long at=0,lastStats=0;String carry="";
        while(dir!=null&&Files.isRegularFile(dir.resolve("ia-session-v3"))){
            try{
                long now=System.nanoTime();
                if(now-lastStats>TimeUnit.MILLISECONDS.toNanos(500)){
                    send.add("TEXTRA\t"+extraVisible.get()+"\t"+extraApplied.get()+"\t"+typingApplied.get()+"\t"+extraLate.get()+"\n");lastStats=now;
                }
                flush(foreground,"foreground-requests");
                flush(send,"requests");
                Path path=dir.resolve("answers");
                if(Files.isRegularFile(path)){
                    try(RandomAccessFile in=new RandomAccessFile(path.toFile(),"r")){
                        if(at<=in.length()){
                            in.seek(at);byte[] block=new byte[(int)Math.min(262144,in.length()-at)];in.readFully(block);at+=block.length;
                            String[] lines=(carry+new String(block,StandardCharsets.US_ASCII)).split("\n",-1);
                            carry=lines[lines.length-1];if(carry.length()>20000)carry="";
                            for(int i=0;i<lines.length-1;i++)answer(lines[i]);
                        }
                    }
                }
                Thread.sleep(55);
            }catch(InterruptedException ex){return;}catch(Exception ignored){try{Thread.sleep(150);}catch(InterruptedException e){return;}}
        }
    }
}

