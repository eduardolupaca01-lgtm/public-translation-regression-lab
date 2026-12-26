package main

import (
    "debug/pe"
    "os"
)

// PE32 exports have a tiny virtual pck section backed by a large on-disk
// pack. Only that identified data section may have the special raw extent.
func godotModernPE32(d godotDetection, f *os.File, p *pe.File) bool {
    h, ok := p.OptionalHeader.(*pe.OptionalHeader32)
    st, err := f.Stat()
    if !ok || err != nil || !st.Mode().IsRegular() || !godotModernPack(d) ||
        p.Machine != pe.IMAGE_FILE_MACHINE_I386 ||
        p.Characteristics&pe.IMAGE_FILE_EXECUTABLE_IMAGE == 0 ||
        p.Characteristics&pe.IMAGE_FILE_DLL != 0 ||
        len(p.Sections) == 0 || len(p.Sections)>96 ||
        h.SectionAlignment==0 || h.FileAlignment==0 ||
        h.SizeOfHeaders==0 || uint64(h.SizeOfHeaders)>uint64(st.Size()) ||
        h.SizeOfHeaders>h.SizeOfImage ||
        h.AddressOfEntryPoint<h.SizeOfHeaders || h.AddressOfEntryPoint>=h.SizeOfImage ||
        (h.Subsystem!=pe.IMAGE_SUBSYSTEM_WINDOWS_GUI && h.Subsystem!=pe.IMAGE_SUBSYSTEM_WINDOWS_CUI) {
        return false
    }
    entry, pack := false, false
    for _, s := range p.Sections {
        raw, size := uint64(s.Offset), uint64(s.Size)
        va, vs := uint64(s.VirtualAddress), uint64(s.VirtualSize)
        executable:=s.Characteristics&0x20000000!=0
        if size!=0 && (raw<uint64(h.SizeOfHeaders) || raw>uint64(st.Size()) || size>uint64(st.Size())-raw) { return false }
        span:=vs
        if size>span { span=size }
        if s.Name=="pck" && d.Kind=="embedded-pck" {
            if pack || executable || size<100 || d.PackOffset<0 ||
                uint64(d.PackOffset)<raw || uint64(d.PackOffset)-raw>8 ||
                uint64(d.PackOffset)-raw>size-100 || vs==0 { return false }
            span=vs
            pack=true
        }
        if span!=0 && (va<uint64(h.SizeOfHeaders) || va>=uint64(h.SizeOfImage) || span>uint64(h.SizeOfImage)-va) { return false }
        ep:=uint64(h.AddressOfEntryPoint)
        if executable && size!=0 && ep>=va && ep-va<size { entry=true }
    }
    return entry && (d.Kind=="external-pck" || (d.Kind=="embedded-pck" && pack))
}
