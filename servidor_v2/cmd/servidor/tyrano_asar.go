package main

// Electron exports use a Chromium pickle header followed by packed data.
// Only renderer resources are admitted. Do not launch the Electron host,
// follow archive links, import saves, or expose node_modules/main.js.
import (
	"encoding/binary"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
)

const tyranoASARMaxHeader = 16 * 1024 * 1024

type tyranoASARNode struct {
	Files    map[string]tyranoASARNode `json:"files"`
	Size     *uint64                   `json:"size"`
	Offset   string                    `json:"offset"`
	Unpacked bool                      `json:"unpacked"`
	Link     string                    `json:"link"`
}

type tyranoASARRange struct { start, size uint64 }

func tyranoASARRendererPlan(p *tyranoPlan, archive string) error {
	if !ordinary(archive) || !vxaceCloneOrdinaryPath(archive) ||
		vxaceCloneCheckAncestors(filepath.Dir(archive)) != nil {
		return tyranoErr("ASAR_NO_VERIFICADO")
	}
	f, err := os.Open(archive)
	if err != nil { return tyranoErr("ASAR_NO_LEIBLE") }
	st, err := f.Stat()
	if err != nil || st.Size() < 16 || uint64(st.Size()) > tyranoMaxTotal {
		f.Close(); return tyranoErr("ASAR_LIMITES")
	}
	if p.opened != nil { p.opened.Close() }
	p.opened, p.before, p.archivePath = f, st, archive
	p.mode = "electron-asar"
	if err := tyranoASARInventory(p, f, uint64(st.Size())); err != nil { return err }
	return p.verify()
}

func tyranoASARInventory(p *tyranoPlan, f io.ReaderAt, fileSize uint64) error {
	var h [16]byte
	if _, err := f.ReadAt(h[:], 0); err != nil { return tyranoErr("ASAR_CABECERA") }
	u := binary.LittleEndian
	first, header, payload, length := uint64(u.Uint32(h[0:4])), uint64(u.Uint32(h[4:8])), uint64(u.Uint32(h[8:12])), uint64(u.Uint32(h[12:16]))
	base := 8 + header
	if first != 4 || header < 8 || header > tyranoASARMaxHeader || payload+4 != header ||
		length == 0 || length+4 > payload || payload-(length+4) > 3 || payload%4 != 0 || base > fileSize {
		return tyranoErr("ASAR_CABECERA")
	}
	raw := make([]byte, int(length))
	if _, err := f.ReadAt(raw, 16); err != nil { return tyranoErr("ASAR_CABECERA") }
	if !tyranoASARUniqueJSON(raw) { return tyranoErr("ASAR_INDICE_INVALIDO") }
	var root tyranoASARNode
	if err := json.Unmarshal(raw, &root); err != nil || root.Files == nil || root.Size != nil {
		return tyranoErr("ASAR_INDICE_INVALIDO")
	}
	seen := map[string]bool{}
	var ranges []tyranoASARRange
	var walk func(map[string]tyranoASARNode, string, int) error
	walk = func(files map[string]tyranoASARNode, prefix string, depth int) error {
		if depth > 64 { return tyranoErr("ASAR_LIMITES") }
		for component, node := range files {
			if !webEmbedSafeName(component) || strings.Contains(component, "/") { return tyranoErr("ASAR_RUTA_INVALIDA") }
			name := component
			if prefix != "" { name = prefix + "/" + component }
			if !webEmbedSafeName(name) { return tyranoErr("ASAR_RUTA_INVALIDA") }
			// Native host scripts are not renderer assets. Reject native
			// resources elsewhere via the existing TYRANO allowlist.
			if prefix == "" && (strings.EqualFold(component,"node_modules") || strings.EqualFold(component,"main.js")) {
				p.skipped++; continue
			}
			if node.Link != "" || node.Unpacked { return &tyranoResourceError{code:"ASAR_RECURSO_EXTERNO",name:name} }
			if node.Files != nil {
				if node.Size != nil || node.Offset != "" { return tyranoErr("ASAR_INDICE_INVALIDO") }
				if tyranoPackagingMetadata(name) || tyranoSavePath(name+"/") { p.skipped++; continue }
				if err := walk(node.Files,name,depth+1); err != nil { return err }
				continue
			}
			if node.Size == nil || node.Offset == "" || strings.Trim(node.Offset, "0123456789") != "" {
				return tyranoErr("ASAR_INDICE_INVALIDO")
			}
			off,err := strconv.ParseUint(node.Offset,10,64)
			if err != nil || off > fileSize-base || *node.Size > fileSize-base-off { return tyranoErr("ASAR_OFFSET_INVALIDO") }
			if *node.Size > 0 { ranges = append(ranges, tyranoASARRange{base+off,*node.Size}) }
			if err:=p.add(tyranoEntry{name:name,size:*node.Size,asar:f,asarOffset:int64(base+off)},seen);err!=nil { return err }
		}
		return nil
	}
	if err:=walk(root.Files,"",0);err!=nil{return err}
	sort.Slice(ranges,func(i,j int)bool{return ranges[i].start<ranges[j].start})
	for i:=1;i<len(ranges);i++ { if ranges[i].start < ranges[i-1].start+ranges[i-1].size { return tyranoErr("ASAR_OFFSET_SOLAPADO") } }
	return nil
}

// encoding/json otherwise silently accepts duplicate keys. Reject ambiguous
// headers before constructing the file inventory.
func tyranoASARUniqueJSON(raw []byte) bool {
	d := json.NewDecoder(strings.NewReader(string(raw)))
	d.UseNumber()
	var value func(int) bool
	value = func(depth int) bool {
		if depth>128{return false}
		t,err:=d.Token();if err!=nil{return false}
		switch t {
		case json.Delim('{'):
			seen:=map[string]bool{}
			for d.More(){
				k,e:=d.Token();s,ok:=k.(string);if e!=nil||!ok||seen[s]{return false};seen[s]=true
				if !value(depth+1){return false}
			}
			close,e:=d.Token();return e==nil&&close==json.Delim('}')
		case json.Delim('['):
			for d.More(){if !value(depth+1){return false}}
			close,e:=d.Token();return e==nil&&close==json.Delim(']')
		case json.Delim('}'),json.Delim(']'):return false
		default:return true
		}
	}
	if !value(0){return false}
	_,err:=d.Token();return err==io.EOF
}

// Only the standard sibling Electron renderer is considered, and only for
// a previously verified PE selected by the user.
func tyranoSiblingASAR(p *tyranoPlan, original error) error {
	archive:=filepath.Join(filepath.Dir(p.source),"resources","app.asar")
	if _,err:=os.Lstat(archive);os.IsNotExist(err){return original}
	return tyranoASARRendererPlan(p,archive)
}
