#if RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using UnityEngine;
namespace UnityRA.Native
{
    internal static class NativeGameFonts
    {
        sealed class Entry
        {
            public double NextDiscovery;
            public readonly List<object> Fonts=new List<object>();
        }
        static readonly Dictionary<Type,Entry> pools=new Dictionary<Type,Entry>();
        static readonly GameFontPool owned=new GameFontPool();
        static readonly Stopwatch elapsed=Stopwatch.StartNew();
        static readonly MethodInfo load=typeof(Resources).GetMethod("Load",BindingFlags.Public|BindingFlags.Static,null,new[]{typeof(string),typeof(Type)},null);
        public static int Count {get{return owned.Count;}}
        public static int Discoveries {get;private set;}
        public static int ResourceLoads {get;private set;}
        public static int Errors {get;private set;}
        static void Add(Entry entry,object value,Type type)
        {
            var obj=value as UnityEngine.Object;
            if(obj==null||!type.IsInstanceOfType(value)||entry.Fonts.Contains(value)||entry.Fonts.Count>=64)return;
            entry.Fonts.Add(value);
        }
        static bool Has(object font,char ch)
        {
            var obj=font as UnityEngine.Object;
            return obj!=null&&FontProbe.HasCharacter(font,ch);
        }
        public static bool Ensure(object primary,char ch)
        {
            var live=primary as UnityEngine.Object;if(live==null)return false;
            try
            {
                Type type=primary.GetType();Entry entry;
                if(!pools.TryGetValue(type,out entry))
                {
                    if(pools.Count>=4)return false;
                    entry=new Entry();pools.Add(type,entry);
                }
                double now=elapsed.Elapsed.TotalSeconds;
                if(now>=entry.NextDiscovery)
                {
                    // Discovery is never repeated for every missing character.
                    entry.NextDiscovery=now+10;entry.Fonts.Clear();Discoveries++;
                    if(load!=null)
                    {
                        // Standard TMP resource, resolved inside this game only.
                        // No filesystem search, network request or bundled font.
                        try{ResourceLoads++;Add(entry,load.Invoke(null,new object[]{"Fonts & Materials/LiberationSans SDF",type}),type);}
                        catch(Exception){Errors++;}
                    }
                    var loaded=Resources.FindObjectsOfTypeAll(type);
                    for(int i=0;i<loaded.Length&&entry.Fonts.Count<64;i++)Add(entry,loaded[i],type);
                }
                return owned.TryAttach(primary,ch,entry.Fonts,Has);
            }
            catch(Exception){Errors++;return false;}
        }
        public static void Release(){owned.Release();pools.Clear();}
    }
}
#endif
