"""Acceptance of the actual frozen Unity sidecar on Windows. Synthetic game
layout; real OPUS, actual C# process host, no native Unity claim or public payload."""
import argparse,json,sqlite3,subprocess,tempfile
from contextlib import closing
from pathlib import Path
from fixtures import make_game
from installer import build_package,install,verify_installed,restore,reactivate,sidecar
from player import digest
from test_r8 import original_hashes

def run(worker,engine,host):
    with tempfile.TemporaryDirectory(prefix="unity-r8-frozen-") as d:
        root=Path(d)
        package=root/"runtime.zip";pins=build_package(worker,engine,package)
        # A Japanese/Spanish directory, and a Steam-layout IL2CPP fixture.
        exe,approval=make_game(root/"steamapps"/"common"/"Prueba 日本語 ñ",backend="il2cpp",steam=True,version="6000.0.62f1",fmt=22)
        before=original_hashes(exe.parent)
        assert install(exe,package,pins["package_sha256"],pins["manifest_sha256"],approval)=="installed"
        runtime,_=verify_installed(exe,approval,pins["manifest_sha256"])
        assert digest(runtime/"UnityRuntime.exe")==digest(worker)
        proc=subprocess.run(["dotnet",str(host),str(exe),approval,pins["manifest_sha256"]],capture_output=True,text=True,encoding="utf8",errors="replace",timeout=600)
        # Do not dump child stdout/stderr; only exact known neutral markers.
        required=("UNITY_R8_CSHARP_FROZEN_REAL_OPUS_EN_JA","UNITY_R8_CSHARP_REOPEN_READY","UNITY_R8_CSHARP_OWNED_PROCESS_CLOSED")
        if proc.returncode!=0 or any(x not in proc.stdout.splitlines() for x in required):
            # Print only static stage markers, no unverified paths/secrets.
            for x in required:
                if x in proc.stdout.splitlines():print(x)
            raise RuntimeError("UNITY_R8_FROZEN_HOST_FAILED")
        for x in required:print(x)
        cache=sidecar(exe.parent)/"unity-r2.sqlite3"
        # The sqlite3 context manager commits/rolls back but does not close.
        # Explicitly release the test's own handle before moving/deleting the game.
        with closing(sqlite3.connect(cache)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
            assert db.execute("SELECT state,count(*) FROM queue GROUP BY state").fetchall()==[("done",2)]
            assert db.execute("SELECT min(attempts),max(attempts) FROM queue").fetchone()==(1,1)
        assert restore(exe.parent,pins["manifest_sha256"],approval)=="restored"
        assert not runtime.exists() and cache.is_file()
        assert reactivate(exe,pins["manifest_sha256"],approval,pins["package_sha256"])=="reactivated"
        assert original_hashes(exe.parent)==before
        moved=exe.parent.with_name("Trasladado 日本語")
        exe.parent.rename(moved)
        relocated=moved/exe.name
        verify_installed(relocated,approval,pins["manifest_sha256"])
        assert original_hashes(moved)==before
        with closing(sqlite3.connect(sidecar(moved)/"unity-r2.sqlite3")) as db:
            assert db.execute("SELECT count(*) FROM queue WHERE state='done'").fetchone()==(2,)
        assert restore(moved,pins["manifest_sha256"],approval)=="restored"
        print("UNITY_R8_FROZEN_INSTALL_REAL_OPUS_REOPEN_RESTORE_PASS")
        print("UNITY_R8_GAME_FOLDER_RELOCATED_NO_OPEN_HANDLES")
    print("UNITY_R8_TEMP_TREE_REMOVED")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("worker","engine","host"):p.add_argument("--"+name,required=True,type=Path)
    a=p.parse_args();run(a.worker,a.engine,a.host)
