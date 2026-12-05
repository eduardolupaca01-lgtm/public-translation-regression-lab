//go:build !windows

package srpgra
import "os/exec"
func hideCodec(c *exec.Cmd){}
