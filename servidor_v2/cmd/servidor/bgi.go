package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

const (
	bgiMaxExecutableBytes = int64(128 << 20)
	bgiMaxArchiveEntries = uint32(0xfffff)
)

var (
	bgiVersionPattern = regexp.MustCompile(`(?i)ethornell\s*-\s*buriko general interpreter\s+ver\s+([0-9.]+)\s*\(\s*build\s*:\s*([0-9]+)\s*\)`)
	bgiErrExecutable = errors.New("IA_BGI_EJECUTABLE_NO_VALIDO")
	bgiErrEngine = errors.New("IA_BGI_MOTOR_NO_RECONOCIDO")
	bgiErrTextAPI = errors.New("IA_BGI_TEXT_API_NO_ADMITIDA")
	bgiErrArchive = errors.New("IA_BGI_ARCHIVOS_ARC_NO_VALIDOS")
)

type bgiArchiveInfo struct {
	Path          string
	Format        string
	Entries       uint32
	ScriptEntries int
	Size          int64
}

type bgiDetection struct {
	Root          string
	Executable    string
	Version       string
	Build         string
	Architecture  string
	Archives      []bgiArchiveInfo
	ScriptEntries int
}

func (d bgiDetection) summary() string {
	version := d.Version
	if version == "" {
		version = "BGI"
	}
	if d.Build != "" {
		version += " build " + d.Build
	}
	formats := make([]string, 0, len(d.Archives))
	seen := map[string]bool{}
	for _, archive := range d.Archives {
		if !seen[archive.Format] {
			seen[archive.Format] = true
			formats = append(formats, archive.Format)
		}
	}
	return fmt.Sprintf("BGI / Ethornell %s · %s · %d archivos ARC · %d scripts DSC · %s",
		version, d.Architecture, len(d.Archives), d.ScriptEntries, strings.Join(formats, ", "))
}

func bgiPEInfo(raw []byte) (machine uint16, marker, textAPI bool, version, build string, err error) {
	if len(raw) < 64 || string(raw[:2]) != "MZ" {
		return 0, false, false, "", "", bgiErrExecutable
	}
	offset := uint64(binary.LittleEndian.Uint32(raw[60:64]))
	if offset < 64 || offset > 1<<20 || offset+26 > uint64(len(raw)) {
		return 0, false, false, "", "", bgiErrExecutable
	}
	header := raw[offset : offset+26]
	if string(header[:4]) != "PE\x00\x00" {
		return 0, false, false, "", "", bgiErrExecutable
	}
	machine = binary.LittleEndian.Uint16(header[4:6])
	optionalMagic := binary.LittleEndian.Uint16(header[24:26])
	if machine != 0x014c || optionalMagic != 0x010b {
		return machine, false, false, "", "", bgiErrExecutable
	}
	lower := bytes.ToLower(raw)
	marker = bytes.Contains(lower, []byte("ethornell")) ||
		bytes.Contains(lower, []byte("buriko general interpreter"))
	textAPI = bytes.Contains(lower, []byte("gdi32.dll")) && bytes.Contains(raw, []byte("TextOutA"))
	if match := bgiVersionPattern.FindSubmatch(raw); len(match) == 3 {
		version, build = string(match[1]), string(match[2])
	}
	return machine, marker, textAPI, version, build, nil
}

