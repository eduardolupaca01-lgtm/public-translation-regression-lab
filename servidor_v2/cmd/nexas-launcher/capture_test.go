package main
import("encoding/binary";"testing";"bytes")
func TestNEXASCapture(t *testing.T){
 const ptr=uint32(0x10000000);const hp=uint32(0x10010000)
 object:=make([]byte,0x138);slot:=make([]byte,4)
 binary.LittleEndian.PutUint32(slot,ptr);binary.LittleEndian.PutUint32(object,dialogueVtable);binary.LittleEndian.PutUint32(object[0x90:],2)
 source:=[]byte("A sample dialogue with spaces.")
 binary.LittleEndian.PutUint32(object[0x120:],hp);binary.LittleEndian.PutUint32(object[0x130:],uint32(len(source)));binary.LittleEndian.PutUint32(object[0x134:],64)
 read:=func(a uintptr,n int)([]byte,bool){data:=map[uintptr][]byte{dialogueSlot:slot,dialogueConstructor:constructorSignature,uintptr(ptr):object,uintptr(hp):source}[a];if len(data)!=n{return nil,false};return append([]byte(nil),data...),true}
 if !attached(read){t.Fatal("signature")};d,ok:=currentDialogue(read);if !ok||!bytes.Equal(d.raw,source){t.Fatal("capture")}
 binary.LittleEndian.PutUint32(object[0x134:],4);if _,ok=currentDialogue(read);ok{t.Fatal("invalid capacity")}
 binary.LittleEndian.PutUint32(object[0x134:],15);binary.LittleEndian.PutUint32(object[0x130:],5);copy(object[0x120:],[]byte("Hello"));d,ok=currentDialogue(read);if !ok||string(d.raw)!="Hello"{t.Fatal("inline")}
 binary.LittleEndian.PutUint32(object[0x90:],6);if _,ok=currentDialogue(read);ok{t.Fatal("closing object")}
}
