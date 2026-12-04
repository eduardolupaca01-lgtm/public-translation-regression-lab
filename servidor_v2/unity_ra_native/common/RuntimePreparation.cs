using System;
using System.Collections.Generic;
namespace UnityRA.Native
{
    public interface IRuntimePreparation
    {
        bool Prepare(string resource,string context,string text,string declaredLocale);
        int PreparedRuntimeCount {get;}
        int PendingRuntimeCount {get;}
    }
    // A discovered script is not an installer-certified asset. The immutable
    // runtime revision and full field identity stay in every request/cache key.
    public sealed class RuntimePreparationIndex
    {
        readonly Dictionary<string,Unit> unique=new Dictionary<string,Unit>(StringComparer.Ordinal);
        readonly HashSet<string> known=new HashSet<string>(StringComparer.Ordinal);
        readonly HashSet<string> done=new HashSet<string>(StringComparer.Ordinal);
        public int Count {get{return known.Count;}}
        public int ReadyCount {get;private set;}
        public int PendingCount {get{return known.Count-done.Count;}}
        public void Add(Unit u)
        {
            if(u==null||!known.Add(u.Key))return;
            var k=Identity.Hash(u.Locale,u.Text);Unit prior;
            if(!unique.TryGetValue(k,out prior))unique.Add(k,u);
            else if(prior==null||prior.Key!=u.Key)unique[k]=null;
        }
        public void Complete(Unit u,Reply r)
        {
            if(u==null||r==null||!known.Contains(u.Key)||!done.Add(u.Key))return;
            if(r.State=="ready")ReadyCount++;
        }
        public Unit Resolve(string locale,string text)
        {
            Unit u;return unique.TryGetValue(Identity.Hash(locale,text),out u)?u:null;
        }
    }
}
