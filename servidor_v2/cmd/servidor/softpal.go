package main

// Engine 11: SoftPAL / Amuse Craft. This module is intentionally read-only.
// It recognizes the author's runtime and validates both loose and packaged
// scenario resources before any future translation/install transaction.
import (
    "bytes"
    "crypto/sha256"
    "encoding/binary"
    "encoding/hex"
    "errors"
    "fmt"
    "os"
    "path/filepath"
    "strings"
)

const softpalMaxDataPAC = 64 << 20
const softpalMaxScript = 32 << 20
const softpalMaxText = 32 << 20
const softpalMaxPoint = 16 << 20

var (
    softpalBadExe = errors.New("IA_SOFTPAL_EXE_INVALIDO")
    softpalBadEngine = errors.New("IA_SOFTPAL_MOTOR_NO_RECONOCIDO")
    softpalBadArchive = errors.New("IA_SOFTPAL_PAC_INVALIDO")
    softpalBadSource = errors.New("IA_SOFTPAL_ESCENARIOS_NO_RECONOCIDOS")
)

type softpalProfile struct {
    Root string
    Executable string
    Library string
    Package string
    Source string // "loose" or "packaged": never mix scripts from two editions
    ScriptSize int
    TextSize int
    OriginalTextEntries int // indexed text entries detected without modification
    PointSize int
    ScriptSHA256 string
    TextSHA256 string
    PointSHA256 string
    TextMarker string
    PACEntries int
    ReadyForPatch bool
}

func (p softpalProfile) summary() string {
    ready := "no: falta verificar el parche de ambos archivos y OPUS"
    if p.ReadyForPatch { ready = "sí" }
    return fmt.Sprintf("SoftPAL | recursos=%s | archivos PAC=%d | script=%d B | textos=%d B | entradas legibles=%d | puntos=%d B | instalación certificada=%s",
        p.Source,p.PACEntries,p.ScriptSize,p.TextSize,p.OriginalTextEntries,p.PointSize,ready)
}

func softpalHash(data []byte) string {
    sha:=sha256.Sum256(data)
    return hex.EncodeToString(sha[:])
}

func softpalReadRegular(path string, limit int64) ([]byte,error) {
    info,err:=os.Lstat(path)
    if err!=nil||!info.Mode().IsRegular()||info.Size()<1||info.Size()>limit {
        return nil,softpalBadSource
    }
    return os.ReadFile(path)
}

func softpalChoice(paths ...string) (string,error) {
    for _,p:=range paths {
        info,err:=os.Lstat(p)
        if os.IsNotExist(err) { continue }
        if err!=nil || !info.Mode().IsRegular() {
            return "",softpalBadSource
        }
        return p,nil
    }
    return "",softpalBadSource
}

// softpalIndexedTextList validates the unencrypted indexed TEXT.DAT original
// table. Only read-only inventory is performed: any appended locale table must
// be interpreted separately before a future OPUS activation.
func softpalIndexedTextList(blob []byte) (int,error) {
    if len(blob)<20||string(blob[:12])!="_TEXT_LIST__" {
        return 0,softpalBadSource
    }
    count:=binary.LittleEndian.Uint32(blob[12:16])
    if count==0||count>100000 {return 0,softpalBadSource}
    cursor:=uint64(16)
    for i:=uint32(0);i<count;i++ {
        if cursor+4>=uint64(len(blob)) {return 0,softpalBadSource}
        if binary.LittleEndian.Uint32(blob[cursor:cursor+4])!=i {
            return 0,softpalBadSource
        }
        cursor+=4
        end:=bytes.IndexByte(blob[cursor:],0)
        if end<1||end>8192 {return 0,softpalBadSource}
        cursor+=uint64(end)+1
    }
    return int(count),nil
}

