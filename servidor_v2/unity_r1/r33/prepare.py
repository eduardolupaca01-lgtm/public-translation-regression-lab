"""Assemble only original R33 owner fixture sources for a licensed local SDK."""
import argparse,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for part in ("r5","r9","r11"):
    sys.path.insert(0,str(ROOT/part))
from prepare_r9 import assemble as modern, VERSIONS as MODERN
from prepare_transitional import assemble as transitional, VERSIONS as TRANSITIONAL
VERSIONS=tuple(sorted(set(MODERN)|set(TRANSITIONAL)))

def assemble(project,version):
    project=Path(project)
    if version not in VERSIONS or project.exists() or project.is_symlink():raise ValueError("R33_PROJECT_SCOPE")
    (modern if version in MODERN else transitional)(project,version)
    runtime=project/"Assets/Runtime"
    for folder,name in (("r30","FirstAppearance.cs"),("r31","OwnerFirstAppearanceHost.cs")):
        shutil.copyfile(ROOT/folder/name,runtime/name)
    shutil.copyfile(HERE/"Corpus.cs",runtime/"Corpus.cs")
    # Extend only the disposable owner's copy. The published R9 and R32
    # sources remain untouched. Expose the already verified/pumped store.
    host=runtime/"UnityOwnedHost.cs";text=host.read_text(encoding="utf8")
    marker="        public bool WorkerReady {get{return store!=null&&!failed&&!closing;}}"
    if text.count(marker)!=1:raise ValueError("R33_HOST_SOURCE_DRIFT")
    host.write_text(text.replace(marker,marker+"\n        public ITranslationStore PresentationStore {get{if(!WorkerReady)throw new InvalidOperationException(\"R33_STORE_NOT_READY\");return deferred;}}"),encoding="utf8")
    player=project/"Assets/Player";player.mkdir()
    (player/"R33Player.cs").write_text(("#define IA_R33_TMP\n" if version in MODERN else "")+(HERE/"R33Player.cs").read_text(encoding="utf8"),encoding="utf8")
    editor=project/"Assets/Editor";editor.mkdir(exist_ok=True)
    shutil.copyfile(HERE/"R33Build.cs",editor/"R33Build.cs")
    return project

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--project",type=Path,required=True);p.add_argument("--version",choices=VERSIONS,required=True)
    v=p.parse_args();assemble(v.project,v.version);print("UNITY_R33_PREPARED_ONLY",v.version)
