package main

import (
	"crypto/sha256"
	"debug/pe"
	"encoding/hex"
	"io"
	"encoding/binary"
	"os"
)

// godotLegacyPE32Image verifies the architecture and essential executable
// image bounds without interpreting optional COFF symbols, string tables,
// relocation debug records or section names. It is a read-only fallback
// for format-0 external PCKs, not a full PE loader or an authenticity check.
// The original pack contract, ownership and exact file hashes remain mandatory.
func godotLegacyPE32Image(f *os.File) bool {
	return godotLegacyPE32Reason(f) == ""
}

// Fixed diagnostic codes for the QA preflight.
func godotLegacyPE32Reason(f *os.File) string {
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() < 64 {
		return "FILE_BOUNDS"
	}
	u := binary.LittleEndian
	size := uint64(st.Size())
	var dos [64]byte
	if _, err = f.ReadAt(dos[:], 0); err != nil || string(dos[:2]) != "MZ" {
		return "DOS_HEADER"
	}
	off := uint64(u.Uint32(dos[60:]))
	if off < 64 || off > 1<<20 || off+24 > size {
		return "PE_OFFSET"
	}
	var coff [24]byte
	if _, err = f.ReadAt(coff[:], int64(off)); err != nil || string(coff[:4]) != "PE\x00\x00" {
		return "COFF_HEADER"
	}
	machine := u.Uint16(coff[4:])
	sections := uint64(u.Uint16(coff[6:]))
	optSize := uint64(u.Uint16(coff[20:]))
	flags := u.Uint16(coff[22:])
	if machine != pe.IMAGE_FILE_MACHINE_I386 || flags&pe.IMAGE_FILE_EXECUTABLE_IMAGE == 0 || flags&pe.IMAGE_FILE_DLL != 0 ||
		sections == 0 || sections > 96 || optSize < 96 || optSize > 4096 {
		return "COFF_FLAGS_OR_SIZE"
	}
	sectionStart := off + 24 + optSize
	sectionEnd := sectionStart + sections*40
	if sectionEnd > size {
		return "SECTION_TABLE_BOUNDS"
	}
	opt := make([]byte, int(optSize))
	if _, err = f.ReadAt(opt, int64(off+24)); err != nil || u.Uint16(opt[:2]) != 0x10b {
		return "OPTIONAL_HEADER"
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
		return "IMAGE_BOUNDS_OR_SUBSYSTEM"
	}
	entryBacked := false
	for i := uint64(0); i < sections; i++ {
		var s [40]byte
		if _, err = f.ReadAt(s[:], int64(sectionStart+i*40)); err != nil {
			return "SECTION_READ"
		}
		virtualSize := uint64(u.Uint32(s[8:]))
		virtualAddr := uint64(u.Uint32(s[12:]))
		rawSize := uint64(u.Uint32(s[16:]))
		rawOff := uint64(u.Uint32(s[20:]))
		characteristics := u.Uint32(s[36:])
		// A zero-file-data section (e.g. BSS) need not have a raw offset.
		if rawSize != 0 && (rawOff < headerSize || rawOff > size || rawSize > size-rawOff) {
			return "SECTION_RAW_BOUNDS"
		}
		span := virtualSize
		if rawSize > span {
			span = rawSize
		}
		if span != 0 && (virtualAddr < headerSize || virtualAddr >= imageSize || span > imageSize-virtualAddr) {
			return "SECTION_VIRTUAL_BOUNDS"
		}
		// Require a real file-backed entry point in an executable section.
		// An image made only of a DOS/COFF header is not enough.
		if characteristics&0x20000000 != 0 && rawSize != 0 && entry >= virtualAddr && entry-virtualAddr < rawSize {
			entryBacked = true
		}
	}
	if !entryBacked { return "ENTRY_NOT_FILE_BACKED" }
	return ""
}


// Exact repeatability pins for the official release templates observed in
// R11/R11.1. No unknown or modified binary can use this exception.
func godotLegacyPE32Pin(version string) string {
	switch version {
	case "1.1.0":
		return "e0c3ce251183bd3606cdfece5431e04f34e828cc53fc81490f25fa6a02837ee6"
	case "2.0.0":
		return "e695b6d8969747a8b7cfb460eb9bf43550705dacfc2a707ef1b3fe75a0809736"
	default:
		return ""
	}
}

func godotLegacyPinnedPE32(d godotDetection, f *os.File) bool {
	if !godotAncientPack(d) || d.Kind != "external-pck" || d.PackOffset != 0 { return false }

	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() { return false }
	return godotLegacyPinnedPE32Prefix(d.Version,f,st.Size())
}

// R12: official old exporters copy the template without changes, then
// append their absolute-offset v0 pack and exact footer. Pin the executable
// prefix only; the appended pack is separately validated by the original
// pack contract. The owner records the hash of the entire combined file.
func godotLegacyPinnedEmbeddedPE32(d godotDetection, f *os.File) bool {
	if !godotAncientPack(d) || d.Kind!="embedded-pck" || d.PackOffset<=0 { return false }
	st,err:=f.Stat()
	if err!=nil || !st.Mode().IsRegular() || !godotLegacyExactFooter(f,d.PackOffset,st.Size()) { return false }
	return godotLegacyPinnedPE32Prefix(d.Version,f,d.PackOffset)
}

func godotLegacyPinnedPE32Prefix(version string,f *os.File,prefix int64) bool {
	expected := godotLegacyPE32Pin(version)
	if expected == "" || prefix <= 1000000 || prefix >= 100000000 { return false }
	st,err:=f.Stat()
	if err!=nil || !st.Mode().IsRegular() || prefix>st.Size() { return false }
	var dos [64]byte
	u := binary.LittleEndian
	if _, err = f.ReadAt(dos[:],0); err != nil || string(dos[:2]) != "MZ" { return false }
	off := int64(u.Uint32(dos[60:]))
	var h [26]byte
	if off < 64 || off > 1<<20 || off > prefix-int64(len(h)) { return false }
	if _, err = f.ReadAt(h[:],off); err != nil || string(h[:4]) != "PE\x00\x00" ||
		u.Uint16(h[4:]) != pe.IMAGE_FILE_MACHINE_I386 || u.Uint16(h[20:]) < 2 ||
		u.Uint16(h[22:])&pe.IMAGE_FILE_DLL != 0 || u.Uint16(h[24:]) != 0x10b { return false }
	sum := sha256.New()
	n, err := io.Copy(sum,io.NewSectionReader(f,0,prefix))
	return err == nil && n == prefix && hex.EncodeToString(sum.Sum(nil)) == expected
}
