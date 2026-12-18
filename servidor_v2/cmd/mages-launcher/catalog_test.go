package main
import("encoding/binary";"testing")
func neutral(s string)[]byte{
 b:=[]byte{1,0x80,138,2}
 for _,c:=range s{if c==' '{b=append(b,0x80,63)}else if c>='a'&&c<='z'{b=append(b,0x80,byte(c-'a'+164))}}
 return append(b,3,255)
}
func TestMAGESControls(t *testing.T){
 a,b:=neutral("hello friend"),neutral("hola amigo")
 if !validTarget(a,b){t.Fatal("valid SC3 rejected")}
 b[2]=139;if validTarget(a,b){t.Fatal("speaker modified")}
 b=neutral("hello");b[len(b)-2]=0;if validTarget(a,b){t.Fatal("changed control accepted")}
 if _,_,ok:=tokenize([]byte{4,0x80});ok{t.Fatal("truncated expression accepted")}
}
func TestMAGESCatalogue(t *testing.T){
 raw:=neutral("hello friend")
 sc:=make([]byte,20+len(raw));copy(sc,"SC3\x00");binary.LittleEndian.PutUint32(sc[4:],16);binary.LittleEndian.PutUint32(sc[8:],20);binary.LittleEndian.PutUint32(sc[16:],20);copy(sc[20:],raw)
 b:=make([]byte,2048+len(sc));copy(b,"MPK\x00");binary.LittleEndian.PutUint32(b[4:],0x20000);binary.LittleEndian.PutUint32(b[8:],1)
 binary.LittleEndian.PutUint64(b[72:],2048);binary.LittleEndian.PutUint64(b[80:],uint64(len(sc)));binary.LittleEndian.PutUint64(b[88:],uint64(len(sc)));copy(b[96:],"SG00_01.SCX");copy(b[2048:],sc)
 c,e:=parseCatalog(b);if e!=nil||len(c[0])!=1||c[0][0].id!=key(string(raw)){t.Fatalf("catalogue failed: %v",e)}
 binary.LittleEndian.PutUint64(b[72:],1);if _,e=parseCatalog(b);e==nil{t.Fatal("invalid MPK accepted")}
}
