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

func TestQLIELiteralQuotesAndContinuation(t *testing.T){
 cases:=[]struct{raw,want,target string}{
  {"\x81\x75We {really} need to go.\x81\x76","We 'really' need to go.","Debemos irnos."},
  {"\x81\x75She said\xa4 {come","She said, 'come","Ella dijo, 'ven"},
  {"here right now}.\x81\x76","here right now'.","aqui ahora'."},
  {"{Meet me tomorrow}.\x81\x76","'Meet me tomorrow'.","'Nos vemos manana'."},
  {"\x81\x75Bread \x81\x95 butter.\x81\x76[n][c]","Bread & butter.","Pan y mantequilla."},
  {"\x81\x75I\x81\x76","I","Yo"},
 }
 for _,c:=range cases{
  d,ok:=parseDisplay([]byte(c.raw))
  if !ok||d.text!=c.want{t.Fatalf("literal canonical key: %q != %q (%v)",d.text,c.want,ok)}
  b:=d.target(c.target)
  if b==nil||bytes.ContainsAny(b,"{}"){t.Fatalf("unsafe or missing substitution: %q",b)}
  if d.literalQuotes!=bytes.ContainsAny([]byte(c.raw),"{}"){t.Fatal("quote diagnostic")}
 }
 for _,raw:=range []string{"{[unknown]Text}","{^command}","{@file}","<unknown>","{path\\file}"}{
  if _,ok:=parseDisplay([]byte(raw));ok{t.Fatalf("accepted unknown control: %q",raw)}
 }
 if !safeText("Y.")||safeText("..."){t.Fatal("lexical continuation")}
 d,_:=parseDisplay([]byte("\x81\x75Bread \x81\x95 butter.\x81\x76[n][c]"))
 if got:=d.target("Pan y mantequilla.");!bytes.Equal(got,[]byte("\x81\x75Pan y mantequilla.\x81\x76[n][c]")){t.Fatalf("stacked formatting lost: %q",got)}
}
