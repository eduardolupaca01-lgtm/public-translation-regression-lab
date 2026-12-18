package main
import("bytes";"encoding/binary";"testing")
func TestQLIEDisplay(t *testing.T){
 d,ok:=parseDisplay([]byte("[f,1][c,$FFFFFFFF]\x81\x75Hello\xa4 friend[n]Good morning.\x81\x76[n]"))
 if !ok||d.text!="Hello, friend Good morning."{t.Fatalf("normalizer %q %v",d.text,ok)}
 b:=d.target("Hola, amigo. Buenos dias.")
 if !bytes.Equal(b,[]byte("[f,1][c,$FFFFFFFF]\x81\x75Hola, amigo. Buenos dias.\x81\x76[n]")){t.Fatalf("tags %q",b)}
 if d.target("[c,$000000] mal")!=nil{t.Fatal("injected command")}
 a:=delphiString(b);if binary.LittleEndian.Uint32(a)!=0xffffffff||int(binary.LittleEndian.Uint32(a[4:]))!=len(b)||a[len(a)-1]!=0{t.Fatal("bad AnsiString")}
 for _,s:=range []string{"[unknown]Text","^bg,thing","path\\file","\x81\x01bad"}{if _,ok:=parseDisplay([]byte(s));ok{t.Fatalf("accepted %q",s)}}
}

func TestQLIEPhysicalPunctuation(t *testing.T){
 a,ok:=parseDisplay([]byte("\x81\x75This isn\x81\x66t a problem\x81\x63"))
 if !ok||a.text!="This isn't a problem..."{t.Fatalf("first physical line %q %v",a.text,ok)}
 if got:=a.target("No es un problema...");!bytes.Equal(got,[]byte("\x81\x75No es un problema...")){t.Fatalf("opening tag lost: %q",got)}
 b,ok:=parseDisplay([]byte("A second line.\x81\x76"))
 if !ok||b.text!="A second line."{t.Fatalf("last physical line %q %v",b.text,ok)}
 if got:=b.target("Una segunda linea.");!bytes.Equal(got,[]byte("Una segunda linea.\x81\x76")){t.Fatalf("closing tag lost: %q",got)}
}
