package main

import (
 "archive/zip"
 "encoding/binary"
 "io"
 "os"
 "strings"
 "testing"

 "servidor-v2/unity_ra"
)

// Validate the compiled release policy against the actual packed ZIP.
// No private model, game text, or archive contents are printed.
func TestFlashRA02PackagedAdapterGate(t *testing.T) {
 path := os.Getenv("FLASH_RA02_PACKAGE")
 if path == "" { t.Skip("only for the sealed Windows experimental package") }
 pins, err := unityra.InstallProfiles()
 if err != nil { t.Fatalf("compiled profiles: %v", err) }
 if len(pins) != 2 { t.Fatalf("compiled profiles count: %d", len(pins)) }
 f, err := os.Open(path)
 if err != nil { t.Fatal(err) }
 defer f.Close()
 st, err := f.Stat()
 if err != nil { t.Fatal(err) }
 footer := make([]byte, 56)
 if _, err = f.ReadAt(footer, st.Size()-56); err != nil { t.Fatal(err) }
 size := int64(binary.LittleEndian.Uint64(footer[:8]))
 zr, err := zip.NewReader(io.NewSectionReader(f, st.Size()-56-size, size), size)
 if err != nil { t.Fatal(err) }
 count := 0
 for _, item := range zr.File {
  if !strings.HasPrefix(item.Name, "unity-ra/") { continue }
  count++
  id := strings.TrimSuffix(strings.TrimPrefix(item.Name, "unity-ra/"), ".zip")
  pin, err := unityra.InstallProfileByID(id)
  if err != nil { t.Fatalf("archive %d profile authorization: %v", count, err) }
  if item.Name != unityra.ArchiveName(pin) { t.Fatalf("archive %d: name mismatch", count) }
  if !item.Mode().IsRegular() { t.Fatalf("archive %d: ZIP mode not regular: %s", count, item.Mode()) }
  if item.UncompressedSize64 == 0 || item.UncompressedSize64 > 128<<20 { t.Fatalf("archive %d: ZIP size invalid", count) }
 }
 if count != len(pins) { t.Fatalf("packed profiles: %d, compiled: %d", count, len(pins)) }
 pkg, err := readPackage(path)
 if err != nil { t.Fatalf("full package reader: %v", err) }
 defer pkg.Close()
 a, err := raAuditPackage(pkg, false)
 if err != nil { t.Fatalf("package audit: %v", err) }
 if a.ExperimentalProfiles != 2 { t.Fatalf("experimental profile audit count: %d", a.ExperimentalProfiles) }
 t.Log("FLASH_RA02_COMPILED_POLICY_AND_PACKAGE_PASS")
}
