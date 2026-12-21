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
        final int id;final String src; volatile String dst; final AtomicBoolean ack=new AtomicBoolean();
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
        hooks.add(cls.endsWith("GlyphLayout")?"GLYPH_LAYOUT":"LABEL_REFRESH");
        note("bridge-hooks",hooks.toString());note("bridge-attach",Integer.toString(hooks.size()));
    }
    static void connected(){
        if(ready.compareAndSet(false,true)){
            String pid=ManagementFactory.getRuntimeMXBean().getName().split("@",2)[0];
            if(pid.matches("[0-9]+"))note("bridge-pid",pid);
            note("bridge-contract","LIBGDX_GLYPH_LAYOUT");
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
            if(row.ack.compareAndSet(false,true))send.add("A\t"+row.id+"\n");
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
    static String enc(String t){return Base64.getEncoder().encodeToString(t.getBytes(StandardCharsets.UTF_8));}
    static String dec(String t){return new String(Base64.getDecoder().decode(t),StandardCharsets.UTF_8);}
    static void answer(String line){
        try{
            if(line.endsWith("\r"))line=line.substring(0,line.length()-1);
            String[] a=line.split("\t",-1);if(a.length!=3)return;
            Row r=byId.get(Integer.parseInt(a[0]));if(r==null||!r.src.equals(dec(a[1])))return;
            String dst=dec(a[2]);
            if(dst.equals(r.src)||dst.trim().isEmpty()||dst.length()>4800||dst.indexOf('\0')>=0)return;
            r.dst=dst;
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
        long at=0;String carry="";
        while(dir!=null&&Files.isRegularFile(dir.resolve("ia-session-v3"))){
            try{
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

