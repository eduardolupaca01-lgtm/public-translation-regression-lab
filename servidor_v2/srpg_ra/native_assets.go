package srpgra

import (
    "bytes"
    "io"
)

const Launcher="Jugar SRPG con IA.exe"
const Codec="engine/srpg-project-codec.exe"
const CodecLicense="engine/SRPG_CODEC_LICENSE.txt"
const LauncherAsset="native/launcher.exe"

var nativeCodec,nativeLicense,nativeLauncher []byte

func nativeAsset(b []byte) Asset {
    return Asset{SHA:hashBytes(b),Size:int64(len(b)),Open:func()(io.ReadCloser,error){return io.NopCloser(bytes.NewReader(b)),nil}}
}
func NativeAssets()(map[string]Asset,error){
    if len(nativeCodec)<1024||len(nativeLauncher)<1024||len(nativeLicense)<100{return nil,Err("NATIVE_NOT_BUILT")}
    return map[string]Asset{Codec:nativeAsset(nativeCodec),CodecLicense:nativeAsset(nativeLicense),LauncherAsset:nativeAsset(nativeLauncher)},nil
}
