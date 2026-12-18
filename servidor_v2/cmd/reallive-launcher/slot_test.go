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
