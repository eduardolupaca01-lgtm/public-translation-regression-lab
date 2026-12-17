package main

import (
    "bytes"
    "encoding/binary"
    "errors"
    "strings"
    "testing"
)

func softpalPatchFixture() ([]byte,[]byte,[]byte,[]uint32) {
    // First, a miniature authentic-index style source table.
    source:=make([]byte,16)
    copy(source[:12],"_TEXT_LIST__")
    binary.LittleEndian.PutUint32(source[12:16],2)
    for i,s:=range []string{"Original 1","Original 2"}{
        b:=make([]byte,4)
        binary.LittleEndian.PutUint32(b,uint32(i))
        source=append(source,b...)
        source=append(source,[]byte(s)...)
        source=append(source,0)
    }
    offset:=make([]uint32,0,3)
    for _,s:=range []string{"Good evening.","Open the <br> door.","Quit now!"}{
        offset=append(offset,uint32(len(source)))
        source=append(source,0,0,0,0)
        source=append(source,[]byte(s)...)
        source=append(source,0)
    }
    original:=make([]byte,64)
    copy(original[:4],"Sv20")
    modified:=append([]byte(nil),original...)
    for i,p:=range []int{16,24,40}{
        binary.LittleEndian.PutUint32(original[p:p+4],uint32(i+1))
        binary.LittleEndian.PutUint32(modified[p:p+4],offset[i])
    }
    return original,modified,source,offset
}
func TestSoftpalRelocationIsExact(t *testing.T){
    old,patch,text,positions:=softpalPatchFixture()
    plan,err:=softpalPlanRelocation(old,patch,text)
    if err!=nil||len(plan.Refs)!=3||len(plan.Entries)!=3{
        t.Fatalf("relocation rejected: %v %+v",err,plan)
    }
    for i,v:=range positions {
        if plan.Entries[i].Offset!=v {t.Fatalf("wrong offset at %d",i)}
    }
    scripts,texts,n,err:=softpalComposeSpanish(patch,text,plan,map[int]string{
        0:"Buenas noches.",
        1:"Abre la <br> puerta.",
        2:"Salir <font> ahora!", // invalid new markup must preserve original
    })
    if err!=nil||n!=2{t.Fatalf("compose failure: %v, translated=%d",err,n)}
    if !bytes.Equal(texts[:len(text)],text) {t.Fatal("old text table rewritten")}
    if binary.LittleEndian.Uint32(scripts[40:44])!=positions[2]{
        t.Fatal("invalid candidate must preserve English pointer")
    }
    for _,p:=range []int{16,24}{
        if binary.LittleEndian.Uint32(scripts[p:p+4])<uint32(len(text)){
            t.Fatal("translated pointer does not address appended Spanish text")
        }
    }
    // Exact output - only the two indexed operands may differ.
    for i:=range patch {
        if i>=16&&i<20 || i>=24&&i<28 {continue}
        if scripts[i]!=patch[i] {t.Fatalf("unexpected script edit at %d",i)}
    }
}
func TestSoftpalNoPartialOrWrongLabels(t *testing.T) {
    orig,patched,text,_:=softpalPatchFixture()
    plan,err:=softpalPlanRelocation(orig,patched,text)
    if err!=nil{t.Fatal(err)}
    if _,_,_,err:=softpalComposeSpanish(patched,text,plan,map[int]string{
        1:"Nueva frase sin salto.",
    });!errors.Is(err,softpalUnsafePatch){t.Fatalf("lost original markup should reject: %v",err)}
    // Unverified bytecode must be refused.
    broken:=append([]byte(nil),patched...)
    broken[52]=0x34
    if _,e:=softpalPlanRelocation(orig,broken,text);!errors.Is(e,softpalUnsafePatch){
        t.Fatalf("unverified script bytes accepted: %v",e)
    }
    missing:=append([]byte(nil),patched...)
    binary.LittleEndian.PutUint32(missing[24:28],0)
    if _,e:=softpalPlanRelocation(orig,missing,text);!errors.Is(e,softpalUnsafePatch){
        t.Fatalf("missing relocated entry accepted: %v",e)
    }
}
func TestSoftpalSpanishCharacters(t *testing.T){
    normalized,ok:=softpalAsciiSpanish("¡Qué ilusión, niña! ¿Sí?")
    if !ok||normalized!="Que ilusion, nina! Si?" {
        t.Fatalf("unsafe Spanish encoding: %q, %v",normalized,ok)
    }
    if _,ok:=softpalSafeSpanish([]byte("Bonjour"),"Éxito 😀");ok {
        t.Fatal("unsupported glyph accepted")
    }
    original:=[]byte("Open the <br> door.")
    if _,ok:=softpalSafeSpanish(original,"Abre la puerta.");ok {
        t.Fatal("lost SoftPAL line break accepted")
    }
    result,ok:=softpalSafeSpanish(original,"Abre la <br> puerta.")
    if !ok||!strings.Contains(result,"<br>"){t.Fatal("line break not preserved")}
}

func TestSoftpalCP932MusicSymbolIsPreserved(t *testing.T){
    source:=[]byte("Do it!\x81\xf4 Come here!\x81\xf4")
    translated,ok:=softpalSafeSpanish(source,"Hazlo!♪ Ven aqui!♪")
    if !ok {
        t.Fatal("legitimate native musical marks should be retained")
    }
    if translated!="Hazlo!\x81\xf4 Ven aqui!\x81\xf4"{
        t.Fatalf("SoftPAL music symbol bytes were not preserved: %x",translated)
    }
    if _,ok:=softpalSafeSpanish(source,"Hazlo! Ven aqui!");ok{
        t.Fatal("translation dropped a native musical note")
    }
    if _,ok:=softpalSafeSpanish([]byte("Name\x81\x79Alice\x81\x7a"),"Nombre Alice");ok{
        t.Fatal("speaker control cannot be translated")
    }
}
