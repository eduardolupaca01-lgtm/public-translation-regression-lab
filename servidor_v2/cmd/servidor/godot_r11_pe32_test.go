package main

import (
	"bytes"
	"debug/pe"
	"encoding/binary"
	"os"
	"path/filepath"
	"testing"
)

// Authored, non-runnable PE fixture with stale optional COFF symbol metadata.
// It models a general-parser failure, not the exact bytes of an official game.
func godotR11PE32Fixture() []byte {
	b := make([]byte, 0x400)
	u := binary.LittleEndian
	copy(b, "MZ")
	u.PutUint32(b[60:], 0x80)
	h := b[0x80:]
	copy(h, "PE\x00\x00")
	u.PutUint16(h[4:], pe.IMAGE_FILE_MACHINE_I386)
	u.PutUint16(h[6:], 1)
	u.PutUint32(h[12:], 0x4000) // COFF symbols are outside the file
	u.PutUint32(h[16:], 1)
	u.PutUint16(h[20:], 224)
	u.PutUint16(h[22:], 0x0102)
	o := h[24:]
	u.PutUint16(o, 0x10b)
	u.PutUint32(o[16:], 0x1000)
	u.PutUint32(o[32:], 0x1000)
	u.PutUint32(o[36:], 0x200)
	u.PutUint32(o[56:], 0x2000)
	u.PutUint32(o[60:], 0x200)
	u.PutUint16(o[68:], pe.IMAGE_SUBSYSTEM_WINDOWS_GUI)
	u.PutUint32(o[92:], 16)
	s := o[224:]
	copy(s, ".text")
	u.PutUint32(s[8:], 0x180)
	u.PutUint32(s[12:], 0x1000)
	u.PutUint32(s[16:], 0x200)
	u.PutUint32(s[20:], 0x200)
	u.PutUint32(s[36:], 0x60000020)
	return b
}

func TestGodotR11PE32FallbackOnlyAncientExternal(t *testing.T) {
	for _, v := range [][2]uint32{{1, 0}, {1, 1}, {2, 0}, {2, 1}} {
		root := t.TempDir()
		exe := filepath.Join(root, "Game.exe")
		pack := filepath.Join(root, "data.pck")
		raw := godotR11PE32Fixture()
		if image, err := pe.NewFile(bytes.NewReader(raw)); err == nil {
			image.Close()
			t.Fatal("fixture must fail the original general PE parser")
		}
		pck := legacyR8Pack(t, v[0], v[1], map[string][]byte{
			"res://engine.cfg": []byte("[application]\nmain_scene=\"res://main.scn\"\n"),
			"res://main.scn": []byte("synthetic"),
		})
		if err := os.WriteFile(exe, raw, 0600); err != nil { t.Fatal(err) }
		if err := os.WriteFile(pack, pck, 0600); err != nil { t.Fatal(err) }
		d, err := detectGodot(exe)
		if err != nil || !godotLegacyCandidate(d) || d.installable() || d.Kind != "external-pck" {
			t.Fatal(v, d, err)
		}
		f, err := os.Open(exe)
		if err != nil { t.Fatal(err) }
		for _, other := range []godotDetection{
			{Root:root, Kind:"external-pck", Version:"4.3.0", PackFormat:2, Launcher:exe, PackPath:pack},
			{Root:root, Kind:"external-pck", Version:"3.2.3", PackFormat:1, Launcher:exe, PackPath:pack},
			{Root:root, Kind:"embedded-pck", Version:d.Version, PackFormat:0, Launcher:exe, PackPath:exe},
		} {
			if candidate := godotExportCandidate(other, f); candidate.ExportReady {
				t.Fatal("PE32 fallback escaped its profile", candidate)
			}
		}
		f.Close()
		for name, want := range map[string][]byte{exe:raw, pack:pck} {
			got, err := os.ReadFile(name)
			if err != nil || !bytes.Equal(got, want) { t.Fatal("read-only detection changed original", name, err) }
		}
		// A recognized PE must not circumvent any legacy PCK validation.
		bad := legacyR8Pack(t, v[0], v[1], map[string][]byte{
			"res://engine.cfg": []byte("[application]\nmain_scene=\"res://main.scn\"\n"),
			"res://override.cfg": []byte("foreign"),
		})
		if err = os.WriteFile(pack, bad, 0600); err != nil { t.Fatal(err) }
		if candidate, err := detectGodot(exe); err == nil && godotLegacyCandidate(candidate) {
			t.Fatal("unsafe PCK admitted via PE32 fallback")
		}
	}
}

func TestGodotR11PE32RejectMalformedImages(t *testing.T) {
	u := binary.LittleEndian
	for _, tc := range []struct{name string; change func([]byte) []byte}{
		{"truncated", func(b []byte) []byte{return b[:0x150]}},
		{"bad DOS signature", func(b []byte) []byte{b[0]='X';return b}},
		{"bad PE offset", func(b []byte) []byte{u.PutUint32(b[60:],0xffffffff);return b}},
		{"bad PE signature", func(b []byte) []byte{b[0x80]='X';return b}},
		{"x64 machine", func(b []byte) []byte{u.PutUint16(b[0x84:],0x8664);return b}},
		{"ARM machine", func(b []byte) []byte{u.PutUint16(b[0x84:],0x1c4);return b}},
		{"DLL", func(b []byte) []byte{u.PutUint16(b[0x96:],0x2102);return b}},
		{"not executable", func(b []byte) []byte{u.PutUint16(b[0x96:],0x100);return b}},
		{"too many sections", func(b []byte) []byte{u.PutUint16(b[0x86:],97);return b}},
		{"short optional header", func(b []byte) []byte{u.PutUint16(b[0x94:],20);return b}},
		{"wrong magic", func(b []byte) []byte{u.PutUint16(b[0x98:],0x20b);return b}},
		{"directories out of bounds", func(b []byte) []byte{u.PutUint32(b[0x98+92:],17);return b}},
		{"entry outside code", func(b []byte) []byte{u.PutUint32(b[0x98+16:],0x1800);return b}},
		{"entry section not executable", func(b []byte) []byte{u.PutUint32(b[0x98+224+36:],0x40000040);return b}},
		{"raw data outside file", func(b []byte) []byte{u.PutUint32(b[0x98+224+20:],0x10000);return b}},
		{"raw data overlaps headers", func(b []byte) []byte{u.PutUint32(b[0x98+224+20:],0x100);return b}},
		{"virtual section outside image", func(b []byte) []byte{u.PutUint32(b[0x98+224+8:],0x2000);return b}},
	} {
		t.Run(tc.name,func(t *testing.T){
			p:=filepath.Join(t.TempDir(),"bad.exe")
			if err:=os.WriteFile(p,tc.change(godotR11PE32Fixture()),0600);err!=nil{t.Fatal(err)}
			f,err:=os.Open(p);if err!=nil{t.Fatal(err)}
			defer f.Close()
			if godotLegacyPE32Image(f){t.Fatal("malformed PE32 accepted")}
		})
	}
}
