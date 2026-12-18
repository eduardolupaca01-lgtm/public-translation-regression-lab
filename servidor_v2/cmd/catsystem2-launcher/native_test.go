package main

import (
 "bytes"
 "encoding/hex"
 "testing"
)

func TestCatSystem2NativeCapacity(t *testing.T){
 raw:=[]byte("Thank you for your help.\\nPlease wait.")
 result:=func(s string)[]byte{return nativeReplacement(raw,hex.EncodeToString([]byte(s)))}
 if got:=result("Gracias por tu ayuda.\\nEspera.");!bytes.Equal(got,[]byte("Gracias por tu ayuda.\\nEspera.\x00")){t.Fatalf("valid native dialogue refused: %q",got)}
 for _,s:=range []string{"Gracias por tu ayuda. Espera.","Gracias por tu ayuda.\\rEspera.","Gracias por tu ayuda.\\nEspera mucho mucho mucho mas.","Gracias por tu ayuda.\\n<cmd>","Gracias por tu ayuda.\\nEspera.\x00","Thank you for your help.\\nPlease wait."}{if result(s)!=nil{t.Fatalf("unsafe replacement accepted: %q",s)}}
}
