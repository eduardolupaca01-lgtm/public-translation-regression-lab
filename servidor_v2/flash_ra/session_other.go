//go:build !windows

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
	f, e := os.OpenFile(path, os.O_RDWR|os.O_CREATE, 0600)
	if e != nil {
		return nil, Error("SESSION_LOCK")
	}
	if e = syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); e != nil {
		f.Close()
		return nil, Error("SESSION_RUNNING_OR_BUSY")
	}
	return func() { _ = syscall.Flock(int(f.Fd()), syscall.LOCK_UN); _ = f.Close() }, nil
}
