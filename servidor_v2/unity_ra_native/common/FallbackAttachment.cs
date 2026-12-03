using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
namespace UnityRA.Native
{
    // Append only a verified, readable fallback. Never replace the game's font.
    public sealed class FallbackAttachment
    {
        sealed class Entry{public object Font,Added,Old;public PropertyInfo Property;public IList List;}
        readonly List<Entry> owned=new List<Entry>();
        public int Count{get{return owned.Count;}}
        public bool Attach(object font,object fallback,char character,Func<object,char,bool> has)
        {
            if(font==null||fallback==null||ReferenceEquals(font,fallback)||has==null||!has(fallback,character))return false;
            var property=font.GetType().GetProperty("fallbackFontAssetTable",BindingFlags.Instance|BindingFlags.Public);
            if(property==null||!property.CanRead)return false;
            object old=property.GetValue(font,null);var list=old as IList;
            if(list!=null&&list.Contains(fallback))return has(font,character);
            if(owned.Count>=16||list!=null&&list.Count>=32)return false;
            bool assigned=false;
            try
            {
                if(list==null)
                {
                    if(old!=null||property.GetSetMethod()==null)return false;
                    list=Activator.CreateInstance(property.PropertyType) as IList;if(list==null)return false;
                    property.SetValue(font,list,null);assigned=true;
                }
                list.Add(fallback);
                if(!has(font,character))throw new InvalidOperationException("FALLBACK_NOT_READABLE");
                owned.Add(new Entry{Font=font,Added=fallback,Old=old,Property=property,List=list});return true;
            }
            catch
            {
                if(list!=null)list.Remove(fallback);
                if(assigned&&ReferenceEquals(property.GetValue(font,null),list)&&list.Count==0)property.SetValue(font,old,null);
                return false;
            }
        }
        public void Release()
        {
            foreach(var e in owned)try
            {
                if(!ReferenceEquals(e.Property.GetValue(e.Font,null),e.List))continue;
                e.List.Remove(e.Added);
                if(e.Old==null&&e.List.Count==0&&e.Property.GetSetMethod()!=null)e.Property.SetValue(e.Font,null,null);
            }catch(Exception){}
            owned.Clear();
        }
    }
}
