"""Exact-context IL2CPP-only transforms already compiled in Fix12."""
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
        "RA12 corresponding source changes and build instructions: https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/blob/fix/servidor-20-unity-r17-20261225/conectar/integrado/unity417/build_unity_ra12_interop.py\\n"
        "Bundled .NET runtime and dependency license files remain intact.\\n"''')
    s = one(s, 'from build_unity_ra12_interop import build_guarded_runtime',
        'from build_unity_ra12_interop import build_guarded_runtime\nfrom pinned_github import pinned_github')
    for prefix in (
        'core=download("https://raw.githubusercontent.com/BepInEx/BepInEx/',
        'notice=download("https://raw.githubusercontent.com/dotnet/runtime/',
        'license=download("https://raw.githubusercontent.com/BepInEx/BepInEx/',
    ):
        s = one(s, prefix, prefix.replace('=download(', '=pinned_github('))
    return s

def retry_build_downloads(s):
    return one(s, 'def download(url, cap=LIMIT):\n    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Servidor-RA08-build"}),timeout=90) as response:\n        if not response.geturl().startswith("https://"):raise RuntimeError("RA08_HTTPS_REQUIRED")\n        data=response.read(cap+1)\n    if not 0<len(data)<=cap:raise RuntimeError("RA08_DOWNLOAD_LIMIT")\n    return data\n', 'def download(url, cap=LIMIT):\n    # Retry only transient transport errors; retain HTTPS, size and all\n    # existing caller-side content/loader/license hash checks.\n    import http.client\n    import time\n    import urllib.error\n    transient = {408, 429, 500, 502, 503, 504}\n    for attempt in range(6):\n        try:\n            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Servidor-RA08-build"}),timeout=90) as response:\n                if not response.geturl().startswith("https://"):raise RuntimeError("RA08_HTTPS_REQUIRED")\n                data=response.read(cap+1)\n            if not 0<len(data)<=cap:raise RuntimeError("RA08_DOWNLOAD_LIMIT")\n            return data\n        except urllib.error.HTTPError as error:\n            if error.code not in transient or attempt == 5: raise\n        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):\n            if attempt == 5: raise\n        print("RA12_BUILD_DOWNLOAD_RETRY",attempt+1,flush=True)\n        time.sleep(min(60, 5 * (2 ** attempt)))\n    raise RuntimeError("RA12_DOWNLOAD_RETRY_EXHAUSTED")\n    \n')
