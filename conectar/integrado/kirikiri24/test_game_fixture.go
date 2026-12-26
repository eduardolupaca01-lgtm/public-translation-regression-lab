//go:build windows
package main
import ("os";"time")
func main(){
 wd,e:=os.Getwd();if e!=nil{os.Exit(2)}
 if e=os.WriteFile("neutral-started.txt",[]byte(wd),0600);e!=nil{os.Exit(3)}
 time.Sleep(4*time.Second)
}
