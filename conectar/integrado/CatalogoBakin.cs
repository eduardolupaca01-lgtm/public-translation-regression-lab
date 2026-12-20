// Lee solo catálogos de eventos que el reproductor ya ha publicado en esta sesión.
// No escribe recursos. No resuelve ni ejecuta los comandos del juego.
using System;
using System.IO;
using System.Collections.Generic;
using System.Text;
using Yukar.Common;
using Script = Yukar.Common.Rom.Script;
public static class CatalogoBakin {
    static readonly HashSet<string> blocked=new HashSet<string>();
    static readonly Dictionary<string,string> words=new Dictionary<string,string>();
    static void Register(Script.Attr a,string kind) {
        var x=a as Script.StringAttr;
        if(x==null || String.IsNullOrEmpty(x.value) || x.value.Length>1200) return;
        if(kind==null || x.GetType()!=typeof(Script.StringAttr) || x.value==Script.CANCEL_BRANCH_NAME)
            blocked.Add(x.value);
        else if(!words.ContainsKey(x.value))words.Add(x.value,kind);
    }
    static void Inspect(Script s){
        if(s==null||s.commands==null)return;
        foreach(var c in s.commands){
            if(c==null||c.attrList==null)continue;
            var a=c.attrList;
            bool message=c.type==Script.Command.FuncType.MESSAGE || c.type==Script.Command.FuncType.DIALOGUE;
            int n=0;
            if(c.type==Script.Command.FuncType.CHOICES && a.Count>0 && a[0] is Script.IntAttr){
                n=a[0].GetInt();if(n<1||n>32||n>=a.Count)n=0;
            }
            for(int i=0;i<a.Count;i++)Register(a[i],message && i==0?"dialogue":i>0 && i<=n?"choice":null);
        }
    }
    public static int Main(){
        string dir=Directory.GetCurrentDirectory();
        if(!String.Equals(Path.GetFileName(Path.GetDirectoryName(dir)),"bakin_engine_tmp",StringComparison.OrdinalIgnoreCase))return 2;
        var files=new List<string>();
        foreach(string d in new[]{dir,Path.Combine(dir,"map")}){
            if(!Directory.Exists(d)||(File.GetAttributes(d)&FileAttributes.ReparsePoint)!=0)continue;
            foreach(string f in Directory.GetFiles(d,"*.rbr")){
                string key=Path.GetFileNameWithoutExtension(f).ToLowerInvariant();
                if(key=="script"||key=="event"||d!=dir||key.StartsWith("map"))files.Add(f);
            }
        }
        if(files.Count>3000)return 3;
        Catalog.sEngineMode=true;
        var cat=new Catalog(false);
        long size=0;
        foreach(string file in files){
            var fi=new FileInfo(file);
            if((fi.Attributes&FileAttributes.ReparsePoint)!=0 || fi.Length>64*1024*1024 || (size+=fi.Length)>256*1024*1024)return 4;
            using(var f=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
                cat.load(f,0,true);
        }
        foreach(Script s in cat.getFilteredItemList<Script>())Inspect(s);
        int count=0;
        foreach(var p in words){
            if(blocked.Contains(p.Key))continue;
            Console.WriteLine(p.Value+"\t"+Convert.ToBase64String(Encoding.UTF8.GetBytes(p.Key)));
            if(++count>=100000)break;
        }
        return 0;
    }
}
