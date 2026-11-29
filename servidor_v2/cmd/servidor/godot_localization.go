package main

// Read-only, deliberately narrow reader of Godot 1.x–4.x RSRC
// PHashTranslation / OptimizedTranslation resources. The native format is documented by
// Godot's core/io/resource_format_binary.cpp and
// core/string/optimized_translation.cpp (MIT, Godot contributors).
// It reads only plain arrays and strings. No Godot object construction,
// arbitrary Variant decoding, external dependencies, script evaluation,
// hash-key replacement, or changes to the original resource.
//
// SMAZ reverse dictionary, from Godot thirdparty/misc/smaz.c.
// Preserve the following upstream license with the source and distribution.
/*
Copyright (c) 2006-2009, Salvatore Sanfilippo
All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

    * Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
    * Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
    * Neither the name of Smaz nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
*/

import (
    "encoding/binary"
    "strings"
    "unicode/utf8"
)

var godotSmazReverse = [...]string{
    " ", "the", "e", "t", "a", "of", "o", "and", "i", "n", "s", "e ",
    "r", " th", " t", "in", "he", "th", "h", "he ", "to", "\r\n", "l", "s ",
    "d", " a", "an", "er", "c", " o", "d ", "on", " of", "re", "of ", "t ",
    ", ", "is", "u", "at", "   ", "n ", "or", "which", "f", "m", "as", "it",
    "that", "\n", "was", "en", "  ", " w", "es", " an", " i", "\r", "f ", "g",
    "p", "nd", " s", "nd ", "ed ", "w", "ed", "http://", "for", "te", "ing", "y ",
    "The", " c", "ti", "r ", "his", "st", " in", "ar", "nt", ",", " to", "y",
    "ng", " h", "with", "le", "al", "to ", "b", "ou", "be", "were", " b", "se",
    "o ", "ent", "ha", "ng ", "their", "\"", "hi", "from", " f", "in ", "de", "ion",
    "me", "v", ".", "ve", "all", "re ", "ri", "ro", "is ", "co", "f t", "are",
    "ea", ". ", "her", " m", "er ", " p", "es ", "by", "they", "di", "ra", "ic",
    "not", "s, ", "d t", "at ", "ce", "la", "h ", "ne", "as ", "tio", "on ", "n t",
    "io", "we", " a ", "om", ", a", "s o", "ur", "li", "ll", "ch", "had", "this",
    "e t", "g ", "e\r\n", " wh", "ere", " co", "e o", "a ", "us", " d", "ss", "\n\r\n",
    "\r\n\r", "=\"", " be", " e", "s a", "ma", "one", "t t", "or ", "but", "el", "so",
    "l ", "e s", "s,", "no", "ter", " wa", "iv", "ho", "e a", " r", "hat", "s t",
    "ns", "ch ", "wh", "tr", "ut", "/", "have", "ly ", "ta", " ha", " on", "tha",
    "-", " l", "ati", "en ", "pe", " re", "there", "ass", "si", " fo", "wa", "ec",
    "our", "who", "its", "z", "fo", "rs", ">", "ot", "un", "<", "im", "th ",
    "nc", "ate", "><", "ver", "ad", " we", "ly", "ee", " n", "id", " cl", "ac",
    "il", "</", "rt", " wi", "div", "e, ", " it", "whi", " ma", "ge", "x", "e c",
    "men", ".com",
}

const godotLocaleMax = 16 << 20
const godotLocaleMessagesMax = 100000

type godotLocaleReader struct {
	raw []byte
	pos int
	bad bool
}
func (r *godotLocaleReader) take(n int) []byte {
	if r.bad || n<0 || r.pos<0 || r.pos>len(r.raw) || n>len(r.raw)-r.pos {
		r.bad=true
		return nil
	}
	out:=r.raw[r.pos:r.pos+n]
	r.pos+=n
	return out
}
func (r *godotLocaleReader) u32() uint32 {
	b:=r.take(4);if len(b)!=4{return 0}
	return binary.LittleEndian.Uint32(b)
}
func (r *godotLocaleReader) u64() uint64 {
	b:=r.take(8);if len(b)!=8{return 0}
	return binary.LittleEndian.Uint64(b)
}
func (r *godotLocaleReader) str() string {
	n:=r.u32()
	if n==0||n>1<<20{r.bad=true;return ""}
	b:=r.take(int(n))
	if len(b)==0||b[len(b)-1]!=0||!utf8.Valid(b[:len(b)-1])||strings.IndexByte(string(b[:len(b)-1]),0)>=0{r.bad=true;return ""}
	return string(b[:len(b)-1])
}
func (r *godotLocaleReader) array(width int) []byte {
	n:=r.u32()
	if n>godotLocaleMax/uint32(width){r.bad=true;return nil}
	b:=r.take(int(n)*width)
	r.take((-len(b))&3)
	return b
}
func godotSmazMessage(raw []byte, expected int) (string,bool) {
	if expected<=0||expected>godotLocaleMax||len(raw)==0||len(raw)>expected{return "",false}
	var b []byte
	if len(raw)==expected {
		b=raw
	}else{
		b=make([]byte,0,expected)
		for i:=0;i<len(raw);{
			code:=raw[i];i++
			if code<254 {
				v:=godotSmazReverse[code]
				if len(v)>expected-len(b){return "",false}
				b=append(b,v...)
			}else{
				n:=1
				if code==255{
					if i>=len(raw){return "",false}
					n=int(raw[i])+1;i++
				}
				if n>len(raw)-i||n>expected-len(b){return "",false}
				b=append(b,raw[i:i+n]...);i+=n
			}
		}
	}
	if len(b)!=expected||!utf8.Valid(b){return "",false}
	if b[len(b)-1]==0{b=b[:len(b)-1]}
	if strings.IndexByte(string(b),0)>=0{return "",false}
	return string(b),true
}

