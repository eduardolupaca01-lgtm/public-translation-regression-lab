//go:build windows
package main
import("encoding/binary";"runtime";"testing";"unsafe")
func TestChimeLiveSlotExactVerification(t *testing.T){
 s:=chimeSlot{0,"scene_key","A sentence","A sentence",256,"IA_CHIME_TEST_SLOT"}
 b:=s.bytes(s.Initial);k:=make([]byte,32);v:=make([]byte,32)
 copy(k,s.Key);binary.LittleEndian.PutUint64(k[16:],uint64(len(s.Key)));binary.LittleEndian.PutUint64(k[24:],15)
 binary.LittleEndian.PutUint64(v,uint64(uintptr(unsafe.Pointer(&b[0]))));binary.LittleEndian.PutUint64(v[16:],uint64(s.Size));binary.LittleEndian.PutUint64(v[24:],uint64(s.Size))
 h,_,_:=probeKernel32.NewProc("GetCurrentProcess").Call()
 l:=chimeLive{handle:h}
 keys,vals:=uintptr(unsafe.Pointer(&k[0])),uintptr(unsafe.Pointer(&v[0]))
 addr,ok:=l.verifySlot(keys,vals,s,s.Initial);if !ok||addr!=uintptr(unsafe.Pointer(&b[0])){t.Fatal("verified slot required")}
 b[0]='?';if _,ok=l.verifySlot(keys,vals,s,s.Initial);ok{t.Fatal("changed value accepted")}
 b[0]='A';k[0]='?';if _,ok=l.verifySlot(keys,vals,s,s.Initial);ok{t.Fatal("changed key accepted")}
 runtime.KeepAlive(k);runtime.KeepAlive(v);runtime.KeepAlive(b)
}
