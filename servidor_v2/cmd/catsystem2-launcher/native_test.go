package main

import (
 "encoding/binary"
 "bytes"
 "encoding/hex"
 "testing"
)

func TestCatSystem2NativeCapacity(t *testing.T){
 raw:=[]byte("Thank you for your help.\\nPlease wait.")
 result:=func(s string)[]byte{return nativeReplacement(raw,hex.EncodeToString([]byte(s)))}
 if got:=result("Gracias por tu ayuda.\\nEspera.");!bytes.Equal(got,[]byte("Gracias por tu ayuda.\\nEspera.\x00")){t.Fatalf("valid native dialogue refused: %q",got)}
 for _,s:=range []string{"Gracias por tu ayuda. Espera.","Gracias por tu ayuda.\\rEspera.","Gracias por tu ayuda.\\nEspera mucho mucho mucho mas.","Gracias por tu ayuda.\\n<cmd>","Gracias por tu ayuda.\\nEspera.\x00","Thank you for your help.\\nPlease wait."}{if result(s)!=nil{t.Fatalf("unsafe replacement accepted: %q",s)}}
}

func TestCatSystem2SceneReplacement(t *testing.T){
    makeBlob:=func(n int)[]byte{
        b:=make([]byte,16+n);copy(b,"CatScene")
        binary.LittleEndian.PutUint32(b[12:],uint32(n))
        return b
    }
    original:=makeBlob(24);translated:=makeBlob(128)
    id:=sourceID([]byte("neutral.cst"))
    entry:=sceneEntry{ID:id,Applied:5}
    r:=sceneResult{Schema:"ia-catsystem2-scene-result-v2",ID:id,SHA256:sourceID(translated),Applied:9,Size:len(translated)}
    if !validSceneBlob(original)||!acceptSceneResult(entry,r,translated){t.Fatal("longer complete scene rejected")}
    args:=sceneArguments(0x30000000,len(translated))
    if binary.LittleEndian.Uint32(args)!=0x30000008||binary.LittleEndian.Uint32(args[4:])!=uint32(len(translated)){t.Fatal("wrong native parser arguments")}
    if sceneArguments(0xfffffff0,len(translated))!=nil{t.Fatal("address wraps")}
    r.Applied=5
    if acceptSceneResult(entry,r,translated){t.Fatal("non-increasing coverage accepted")}
    r.Applied=9;translated[20]=1
    if acceptSceneResult(entry,r,translated){t.Fatal("modified buffer accepted")}
    if validSceneBlob(original[:len(original)-1]){t.Fatal("invalid scene length accepted")}
}

func TestCatSystem2VerifiedLiveLine(t *testing.T){
 raw:=[]byte("\\fnShort original.\\fn")
 out:=[]byte("\\fnUna traduccion bastante mas larga que el original.\\fn")
 r:=lineEntry{Source:sourceID(raw),Hex:hex.EncodeToString(out)}
 if actual:=verifiedLine(raw,r);!bytes.Equal(actual,append(out,0)){t.Fatal("valid long dialogue rejected")}
 for _,bad:=range []string{"\\fnTexto sin cierre", "\\fnTexto $variable\\fn","\\fnTexto\\n\\fn","\\fnTexto\x00\\fn"}{
  r.Hex=hex.EncodeToString([]byte(bad));if verifiedLine(raw,r)!=nil{t.Fatal("invalid result accepted")}
 }
 r.Hex=hex.EncodeToString(out);r.Source=sourceID([]byte("different record"))
 if verifiedLine(raw,r)!=nil{t.Fatal("wrong record accepted")}
}
