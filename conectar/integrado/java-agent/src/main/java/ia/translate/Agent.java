package ia.translate;

import java.lang.instrument.*;
import java.security.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.objectweb.asm.*;

/** Only the verified game renderer; no game bytecode or files are written to disk. */
public final class Agent {
    static final String GLYPH="com/badlogic/gdx/graphics/g2d/GlyphLayout";
    static final String LABEL="com/badlogic/gdx/scenes/scene2d/ui/Label";
    static final String PREFIX="(Lcom/badlogic/gdx/graphics/g2d/BitmapFont;Ljava/lang/CharSequence;IILcom/badlogic/gdx/graphics/Color;FIZ";
    static final String TYPING="com/github/tommyettinger/textra/TypingLabel";
    static final String TEXTRA="com/github/tommyettinger/textra/TextraLabel";
    static final String DRAW="(Lcom/badlogic/gdx/graphics/g2d/Batch;F)V";
    static final String SET_LABEL="(Ljava/lang/CharSequence;)V";
    public static void premain(String options, Instrumentation inst) {
        try {
            String env=System.getenv("IA_JAVA_SESSION");
            if(env==null)return;
            Path dir=Paths.get(env).toRealPath();
            if(!Files.isRegularFile(dir.resolve("ia-session-v3")))return;
            final Map<String,Witness> expected=new HashMap<>();
            for(String row:Files.readAllLines(dir.resolve("java-manifest"),StandardCharsets.US_ASCII)){
                String[] fields=row.split("\t",-1);
                if(fields.length!=3||(!GLYPH.equals(fields[0])&&!LABEL.equals(fields[0])&&!TYPING.equals(fields[0])&&!TEXTRA.equals(fields[0]))||!fields[2].matches("[0-9a-f]{64}"))return;
                Path file=Paths.get(new String(Base64.getDecoder().decode(fields[1]),StandardCharsets.UTF_8)).toRealPath();
                if(expected.put(fields[0],new Witness(file,fields[2]))!=null)return;
            }
            if(!expected.containsKey(GLYPH))return;
            Bridge.init(dir);
            inst.addTransformer(new ClassFileTransformer(){
                @Override public byte[] transform(ClassLoader loader,String name,Class<?> cls,ProtectionDomain domain,byte[] bytes) {
                    Witness witness=expected.get(name);
                    if(witness==null||loader==null||cls!=null)return null;
                    try{
                        if(domain==null||domain.getCodeSource()==null||!witness.path.equals(Paths.get(domain.getCodeSource().getLocation().toURI()).toRealPath())||!witness.sha.equals(sha(bytes))){
                            Bridge.note("bridge-error","JAVA_HUELLA_CLASE_DISTINTA");return null;
                        }
                        if(Class.forName("ia.translate.Bridge",false,loader)!=Bridge.class){Bridge.note("bridge-error","JAVA_CLASSLOADER_NO_COMPATIBLE");return null;}
                        byte[] changed=change(name,bytes);
                        if(changed==null){Bridge.note("bridge-error","JAVA_CONTRATO_"+name.substring(name.lastIndexOf('/')+1)+"_NO_COMPATIBLE");return null;}
                        Bridge.hook(name);
                        return changed;
                    }catch(Throwable ex){Bridge.note("bridge-error","JAVA_TRANSFORM_"+ex.getClass().getSimpleName());return null;}
                }
            });
        }catch(Throwable ignored){/* preserve the game on unsupported JVMs */}
    }
    static final class Witness {
        final Path path; final String sha;
        Witness(Path p,String s){path=p;sha=s;}
    }
    static String sha(byte[] b)throws Exception{
        StringBuilder s=new StringBuilder();
        for(byte v:MessageDigest.getInstance("SHA-256").digest(b))s.append(String.format(Locale.ROOT,"%02x",v&255));
        return s.toString();
    }
    static byte[] change(final String name,byte[] original){
        ClassReader reader=new ClassReader(original);
        if(TYPING.equals(name)||TEXTRA.equals(name))return changeTextra(name,reader);
        final String[] selected={null};
        reader.accept(new ClassVisitor(Opcodes.ASM9){
            @Override public MethodVisitor visitMethod(int access,String method,String desc,String sig,String[] ex) {
                if((access&(Opcodes.ACC_STATIC|Opcodes.ACC_ABSTRACT|Opcodes.ACC_NATIVE))!=0)return null;
                boolean match=GLYPH.equals(name)?method.equals("setText")&&desc.startsWith(PREFIX)&&desc.endsWith(")V"):
                    method.equals("draw")&&desc.equals(DRAW);
                // New libGDX versions add a Justify argument; use the innermost full-range overload.
                if(match&&(selected[0]==null||Type.getArgumentTypes(desc).length>Type.getArgumentTypes(selected[0]).length))selected[0]=desc;
                return null;
            }
        },ClassReader.SKIP_CODE|ClassReader.SKIP_DEBUG|ClassReader.SKIP_FRAMES);
        if(selected[0]==null)return null;
        ClassWriter writer=new ClassWriter(reader,ClassWriter.COMPUTE_MAXS);
        reader.accept(new ClassVisitor(Opcodes.ASM9,writer){
            @Override public MethodVisitor visitMethod(int access,String method,String desc,String sig,String[] ex){
                MethodVisitor v=super.visitMethod(access,method,desc,sig,ex);
                if((access&(Opcodes.ACC_STATIC|Opcodes.ACC_ABSTRACT|Opcodes.ACC_NATIVE))!=0)return v;
                boolean preload=LABEL.equals(name)&&method.equals("setText")&&desc.equals(SET_LABEL);
                if(!preload&&(!selected[0].equals(desc)||!(GLYPH.equals(name)?method.equals("setText"):method.equals("draw"))))return v;
                return new MethodVisitor(Opcodes.ASM9,v){
                    @Override public void visitCode(){
                        super.visitCode();
                        if(GLYPH.equals(name)){
                            // Replace the argument only before native measuring/wrapping.
                            mv.visitVarInsn(Opcodes.ALOAD,2);mv.visitVarInsn(Opcodes.ILOAD,3);mv.visitVarInsn(Opcodes.ILOAD,4);
                            mv.visitMethodInsn(Opcodes.INVOKESTATIC,"ia/translate/Bridge","render","(Ljava/lang/CharSequence;II)Ljava/lang/CharSequence;",false);
                            mv.visitInsn(Opcodes.DUP);mv.visitVarInsn(Opcodes.ALOAD,2);mv.visitVarInsn(Opcodes.ILOAD,4);
                            mv.visitMethodInsn(Opcodes.INVOKESTATIC,"ia/translate/Bridge","end","(Ljava/lang/CharSequence;Ljava/lang/CharSequence;I)I",false);
                            mv.visitVarInsn(Opcodes.ISTORE,4);mv.visitVarInsn(Opcodes.ASTORE,2);
                        }else if(preload){
                            mv.visitVarInsn(Opcodes.ALOAD,1);
                            mv.visitMethodInsn(Opcodes.INVOKESTATIC,"ia/translate/Bridge","preload","(Ljava/lang/CharSequence;)V",false);
                        }else{
                            mv.visitVarInsn(Opcodes.ALOAD,0);
                            mv.visitVarInsn(Opcodes.FLOAD,2);
                            mv.visitMethodInsn(Opcodes.INVOKESTATIC,"ia/translate/Bridge","refreshLabel","(Ljava/lang/Object;F)V",false);
                        }
                    }
                };
            }
        },0);
        return writer.toByteArray();
    }
    static byte[] changeTextra(final String name,ClassReader reader){
        final boolean typing=TYPING.equals(name);
        final Set<String> found=new HashSet<>();
        final String set=typing?"(Ljava/lang/String;ZZ)V":"(Ljava/lang/String;)V";
        final String restart="(Ljava/lang/CharSequence;)V";
        reader.accept(new ClassVisitor(Opcodes.ASM9){
            @Override public MethodVisitor visitMethod(int access,String method,String desc,String sig,String[] ex){
                if((access&(Opcodes.ACC_STATIC|Opcodes.ACC_ABSTRACT|Opcodes.ACC_NATIVE))==0){
                    if(method.equals("setText")&&desc.equals(set))found.add("set");
                    if(method.equals("draw")&&desc.equals(DRAW))found.add("draw");
                    if(typing&&method.equals("restart")&&desc.equals(restart))found.add("restart");
                }
                return null;
            }
        },ClassReader.SKIP_CODE|ClassReader.SKIP_DEBUG|ClassReader.SKIP_FRAMES);
        if(!found.contains("set")||!found.contains("draw")||(typing&&!found.contains("restart")))return null;
        ClassWriter writer=new ClassWriter(reader,ClassWriter.COMPUTE_MAXS);
        reader.accept(new ClassVisitor(Opcodes.ASM9,writer){
            @Override public MethodVisitor visitMethod(int access,String method,String desc,String sig,String[] ex){
                MethodVisitor v=super.visitMethod(access,method,desc,sig,ex);
                if((access&(Opcodes.ACC_STATIC|Opcodes.ACC_ABSTRACT|Opcodes.ACC_NATIVE))!=0)return v;
                final boolean setter=method.equals("setText")&&desc.equals(set);
                final boolean drawing=method.equals("draw")&&desc.equals(DRAW);
                final boolean restarting=typing&&method.equals("restart")&&desc.equals(restart);
                if(!setter&&!drawing&&!restarting)return v;
                return new MethodVisitor(Opcodes.ASM9,v){
                    @Override public void visitCode(){
                        super.visitCode();
                        mv.visitVarInsn(Opcodes.ALOAD,0);
                        if(setter){
                            mv.visitVarInsn(Opcodes.ALOAD,1);
                            if(typing)mv.visitVarInsn(Opcodes.ILOAD,2);else mv.visitInsn(Opcodes.ICONST_1);
                            mv.visitInsn(typing?Opcodes.ICONST_1:Opcodes.ICONST_0);
                            mv.visitMethodInsn(Opcodes.INVOKESTATIC,"ia/translate/Bridge","textraSet","(Ljava/lang/Object;Ljava/lang/String;ZZ)Ljava/lang/String;",false);
                            mv.visitVarInsn(Opcodes.ASTORE,1);
                        }else if(restarting){
                            mv.visitVarInsn(Opcodes.ALOAD,1);
                            mv.visitMethodInsn(Opcodes.INVOKESTATIC,"ia/translate/Bridge","textraRestart","(Ljava/lang/Object;Ljava/lang/CharSequence;)Ljava/lang/CharSequence;",false);
                            mv.visitVarInsn(Opcodes.ASTORE,1);
                        }else{
                            mv.visitInsn(typing?Opcodes.ICONST_1:Opcodes.ICONST_0);
                            mv.visitVarInsn(Opcodes.FLOAD,2);
                            mv.visitMethodInsn(Opcodes.INVOKESTATIC,"ia/translate/Bridge","textraDraw","(Ljava/lang/Object;ZF)V",false);
                        }
                    }
                };
            }
        },0);
        return writer.toByteArray();
    }

}

