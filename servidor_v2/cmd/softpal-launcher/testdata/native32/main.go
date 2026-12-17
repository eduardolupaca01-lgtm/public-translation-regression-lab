//go:build windows && 386

package main

import (
    "os"
    "runtime"
)
var observed byte
func probe(p *byte)
func main(){
    runtime.LockOSThread()
    var b [32]byte
    copy(b[:],"Hello")
    probe(&b[0])
    if observed!='S'||string(b[:5])!="Hello"{os.Exit(7)}
}
