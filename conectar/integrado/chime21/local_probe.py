"""Private game-archive test. Produces no distributable game data."""
import hashlib, io, json, struct, tempfile, sys, time, gettext
from pathlib import Path

from chime_cfsi import CFSI, MO, catalogue_candidate
LABELS={"Save":"Guardar","Load":"Cargar","Options":"Opciones","Quit":"Salir","Back":"Atrás",
        "Cancel":"Cancelar","Menu":"Menú IA","Backlog":"Registro","Help":"Ayuda","Skip":"Saltar"}
def run(path):
    t=time.monotonic()
    a=CFSI(path);source=a.read("locale/en.mo");old=MO.parse(source)
    _,_,n,ko,vo,hn,ho=struct.unpack_from(old.endian+"7I",source)
    out=bytearray(source);count=0;desired=[]
    for i,(k,v) in enumerate(old.rows):
        s=v.decode("utf8");target=LABELS.get(s) if k else None
        if target:
            val=target.encode("utf8")
            struct.pack_into(old.endian+"II",out,vo+8*i,len(val),len(out))
            out.extend(val+b"\0")
            count+=1;desired.append((k,val))
        else:desired.append((k,v))
    new=MO.parse(out)
    assert new.rows==desired and new.hash_bytes==old.hash_bytes
    tr=gettext.GNUTranslations(io.BytesIO(out))
    translated=sum(tr.gettext(k.decode("utf8"))==v.decode("utf8") for k,v in desired if k and v.decode("utf8") in LABELS.values())
    assert translated>=count
    pack=catalogue_candidate("locale/en.mo",out)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"0.cfsi";p.write_bytes(pack);candidate=CFSI(p)
        # Independent model of the statically observed sorted, first-insertion rule.
        index={}
        for archive in sorted((a,candidate),key=lambda x:x.filename.name):
            for name in archive.entries:index.setdefault(name,archive)
        assert index["locale/en.mo"] is candidate and len(index)==len(a.entries)
        assert sum(v is candidate for v in index.values())==1
        assert candidate.read("locale/en.mo")==out
        assert all(index[x] is a for x in a.entries if x!="locale/en.mo")
    print(json.dumps({"profile":"private-real-catalog","catalogue_keys":n-1,"changed_generic_labels":count,
        "remaining_original_values":n-1-count,"original_catalog_bytes":len(source),"candidate_cfsi_bytes":len(pack),
        "unchanged_original_resources":len(a.entries)-1,"original_catalog_sha256":hashlib.sha256(source).hexdigest(),
        "candidate_sha256":hashlib.sha256(pack).hexdigest(),"load_model_first_wins":True,
        "runtime_presentation_verified":False,"seconds":round(time.monotonic()-t,3)},indent=2))
if __name__=="__main__":run(Path(sys.argv[1]))
