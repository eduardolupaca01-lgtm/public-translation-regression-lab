package main

import (
 "bytes"
 "encoding/binary"
 "os"
 "path/filepath"
 "strings"
 "testing"
)

func godotR3NewHeader(format,minor,flags uint32) []byte {
 h:=make([]byte,260)
 copy(h,"GDPC")
 u:=binary.LittleEndian
 u.PutUint32(h[4:],format);u.PutUint32(h[8:],4);u.PutUint32(h[12:],minor);u.PutUint32(h[16:],1)
 u.PutUint32(h[20:],flags)
 if format>=3{
  u.PutUint64(h[24:],112)
  u.PutUint64(h[32:],224)
  u.PutUint32(h[224:],3)
 }else{
  u.PutUint64(h[24:],200);u.PutUint32(h[96:],3)
 }
 return h
}

func godotR3EmbeddedFixture(h []byte) []byte{
 raw:=append([]byte("MZsynthetic"),h...)
 tail:=make([]byte,12)
 binary.LittleEndian.PutUint64(tail,uint64(len(h)));copy(tail[8:],"GDPC")
 return append(raw,tail...)
}

func TestGodotR3RecognizesNewPackFormatsWithoutEnablingInstallation(t *testing.T){
 for _,tc:=range []struct{format,minor,flags uint32;version,block string}{
  {2,4,0,"4.4.1","VERSION_GODOT_NO_CERTIFICADA"},
  {3,5,0,"4.5.1","FORMATO_PCK_NO_CERTIFICADO"},
  {3,6,1,"4.6.1","DIRECTORIO_CIFRADO"},
  {4,7,0,"4.7.1","FORMATO_PCK_NO_CERTIFICADO"},
 }{
  t.Run(tc.version,func(t *testing.T){
   root:=t.TempDir();p:=filepath.Join(root,"Game.exe")
   raw:=godotR3EmbeddedFixture(godotR3NewHeader(tc.format,tc.minor,tc.flags))
   if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
   d,e:=detectGodot(p)
   if e!=nil||d.Kind!="embedded-pck"||d.PackFormat!=tc.format||d.PackFlags!=tc.flags||d.Version!=tc.version||d.Files!=3||d.Block!=tc.block||d.installable(){t.Fatal(d,e)}
   if !strings.Contains(d.summary(),"piloto_instalable=false"){t.Fatal(d.summary())}
   if e:=godotInstall(p,nil);e==nil||e.Error()!="IA_GODOT_PERFIL_43_NO_HABILITADO"{t.Fatal("uncertified version installed",e)}
   after,e:=os.ReadFile(p);if e!=nil||!bytes.Equal(after,raw){t.Fatal("original changed",e)}
   if !godotAbsent(filepath.Join(root,godotSide)){t.Fatal("unexpected installation")}
   standalone:=filepath.Join(root,"Other.pck")
   if e=os.WriteFile(standalone,godotR3NewHeader(tc.format,tc.minor,tc.flags),0600);e!=nil{t.Fatal(e)}
   d,e=detectGodot(standalone);if e!=nil||d.PackFormat!=tc.format||d.Files!=3||d.installable(){t.Fatal(d,e)}
  })
 }
}

func TestGodotR3MalformedPackIsNotReportedAsAbsent(t *testing.T){
 root:=t.TempDir();p:=filepath.Join(root,"Game.exe")
 u:=binary.LittleEndian
 bad:=godotR3NewHeader(3,6,0);u.PutUint64(bad[32:],^uint64(0))
 if e:=os.WriteFile(p,godotR3EmbeddedFixture(bad),0600);e!=nil{t.Fatal(e)}
 if _,e:=detectGodot(p);e==nil||e.Error()!="IA_GODOT_PCK_DIRECTORIO_OFFSET_INVALIDO"{t.Fatal(e)}
 bad=godotR3NewHeader(3,6,0);u.PutUint32(bad[224:],0)
 if e:=os.WriteFile(p,godotR3EmbeddedFixture(bad),0600);e!=nil{t.Fatal(e)}
 if _,e:=detectGodot(p);e==nil||e.Error()!="IA_GODOT_PCK_INVENTARIO_INVALIDO"{t.Fatal(e)}
 raw:=godotR3EmbeddedFixture(godotR3NewHeader(3,6,0));u.PutUint64(raw[len(raw)-12:],^uint64(0))
 if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 if _,e:=detectGodot(p);e==nil||e.Error()!="IA_GODOT_PCK_FOOTER_INVALIDO"{t.Fatal(e)}
 if e:=os.WriteFile(p,[]byte("MZsynthetic"),0600);e!=nil{t.Fatal(e)}
 if _,e:=detectGodot(p);e==nil||e.Error()!="IA_GODOT_PCK_AUSENTE"{t.Fatal(e)}
 for _,name:=range []string{"Game.pck","Game.exe.pck"}{
  if e:=os.WriteFile(filepath.Join(root,name),godotR3NewHeader(3,6,0),0600);e!=nil{t.Fatal(e)}
 }
 if _,e:=detectGodot(p);e==nil||e.Error()!="IA_GODOT_PCK_AMBIGUO"{t.Fatal(e)}
}

func TestGodotR3PESectionLocatesPackWithTrailingData(t *testing.T){
 // Minimal PE section table, no runnable code. No footer at the file end:
 // the reader must locate the GDPC header via the pck section.
 raw:=make([]byte,2048)
 copy(raw,"MZ");u:=binary.LittleEndian;u.PutUint32(raw[0x3c:],0x80)
 copy(raw[0x80:],"PE\x00\x00")
 u.PutUint16(raw[0x84:],0x8664);u.PutUint16(raw[0x86:],1)
 // COFF optional header size is zero in this parser-only fixture.
 section:=0x98
 copy(raw[section:],"pck")
 u.PutUint32(raw[section+8:],512)
 u.PutUint32(raw[section+16:],512)
 u.PutUint32(raw[section+20:],1024)
 copy(raw[1024+3:],godotR3NewHeader(3,6,0))
 copy(raw[1800:],"trailing data, not a PCK footer")
 p:=filepath.Join(t.TempDir(),"Game.exe")
 if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 d,e:=detectGodot(p)
 if e!=nil||d.Kind!="embedded-pck"||d.PackOffset!=1027||d.Version!="4.6.1"||d.PackFormat!=3||d.Files!=3||d.installable(){t.Fatal(d,e)}
}
