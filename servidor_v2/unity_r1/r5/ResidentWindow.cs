// LRU window for the native client's resident entries. Not a total text cap.
// Callers decide which entries may be evicted, and durable data lives in SQLite.
using System;
using System.Collections.Generic;
namespace Servidor.UnityR5 {
    public sealed class ResidentWindow<T> {
        readonly int capacity;
        readonly LinkedList<T> order=new LinkedList<T>();
        readonly Dictionary<T,LinkedListNode<T>> nodes=new Dictionary<T,LinkedListNode<T>>();
        public ResidentWindow(int limit){if(limit<1)throw new ArgumentException("limit");capacity=limit;}
        public int Count{get{return nodes.Count;}}
        public bool Contains(T key){return nodes.ContainsKey(key);}
        public bool Admit(T key,Predicate<T> canEvict,out T evicted){
            evicted=default(T);
            LinkedListNode<T> existing;
            if(nodes.TryGetValue(key,out existing)){order.Remove(existing);order.AddLast(existing);return true;}
            if(nodes.Count>=capacity){
                LinkedListNode<T> node=order.First;
                while(node!=null&&!canEvict(node.Value))node=node.Next;
                if(node==null)return false;
                evicted=node.Value;nodes.Remove(evicted);order.Remove(node);
            }
            nodes.Add(key,order.AddLast(key));return true;
        }
        public void Clear(){nodes.Clear();order.Clear();}
    }
}
