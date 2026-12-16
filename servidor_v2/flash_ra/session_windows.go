//go:build windows

package flashra

import (
	"os"
	"path/filepath"
	"syscall"
)

func lockSession(game string) (func(), error) {
	root := filepath.Join(game, filepath.FromSlash(Folder))
	if e := Ordinary(root, true); e != nil {
		return nil, e
	}
	path := filepath.Join(root, "session.lock")
	if _, e := os.Lstat(path); e == nil {
		if e = Ordinary(path, false); e != nil {
			return nil, e
		}
	} else if !os.IsNotExist(e) {
		return nil, Error("SESSION_LOCK")
	}
	p, e := syscall.UTF16PtrFromString(path)
	if e != nil {
		return nil, Error("SESSION_LOCK")
	}
	h, e := syscall.CreateFile(p, syscall.GENERIC_READ|syscall.GENERIC_WRITE, 0, nil, syscall.OPEN_ALWAYS, syscall.FILE_ATTRIBUTE_NORMAL, 0)
	if e != nil {
		return nil, Error("SESSION_RUNNING_OR_BUSY")
	}
	return func() { _ = syscall.CloseHandle(h) }, nil
}
