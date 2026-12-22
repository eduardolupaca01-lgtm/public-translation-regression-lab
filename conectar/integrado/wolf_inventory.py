"""Bounded WOLF filename/extension inventory; never reads resource contents."""
import os, stat, time
from collections import Counter
from pathlib import Path

EXTENSIONS=frozenset(('.txt','.json','.csv','.tsv','.xml','.dat','.project','.mps','.wolf','.data'))
EXCLUDE=frozenset(('save','saves','ia traductora','.git','.local'))
def ordinary(path):
    try:
        info=path.lstat()
        return not (stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400))
    except OSError:return False

def metadata_inventory(root, selected, max_entries=50000, max_seconds=2.0):
    """Counts only existing filename types and selection by the structural reader.
    Files not selected may be config, documentation, data, archives, or text;
    never infer that they are dialogue. No filenames or file contents returned.
    """
    root=Path(root)
    selected={str(p).replace('\\','/').casefold() for p in selected}
    report={'selected_files':0,'not_selected_files':0,'not_selected_extensions':{},'limited':False,'entries_examined':0,'enumeration_errors':0}
    if not ordinary(root) or not root.is_dir():report['limited']=True;return report
    counts=Counter();start=time.monotonic();limit=max(0,int(max_entries))
    def onerror(error):
        report['enumeration_errors']+=1
    for base, dirs, files in os.walk(root,followlinks=False,onerror=onerror):
        if report['entries_examined']>=limit or time.monotonic()-start>max_seconds:report['limited']=True;break
        parent=Path(base);remaining=limit-report['entries_examined'];report['entries_examined']+=min(len(dirs),remaining)
        if len(dirs)>remaining:report['limited']=True;break
        dirs[:]=[n for n in dirs if n.casefold() not in EXCLUDE and not n.casefold().startswith(('.instalar-','.git')) and ordinary(parent/n)]
        for name in files:
            if report['entries_examined']>=limit or time.monotonic()-start>max_seconds:report['limited']=True;break
            report['entries_examined']+=1
            p=parent/name;ext=p.suffix.casefold()
            if ext not in EXTENSIONS or not ordinary(p) or not p.is_file():continue
            rel=p.relative_to(root).as_posix().casefold()
            if rel in selected:report['selected_files']+=1
            else:counts[ext]+=1;report['not_selected_files']+=1
        if report['limited']:break
    report['not_selected_extensions']=dict(counts)
    if report['enumeration_errors']:report['limited']=True
    return report
