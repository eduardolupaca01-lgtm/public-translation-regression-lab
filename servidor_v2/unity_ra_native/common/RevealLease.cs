using System;
using System.Reflection;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    public interface INativeTextSurface
    {
        RevealLease ApplyTranslation(string original,string translated);
    }
    // A property lease belongs only to the exact translated string. It never
    // changes font size, overflow, pagination, game time, or the next dialogue.
    public sealed class RevealLease
    {
        readonly object component;
        readonly PropertyInfo cap;
        readonly Func<string> readText;
        readonly string original,target;
        readonly int sourceCount,targetCount;
        int sourceVisible,lastWrite;
        bool owned;
        public static int Adjustments {get;private set;}
        static int Count(string text)
        {
            var raw=Regex.Replace(text,@"<[^<>]*>|&(?:[A-Za-z]+|#\d+|#x[0-9a-fA-F]+);",m=>m.Value[0]=='<'?"":"_");
            int n=0;for(int i=0;i<raw.Length;i++){if(char.IsHighSurrogate(raw[i])&&i+1<raw.Length&&char.IsLowSurrogate(raw[i+1]))i++;n++;}return n;
        }
        RevealLease(object instance,PropertyInfo property,Func<string> read,string source,string translated,int visible)
        {component=instance;cap=property;readText=read;original=source;target=translated;sourceCount=Count(source);targetCount=Count(translated);sourceVisible=visible;lastWrite=visible;}
        public static RevealLease Apply(object instance,Func<string> read,Action<string> write,string original,string translated)
        {
            PropertyInfo property=null;int visible=int.MaxValue;
            try
            {
                property=instance.GetType().GetProperty("maxVisibleCharacters",BindingFlags.Instance|BindingFlags.Public);
                if(property!=null&&property.PropertyType==typeof(int)&&property.CanRead&&property.GetSetMethod()!=null)
                    visible=(int)property.GetValue(instance,null);
                else property=null;
            }catch(Exception){property=null;}
            write(translated);
            if(property==null||read()!=translated)return null;
            var lease=new RevealLease(instance,property,read,original,translated,visible);
            lease.Maintain();return lease;
        }
        public void Maintain()
        {
            if(readText()!=target||sourceCount==0||targetCount==0)return;
            int current=(int)cap.GetValue(component,null);
            if(!owned||current!=lastWrite)sourceVisible=current;
            if(sourceVisible<0||sourceVisible==int.MaxValue)return;
            int next=sourceVisible>=sourceCount?targetCount:(int)Math.Min(targetCount,(long)sourceVisible*targetCount/sourceCount);
            if(current==next)return;
            cap.SetValue(component,next,null);lastWrite=next;owned=true;Adjustments++;
        }
        public void Release()
        {
            if(owned&&readText()==target&&(int)cap.GetValue(component,null)==lastWrite)
                cap.SetValue(component,sourceVisible,null);
            owned=false;
        }
    }
}
