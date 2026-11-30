"""Owned synthetic Windows-layout fixtures; not Unity engine binaries."""
import json,struct
from pathlib import Path
from player import digest
from installer import build_package,REQUIRED

def write_pe(path,arch="x64"):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    machine,opt,magic=(0x14c,224,0x10b) if arch=="x86" else (0x8664,240,0x20b)
    buf=bytearray(64+24+opt+40+32)
    buf[:2]=b"MZ";struct.pack_into("<I",buf,60,64)
    buf[64:68]=b"PE\0\0"
    struct.pack_into("<HHIIIHH",buf,68,machine,1,0,0,0,opt,0x0002)
    struct.pack_into("<H",buf,88,magic)
    buf[64+24+opt:64+24+opt+8]=b".text\0\0\0"
    p.write_bytes(buf);return p
def write_serialized(path,version="2022.3.62f1",fmt=17):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    field=version.encode("ascii")+b"\0";start=48 if fmt>=22 else 20
    size=start+len(field)+64;offset=start+len(field)
    if fmt>=22:head=struct.pack(">IIII",0,0,fmt,0)+b"\0"*4+struct.pack(">IQQQ",len(field),size,offset,0)
    else:head=struct.pack(">IIII",len(field),size,fmt,offset)+b"\0"*4
    p.write_bytes(head+field+b"\0"*64)
    return p
def make_game(root,backend="mono",version="2022.3.62f1",arch="x64",steam=False,fmt=17):
    root=Path(root);root.mkdir(parents=True)
    exe=write_pe(root/"Game.exe",arch)
    data=root/"Game_Data";data.mkdir()
    write_serialized(data/"globalgamemanagers",version,fmt)
    write_pe(root/"UnityPlayer.dll",arch)
    if backend=="mono":
        adapter=write_pe(data/"Managed/Assembly-CSharp.dll","x86")
        write_pe(root/"MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll",arch)
    else:
        adapter=write_pe(root/"GameAssembly.dll",arch)
        meta=data/"il2cpp_data/Metadata/global-metadata.dat";meta.parent.mkdir(parents=True)
        meta.write_bytes(b"\xaf\x1b\xb1\xfa"+(29).to_bytes(4,"little")+b"\0"*128)
    if steam:write_pe(data/"Plugins/x86_64/steam_api64.dll",arch)
    (root/"save.dat").write_bytes(b"original-save")
    approval=root/"unity-translation-owner.json"
    data={"schema":"ia-unity-owner-v1","exe":exe.name,"exe_sha256":digest(exe),"backend":backend,
          "adapter":adapter.relative_to(root).as_posix(),"adapter_sha256":digest(adapter),"protocol":"ia-unity-mailbox-v1",
          "launch":"store-native" if steam else "native-owner","version":version}
    approval.write_text(json.dumps(data),encoding="utf8")
    return exe,digest(approval)
def tiny_package(root):
    root=Path(root);root.mkdir()
    engine=root/"engine";engine.mkdir()
    for name in REQUIRED:
        p=engine/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(("fixture-"+name).encode())
    worker=write_pe(root/"UnityRuntime.exe")
    package=root/"runtime.zip";pins=build_package(worker,engine,package)
    return package,pins
