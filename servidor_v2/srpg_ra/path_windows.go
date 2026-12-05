//go:build windows

package srpgra

import ("os";"syscall")

// Detect native reparse tags, not just the ModeSymlink bit.
func redirected(st os.FileInfo)bool{
    attrs,ok:=st.Sys().(*syscall.Win32FileAttributeData)
    return !ok||attrs.FileAttributes&syscall.FILE_ATTRIBUTE_REPARSE_POINT!=0
}