func bgiInspectArchive(filename string) (bgiArchiveInfo, bool) {
	var result bgiArchiveInfo
	info, err := os.Stat(filename)
	if err != nil || !info.Mode().IsRegular() || info.Size() < 16 {
		return result, false
	}
	file, err := os.Open(filename)
	if err != nil {
		return result, false
	}
	defer file.Close()

	header := make([]byte, 16)
	if _, err = file.ReadAt(header, 0); err != nil {
		return result, false
	}
	var (
		format    string
		count     uint32
		entrySize uint64
		nameSize  uint64
		offsetAt  uint64
		sizeAt    uint64
	)
	switch {
	case string(header[0:4]) == "Pack" && string(header[4:12]) == "File    ":
		format, entrySize, nameSize, offsetAt, sizeAt = "PackFile", 0x20, 0x10, 0x10, 0x14
		count = binary.LittleEndian.Uint32(header[12:16])
	case string(header[:12]) == "BURIKO ARC20":
		format, entrySize, nameSize, offsetAt, sizeAt = "BURIKO ARC20", 0x80, 0x60, 0x60, 0x64
		count = binary.LittleEndian.Uint32(header[12:16])
	default:
		return result, false
	}
	if count == 0 || count > bgiMaxArchiveEntries {
		return result, false
	}
	base := uint64(16) + uint64(count)*entrySize
	if base > uint64(info.Size()) {
		return result, false
	}
	entry := make([]byte, entrySize)
	scripts := 0
	for index := uint32(0); index < count; index++ {
		position := int64(16 + uint64(index)*entrySize)
		if _, err = file.ReadAt(entry, position); err != nil {
			return result, false
		}
		name := strings.TrimRight(string(entry[:nameSize]), "\x00")
		if name == "" || strings.Contains(name, "\x00") {
			return result, false
		}
		relative := uint64(binary.LittleEndian.Uint32(entry[offsetAt : offsetAt+4]))
		size := uint64(binary.LittleEndian.Uint32(entry[sizeAt : sizeAt+4]))
		start := base + relative
		if start > uint64(info.Size()) || size > uint64(info.Size())-start {
			return result, false
		}
		if size >= 16 {
			var signature [16]byte
			if _, err = file.ReadAt(signature[:], int64(start)); err != nil {
				return result, false
			}
			if string(signature[:15]) == "DSC FORMAT 1.00" {
				scripts++
			}
		}
	}
	result = bgiArchiveInfo{
		Path: filename, Format: format, Entries: count,
		ScriptEntries: scripts, Size: info.Size(),
	}
	return result, true
}

func detectBGI(gameEXE string) (bgiDetection, error) {
	var result bgiDetection
	absolute, err := filepath.Abs(gameEXE)
	if err != nil || !strings.EqualFold(filepath.Ext(absolute), ".exe") ||
		strings.EqualFold(filepath.Base(absolute), "BGI IA.exe") {
		return result, bgiErrExecutable
	}
	root := filepath.Dir(absolute)
	if _, err := visualNovelRegularDir(root); err != nil {
		return result, bgiErrExecutable
	}
	if _, err := visualNovelRegularFile(root, filepath.Base(absolute), bgiMaxExecutableBytes); err != nil {
		return result, bgiErrExecutable
	}
	raw, err := os.ReadFile(absolute)
	if err != nil {
		return result, bgiErrExecutable
	}
	_, marker, textAPI, version, build, err := bgiPEInfo(raw)
	if err != nil {
		return result, err
	}
	if !marker {
		return result, bgiErrEngine
	}
	if !textAPI {
		return result, bgiErrTextAPI
	}

	archives := make([]bgiArchiveInfo, 0, 8)
	seen := map[string]bool{}
	directories := []string{root, filepath.Join(root, "data"), filepath.Join(root, "Data")}
	for _, directory := range directories {
		if _, err := os.Stat(directory); err != nil {
			continue
		}
		entries, readErr := os.ReadDir(directory)
		if readErr != nil {
			continue
		}
		if len(entries) > 4096 {
			return result, bgiErrArchive
		}
		for _, entry := range entries {
			if entry.IsDir() || !strings.EqualFold(filepath.Ext(entry.Name()), ".arc") {
				continue
			}
			path := filepath.Join(directory, entry.Name())
			clean, cleanErr := filepath.Abs(path)
			if cleanErr != nil || seen[clean] {
				continue
			}
			seen[clean] = true
			if _, err := visualNovelRegularFile(directory, entry.Name(), 8<<30); err != nil {
				continue
			}
			if archive, ok := bgiInspectArchive(path); ok {
				archives = append(archives, archive)
			}
		}
	}
	if len(archives) == 0 {
		return result, bgiErrArchive
	}
	for _, archive := range archives {
		result.ScriptEntries += archive.ScriptEntries
	}
	result.Root = root
	result.Executable = absolute
	result.Version = version
	result.Build = build
	result.Architecture = "x86"
	result.Archives = archives
	return result, nil
}

// bgiReadPrefix is shared by the worker and installer to avoid loading a
// potentially multi-gigabyte game archive into memory.
func bgiReadPrefix(path string, size int) ([]byte, error) {
	if size <= 0 || size > 4096 {
		return nil, bgiErrArchive
	}
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	buffer := make([]byte, size)
	n, err := io.ReadFull(file, buffer)
	if err != nil && err != io.ErrUnexpectedEOF && err != io.EOF {
		return nil, err
	}
	return buffer[:n], nil
}
