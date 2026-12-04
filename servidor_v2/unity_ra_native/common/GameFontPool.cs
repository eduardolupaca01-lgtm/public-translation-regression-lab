using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
namespace UnityRA.Native
{
    // Only attach font assets that already prove the requested glyph.
    // No primary-font substitution and no cycle introduced into fallback lists.
    public sealed class GameFontPool
    {
        readonly FallbackAttachment owned=new FallbackAttachment();
        public int Count {get{return owned.Count;}}
        static bool Reaches(object start,object target)
        {
            var pending=new Stack<object>();var seen=new HashSet<object>();pending.Push(start);
            int visited=0;
            while(pending.Count!=0)
            {
                var node=pending.Pop();if(node==null)continue;
                if(object.ReferenceEquals(node,target))return true;
                if(!seen.Add(node))continue;
                if(++visited>64)return true;
                var prop=node.GetType().GetProperty("fallbackFontAssetTable",BindingFlags.Public|BindingFlags.Instance);
                if(prop==null||!prop.CanRead)return true;
                var list=prop.GetValue(node,null) as IList;
                if(list==null)continue;
                if(list.Count>32)return true;
                foreach(var child in list)if(child!=null)pending.Push(child);
                if(pending.Count>128)return true;
            }
            return false;
        }
        public bool TryAttach(object primary,char character,IEnumerable<object> candidates,Func<object,char,bool> has)
        {
            if(primary==null||candidates==null||has==null)return false;
            int visited=0;
            foreach(var candidate in candidates)
            {
                if(++visited>64)break;
                if(candidate==null||object.ReferenceEquals(candidate,primary)||!primary.GetType().IsInstanceOfType(candidate))continue;
                try
                {
                    if(Reaches(candidate,primary)||!has(candidate,character))continue;
                    if(owned.Attach(primary,candidate,character,has))return true;
                }
                catch(Exception){}
            }
            return false;
        }
        public void Release(){owned.Release();}
    }
}
