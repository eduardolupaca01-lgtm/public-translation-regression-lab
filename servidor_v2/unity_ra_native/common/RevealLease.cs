using System;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    public interface INativeTextSurface
    {
        RevealLease ApplyTranslation(string original,string translated);
    }
    // Only extend an ended source reveal. Never reduce a game's visible count,
    // rescale a count written by this adapter, or restore a previous line's state.
    public sealed class RevealLease
    {
        static readonly ConditionalWeakTable<object,RevealLease> active=new ConditionalWeakTable<object,RevealLease>();
        [ThreadStatic] static int writes;
        public static bool IsWriting { get { return writes!=0; } }
        readonly object component;
        readonly PropertyInfo cap;
        readonly Func<string> readText;
        readonly string target;
        readonly int sourceCount,targetCount;
        int sourceVisible,lastWrite;
        bool owned,released;
        public static int Adjustments {get;private set;}
        public static int SetterAdjustments {get;private set;}
        static int Count(string text)
        {
            var raw=Regex.Replace(text,@"<[^<>]*>|&(?:[A-Za-z]+|#\d+|#x[0-9a-fA-F]+);",m=>m.Value[0]=='<'?"":"_");
            int n=0;for(int i=0;i<raw.Length;i++){if(char.IsHighSurrogate(raw[i])&&i+1<raw.Length&&char.IsLowSurrogate(raw[i+1]))i++;n++;}return n;
        }
        public static int MapVisible(int visible,int sourceLength,int targetLength)
        {
            if(visible<=0||visible==int.MaxValue||sourceLength<=0||targetLength<=0||visible<sourceLength)return visible;
            return Math.Max(visible,targetLength);
        }
        RevealLease(object instance,PropertyInfo property,Func<string> read,string source,string translated,int visible)
        {component=instance;cap=property;readText=read;target=translated;sourceCount=Count(source);targetCount=Count(translated);sourceVisible=visible;lastWrite=visible;}
        public static RevealLease Apply(object instance,Func<string> read,Action<string> write,string original,string translated)
        {
            if(instance==null||string.IsNullOrWhiteSpace(original)||string.IsNullOrWhiteSpace(translated)||read()!=original)return null;
            RevealLease previous;if(active.TryGetValue(instance,out previous))previous.Release();
            PropertyInfo property=null;int visible=int.MaxValue;
            try
            {
                property=instance.GetType().GetProperty("maxVisibleCharacters",BindingFlags.Instance|BindingFlags.Public);
                if(property!=null&&property.PropertyType==typeof(int)&&property.CanRead&&property.GetSetMethod()!=null)visible=(int)property.GetValue(instance,null);
                else property=null;
            }catch(Exception){property=null;}
            writes++;
            try{write(translated);}
            catch
            {
                // A setter that wrote then threw must not leave an untracked caption.
                try{if(read()==translated)write(original);}catch(Exception){}
                throw;
            }
            finally{writes--;}
            if(property==null||read()!=translated)return null;
            var lease=new RevealLease(instance,property,read,original,translated,visible);
            active.Remove(instance);active.Add(instance,lease);
            try{lease.Maintain();return lease;}
            catch
            {
                try{lease.Release();}catch(Exception){}
                writes++;try{if(read()==translated)write(original);}finally{writes--;}
                throw;
            }
        }
        public static void GameTextChanged(object instance)
        {
            if(IsWriting||instance==null)return;
            RevealLease lease;
            if(active.TryGetValue(instance,out lease))
            {
                // A harmless re-assignment of the translated value is not a new
                // source line. Real source changes invalidate without writes.
                if(lease.readText()==lease.target)return;
                // Do not write a stale cap after a new text setter has run.
                lease.released=true;lease.owned=false;active.Remove(instance);
            }
        }
        public static int BeforeGameVisibleWrite(object instance,int value)
        {
            if(IsWriting||instance==null)return value;
            RevealLease lease;
            if(!active.TryGetValue(instance,out lease)||lease.released)return value;
            try
            {
                if(lease.readText()!=lease.target){GameTextChanged(instance);return value;}
                lease.sourceVisible=value;
                int result=MapVisible(value,lease.sourceCount,lease.targetCount);
                lease.lastWrite=result;lease.owned=result!=value;
                if(result!=value){Adjustments++;SetterAdjustments++;}
                return result;
            }catch(Exception){return value;}
        }
        public void Maintain()
        {
            if(released||readText()!=target)return;
            int current=(int)cap.GetValue(component,null);
            if(!owned||current!=lastWrite)sourceVisible=current;
            int next=MapVisible(sourceVisible,sourceCount,targetCount);
            if(current==next)return;
            writes++;
            try{cap.SetValue(component,next,null);lastWrite=next;owned=true;Adjustments++;}
            finally{writes--;}
        }
        public void Release()
        {
            if(released)return;
            try
            {
                if(owned&&readText()==target&&(int)cap.GetValue(component,null)==lastWrite)
                {writes++;try{cap.SetValue(component,sourceVisible,null);}finally{writes--;}}
            }
            finally{owned=false;released=true;active.Remove(component);}
        }
    }
}
