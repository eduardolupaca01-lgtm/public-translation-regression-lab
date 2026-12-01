"""Run the new IL2CPP inventory typed candidate in an isolated copy."""
import argparse,tempfile,json
from pathlib import Path
import plan as p
import inventory_extension as il
def main():
    a=argparse.ArgumentParser()
    for name in ("discovery","plan","out"):a.add_argument("--"+name,type=Path,required=True)
    v=a.parse_args();doc=p.discovery(p.read(v.discovery));candidate=p.translated(doc,p.read(v.plan))
    report={"schema":"unity-r34-il2cpp-inventory-v1","pass":False,"plan_sha256":p.sha(candidate),
            "native_inventory_render_certified":False,"production_install_enabled":False,"unity":"2020.3.12f1"}
    try:
        with tempfile.TemporaryDirectory(prefix="r34-inventory-roundtrip-") as d:
            archive,catalog,raw,mapping,paths=il.tables.acquire(Path(d))
            env,bundles,records=il.tables.read_tables(mapping,paths)
            il.roundtrip(catalog,raw,mapping,paths,env,bundles,records,candidate["il2cpp"],report)
        report["pass"]=report.get("originals_restored") is True and report.get("typed_roundtrip") is True and report.get("rows")==10
        if not report["pass"]:raise RuntimeError("r34-inventory-held")
    except BaseException as e:report["failure"]=type(e).__name__+":"+str(e)[:180];raise
    finally:
        p.write(v.out,report);print("UNITY_R34_IL2CPP "+json.dumps(report),flush=True)
if __name__=="__main__":main()
