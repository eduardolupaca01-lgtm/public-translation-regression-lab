package main
import("bytes";"compress/gzip";"sort";"encoding/binary";"os";"path/filepath";"testing")

func syntheticMO()[]byte {
 keys:=[][]byte{[]byte(""),[]byte("Hello"),[]byte("Settings")}
 values:=[][]byte{[]byte("Content-Type: text/plain; charset=UTF-8\n"),[]byte("Hola"),[]byte("Configuración")}
 n:=len(keys);base:=28+16*n;head:=make([]byte,base);le:=binary.LittleEndian
 for i,v:=range []uint32{0x950412de,0,uint32(n),28,uint32(28+8*n),0,0}{le.PutUint32(head[i*4:],v)}
 for j,rows:=range [][][]byte{keys,values}{for i,s:=range rows{p:=28+j*8*n+i*8;le.PutUint32(head[p:],uint32(len(s)));le.PutUint32(head[p+4:],uint32(len(head)));head=append(head,s...);head=append(head,0)}}
 return head
}
func syntheticCFSI(mo []byte)[]byte {
 var b bytes.Buffer
 b.WriteByte(2)
 name:=func(s string){b.WriteByte(byte(len(s)));b.WriteString(s)}
 name("as/");b.WriteByte(1);name("boot.asb");binary.Write(&b,binary.LittleEndian,uint32(0));binary.Write(&b,binary.LittleEndian,uint32(4))
 name("locale/");b.WriteByte(1);name("en.mo");binary.Write(&b,binary.LittleEndian,uint32(1));binary.Write(&b,binary.LittleEndian,uint32(len(mo)))
 for b.Len()%16!=0{b.WriteByte(0)}
 b.WriteString("ASB\x00");for i:=0;i<12;i++{b.WriteByte(0)};b.Write(mo)
 return b.Bytes()
}
func TestChimeMO(t *testing.T){
 b:=syntheticMO();m,e:=chimeReadMO(b);if e!=nil||m.Keys!=2||m.Empty!=0{t.Fatal(m,e)}
 binary.LittleEndian.PutUint32(b[32:],0xffffffff)
 if _,e=chimeReadMO(b);e==nil{t.Fatal("MO_BOUNDS")}
}
func TestChimeCFSI(t *testing.T){
 b:=syntheticCFSI(syntheticMO())
 x,e:=chimeReadIndex(bytes.NewReader(b),int64(len(b)));if e!=nil||len(x.entries)!=2{t.Fatal(x,e)}
 p:=filepath.Join(t.TempDir(),"00000000.cfsi");if e=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
 r,e:=chimeInspectArchive(p);if e!=nil||r.ASB!=1||r.Catalogs["locale/en.mo"].Keys!=2||r.RuntimeVerified{t.Fatal(r,e)}
 if _,e=chimeReadIndex(bytes.NewReader(b[:20]),20);e==nil{t.Fatal("CFSI_BOUNDS")}
 bad:=bytes.Replace(b,[]byte("locale/"),[]byte("../bad/"),1)
 if _,e=chimeReadIndex(bytes.NewReader(bad),int64(len(bad)));e==nil{t.Fatal("CFSI_TRAVERSAL")}
}

func TestChimeBFT(t *testing.T){
 spanish:=[]rune("áéíóúüñÁÉÍÓÚÜÑ¿¡")
 sort.Slice(spanish,func(i,j int)bool{return spanish[i]<spanish[j]})
 data:=make([]byte,16+16*len(spanish));copy(data,[]byte("BF"));binary.LittleEndian.PutUint32(data[12:],uint32(len(spanish)))
 for i,c:=range spanish{p:=16+16*i;data[p]=byte(c);data[p+1]=byte(c>>8);data[p+2]=byte(c>>16)}
 var out bytes.Buffer;binary.Write(&out,binary.LittleEndian,uint32(len(data)));z:=gzip.NewWriter(&out);z.Write(data);z.Close()
 m,e:=chimeReadBFT(out.Bytes());if e!=nil||m.SpanishCodepoints!=16||m.RenderVerified{t.Fatal(m,e)}
}
