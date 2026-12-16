// Package flashra implements the independent Flash installer contract.
package flashra

import (
	"bytes"
	"compress/zlib"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

const MaxInput = int64(512 << 20)
const MaxSWF = int64(128 << 20)
const Folder = "IA Traductora/Flash"
const Launcher = "Jugar Flash con IA.exe"

type Profile struct {
	Version     int     `json:"version"`
	Backend     string  `json:"backend"`
	Compression string  `json:"compression"`
	Width       float64 `json:"width"`
	Height      float64 `json:"height"`
	FPS         float64 `json:"fps"`
	SHA256      string  `json:"sha256"`
	Container   string  `json:"container"`
	Tags        int     `json:"tags"`
}

func Error(code string) error { return errors.New("FLASH_" + code) }
func Hash(b []byte) string    { s := sha256.Sum256(b); return hex.EncodeToString(s[:]) }
func SafeCode(e error) string {
	if e == nil {
		return "FLASH_OK"
	}
	s := e.Error()
	if strings.HasPrefix(s, "FLASH_") && len(s) < 100 && !strings.ContainsAny(s, " /\\:\n\r") {
		return s
	}
	return "FLASH_IO_ERROR"
}
func Ordinary(p string, dir bool) error {
	a, e := filepath.Abs(p)
	if e != nil {
		return Error("PATH")
	}
	for c := a; ; c = filepath.Dir(c) {
		s, e := os.Lstat(c)
		if e != nil {
			return Error("FILE_MISSING")
		}
		if s.Mode()&os.ModeSymlink != 0 || reparse(s) {
			return Error("LINK_REFUSED")
		}
		if c == a {
			if dir != s.IsDir() || (!dir && !s.Mode().IsRegular()) {
				return Error("FILE_TYPE")
			}
		} else if !s.IsDir() {
			return Error("PATH")
		}
		if filepath.Dir(c) == c {
			break
		}
	}
	return nil
}
func ReadFile(p string, limit int64) ([]byte, error) {
	if e := Ordinary(p, false); e != nil {
		return nil, e
	}
	f, e := os.Open(p)
	if e != nil {
		return nil, Error("READ")
	}
	defer f.Close()
	s, e := f.Stat()
	if e != nil || s.Size() > limit {
		return nil, Error("INPUT_LIMIT")
	}
	b, e := io.ReadAll(io.LimitReader(f, limit+1))
	if e != nil || int64(len(b)) > limit {
		return nil, Error("READ")
	}
	return b, nil
}
func Decode(raw []byte) ([]byte, string, error) {
	kind := "SWF"
	if int64(len(raw)) > MaxInput {
		return nil, kind, Error("INPUT_LIMIT")
	}
	if len(raw) >= 2 && string(raw[:2]) == "MZ" {
		kind = "projector"
		if len(raw) < 72 || !bytes.Equal(raw[len(raw)-8:len(raw)-4], []byte{0x56, 0x34, 0x12, 0xfa}) {
			return nil, kind, Error("PROJECTOR_UNRECOGNIZED")
		}
		off := int(binary.LittleEndian.Uint32(raw[60:64]))
		n := int(binary.LittleEndian.Uint32(raw[len(raw)-4:]))
		if off < 64 || off > 1<<20 || off+24 > len(raw) || string(raw[off:off+4]) != "PE\x00\x00" {
			return nil, kind, Error("PROJECTOR_PE")
		}
		if n < 12 || int64(n) > MaxSWF || n > len(raw)-off-32 {
			return nil, kind, Error("PROJECTOR_LENGTH")
		}
		raw = raw[len(raw)-8-n : len(raw)-8]
	}
	if len(raw) < 12 {
		return nil, kind, Error("HEADER_TRUNCATED")
	}
	size := int64(binary.LittleEndian.Uint32(raw[4:8]))
	if size < 12 || size > MaxSWF || raw[3] < 1 || raw[3] > 50 {
		return nil, kind, Error("HEADER_INVALID")
	}
	switch string(raw[:3]) {
	case "ZWS":
		return nil, kind, Error("LZMA_PROFILE_PENDING")
	case "CWS":
		if raw[3] < 6 {
			return nil, kind, Error("COMPRESSION_VERSION")
		}
		reader := bytes.NewReader(raw[8:])
		z, e := zlib.NewReader(reader)
		if e != nil {
			return nil, kind, Error("COMPRESSION_INVALID")
		}
		body, e := io.ReadAll(io.LimitReader(z, size-8+1))
		closeErr := z.Close()
		if e != nil || closeErr != nil || int64(len(body)) != size-8 || reader.Len() != 0 {
			return nil, kind, Error("COMPRESSION_LENGTH")
		}
		out := append([]byte{}, raw[:8]...)
		out[0] = 'F'
		raw = append(out, body...)
	case "FWS":
	default:
		return nil, kind, Error("FORMAT_UNRECOGNIZED")
	}
	if int64(len(raw)) != size {
		return nil, kind, Error("LENGTH_MISMATCH")
	}
	return raw, kind, nil
}
func Inspect(file string) (Profile, error) {
	var p Profile
	raw, e := ReadFile(file, MaxInput)
	if e != nil {
		return p, e
	}
	p.SHA256 = Hash(raw)
	p.Compression = string(raw[:min(3, len(raw))])
	b, k, e := Decode(raw)
	p.Container = k
	if e != nil {
		return p, e
	}
	p.Version = int(b[3])
	bit := 64
	take := func(n int) (int, error) {
		if n < 1 || bit+n > len(b)*8 {
			return 0, Error("RECT_TRUNCATED")
		}
		v := 0
		for j := 0; j < n; j++ {
			v = (v << 1) | int((b[bit/8]>>(7-bit%8))&1)
			bit++
		}
		return v, nil
	}
	n, _ := take(5)
	if n < 1 || n > 31 {
		return p, Error("RECT_INVALID")
	}
	v := [4]int{}
	for i := range v {
		x, e := take(n)
		if e != nil {
			return p, e
		}
		if x&(1<<(n-1)) != 0 {
			x -= 1 << n
		}
		v[i] = x
	}
	pos := (bit + 7) / 8
	p.Width = float64(v[1]-v[0]) / 20
	p.Height = float64(v[3]-v[2]) / 20
	if p.Width < 1 || p.Width > 8192 || p.Height < 1 || p.Height > 8192 || pos+4 > len(b) {
		return p, Error("STAGE_INVALID")
	}
	p.FPS = float64(binary.LittleEndian.Uint16(b[pos:pos+2])) / 256
	if p.FPS < 1 || p.FPS > 240 {
		return p, Error("FRAME_RATE_INVALID")
	}
	pos += 4
	as3, abc, end := false, false, false
	for pos+2 <= len(b) {
		h := int(binary.LittleEndian.Uint16(b[pos : pos+2]))
		pos += 2
		code, size := h>>6, h&63
		if size == 63 {
			if pos+4 > len(b) {
				return p, Error("TAG_TRUNCATED")
			}
			size = int(binary.LittleEndian.Uint32(b[pos : pos+4]))
			pos += 4
		}
		if size < 0 || size > len(b)-pos {
			return p, Error("TAG_TRUNCATED")
		}
		t := b[pos : pos+size]
		pos += size
		p.Tags++
		if p.Tags > 200000 {
			return p, Error("TAG_LIMIT")
		}
		if code == 69 {
			if len(t) != 4 {
				return p, Error("ATTRIBUTES_INVALID")
			}
			as3 = binary.LittleEndian.Uint32(t)&8 != 0
		}
		if code == 82 || code == 72 {
			abc = true
		}
		if code == 0 {
			if size != 0 || pos != len(b) {
				return p, Error("TRAILING_BYTES")
			}
			end = true
			break
		}
	}
	if !end {
		return p, Error("END_TAG_MISSING")
	}
	if abc && !as3 {
		return p, Error("AS3_ATTRIBUTES_MISSING")
	}
	p.Backend = "AVM1"
	if as3 {
		p.Backend = "AVM2"
	}
	return p, nil
}
func (p Profile) Summary() string {
	return fmt.Sprintf("[FLASH_PROFILE] %s | SWF %d | %s | %s\r\nEscenario: %.0fx%.0f | FPS original: %.2f | Etiquetas: %d\r\nLa deteccion no demuestra traduccion. RA01: TextField AS3; otros perfiles pendientes.", p.Container, p.Version, p.Backend, p.Compression, p.Width, p.Height, p.FPS, p.Tags)
}
