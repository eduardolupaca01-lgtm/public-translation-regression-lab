package main

import (
    "testing"
)

func TestSoftpalNativeProbeDistinguishesEnglishAndInstalledSpanish(t *testing.T){
    original,english,table,_:=softpalPatchFixture()
    plan,e:=softpalPlanRelocation(original,english,table)
    if e!=nil{t.Fatal(e)}
    n,first,second,ok:=softpalProbePointers(plan,english,table)
    if !ok||n!=0||first!="ingles-original"||second!="ingles-original"{
        t.Fatalf("unmodified English game was mistaken for translated: n=%d first=%s second=%s valid=%v",n,first,second,ok)
    }
    spanish,newTable,translated,e:=softpalComposeSpanish(english,table,plan,map[int]string{
        0:"Buenas noches.",
        1:"Abre la <br> puerta.",
    })
    if e!=nil||translated!=2{t.Fatalf("translation fixture invalid: %v %d",e,translated)}
    n,first,second,ok=softpalProbePointers(plan,spanish,newTable)
    if !ok||n!=2||first!="puntero-cambiado-texto-nuevo"||
        second!="puntero-cambiado-texto-nuevo"{
        t.Fatalf("did not detect native Spanish references: n=%d first=%s second=%s valid=%v",n,first,second,ok)
    }
    // A valid receipt and file hash cannot substitute for pointer validation.
    tampered:=append([]byte(nil),spanish...)
    copy(tampered[24:28],[]byte{0xff,0xff,0xff,0xff})
    _,_,_,ok=softpalProbePointers(plan,tampered,newTable)
    if ok{t.Fatal("invalid native SoftPAL text pointer escaped verification")}
}

func TestSoftpalNativeProbeRejectsTruncatedText(t *testing.T){
    _,english,table,_:=softpalPatchFixture()
    source,_,_,_:=softpalPatchFixture()
    plan,e:=softpalPlanRelocation(source,english,table)
    if e!=nil{t.Fatal(e)}
    _,_,_,ok:=softpalProbePointers(plan,english,table[:len(table)-3])
    if ok{t.Fatal("truncated native text was marked valid")}
}

func TestSoftpalNativeProbeBoundedRecordsHaveUnchangedPointers(t *testing.T){
    original,english,table,_:=softpalPatchFixture()
    plan,e:=softpalPlanRelocation(original,english,table)
    if e!=nil{t.Fatal(e)}
    copyTable:=append([]byte(nil),table...)
    record:=plan.Entries[0]
    at:=int(record.Offset)+4
    copy(copyTable[at:at+len(record.Source)],[]byte("Hola"))
    n,first,_,ok:=softpalProbePointers(plan,english,copyTable,true)
    if !ok||n!=1||first!="texto-nuevo-mismo-puntero"{t.Fatalf("bounded record not counted: %d %s %v",n,first,ok)}
    _,_,_,ok=softpalProbePointers(plan,english,copyTable)
    if ok{t.Fatal("unlabelled in-place change accepted")}
}
