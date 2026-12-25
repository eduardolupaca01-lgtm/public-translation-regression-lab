#!/usr/bin/env python3
"""Compose Fix11 then add scoped Unity 2023.2 safety and purple status HUD."""
from pathlib import Path
import hashlib
import json
import apply_ra08_live_fix11 as previous

ROOT = Path(__file__).resolve().parents[1]
STAMP = ".ra08-fix12-source-state.json"
TITLE = "IA Traductora | Unity | F10"


def one(s, before, after):
    if s.count(before) != 1:
        raise RuntimeError("RA12_SOURCE_ANCHOR:" + before[:110])
    return s.replace(before, after, 1)


def il2cpp_hud(s):
    s = one(s, "        bool expanded,skip;\n        readonly Type gui", "        bool expanded,skip;\n        double lastToggle=-1;\n        readonly Type gui")
    s = one(s, '        MethodInfo button,box,label;', '        MethodInfo button,box,label,drawTexture;\n        object whiteTexture;')
    s = one(s, '            label=gui.GetMethod("Label",new[]{typeof(Rect),typeof(string)});',
        '''            label=gui.GetMethod("Label",new[]{typeof(Rect),typeof(string)});
            drawTexture=gui.GetMethod("DrawTexture",new[]{typeof(Rect),typeof(Texture)});
            // Resolve the native texture lazily, inside the first OnGUI call.''')
    s = one(s, '        public bool Draw(HudView view,Action<string> locale)',
        '''        void Panel(Rect r,Rect accent)
        {
            var color=gui.GetProperty("color");
            if(whiteTexture==null)
                try{whiteTexture=typeof(Texture2D).GetProperty("whiteTexture")?.GetValue(null,null);}catch(Exception){}
            if(drawTexture==null||whiteTexture==null||color==null||!color.CanWrite)
            {box.Invoke(null,new object[]{r,""});return;}
            var old=color.GetValue(null,null);
            try{
                color.SetValue(null,new Color(.12f,.075f,.19f,.96f),null);
                drawTexture.Invoke(null,new object[]{r,whiteTexture});
                color.SetValue(null,new Color(.63f,.36f,.94f,1f),null);
                drawTexture.Invoke(null,new object[]{accent,whiteTexture});
            }finally{color.SetValue(null,old,null);}
        }
        public bool Draw(HudView view,Action<string> locale)''')
    s = one(s, '            var depth=gui.GetProperty("depth");var old=depth?.GetValue(null,null);',
        '''            var depth=gui.GetProperty("depth");var old=depth?.GetValue(null,null);
            var background=gui.GetProperty("backgroundColor");
            var content=gui.GetProperty("contentColor");
            var oldBackground=background?.GetValue(null,null);var oldContent=content?.GetValue(null,null);
            var tint=gui.GetProperty("color");var oldTint=tint?.GetValue(null,null);''')
    s = one(s, '                depth?.SetValue(null,-10000,null);',
        '''                depth?.SetValue(null,-10000,null);
                background?.SetValue(null,new Color(.55f,.30f,.83f,1f),null);
                content?.SetValue(null,new Color(1f,1f,1f,1f),null);
                tint?.SetValue(null,new Color(1f,1f,1f,1f),null);''')
    s = one(s, 'new Rect(Math.Max(8,Screen.width-212),12,200,36),"IA Traductora | F10"',
        'new Rect(Math.Max(8,Screen.width-256),12,244,36),"'+TITLE+'"')
    s = one(s, 'IlApi.Get(ev,"keyCode")?.ToString()=="F10")\n                {expanded=!expanded;',
        'IlApi.Get(ev,"keyCode")?.ToString()=="F10"&&view.Elapsed-lastToggle>.15)\n                {expanded=!expanded;lastToggle=view.Elapsed;')
    s = one(s, 'box.Invoke(null,new object[]{new Rect(x,y,width,118),""});',
        'Panel(new Rect(x,y,width,118),new Rect(x,y,4,118));')
    s = one(s, 'box.Invoke(null,new object[]{new Rect(x,y,width,350),""});',
        'Panel(new Rect(x,y,width,350),new Rect(x,y,4,350));')
    s = one(s, '            finally{if(old!=null)depth.SetValue(null,old,null);}',
        '''            finally{
                if(oldBackground!=null)background.SetValue(null,oldBackground,null);
                if(oldContent!=null)content.SetValue(null,oldContent,null);
                if(oldTint!=null)tint.SetValue(null,oldTint,null);
                if(old!=null)depth.SetValue(null,old,null);
            }''')
    return s


