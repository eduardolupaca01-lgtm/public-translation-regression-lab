//go:build windows

package main

import (
 "encoding/binary"
 "hash/crc32"
 "os"
 "path/filepath"
 "testing"
)
func TestJavaScriptSetupEnvelope(t *testing.T){
 self,e:=os.Executable();if e!=nil{t.Fatal(e)}
 raw:=make([]byte,1<<20);copy(raw,[]byte("MZ"));binary.LittleEndian.PutUint32(raw[60:64],128);copy(raw[128:],[]byte("PE\x00\x00"));binary.LittleEndian.PutUint16(raw[132:134],0x8664)
 // A neutral PE with an appended NSIS/7z envelope. No commercial game
 // executable or resources are needed in CI.
 raw=append(raw,[]byte("NullsoftInst")...)
 head:=make([]byte,32);copy(head,js7zMagic);head[7]=4
 next:=[]byte{0,1,2,3,4,5}
 binary.LittleEndian.PutUint64(head[20:28],uint64(len(next)))
 binary.LittleEndian.PutUint32(head[28:32],crc32.ChecksumIEEE(next))
 binary.LittleEndian.PutUint32(head[8:12],crc32.ChecksumIEEE(head[12:]))
 raw=append(raw,head...);raw=append(raw,next...)
 p:=filepath.Join(t.TempDir(),"Neutral Game Setup 1.4.0.exe");if e=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 if title,e:=jsSetupProbe(p);e!=nil||title!="Neutral Game"{t.Fatalf("expected verified envelope: %q %v",title,e)}
 raw[len(raw)-1]^=0x20
 if e=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 if _,e:=jsSetupProbe(p);e==nil{t.Fatal("bad next header CRC accepted")}
 if _,e:=jsSetupProbe(self);e==nil{t.Fatal("ordinary executable accepted as setup")}
}
