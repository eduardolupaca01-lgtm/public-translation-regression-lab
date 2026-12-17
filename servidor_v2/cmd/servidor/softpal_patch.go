package main

// SoftPAL translated-scenario relinker.
//
// The engine's scenario operands address byte positions inside TEXT.DAT,
// not the apparent sequential IDs. For an existing paired English patch,
// this reader accepts only positions proven by comparing its .src against
// SCRIPT.SRC from the original PAC. No guessing or scanning every integer
// equal to a text offset is allowed.
import (
    "bytes"
    "encoding/binary"
    "errors"
    "fmt"
    "strings"
)

var softpalUnsafePatch=errors.New("IA_SOFTPAL_REUBICACION_NO_VERIFICADA")

type softpalTextEntry struct {
    Index int
    Offset uint32
    Source []byte
}
type softpalRef struct {
    At int
    Entry int
}
type softpalRelocation struct {
    SourceTableEnd uint32
    Entries []softpalTextEntry
    Refs []softpalRef
}

func softpalPlanRelocation(original, patched, looseText []byte) (softpalRelocation,error) {
    var plan softpalRelocation
    if len(original)<32||len(original)!=len(patched)||len(original)%4!=0||
        string(original[:4])!="Sv20"||string(patched[:4])!="Sv20"||
        len(looseText)<20||string(looseText[:12])!="_TEXT_LIST__" {
        return plan,softpalUnsafePatch
    }
    count:=binary.LittleEndian.Uint32(looseText[12:16])
    if count==0||count>100000{return plan,softpalUnsafePatch}
    cursor:=uint64(16)
    for i:=uint32(0);i<count;i++ {
        if cursor+5>uint64(len(looseText))||
            binary.LittleEndian.Uint32(looseText[cursor:cursor+4])!=i{
            return plan,softpalUnsafePatch
        }
        cursor+=4
        end:=bytes.IndexByte(looseText[cursor:],0)
        if end<1||end>8192 {return plan,softpalUnsafePatch}
        cursor+=uint64(end)+1
    }
    if cursor>=uint64(len(looseText))||cursor>uint64(^uint32(0)){
        return plan,softpalUnsafePatch
    }
    plan.SourceTableEnd=uint32(cursor)
    byOffset:=make(map[uint32]int)
    for cursor<uint64(len(looseText)) {
        if cursor+5>uint64(len(looseText))||binary.LittleEndian.Uint32(looseText[cursor:cursor+4])!=0 {
            return softpalRelocation{},softpalUnsafePatch
        }
        start:=cursor
        cursor+=4
        end:=bytes.IndexByte(looseText[cursor:],0)
        if end<1||end>8192 {return softpalRelocation{},softpalUnsafePatch}
        source:=append([]byte(nil),looseText[cursor:cursor+uint64(end)]...)
        cursor+=uint64(end)+1
        if cursor>uint64(^uint32(0)){return softpalRelocation{},softpalUnsafePatch}
        offset:=uint32(start)
        byOffset[offset]=len(plan.Entries)
        plan.Entries=append(plan.Entries,softpalTextEntry{
            Index:len(plan.Entries),Offset:offset,Source:source,
        })
        if len(plan.Entries)>100000{return softpalRelocation{},softpalUnsafePatch}
    }
    seen:=make([]bool,len(plan.Entries))
    for at:=0;at<len(original);at+=4{
        from:=binary.LittleEndian.Uint32(original[at:at+4])
        to:=binary.LittleEndian.Uint32(patched[at:at+4])
        if from==to{continue}
        id,exists:=byOffset[to]
        if !exists||from>=plan.SourceTableEnd||seen[id]{
            return softpalRelocation{},softpalUnsafePatch
        }
        seen[id]=true
        plan.Refs=append(plan.Refs,softpalRef{At:at,Entry:id})
    }
    if len(plan.Refs)==0||len(plan.Refs)!=len(plan.Entries){
        return softpalRelocation{},softpalUnsafePatch
    }
    return plan,nil
}

func softpalAsciiSpanish(value string) (string,bool) {
    const accented="áàäâãéèëêíìïîóòöôõúùüûñÁÀÄÂÃÉÈËÊÍÌÏÎÓÒÖÔÕÚÙÜÛÑ"
    const plain="aaaaaeeeeiiiiooooouuuunAAAAAEEEEIIIIOOOOOUUUUN"
    // The SoftPAL reference font uses Shift-JIS; only legal display bytes
    // are emitted. Untestable glyphs reject the proposed text.
    var out strings.Builder
    for _,r:=range value {
        switch r {
        case '¿','¡': continue
        case '“','”','„':out.WriteByte('"');continue
        case '‘','’':out.WriteByte('\'');continue
        case '—','–':out.WriteByte('-');continue
        case '…':out.WriteString("...");continue
        // The native SoftPAL font recognizes these Shift-JIS symbols.
        // Only these exact CP932 byte pairs are permitted in new text.
        case '♪':out.WriteString("\x81\xf4");continue
        case '？':out.WriteString("\x81\x48");continue
        case '―':out.WriteString("\x81\x5c");continue
        case '（':out.WriteString("\x81\x69");continue
        case '）':out.WriteString("\x81\x6a");continue
        case '　':out.WriteString("\x81\x40");continue
        }
        if r>=32&&r<=126 {out.WriteByte(byte(r));continue}
        found:=false
        for i,accent:=range []rune(accented) {
            if accent==r {
                if i>=len(plain){return "",false}
                out.WriteByte(plain[i])
                found=true
                break
            }
        }
        if found {continue}
        return "",false
    }
    return out.String(),true
}

