#if RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
namespace UnityRA.Native
{
    // Resolve only known Unity presentation APIs at runtime: no game-specific code execution.
    internal static class ReflectionUI
    {
        static readonly string[] InputNames={"UnityEngine.UI.InputField","TMPro.TMP_InputField"};
        static Type Find(string name)
        {
            Type found=null;
            foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
            {
                var t=a.GetType(name,false);
                if(t==null)continue;
                if(!typeof(Component).IsAssignableFrom(t)||found!=null&&found!=t)
                    throw new InvalidOperationException("AMBIGUOUS_UNITY_TYPE");
                found=t;
            }
            return found;
        }
        public static bool ProtectInputs(Action<Component> protect)
        {
            foreach(var n in InputNames)
            {
                var t=Find(n);if(t==null)continue;
                var items=Resources.FindObjectsOfTypeAll(t);
                if(items.Length>4096)return false;
                foreach(var key in new[]{"textComponent","placeholder"})
                {
                    var prop=t.GetProperty(key,BindingFlags.Instance|BindingFlags.Public);
                    if(prop==null||!prop.CanRead||!typeof(Component).IsAssignableFrom(prop.PropertyType))return false;
                    foreach(var item in items)
                        if(item!=null)protect(prop.GetValue(item,null) as Component);
                }
            }
            return true;
        }
        public static bool IsInput(Component c)
        {
            try
            {
                foreach(var n in InputNames)
                {
                    var t=Find(n);if(t==null)continue;
                    for(var node=c.transform;node!=null;node=node.parent)
                        if(node.GetComponents(t).Length!=0)return true;
                }
                return false;
            }catch(Exception){return true;}
        }
        static bool Glyph(object font,char ch)
        {
            try
            {
                if(font is Font f)return f!=null&&f.HasCharacter(ch);
                if(font==null||font is UnityEngine.Object o&&o==null)return false;
                var t=font.GetType();
                var m=t.GetMethod("HasCharacter",new[]{typeof(int)});
                if(m!=null&&m.ReturnType==typeof(bool))return (bool)m.Invoke(font,new object[]{(int)ch});
                m=t.GetMethod("HasCharacter",new[]{typeof(char)});
                return m!=null&&m.ReturnType==typeof(bool)&&(bool)m.Invoke(font,new object[]{ch});
            }catch(Exception){return false;}
        }
        static int Ordinal(Component c,Type t)
        {
            var components=c.GetComponents(t);
            for(int i=0;i<components.Length;i++)if(components[i]==c)return i;
            return -1;
        }
        public static void Collect(List<ISurface> result,FieldProtection protection,Func<string,int,int> begin,Action<string,int,int> finish)
        {
            CollectOne("UnityEngine.UI.Text","ugui",result,protection,begin,finish);
            CollectOne("TMPro.TMP_Text","tmp",result,protection,begin,finish);
        }
        static void CollectOne(string name,string key,List<ISurface> result,FieldProtection protection,Func<string,int,int> begin,Action<string,int,int> finish)
        {
            var t=Find(name);if(t==null||!typeof(Behaviour).IsAssignableFrom(t))return;
            var text=t.GetProperty("text",BindingFlags.Instance|BindingFlags.Public);
            var font=t.GetProperty("font",BindingFlags.Instance|BindingFlags.Public);
            if(text==null||text.PropertyType!=typeof(string)||!text.CanRead||text.GetSetMethod()==null||font==null||!font.CanRead)return;
            var all=UnityEngine.Object.FindObjectsOfType(t);
            if(all.Length==0)return;
            var start=begin(key,all.Length);
            var count=Math.Min(all.Length,1024);
            for(int i=0;i<count;i++)
            {
                var c=all[(start+i)%all.Length] as Behaviour;
                if(c==null||!c.isActiveAndEnabled)continue;
                result.Add(new ComponentSurface(c,key,()=>c.isActiveAndEnabled,()=>(string)text.GetValue(c,null),v=>text.SetValue(c,v,null),ch=>Glyph(font.GetValue(c,null),ch),()=>protection.Protected(c),()=>Ordinal(c,t)));
            }
            finish(key,all.Length,start);
        }
    }
}
#endif