def mono_hud(s):
    s = one(s, '        public void Draw(HudView v,Action<string> setLocale)',
        '''        static void Panel(Rect rect,Rect accent)
        {
            var old=GUI.color;
            try{
                GUI.color=new Color(.12f,.075f,.19f,.96f);GUI.DrawTexture(rect,Texture2D.whiteTexture);
                GUI.color=new Color(.63f,.36f,.94f,1f);GUI.DrawTexture(accent,Texture2D.whiteTexture);
            }finally{GUI.color=old;}
        }
        public void Draw(HudView v,Action<string> setLocale)''')
    s = one(s, '            var savedDepth=GUI.depth;',
        '            var savedDepth=GUI.depth;var oldBackground=GUI.backgroundColor;var oldContent=GUI.contentColor;var oldTint=GUI.color;')
    s = one(s, '                GUI.depth=-10000;',
        '                GUI.depth=-10000;GUI.backgroundColor=new Color(.55f,.30f,.83f,1f);GUI.contentColor=new Color(1f,1f,1f,1f);GUI.color=new Color(1f,1f,1f,1f);')
    s = one(s, 'new Rect(Math.Max(8,Screen.width-212),12,200,36),"IA Traductora | F10"',
        'new Rect(Math.Max(8,Screen.width-256),12,244,36),"'+TITLE+'"')
    s = one(s, 'GUI.Box(new Rect(x,54,width,129),"");', 'Panel(new Rect(x,54,width,129),new Rect(x,54,4,129));')
    s = one(s, 'GUI.Box(new Rect(x,y,width,360),"");', 'Panel(new Rect(x,y,width,360),new Rect(x,y,4,360));')
    s = one(s, 'finally{GUI.depth=savedDepth;}',
        'finally{GUI.depth=savedDepth;GUI.backgroundColor=oldBackground;GUI.contentColor=oldContent;GUI.color=oldTint;}')
    return s


def shims(s):
    s = one(s, '    public struct Rect', '''    public struct Color {public float r,g,b,a;public Color(float r,float g,float b,float a){this.r=r;this.g=g;this.b=b;this.a=a;}}
    public class Texture2D {public static Texture2D whiteTexture=new Texture2D();}
    public struct Rect''')
    s = one(s, '        public static int depth;', '''        public static Color color,backgroundColor,contentColor;
        public static int Draws;
        public static void DrawTexture(Rect rect,Texture2D texture){Draws++;}
        public static int depth;''')
    return s


def hud_tests(s):
    if s.count('"IA Traductora | F10"') < 1: raise RuntimeError("RA12_HUD_TEST_ANCHOR")
    s = s.replace('"IA Traductora | F10"', '"'+TITLE+'"')
    s = one(s, '        Console.WriteLine("RA08_FIX3_NATIVE_HUD_SHIM_PASS_NOT_VISUAL_ACCEPTANCE");',
        '''        GUI.color=new Color(.1f,.2f,.3f,.4f);GUI.backgroundColor=new Color(.4f,.3f,.2f,.1f);GUI.contentColor=new Color(.6f,.5f,.4f,.3f);
        int draws=GUI.Draws;view.Elapsed=27;hud.Draw(view,v=>locale=v);
        Need(GUI.Draws>=draws+2,"purple_panel");
        Need(GUI.color.r==.1f&&GUI.backgroundColor.r==.4f&&GUI.contentColor.r==.6f,"restore_gui_state");
        Console.WriteLine("RA08_FIX12_NATIVE_HUD_SHIM_PASS_NOT_VISUAL_ACCEPTANCE");''')
    return s


def packaging(s):
    s = one(s, 'from unity_ra_experimental import sha, IL2CPP_LOADER',
        'from unity_ra_experimental import sha, IL2CPP_LOADER\nfrom build_unity_ra12_interop import build_guarded_runtime')
    s = one(s, '    (refs/"Il2Cppmscorlib.dll").write_bytes(mscorlib)',
        '''    (refs/"Il2Cppmscorlib.dll").write_bytes(mscorlib)
    runtime="BepInEx/core/Il2CppInterop.Runtime.dll"
    if sha(payload[runtime])!="65ab051a681c2c1e52df7596ff738be401aae72cff882ff18241cf54a3ea38a4":
        raise RuntimeError("RA12_PINNED_INTEROP_HASH")
    payload[runtime]=build_guarded_runtime(work,mscorlib)
    (work/runtime).write_bytes(payload[runtime])
    payload["BepInEx/core/RA12-Il2CppInterop-LICENSE.txt"]=(work/"ra12-interop-source"/"LICENSE").read_bytes()''')
    s = one(s, 'BepInEx build 793, MIT. Upstream binaries unmodified.',
        'BepInEx build 793, MIT. Il2CppInterop.Runtime is rebuilt with the RA12 enum-default guard; remaining upstream binaries are unchanged.')
    s = one(s, '        "Bundled .NET runtime and dependency license files remain intact.\\n"',
        '''        "Il2CppInterop.Runtime 1.5.3 (LGPL-3.0-only), source: https://github.com/BepInEx/Il2CppInterop/tree/dbda1cb353b0f4253345dc45136d170b9e50a5a0\\n"
        "RA12 corresponding source changes and build instructions: https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/blob/fix/servidor-unity-ra08-live-fix12-20261224/servidor_v2/tools/build_unity_ra12_interop.py\\n"
        "Bundled .NET runtime and dependency license files remain intact.\\n"''')
    return s


