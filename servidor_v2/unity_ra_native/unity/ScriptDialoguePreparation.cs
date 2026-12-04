#if RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using UnityEngine;
namespace UnityRA.Native
{
    // Read only schema-known script fields. Never call game methods, execute a
    // command, enumerate arbitrary object graphs, or inspect editable controls.
    internal static class ScriptDialoguePreparation
    {
        sealed class Schema { public FieldInfo Text;public string Resource; }
        static readonly Dictionary<Type,Schema> schemas=new Dictionary<Type,Schema>();
        sealed class Pending {public Component Component;public int Id;}
        static readonly Queue<Pending> pending=new Queue<Pending>();
        static readonly HashSet<int> queued=new HashSet<int>();
        static readonly HashSet<string> submitted=new HashSet<string>(StringComparer.Ordinal);
        const int Limit=8192;
        public static int Located{get;private set;}
        public static int Submitted{get;private set;}
        public static int Unsupported{get;private set;}
        public static bool Busy{get{return pending.Count>0;}}
        static Schema For(Type type)
        {
            Schema found;if(schemas.TryGetValue(type,out found))return found;
            for(var t=type;t!=null&&t!=typeof(Component);t=t.BaseType)
            {
                string field=null,resource=null;
                if(t.FullName=="Fungus.Say"){field="storyText";resource="runtime-script/fungus-say";}
                else if(t.FullName=="Fungus.Menu"){field="text";resource="runtime-script/fungus-menu";}
                if(field==null)continue;
                var f=t.GetField(field,BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly);
                if(f!=null&&f.FieldType==typeof(string)&&!f.IsStatic)found=new Schema{Text=f,Resource=resource};
                break;
            }
            if(schemas.Count<4096)schemas[type]=found;
            return found;
        }
        public static void Track(Component c)
        {
            if(c==null||pending.Count>=Limit||For(c.GetType())==null)return;
            if(queued.Add(c.GetInstanceID())){pending.Enqueue(new Pending{Component=c,Id=c.GetInstanceID()});Located++;}
        }
        public static void Pump(IRuntimePreparation bridge,string locale,Func<bool> budget)
        {
            if(bridge==null)return;int count=0;
            while(pending.Count>0&&count++<8&&(budget==null||budget()))
            {
                var waiting=pending.Peek();var c=waiting.Component;
                if(c==null){pending.Dequeue();queued.Remove(waiting.Id);continue;}
                var schema=For(c.GetType());string text,context;
                try
                {
                    text=(string)schema.Text.GetValue(c);
                    var all=c.GetComponents(c.GetType());int ordinal=Array.IndexOf(all,c);
                    context=NativeIdentity.Context(c,ordinal);
                    if(!string.IsNullOrEmpty(context))context+="|field:"+schema.Text.Name;
                }
                catch(Exception){pending.Dequeue();queued.Remove(c.GetInstanceID());Unsupported++;continue;}
                if(!LanguageEvidence.Natural(text)||string.IsNullOrEmpty(context))
                {pending.Dequeue();queued.Remove(c.GetInstanceID());Unsupported++;continue;}
                string fingerprint=Identity.Hash(schema.Resource,context,text);
                if(submitted.Contains(fingerprint)){pending.Dequeue();queued.Remove(c.GetInstanceID());continue;}
                if(submitted.Count>=Limit){pending.Dequeue();queued.Remove(c.GetInstanceID());Unsupported++;continue;}
                if(!bridge.Prepare(schema.Resource,context,text,locale))break; // bridge not ready: retain
                pending.Dequeue();queued.Remove(c.GetInstanceID());submitted.Add(fingerprint);Submitted++;
            }
        }
        public static void Reset(){schemas.Clear();pending.Clear();queued.Clear();submitted.Clear();Located=Submitted=Unsupported=0;}
    }
}
#endif
