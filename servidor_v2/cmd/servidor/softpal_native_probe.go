package main

// SoftPAL diagnostic: verify what the *selected game folder* actually contains.
// This is strictly read-only. The receipt count alone cannot prove that the
// scenario bytecode references the translated records, or even that the files
// archived for support are from the same installed game.
import (
    "bytes"
    "crypto/sha256"
    "encoding/binary"
    "encoding/hex"
    "fmt"
    "path/filepath"
    "strings"
)

func softpalInstallationID(root string) string {
    absolute,e:=filepath.Abs(root)
    if e!=nil{return "no-disponible"}
    canonical,e:=filepath.EvalSymlinks(absolute)
    if e!=nil{return "no-disponible"}
    sum:=sha256.Sum256([]byte(strings.ToLower(canonical)))
    return hex.EncodeToString(sum[:])[:12]
}

func softpalReadNativeRecord(table []byte, offset uint32)([]byte,bool){
    at:=uint64(offset)
    if at+5>uint64(len(table)) {return nil,false}
    start:=int(at)
    if binary.LittleEndian.Uint32(table[start:start+4])!=0{return nil,false}
    rest:=table[start+4:]
    end:=bytes.IndexByte(rest,0)
    if end<1||end>8192{return nil,false}
    return rest[:end],true
}

func softpalProbePointers(plan softpalRelocation, script, table []byte, bounded ...bool)(int,string,string,bool){
    if len(plan.Refs)==0||len(plan.Refs)!=len(plan.Entries){
        return 0,"sin-referencias","sin-referencias",false
    }
    status:=[2]string{"no-disponible","no-disponible"}
    modified:=0
    for _,ref:=range plan.Refs{
        if ref.At<0||ref.At+4>len(script)||ref.Entry<0||ref.Entry>=len(plan.Entries){
            return modified,status[0],status[1],false
        }
        ptr:=binary.LittleEndian.Uint32(script[ref.At:ref.At+4])
        word,ok:=softpalReadNativeRecord(table,ptr)
        if !ok{return modified,status[0],status[1],false}
        original:=plan.Entries[ref.Entry]
        label:="ingles-original"
        if ptr!=original.Offset{
            if bytes.Equal(word,original.Source){
                label="puntero-cambiado-texto-original"
            }else{
                label="puntero-cambiado-texto-nuevo"
            }
            modified++
        }else if !bytes.Equal(word,original.Source){
            if len(bounded)==0||!bounded[0]||len(word)!=len(original.Source){
                return modified,status[0],status[1],false
            }
            label="texto-nuevo-mismo-puntero"
            modified++
        }
        if ref.Entry<2{status[ref.Entry]=label}
    }
    return modified,status[0],status[1],true
}

func softpalNativeReport(root string)string{
    id:=softpalInstallationID(root)
    rc,e:=softpalReadReceipt(root)
    if e!=nil{return fmt.Sprintf("[IA_SOFTPAL_LECTURA_NATIVA] copia=%s recibo=no-verificado",id)}
    original,script,table,e:=softpalReadSource(root)
    if e!=nil{return fmt.Sprintf("[IA_SOFTPAL_LECTURA_NATIVA] copia=%s archivos=no-legibles",id)}
    scriptState:="ajeno"
    textState:="ajeno"
    if softpalHash(script)==rc.NewScript {scriptState="recibo"}
    if softpalHash(table)==rc.NewText {textState="recibo"}
    if rc.State=="installed"&&rc.NewScript!=rc.OriginalScript&&softpalHash(script)==rc.OriginalScript {
        scriptState="original-no-parcheado"
    }
    if rc.State=="installed"&&rc.NewText!=rc.OriginalText&&softpalHash(table)==rc.OriginalText {
        textState="original-no-parcheado"
    }
    prefix:=fmt.Sprintf("[IA_SOFTPAL_LECTURA_NATIVA] copia=%s recibo=%s declaradas=%d script=%s texto=%s",
        id,rc.State,rc.Translated,scriptState,textState)
    if scriptState!="recibo"||textState!="recibo" {
        return prefix+" resultado=ARCHIVOS_NO_COINCIDEN"
    }
    backup:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"backup")
    origScript,e1:=softpalReadRegular(filepath.Join(backup,"script.src.original"),softpalMaxScript)
    origText,e2:=softpalReadRegular(filepath.Join(backup,"TEXT.DAT.original"),softpalMaxText)
    if e1!=nil||e2!=nil||softpalHash(origScript)!=rc.OriginalScript||
        softpalHash(origText)!=rc.OriginalText{
        return prefix+" resultado=RESPALDO_NO_VERIFICADO"
    }
    plan,e:=softpalPlanRelocation(original,origScript,origText)
    if e!=nil{return prefix+" resultado=REUBICACION_NO_VERIFICADA"}
    bounded:=rc.PatchPolicy=="bounded-inplace-v1"
    if bounded&&(len(table)!=len(origText)||!bytes.Equal(script,origScript)){
        return prefix+" resultado=POLITICA_NATIVA_INVALIDA"
    }
    n,first,second,valid:=softpalProbePointers(plan,script,table,bounded)
    if !valid{return prefix+" resultado=PUNTEROS_INVALIDOS"}
    result:="COINCIDE"
    if n!=rc.Translated{result="CONTADOR_NO_COINCIDE"}
    pointers:=n
    if bounded{pointers=0}
    return fmt.Sprintf("%s politica=%s textos_modificados=%d punteros_modificados=%d primera=%s segunda=%s resultado=%s",
        prefix,rc.PatchPolicy,n,pointers,first,second,result)
}