// SoftPAL PAC's directory begins at 0x800; the first payload begins after
// the final directory entry and a four-byte sentinel. Offsets in each row
// identify the PREVIOUS payload start. Use the size to find the current
// entry; never trust a name alone or treat a random .pac file as SoftPAL.
func softpalPACFiles(blob []byte) (map[string][]byte,error) {
    if len(blob)<0x808 || string(blob[:4])!="PAC " { return nil,softpalBadArchive }
    count:=binary.LittleEndian.Uint32(blob[8:12])
    if count<3||count>2048 { return nil,softpalBadArchive }
    tableEnd:=uint64(0x800)+uint64(count)*40
    if tableEnd+4>uint64(len(blob)) { return nil,softpalBadArchive }
    next:=tableEnd+4
    var previous uint64
    files:=make(map[string][]byte,int(count))
    for i:=uint32(0);i<count;i++ {
        start:=uint64(0x800)+uint64(i)*40
        row:=blob[start:start+40]
        recorded:=uint64(binary.LittleEndian.Uint32(row[:4]))
        if (i==0&&recorded!=0)||(i>0&&recorded!=previous) {
            return nil,softpalBadArchive
        }
        rawName:=row[4:36]
        zero:=bytes.IndexByte(rawName,0)
        if zero<=0 { return nil,softpalBadArchive }
        name:=string(rawName[:zero])
        if strings.ContainsAny(name,"/\\:")||name=="."||name==".." {return nil,softpalBadArchive}
        for _,c:=range name { if c<32||c>126 {return nil,softpalBadArchive} }
        size:=uint64(binary.LittleEndian.Uint32(row[36:40]))
        if size==0||next+size>uint64(len(blob)) {return nil,softpalBadArchive}
        key:=strings.ToUpper(name)
        if _,exists:=files[key];exists {return nil,softpalBadArchive}
        files[key]=blob[next:next+size]
        previous=next
        next+=size
    }
    // Four trailing bytes are present in the observed reference export.
    // Other harmless footers are not accepted until their format is tested.
    if next+4!=uint64(len(blob)) {return nil,softpalBadArchive}
    return files,nil
}

func detectSoftpal(exe string) (softpalProfile,error) {
    var profile softpalProfile
    absolute,err:=filepath.Abs(exe)
    if err!=nil||!strings.EqualFold(filepath.Ext(absolute),".exe") {
        return profile,softpalBadExe
    }
    root:=filepath.Dir(absolute)
    executable,err:=softpalReadRegular(absolute,64<<20)
    if err!=nil||len(executable)<256||string(executable[:2])!="MZ" {
        return profile,softpalBadExe
    }
    if !bytes.Contains(bytes.ToLower(executable),[]byte("pal.dll")) {
        return profile,softpalBadEngine
    }
    library,err:=softpalChoice(filepath.Join(root,"dll","PAL.dll"),filepath.Join(root,"PAL.dll"))
    if err!=nil{return profile,softpalBadEngine}
    lib,err:=softpalReadRegular(library,32<<20)
    if err!=nil||len(lib)<256||string(lib[:2])!="MZ" {return profile,softpalBadEngine}
    pacPath:=filepath.Join(root,"data.pac")
    pac,err:=softpalReadRegular(pacPath,softpalMaxDataPAC)
    if err!=nil{return profile,softpalBadArchive}
    entries,err:=softpalPACFiles(pac)
    if err!=nil{return profile,err}
    script,text,point:=entries["SCRIPT.SRC"],entries["TEXT.DAT"],entries["POINT.DAT"]
    if len(script)==0||len(text)==0||len(point)==0 {
        return profile,softpalBadSource
    }
    source:="packaged"
    // Author-provided translations may override both files under data/.
    // Do not combine an override from one edition with a packed companion.
    looseScript:=filepath.Join(root,"data","script.src")
    looseText:=filepath.Join(root,"data","TEXT.DAT")
    a,ea:=os.Lstat(looseScript)
    b,eb:=os.Lstat(looseText)
    if ea==nil||eb==nil {
        if ea!=nil||eb!=nil||!a.Mode().IsRegular()||!b.Mode().IsRegular() {
            return profile,softpalBadSource
        }
        script,err=softpalReadRegular(looseScript,softpalMaxScript)
        if err!=nil{return profile,softpalBadSource}
        text,err=softpalReadRegular(looseText,softpalMaxText)
        if err!=nil{return profile,softpalBadSource}
        source="loose"
    } else if !os.IsNotExist(ea)||!os.IsNotExist(eb) {
        return profile,softpalBadSource
    }
    if len(script)<12||string(script[:4])!="Sv20"||
        len(text)<20||(string(text[:12])!="_TEXT_LIST__"&&string(text[:12])!="$TEXT_LIST__")||
        len(point)<16||string(point[:16])!="$POINT_LIST_****" {
        return profile,softpalBadSource
    }
    if len(script)>softpalMaxScript||len(text)>softpalMaxText||len(point)>softpalMaxPoint {
        return profile,softpalBadSource
    }
    entryCount:=0
    if source=="loose" {
        entryCount,err=softpalIndexedTextList(text)
        if err!=nil{return profile,err}
    }
    profile=softpalProfile{
        Root:root,Executable:absolute,Library:library,Package:pacPath,Source:source,
        ScriptSize:len(script),TextSize:len(text),OriginalTextEntries:entryCount,PointSize:len(point),
        ScriptSHA256:softpalHash(script),TextSHA256:softpalHash(text),
        PointSHA256:softpalHash(point),TextMarker:string(text[:12]),PACEntries:len(entries),
        ReadyForPatch:false,
    }
    return profile,nil
}
