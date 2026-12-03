#if RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
namespace UnityRA.Native
{
    internal static class ReflectionUI
    {
        static readonly string[] InputNames={"UnityEngine.UI.InputField","TMPro.TMP_InputField"};
        static readonly HashSet<string> blocked=new HashSet<string>();
        static int errors;
        public static int TakeErrors(){var n=errors;errors=0;return n;}
        static Type Find(string name)
        {
            Type found=null;
            foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
            {
                var t=a.GetType(name,false);if(t==null)continue;
                if(!typeof(Component).IsAssignableFrom(t)||found!=null&&found!=t)throw new InvalidOperationException("AMBIGUOUS_UNITY_TYPE");
                found=t;
            }
            return found;
        }
        public static bool ProtectInputs(Action<Component> protect)
        {
            blocked.Clear();bool safe=true;
            foreach(var n in InputNames)
            {
                var family=n.StartsWith("TMPro.")?"tmp":"ugui";
                try
                {
                    var t=Find(n);if(t==null)continue;
                    var items=Resources.FindObjectsOfTypeAll(t);
                    if(items.Length>4096)throw new InvalidOperationException("INPUT_LIMIT");
                    // No live input objects: an unused optional API must not
                    // disable unrelated text. Actual uncertain inputs remain fail-closed.
                    if(items.Length==0)continue;
                    foreach(var key in new[]{"textComponent","placeholder"})
                    {
                        var prop=t.GetProperty(key,BindingFlags.Instance|BindingFlags.Public);
                        if(prop==null||!prop.CanRead||!typeof(Component).IsAssignableFrom(prop.PropertyType))throw new InvalidOperationException("INPUT_BINDING");
                        foreach(var item in items)if(item!=null)protect(prop.GetValue(item,null) as Component);
                    }
                }
                catch(Exception){blocked.Add(family);errors++;safe=false;}
            }
            return safe;
        }
        static bool InFamily(Component c,string family)
        {
            for(var t=c.GetType();t!=null;t=t.BaseType)
                if(t.FullName==(family=="tmp"?"TMPro.TMP_Text":"UnityEngine.UI.Text"))return true;
            return false;
        }
        public static bool IsInput(Component c)
        {
            try
            {
                foreach(var family in blocked)if(InFamily(c,family))return true;
                foreach(var n in InputNames)
                {
                    var t=Find(n);if(t==null)continue;int depth=0;
                    for(var node=c.transform;node!=null;node=node.parent)
                    {if(++depth>64||node.GetComponents(t).Length!=0)return true;}
                }
                return false;
            }catch(Exception){errors++;return true;}
        }
        static bool Glyph(object font,char ch)
        {
            try
            {
                if(font is Font f)return f!=null&&f.HasCharacter(ch);
                if(font==null||font is UnityEngine.Object o&&o==null)return false;
                var t=font.GetType();var m=t.GetMethod("HasCharacter",new[]{typeof(int)});
                if(m!=null&&m.ReturnType==typeof(bool)&&(bool)m.Invoke(font,new object[]{(int)ch}))return true;
                m=t.GetMethod("HasCharacter",new[]{typeof(char)});
                if(m!=null&&m.ReturnType==typeof(bool)&&(bool)m.Invoke(font,new object[]{ch}))return true;
                m=t.GetMethod("HasCharacter",new[]{typeof(char),typeof(bool),typeof(bool)});
                return m!=null&&m.ReturnType==typeof(bool)&&(bool)m.Invoke(font,new object[]{ch,true,false});
            }catch(Exception){errors++;return false;}
        }
        static int Ordinal(Component c,Type t)
        {var a=c.GetComponents(t);for(int i=0;i<a.Length;i++)if(a[i]==c)return i;return -1;}
        public static void Collect(List<ISurface> result,FieldProtection protection,Func<string,int,int> begin,Action<string,int,int> finish)
        {
            foreach(var family in new[]{"ugui","tmp"})
            {
                if(blocked.Contains(family))continue;
                try{CollectOne(family=="tmp"?"TMPro.TMP_Text":"UnityEngine.UI.Text",family,result,protection,begin,finish);}
                catch(Exception){errors++;}
            }
        }
        static void CollectOne(string name,string key,List<ISurface> result,FieldProtection protection,Func<string,int,int> begin,Action<string,int,int> finish)
        {
            var t=Find(name);if(t==null)return;
            if(!typeof(Behaviour).IsAssignableFrom(t))throw new InvalidOperationException("TEXT_BEHAVIOUR");
            var text=t.GetProperty("text",BindingFlags.Instance|BindingFlags.Public);
            var font=t.GetProperty("font",BindingFlags.Instance|BindingFlags.Public);
            if(text==null||text.PropertyType!=typeof(string)||!text.CanRead||text.GetSetMethod()==null||font==null||!font.CanRead)throw new InvalidOperationException("TEXT_BINDING");
            var all=UnityEngine.Object.FindObjectsOfType(t);if(all.Length==0)return;
            int start=begin(key,all.Length),count=Math.Min(all.Length,1024);
            for(int i=0;i<count;i++)
            {
                var c=all[(start+i)%all.Length] as Behaviour;if(c==null||!c.isActiveAndEnabled)continue;
                result.Add(new ComponentSurface(c,key,()=>c.isActiveAndEnabled,()=>(string)text.GetValue(c,null),v=>text.SetValue(c,v,null),ch=>Glyph(font.GetValue(c,null),ch),()=>protection.Protected(c),()=>Ordinal(c,t)));
            }
            finish(key,all.Length,start);
        }
    }
}
#endif
