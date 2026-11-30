"""Preserve Unity 2019/2020 managed-reference registry v1 byte-for-byte.

UnityDataTools documents the variable sequence and Terminus sentinel. Use the
actual serialized type tree to decode each known reference payload, not a
search for the sentinel bytes. No guessed type layout or discarded registry.
This is scoped CI-only compatibility for the pinned UnityPy reader.
"""
from contextlib import contextmanager
import struct

TERMINUS=("Terminus","UnityEngine.DMAT","FAKE_ASM")
MARKER="__r27_registry_v1_raw"
MAX_BYTES=16*1024*1024
MAX_REFERENCES=4096

def children(node):
    return node.m_Children

def aligned(node):
    return bool(node.m_MetaFlag&0x4000)

def read_registry(node,reader,config,base_read,resolve):
    start=reader.Position
    version=reader.read_int()
    reader.Position=start
    if version!=1:return base_read(node,reader,config)
    if start%4:raise ValueError("registry-v1-start-alignment")
    fields=children(node)
    if len(fields)!=2 or fields[0].m_Name!="version" or fields[1].m_Type!="ReferencedObject":
        raise ValueError("registry-v1-tree-layout")
    ref=fields[1];parts=children(ref)
    if len(parts)!=2 or parts[0].m_Name!="type" or parts[1].m_Type!="ReferencedObjectData":
        raise ValueError("registry-v1-reference-layout")
    if base_read(fields[0],reader,config)!=1:raise ValueError("registry-v1-version")
    for _ in range(MAX_REFERENCES):
        before=reader.Position
        typ=base_read(parts[0],reader,config)
        if not isinstance(typ,dict) or not all(isinstance(typ.get(k),str) for k in ("class","ns","asm")):
            raise ValueError("registry-v1-type-shape")
        ident=tuple(typ[k] for k in ("class","ns","asm"))
        if ident==TERMINUS:
            if aligned(ref):reader.align_stream()
            if aligned(node):reader.align_stream()
            end=reader.Position
            if not 4<end-start<=MAX_BYTES or end%4:raise ValueError("registry-v1-end")
            reader.Position=start;raw=reader.read_bytes(end-start)
            if reader.Position!=end or len(raw)!=end-start:raise ValueError("registry-v1-truncated")
            return {MARKER:raw}
        if ident!=("","",""):
            schema=resolve({"type":typ},config.assetsfile)
            if schema is None:raise ValueError("registry-v1-missing-type:"+str(ident)[:160])
            base_read(schema,reader,config)
        if aligned(ref):reader.align_stream()
        if not before<reader.Position<=start+MAX_BYTES:raise ValueError("registry-v1-progress")
    raise ValueError("registry-v1-terminus-not-found")

def write_registry(value,node,writer,config,base_write):
    if not isinstance(value,dict) or MARKER not in value:
        return base_write(value,node,writer,config)
    if set(value)!={MARKER}:raise ValueError("registry-v1-value")
    raw=value[MARKER]
    if not isinstance(raw,bytes) or not 4<len(raw)<=MAX_BYTES or len(raw)%4 or writer.Position%4:
        raise ValueError("registry-v1-write-bounds")
    if raw[:4] not in (struct.pack("<i",1),struct.pack(">i",1)):
        raise ValueError("registry-v1-write-version")
    writer.write_bytes(raw)

@contextmanager
def legacy_typetrees():
    from UnityPy.helpers import TypeTreeHelper as helper
    read,write,boost=helper.read_value,helper.write_value,helper.read_typetree_boost
    def reader(node,stream,config):
        if node.m_Type=="ManagedReferencesRegistry" and config.as_dict:
            return read_registry(node,stream,config,read,helper.get_ref_type_node)
        return read(node,stream,config)
    def writer(value,node,stream,config):
        if node.m_Type=="ManagedReferencesRegistry":
            return write_registry(value,node,stream,config,write)
        return write(value,node,stream,config)
    helper.read_typetree_boost=False
    helper.read_value=reader;helper.write_value=writer
    try:yield
    finally:
        helper.read_value=read;helper.write_value=write;helper.read_typetree_boost=boost
