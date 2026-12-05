//go:build windows

package srpgra
import("os/exec";"syscall")
func hideCodec(c *exec.Cmd){c.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}}
