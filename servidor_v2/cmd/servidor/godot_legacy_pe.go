package main

import (
	"debug/pe"
	"encoding/binary"
	"os"
)

// godotLegacyPE32Image verifies the architecture and essential executable
// image bounds without interpreting optional COFF symbols, string tables,
// relocation debug records or section names. It is a read-only fallback
// for format-0 external PCKs, not a full PE loader or an authenticity check.
// The original pack contract, ownership and exact file hashes remain mandatory.
func godotLegacyPE32Image(f *os.File) bool {
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() < 64 {
		return false
	}
	u := binary.LittleEndian
	size := uint64(st.Size())
	var dos [64]byte
	if _, err = f.ReadAt(dos[:], 0); err != nil || string(dos[:2]) != "MZ" {
		return false
	}
	off := uint64(u.Uint32(dos[60:]))
	if off < 64 || off > 1<<20 || off+24 > size {
		return false
	}
	var coff [24]byte
	if _, err = f.ReadAt(coff[:], int64(off)); err != nil || string(coff[:4]) != "PE\x00\x00" {
		return false
	}
	machine := u.Uint16(coff[4:])
	sections := uint64(u.Uint16(coff[6:]))
	optSize := uint64(u.Uint16(coff[20:]))
	flags := u.Uint16(coff[22:])
	if machine != pe.IMAGE_FILE_MACHINE_I386 || flags&pe.IMAGE_FILE_EXECUTABLE_IMAGE == 0 || flags&pe.IMAGE_FILE_DLL != 0 ||
		sections == 0 || sections > 96 || optSize < 96 || optSize > 4096 {
		return false
	}
	sectionStart := off + 24 + optSize
	sectionEnd := sectionStart + sections*40
	if sectionEnd > size {
		return false
	}
	opt := make([]byte, int(optSize))
	if _, err = f.ReadAt(opt, int64(off+24)); err != nil || u.Uint16(opt[:2]) != 0x10b {
		return false
	}
	entry := uint64(u.Uint32(opt[16:]))
	imageSize := uint64(u.Uint32(opt[56:]))
	headerSize := uint64(u.Uint32(opt[60:]))
	subsystem := u.Uint16(opt[68:])
	// The declared directory count must fit; tolerate unused optional-header
	// padding rather than requiring exact equality as debug/pe does.
	if uint64(u.Uint32(opt[92:])) > (optSize-96)/8 ||
		(subsystem != pe.IMAGE_SUBSYSTEM_WINDOWS_GUI && subsystem != pe.IMAGE_SUBSYSTEM_WINDOWS_CUI) ||
		u.Uint32(opt[32:]) == 0 || u.Uint32(opt[36:]) == 0 ||
		headerSize < sectionEnd || headerSize > size || headerSize > imageSize ||
		entry < headerSize || entry >= imageSize {
		return false
	}
	entryBacked := false
	for i := uint64(0); i < sections; i++ {
		var s [40]byte
		if _, err = f.ReadAt(s[:], int64(sectionStart+i*40)); err != nil {
			return false
		}
		virtualSize := uint64(u.Uint32(s[8:]))
		virtualAddr := uint64(u.Uint32(s[12:]))
		rawSize := uint64(u.Uint32(s[16:]))
		rawOff := uint64(u.Uint32(s[20:]))
		characteristics := u.Uint32(s[36:])
		// A zero-file-data section (e.g. BSS) need not have a raw offset.
		if rawSize != 0 && (rawOff < headerSize || rawOff > size || rawSize > size-rawOff) {
			return false
		}
		span := virtualSize
		if rawSize > span {
			span = rawSize
		}
		if span != 0 && (virtualAddr < headerSize || virtualAddr >= imageSize || span > imageSize-virtualAddr) {
			return false
		}
		// Require a real file-backed entry point in an executable section.
		// An image made only of a DOS/COFF header is not enough.
		if characteristics&0x20000000 != 0 && rawSize != 0 && entry >= virtualAddr && entry-virtualAddr < rawSize {
			entryBacked = true
		}
	}
	return entryBacked
}