func softpalTags(s string) ([]string,bool) {
    var tags []string
    for i:=0;i<len(s); {
        if s[i]=='<' {
            end:=strings.IndexByte(s[i:],'>' )
            if end<0||end>80{return nil,false}
            token:=s[i:i+end+1]
            if strings.ContainsAny(token,"\r\n\x00") {return nil,false}
            tags=append(tags,token)
            i+=end+1
        }else if s[i]=='>' {
            return nil,false
        }else {i++}
    }
    return tags,true
}

// Return the original byte-exact native symbols in encounter order.
// Unknown multibyte control data and speaker-name brackets are rejected.
func softpalNativeSymbols(source []byte) (string,bool) {
    var symbols strings.Builder
    for i:=0;i<len(source);i++ {
        current:=source[i]
        if current>=32&&current<=126 {continue}
        if current<32||i+1>=len(source) {return "",false}
        pair:=string(source[i:i+2])
        switch pair {
        case "\x81\xf4","\x81\x48","\x81\x5c",
             "\x81\x69","\x81\x6a","\x81\x40":
            symbols.WriteString(pair)
            i++
        default:return "",false
        }
    }
    return symbols.String(),true
}

func softpalSafeSpanish(source []byte, candidate string) (string,bool) {
    if len(source)==0||len(source)>128||len(candidate)==0||len(candidate)>512{return "",false}
    // Keep native CP932 symbols, but never alter speaker markers or opcodes.
    sourceSymbols,okSource:=softpalNativeSymbols(source)
    if !okSource{return "",false}
    original:=string(source)
    before,ok1:=softpalTags(original)
    ascii,ok2:=softpalAsciiSpanish(candidate)
    after,ok3:=softpalTags(ascii)
    candidateSymbols,okSymbols:=softpalNativeSymbols([]byte(ascii))
    if !ok1||!ok2||!ok3||!okSymbols||sourceSymbols!=candidateSymbols||len(before)!=len(after) {return "",false}
    for i:=range before {if before[i]!=after[i] {return "",false}}
    // Protect parameter format strings and SoftPAL layout controls.
    for _,marker:=range []string{"%d","%s","%02d","%03d","\\n","\\t","[","]","{","}"} {
        if strings.Count(original,marker)!=strings.Count(ascii,marker){return "",false}
    }
    if len(ascii)==0||len(ascii)>128||ascii==original{return "",false}
    return ascii,true
}

// softpalComposeSpanish appends (not replaces) translated records, leaving
// both original Japanese and the author's existing English translation
// untouched. Only 32-bit scenario operands verified by softpalPlanRelocation
// may be altered; unmatched, rejected, or failed translations keep English.
func softpalComposeSpanish(patched, looseText []byte, plan softpalRelocation, translated map[int]string) ([]byte,[]byte,int,error) {
    if len(plan.Refs)==0||len(plan.Refs)!=len(plan.Entries) {
        return nil,nil,0,softpalUnsafePatch
    }
    resultScript:=append([]byte(nil),patched...)
    resultText:=append([]byte(nil),looseText...)
    remap:=make(map[int]uint32)
    successes:=0
    for _,entry:=range plan.Entries{
        candidate,exists:=translated[entry.Index]
        if !exists {continue}
        clean,ok:=softpalSafeSpanish(entry.Source,candidate)
        if !ok {continue}
        if len(resultText)>int(^uint32(0))-4-len(clean)-1{
            return nil,nil,0,softpalUnsafePatch
        }
        remap[entry.Index]=uint32(len(resultText))
        resultText=append(resultText,0,0,0,0)
        resultText=append(resultText,[]byte(clean)...)
        resultText=append(resultText,0)
        successes++
    }
    if successes==0{return nil,nil,0,fmt.Errorf("%w: cero traducciones validas",softpalUnsafePatch)}
    for _,ref:=range plan.Refs{
        if ref.At<0||ref.At+4>len(resultScript){return nil,nil,0,softpalUnsafePatch}
        if dest,ok:=remap[ref.Entry];ok {
            if binary.LittleEndian.Uint32(resultScript[ref.At:ref.At+4])!=plan.Entries[ref.Entry].Offset {
                return nil,nil,0,softpalUnsafePatch
            }
            binary.LittleEndian.PutUint32(resultScript[ref.At:ref.At+4],dest)
        }
    }
    return resultScript,resultText,successes,nil
}
