"""Secretless exact published archive discovery."""
import argparse,tempfile
from pathlib import Path
import plan as p
import quest_extension as mono
import inventory_extension as il
def main():
    a=argparse.ArgumentParser()
    for name in ("r32","r33","out"):a.add_argument("--"+name,type=Path,required=True)
    v=a.parse_args();p.prior_gate(p.read(v.r32,2*1024*1024),p.read(v.r33))
    with tempfile.TemporaryDirectory(prefix="r34-dfu-discovery-") as d:
        archive=mono.download("x64",Path(d)/"release.zip")
        rows=mono.discover(mono.archive_sources(archive))
    with tempfile.TemporaryDirectory(prefix="r34-il2cpp-discovery-") as d:
        archive,catalog,raw,mapping,paths=il.tables.acquire(Path(d))
        env,bundles,records=il.tables.read_tables(mapping,paths)
        inventory=il.discover(records)
    doc=p.discovery({"schema":"unity-r34-discovery-v1","r32_run":p.R32_RUN,"r33_run":p.R33_RUN,"mono":rows,"il2cpp":inventory})
    p.write(v.out,doc)
    print("UNITY_R34_DISCOVERY mono_messages=3 il2cpp_inventory_rows=10",flush=True)
if __name__=="__main__":main()