def bump(s):
    return one(s, '"0.8.11"', '"0.8.12"')


def boot_record(s):
    return one(s, r'\"0.8.11\"', r'\"0.8.12\"')


def boot_report(s):
    return one(s, 'r.Revision!="0.8.11")', 'r.Revision!="0.8.11"&&r.Revision!="0.8.12")')


def summary(s):
    return one(s, "IA Traductora - Unity RA08 Fix11 | F10", "IA Traductora | Unity Fix12 | F10")


def retry_build_downloads(s):
    return one(s, 'def download(url, cap=LIMIT):\n    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Servidor-RA08-build"}),timeout=90) as response:\n        if not response.geturl().startswith("https://"):raise RuntimeError("RA08_HTTPS_REQUIRED")\n        data=response.read(cap+1)\n    if not 0<len(data)<=cap:raise RuntimeError("RA08_DOWNLOAD_LIMIT")\n    return data\n', 'def download(url, cap=LIMIT):\n    # Retry only transient transport errors; retain HTTPS, size and all\n    # existing caller-side content/loader/license hash checks.\n    import http.client\n    import time\n    import urllib.error\n    transient = {408, 429, 500, 502, 503, 504}\n    for attempt in range(4):\n        try:\n            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Servidor-RA08-build"}),timeout=90) as response:\n                if not response.geturl().startswith("https://"):raise RuntimeError("RA08_HTTPS_REQUIRED")\n                data=response.read(cap+1)\n            if not 0<len(data)<=cap:raise RuntimeError("RA08_DOWNLOAD_LIMIT")\n            return data\n        except urllib.error.HTTPError as error:\n            if error.code not in transient or attempt == 3: raise\n        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):\n            if attempt == 3: raise\n        print("RA12_BUILD_DOWNLOAD_RETRY",attempt+1,flush=True)\n        time.sleep(2 ** attempt)\n    raise RuntimeError("RA12_DOWNLOAD_RETRY_EXHAUSTED")\n    \n')


def apply(root=ROOT):
    root=Path(root)
    receipt=root/STAMP
    def digest(p): return hashlib.sha256((root/p).read_bytes()).hexdigest()
    if receipt.exists():
        expected=json.loads(receipt.read_text("utf-8"))
        if not expected or any(digest(p)!=h for p,h in expected.items()):
            raise RuntimeError("RA12_GENERATED_SOURCE_CHANGED")
        print("RA12_SOURCE_RECEIPT_VERIFIED")
        return
    previous.apply(root)
    old=json.loads((root/".ra08-fix11-source-state.json").read_text("utf-8"))
    transforms={
        "unity_ra_native/il2cpp/DynamicIl2Cpp.cs":il2cpp_hud,
        "unity_ra_native/unity/LiveHud.cs":mono_hud,
        "unity_ra_native/tests/LiveHudShims.cs":shims,
        "unity_ra_native/tests/LiveHudTests.cs":hud_tests,
        "tools/build_unity_ra10_il2cpp.py":packaging,
        "tools/build_unity_ra08.py":retry_build_downloads,
        "unity_ra_native/il2cpp/Il2CppPlugin.cs":bump,
        "unity_ra_native/mono/MonoPlugin.cs":bump,
        "unity_ra_native/common/BootRecord.cs":boot_record,
        "unity_ra_native/common/LiveState.cs":summary,
        "unity_ra/boot_report.go":boot_report,
    }
    # Verify exact source anchors before any modification.
    updates={p:fn((root/p).read_text("utf-8")) for p,fn in transforms.items()}
    extra={"tools/build_unity_ra12_interop.py","tools/apply_ra08_live_fix12.py","tests/test_unity_ra08_fix12.py","tools/extract_ra12_verified_models.py","tests/test_unity_ra12_model_source.py","tests/test_unity_ra12_build_retry.py"}
    for p in extra:
        if not (root/p).is_file(): raise RuntimeError("RA12_SOURCE_MISSING:"+p)
    for p,value in updates.items(): (root/p).write_bytes(value.encode("utf-8"))
    paths=set(old)|set(updates)|extra
    receipt.write_text(json.dumps({p:digest(p) for p in sorted(paths)},sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print("RA12_SOURCE_COMPOSED",len(paths))


if __name__=="__main__": apply()
