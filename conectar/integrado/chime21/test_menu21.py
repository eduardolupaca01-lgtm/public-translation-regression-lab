"""Verify the complete 20-engine menu transforms to 21, in a temp copy."""
import importlib.util
import re
import shutil
import sys
import tempfile
from pathlib import Path
from menu21 import ROWS,apply

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def load_integrar():
    spec=importlib.util.spec_from_file_location("integrar20",HERE.parent/"integrar.py")
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module
def run():
    with tempfile.TemporaryDirectory() as directory:
        target=Path(directory)/"servidor"
        base=ROOT/"servidor_v2"/"cmd"/"servidor"
        shutil.copytree(base,target)
        old=load_integrar()
        old.ui=target
        old.overlay()
        u=target/"ui_windows.go";s=u.read_text("utf8")
        apply(target)
        now=u.read_text("utf8")
        items=re.findall(r'\{Label:"([^"]+)",X:(\d+),Y:(\d+),Width:(\d+),Height:(\d+),Command:([\w]+)\}',now)
        assert len(items)==21 and len(set(t[5] for t in items))==21
        assert items[0][0]=="SIGLUS" and items[1][0]=="CHIME CFSI" and items[2][0]=="REN'PY"
        assert set(i[0] for i in items)==set(n for row in ROWS for n,_ in row)
        coords={(int(x),int(y),int(w),int(h)) for _,x,y,w,h,_ in items}
        assert len(coords)==21
        for a in coords:
            x,y,w,h=a;assert x+w<=380
            for b in coords-{a}:
                x2,y2,w2,h2=b
                assert x+w<=x2 or x2+w2<=x or y+h<=y2 or y2+h2<=y
        # Independent pages and old motor numbers unchanged.
        oldlabels=re.search(r"var iaEngineMenuLabels=\[\]string\{([^}]+)\}",s).group(1)
        assert f"var iaEngineMenuLabels=[]string{{{oldlabels},\"CHIME CFSI\"}}" in now
        assert "cnBtns [4]uintptr" in now and "cnTab [5]cnTab" in now
        assert "case 321:if lparam==ui.cnBtns[3]{iaSwitchProgram(ui,20)}" in now
        assert "if x>=230{if _,nav:=iaNavigationCaption(id);!nav{x+=iaContentOffset}}" in now
        assert 'case 318,319,320,321: return ui.cnPage==id-301' in (target/'ui_theme_windows.go').read_text('utf8')
        panel=(target/'conectar_windows.go').read_text('utf8')
        assert "func cnStart(ui *iaUI){\n if ui.cnPage==20{chimeServerStart(ui);return}" in panel
        assert "result,e:=chimeInspect(p)" in panel
        assert 'IA_CHIME_ENTRADA_LISTA' in (target/'ui_nexas_windows.go').read_text('utf8')
        print("CHIME21_LAYOUT_21_UNIQUE_3_COLUMNS_OLD_IDS_RETAINED_INSTALL_PROFILE_GUARDED")
if __name__=="__main__":run()
