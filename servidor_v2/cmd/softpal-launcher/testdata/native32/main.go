//go:build windows && 386

package main

import (
    "os"
    "runtime"
)
var observed,restored,advanced byte
var context [0x30c]byte
func probe(ctx,obj *byte)
func appendProbe(ctx,obj *byte)
func main(){
    runtime.LockOSThread()
    copy(context[0x208:],"Hello")
    probe(&context[0],&context[8])
    if observed!='S'||advanced!=5||string(context[0x208:0x20d])!="Hello"{os.Exit(7)}
    observed=0; advanced=0
    appendProbe(&context[0],&context[8])
    if observed!='M'||restored!='W'||advanced!=5{os.Exit(8)}
}
