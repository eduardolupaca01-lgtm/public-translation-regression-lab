//go:build !windows

package srpgra
import "os"
func redirected(st os.FileInfo)bool{return false}
