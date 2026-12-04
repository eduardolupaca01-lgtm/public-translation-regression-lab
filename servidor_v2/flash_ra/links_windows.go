//go:build windows

package flashra

import (
	"os"
	"syscall"
)

func reparse(s os.FileInfo) bool {
	v, ok := s.Sys().(*syscall.Win32FileAttributeData)
	return ok && v.FileAttributes&0x400 != 0
}
