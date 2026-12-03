// RA07 synthetic parent: not Unity and never distributed.
package main
import ("io";"os")
func main(){_,_=io.Copy(io.Discard,os.Stdin)}