// Decode complete native catalogues transactionally. On a corrupt or
// unsupported resource return no messages; the caller counts it omitted.
// The default Translation locale is "en"; explicit other locales are
// accepted only for en/ja, never feed Russian/other language into EN OPUS.
func godotReadOptimizedTranslation(raw []byte)([]string,bool){
	if len(raw)<100||len(raw)>godotPrepareFileLimit{return nil,false}
	r:=godotLocaleReader{raw:raw}

	if string(r.take(4))!="RSRC"||r.u32()!=0||r.u32()!=0{return nil,false}
	major,minor,format:=r.u32(),r.u32(),r.u32()
	versionOK:=false
	switch major{
	case 1:versionOK=minor<=1&&format==0
	case 2:versionOK=minor<=1&&format==1
	case 3:versionOK=minor<=6&&format>=1&&format<=3
	case 4:versionOK=minor<=7&&format>=4&&format<=6
	}
	class:=r.str()
	if !versionOK||r.bad||r.u64()!=0{return nil,false}
	if major==4{
		if class!="OptimizedTranslation"{return nil,false}
		flags:=r.u32()
		// Named scene IDs and UIDs only. No script-class, object or unknown flags.
		if flags&^uint32(3)!=0{return nil,false}
		r.u64()
		r.take(44)
	}else{
		if class!="PHashTranslation"{return nil,false}
		// Original ResourceInteractiveLoaderBinary::open (1.x–3.x)
		// reserves fourteen uint32 fields after the metadata offset.
		r.take(56)
	}
	n:=r.u32()
	if r.bad||n==0||n>128{return nil,false}
	names:=make([]string,int(n))
	seenNames:=map[string]bool{}
	for i:=range names{
		names[i]=r.str()
		if r.bad||names[i]==""||seenNames[names[i]]{return nil,false}
		seenNames[names[i]]=true
	}
	// Exactly one local native resource, no ext/subresources.
	if r.u32()!=0||r.u32()!=1||!strings.HasPrefix(r.str(),"local://"){return nil,false}
	off:=r.u64()
	if r.bad||off!=uint64(r.pos)||off>=uint64(len(raw))||r.str()!=class{return nil,false}
	props:=r.u32()
	if r.bad||props==0||props>uint32(len(names)){return nil,false}
	locale:="en"
	var hashTable,bucketTable,stringsTable []byte
	seen:=map[string]bool{}
	for i:=uint32(0);i<props;i++{
		idx,kind:=r.u32(),r.u32()
		if r.bad||idx>=uint32(len(names)){return nil,false}
		name:=names[idx]
		if seen[name]{return nil,false};seen[name]=true
		switch name{
		case "locale":
			if kind!=5{return nil,false};locale=r.str()
		case "hash_table":
			if kind!=32{return nil,false};hashTable=r.array(4)
		case "bucket_table":
			if kind!=32{return nil,false};bucketTable=r.array(4)
		case "strings":
			if kind!=31{return nil,false};stringsTable=r.array(1)
		case "script":
			// Native nil or empty resource reference only.
			if kind!=1&&(kind!=24||r.u32()!=0){return nil,false}
		case "resource_local_to_scene":
			if kind!=2||r.u32()>1{return nil,false}
		case "resource_name","plural_rules_override":
			if kind!=5{return nil,false};r.str()
		case "messages":
			// Native optimized resources inherit an empty base map. Older
			// Translation stores that base map as a string array.
			want:=uint32(26)
			if major<4{want=34}
			if kind!=want||r.u32()!=0{return nil,false}
		default:return nil,false
		}
		if r.bad{return nil,false}
	}
	if string(r.take(4))!="RSRC"||r.bad||r.pos!=len(raw)||len(hashTable)==0||len(bucketTable)==0||len(stringsTable)==0{return nil,false}
	lang:=strings.ToLower(strings.Split(strings.ReplaceAll(locale,"-","_"),"_")[0])
	if lang!="en"&&lang!="ja"{return nil,false}
	u:=binary.LittleEndian
	buckets:=len(bucketTable)/4
	used:=make([]bool,buckets)
	at:=func(i int)uint32{return u.Uint32(bucketTable[i*4:])}
	out:=[]string{}
	decoded:=0
	for i:=0;i<len(hashTable);i+=4{
		offset:=u.Uint32(hashTable[i:])
		if offset==0xffffffff{continue}
		if uint64(offset)+2>uint64(buckets){return nil,false}
		p:=int(offset)
		count:=at(p)
		if count==0||count>godotLocaleMessagesMax||at(p+1)==0||uint64(p)+2+4*uint64(count)>uint64(buckets)||len(out)+int(count)>godotLocaleMessagesMax{return nil,false}
		last:=p+2+4*int(count)
		for k:=p;k<last;k++{if used[k]{return nil,false};used[k]=true}
		keys:=map[uint32]bool{}
		for k:=p+2;k<last;k+=4{
			key,ofs,compressed,uncompressed:=at(k),at(k+1),at(k+2),at(k+3)
			if keys[key]||compressed==0||compressed>uncompressed||uint64(ofs)+uint64(compressed)>uint64(len(stringsTable))||uncompressed>godotLocaleMax||decoded+int(uncompressed)>godotLocaleMax{return nil,false}
			keys[key]=true
			message,ok:=godotSmazMessage(stringsTable[int(ofs):int(ofs+compressed)],int(uncompressed))
			if !ok{return nil,false}
			decoded+=int(uncompressed)
			out=append(out,message)
		}
	}
	for _,b:=range used{if !b{return nil,false}}
	return out,len(out)>0
}
