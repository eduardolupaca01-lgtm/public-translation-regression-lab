//go:build windows && amd64
package main
import "testing"
func TestNEXASUnicodeMeasure(t *testing.T){
 dc,_,_:=u32.NewProc("GetDC").Call(0);if dc==0{t.Fatal("DC")};defer u32.NewProc("ReleaseDC").Call(0,dc)
 w,h:=measure(dc,"¿Mañana volverás? ¡La traducción está activa!\nEsto es una prueba de espaciado y ajuste.",500,22)
 if w>500||h<40||h>120{t.Fatalf("unexpected layout %d×%d",w,h)}
}
