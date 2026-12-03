using System;
using System.Collections.Generic;
using System.Runtime.Serialization;
namespace UnityRA.Native
{
    public interface IPreparedBridge
    {
        Unit ResolvePrepared(string locale,string original);
        int PreparedCount {get;}
    }
    [DataContract] public sealed class PreparedItem
    {
        [DataMember(Name="unit")] public Unit Unit;
        [DataMember(Name="reply")] public Reply Reply;
    }
    [DataContract] public sealed class PreparedPacket
    {
        [DataMember(Name="schema")] public string Schema;
        [DataMember(Name="game_sha256")] public string Game;
        [DataMember(Name="plan_sha256")] public string Plan;
        [DataMember(Name="next")] public int Next;
        [DataMember(Name="total")] public int Total;
        [DataMember(Name="items")] public PreparedItem[] Items;
    }
    [DataContract] public sealed class PreparedRequest
    {
        [DataMember(Name="cursor")] public int Cursor;
    }
    // Only an exact original with a SINGLE identity in this verified plan is
    // reusable without a game-specific resource binding. Ambiguity is excluded.
    public sealed class PreparedCache
    {
        readonly PlanIndex plan;
        readonly Dictionary<string,Unit> unique=new Dictionary<string,Unit>(StringComparer.Ordinal);
        readonly Dictionary<string,Reply> ready=new Dictionary<string,Reply>(StringComparer.Ordinal);
        long stored;
        public int Count {get{return ready.Count;}}
        public PreparedCache(IEnumerable<PlannedUnit> rows,PlanIndex verified)
        {
            plan=verified;
            foreach(var row in rows)
            {
                var u=plan.Exact(row.AsUnit());if(u==null)continue;
                var k=Identity.Hash(u.Locale,u.Text);
                Unit prior;
                if(!unique.TryGetValue(k,out prior))unique.Add(k,u);
                else if(prior==null||prior.Key!=u.Key)unique[k]=null;
            }
        }
        public Unit Resolve(string locale,string text)
        {Unit u;return unique.TryGetValue(Identity.Hash(locale,text),out u)?u:null;}
        public Reply Read(Unit u)
        {Reply r;return ready.TryGetValue(u.Key,out r)?r:null;}
        public int Accept(PreparedPacket packet,string game,string planSha,int cursor)
        {
            if(packet==null||packet.Schema!="unity-ra-prepared-v1"||packet.Game!=game||packet.Plan!=planSha||packet.Items==null||packet.Items.Length>24||packet.Next<cursor||packet.Next>packet.Total||packet.Total>100000||packet.Total<0)
                throw new InvalidOperationException("RA08_PREPARED_IDENTITY");
            foreach(var item in packet.Items)
            {
                if(item==null||item.Unit==null||item.Reply==null)throw new InvalidOperationException("RA08_PREPARED_ROW");
                var u=plan.Exact(item.Unit);var r=item.Reply;
                if(u==null||r.State!="ready"||(r.Origin!="opus"&&r.Origin!="authored")||!Identity.ValidSource(r.Text)||r.Text==u.Text)
                    throw new InvalidOperationException("RA08_PREPARED_RESULT");
                if(ready.ContainsKey(u.Key))continue;
                long bytes=2L*(u.Text.Length+r.Text.Length+u.Context.Length+u.Resource.Length+160);
                if(stored+bytes>48L*1024*1024)continue;
                ready.Add(u.Key,r);stored+=bytes;
            }
            return packet.Next;
        }
    }
}
