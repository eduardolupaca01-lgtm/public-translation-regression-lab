//go:build !windows

package flashra

import "os"

func reparse(s os.FileInfo) bool { return false }
