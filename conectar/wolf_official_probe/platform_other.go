//go:build !windows

package main
import("os";"os/exec")
func isReparse(st os.FileInfo)bool{return st.Mode()&os.ModeSymlink!=0}
func quiet(c *exec.Cmd){}
