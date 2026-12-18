package main
import("bytes";"testing")
func TestREALLIVESlot(t *testing.T){
 src:=[]byte(`"Good morning, friend."`)
 data:=append(append([]byte{},src...),suffix...)
 if !bytes.Equal(sourceSlot(data),src){t.Fatal("known slot rejected")}
 dst:=[]byte(`"Buenos dias, amigo."`);dst=append(dst,bytes.Repeat([]byte{','},len(src)-len(dst))...)
 if len(dst)!=len(src){t.Fatalf("fixture lengths %d %d",len(dst),len(src))}
 if !validSlot(src,dst){t.Fatal("valid same-size slot rejected")}
 dst[len(dst)-1]='#';if validSlot(src,dst){t.Fatal("command padding accepted")}
 if sourceSlot([]byte(`"unknown"`))!=nil{t.Fatal("missing suffix accepted")}
}

func TestREALLIVEExpandedText(t *testing.T){
 if !validText([]byte("Una traduccion mas larga que el original.")){t.Fatal("long valid text rejected")}
 if !validText(append([]byte("Musica "),0x81,0xf4)){t.Fatal("music glyph rejected")}
 for _,bad:=range [][]byte{nil,[]byte("!?"),[]byte("Hello\x00world"),[]byte("Line\nnext"),{0x82,0xa0,'A'}}{
  if validText(bad){t.Fatalf("unsafe text accepted: %q",bad)}
 }
 raw:=append([]byte(`"Song `),0x81,0xf4,'"')
 if !bytes.Equal(sourceSlot(append(append([]byte{},raw...),suffix...)),raw){t.Fatal("verified punctuation rejected")}
}
func TestREALLIVEChoicesAndBoundaries(t *testing.T){
 raw:=[]byte(`"Another example."`)
 for _,tail:=range extraTails{
  if got:=sourceSlot(append(append([]byte{},raw...),[]byte(tail)...));!bytes.Equal(got,raw){t.Fatal("verified extra tail rejected")}
 }
 if sourceSlot(append(append([]byte{},raw...),[]byte("#UNKNOWN")...))!=nil{t.Fatal("unknown tail")}
 body:=[]byte("Choose a path")
 if !choiceSource(append(append([]byte{},body...),0))||choiceSource(body)||choiceSource([]byte("A\x00B\x00")){t.Fatal("native label bounds")}
 if choiceKey(body)==key(body){t.Fatal("choice role collision")}
 if !choiceTarget([]byte("Elige otro camino"))||choiceTarget([]byte("###PRINT option"))||choiceTarget([]byte("Bad\\command")){t.Fatal("choice output guard")}
}

func TestREALLIVEChoiceLiteralRoundTrip(t *testing.T){
 for _,v:=range []struct{raw,want []byte}{
  {[]byte("Choose a path\x00"),[]byte(`"Choose a path"`)},
  {[]byte("A \"quote\" and \\ path\x00"),[]byte(`"A \"quote\" and \\ path"`)},
  {[]byte{'A',0x81,0xf4,0},[]byte{'"','A',0x81,0xf4,'"'}},
 }{
  if got:=choiceLiteral(v.raw);!bytes.Equal(got,v.want){t.Fatalf("literal: %x != %x",got,v.want)}
 }
 for _,bad:=range [][]byte{[]byte("A"),[]byte("A\x00B\x00"),[]byte("A\nB\x00")}{
  if choiceLiteral(bad)!=nil{t.Fatal("invalid literal accepted")}
 }
}
