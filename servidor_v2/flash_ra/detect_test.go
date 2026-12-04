package flashra

import (
	"bytes"
	"compress/zlib"
	"encoding/binary"
	"io"
	"os"
	"path/filepath"
	"testing"
)

func sample(as3 bool) []byte {
	bits := []byte{}
	put := func(v, n int) {
		for i := n - 1; i >= 0; i-- {
			bits = append(bits, byte((v>>i)&1))
		}
	}
	put(15, 5)
	for _, v := range []int{0, 16000, 0, 12000} {
		put(v, 15)
	}
	body := make([]byte, (len(bits)+7)/8)
	for i, b := range bits {
		body[i/8] |= b << uint(7-i%8)
	}
	body = append(body, 0, 30, 1, 0, 0x44, 0x11, 0, 0, 0, 0, 0, 0)
	if as3 {
		body[len(body)-6] = 8
	}
	raw := append([]byte("FWS\x0b\x00\x00\x00\x00"), body...)
	binary.LittleEndian.PutUint32(raw[4:8], uint32(len(raw)))
	return raw
}
func TestDetectFamiliesAndCompression(t *testing.T) {
	for _, as3 := range []bool{true, false} {
		for _, c := range []bool{true, false} {
			raw := sample(as3)
			if c {
				var b bytes.Buffer
				w := zlib.NewWriter(&b)
				w.Write(raw[8:])
				w.Close()
				raw = append(append([]byte{}, raw[:8]...), b.Bytes()...)
				raw[0] = 'C'
			}
			p := filepath.Join(t.TempDir(), "game.swf")
			os.WriteFile(p, raw, 0600)
			r, e := Inspect(p)
			if e != nil || r.Width != 800 || r.Height != 600 || r.FPS != 30 || ((r.Backend == "AVM2") != as3) {
				t.Fatalf("%+v %v", r, e)
			}
		}
	}
}
func TestTruncatedNeverAccepted(t *testing.T) {
	raw := sample(true)
	p := filepath.Join(t.TempDir(), "game.swf")
	for n := 0; n < len(raw); n++ {
		os.WriteFile(p, raw[:n], 0600)
		if _, e := Inspect(p); e == nil {
			t.Fatalf("accepted truncation %d", n)
		}
	}
}
func testAssets() map[string]Asset {
	out := map[string]Asset{}
	for _, rel := range Required() {
		b := []byte("test-fixture-not-executable-" + rel)
		out[rel] = Asset{SHA: Hash(b), Size: int64(len(b)), Open: func() (io.ReadCloser, error) { return io.NopCloser(bytes.NewReader(b)), nil }}
	}
	return out
}
func TestInstallVerifyRestorePreservesOriginal(t *testing.T) {
	game := t.TempDir()
	original := filepath.Join(game, "test.swf")
	raw := sample(true)
	os.WriteFile(original, raw, 0600)
	os.WriteFile(filepath.Join(game, "save.sol"), []byte("unchanged"), 0600)
	if e := Install(original, testAssets()); e != nil {
		t.Fatal(e)
	}
	if _, e := Verify(game); e != nil {
		t.Fatal(e)
	}
	memory := filepath.Join(game, filepath.FromSlash(Folder), "memory.sqlite3")
	os.WriteFile(memory, []byte("keep"), 0600)
	if e := Restore(game); e != nil {
		t.Fatal(e)
	}
	if b, _ := os.ReadFile(original); !bytes.Equal(b, raw) {
		t.Fatal("original modified")
	}
	if b, _ := os.ReadFile(memory); string(b) != "keep" {
		t.Fatal("memory removed")
	}
	if b, _ := os.ReadFile(filepath.Join(game, "save.sol")); string(b) != "unchanged" {
		t.Fatal("save changed")
	}
}
func TestAlteredFileBlocksRestore(t *testing.T) {
	game := t.TempDir()
	p := filepath.Join(game, "test.swf")
	os.WriteFile(p, sample(true), 0600)
	if e := Install(p, testAssets()); e != nil {
		t.Fatal(e)
	}
	owned := filepath.Join(game, filepath.FromSlash(Folder), "adapter.swf")
	os.WriteFile(owned, []byte("foreign replacement"), 0600)
	if e := Restore(game); e == nil {
		t.Fatal("foreign file removed")
	}
	if b, _ := os.ReadFile(owned); string(b) != "foreign replacement" {
		t.Fatal("foreign mutation")
	}
}
func TestInstallerRefusesAVM1AndBadHash(t *testing.T) {
	game := t.TempDir()
	p := filepath.Join(game, "test.swf")
	os.WriteFile(p, sample(false), 0600)
	if e := Install(p, testAssets()); e == nil {
		t.Fatal("AVM1 falsely supported")
	}
	os.WriteFile(p, sample(true), 0600)
	a := testAssets()
	x := a["adapter.swf"]
	x.SHA = Hash([]byte("wrong"))
	a["adapter.swf"] = x
	if e := Install(p, a); e == nil {
		t.Fatal("bad asset accepted")
	}
	if _, e := os.Stat(filepath.Join(game, Launcher)); !os.IsNotExist(e) {
		t.Fatal("failed install activated")
	}
}

func TestReinstallPreservesMemoryAndBlocksLiveSession(t *testing.T) {
	game := t.TempDir()
	p := filepath.Join(game, "test.swf")
	os.WriteFile(p, sample(true), 0600)
	if e := Install(p, testAssets()); e != nil {
		t.Fatal(e)
	}
	memory := filepath.Join(game, filepath.FromSlash(Folder), "memory.sqlite3")
	os.WriteFile(memory, []byte("keep"), 0600)
	release, e := lockSession(game)
	if e != nil {
		t.Fatal(e)
	}
	if e := Restore(game); e == nil {
		release()
		t.Fatal("restored active session")
	}
	release()
	if e := Restore(game); e != nil {
		t.Fatal(e)
	}
	if e := Install(p, testAssets()); e != nil {
		t.Fatal(e)
	}
	if _, e := Verify(game); e != nil {
		t.Fatal(e)
	}
	if b, _ := os.ReadFile(memory); string(b) != "keep" {
		t.Fatal("reinstall erased memory")
	}
}
