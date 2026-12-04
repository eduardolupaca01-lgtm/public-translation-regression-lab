using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text;
namespace UnityRA.Native
{
    [AttributeUsage(AttributeTargets.Class|AttributeTargets.Struct)]
    public sealed class WireObjectAttribute:Attribute{}
    [AttributeUsage(AttributeTargets.Field)]
    public sealed class WireFieldAttribute:Attribute{public string Name{get;set;}}
    // Fixed DTO JSON on stripped Mono installations. No external serializer,
    // polymorphic type metadata, constructor selection or arbitrary type loading.
    public static class WireJson
    {
        const int MaxBytes=16*1024*1024,MaxDepth=48,MaxItems=1500000;
        static readonly UTF8Encoding Utf8=new UTF8Encoding(false,true);
        sealed class Member{public FieldInfo Field;public string Name;}
        static readonly object gate=new object();
        static readonly Dictionary<Type,Member[]> members=new Dictionary<Type,Member[]>();
        static Member[] Members(Type type)
        {
            lock(gate)
            {
                Member[] found;if(members.TryGetValue(type,out found))return found;
                if(!Attribute.IsDefined(type,typeof(WireObjectAttribute)))throw Bad();
                var list=new List<Member>();var names=new HashSet<string>(StringComparer.Ordinal);
                foreach(var field in type.GetFields(BindingFlags.Public|BindingFlags.Instance))
                {
                    var a=(WireFieldAttribute)Attribute.GetCustomAttribute(field,typeof(WireFieldAttribute));
                    if(a==null)continue;
                    if(string.IsNullOrEmpty(a.Name)||!names.Add(a.Name)||field.IsInitOnly)throw Bad();
                    list.Add(new Member{Field=field,Name=a.Name});
                }
                if(members.Count>=128)throw Bad();found=list.ToArray();members.Add(type,found);return found;
            }
        }
        static FormatException Bad(){return new FormatException("RA09_WIRE_INVALID");}
        static void String(StringBuilder b,string value)
        {
            b.Append('"');
            foreach(char c in value)
            {
                switch(c){case '"':b.Append("\\\"");break;case '\\':b.Append("\\\\");break;
                case '\b':b.Append("\\b");break;case '\f':b.Append("\\f");break;
                case '\n':b.Append("\\n");break;case '\r':b.Append("\\r");break;case '\t':b.Append("\\t");break;
                default:if(c<32)b.Append("\\u").Append(((int)c).ToString("x4",CultureInfo.InvariantCulture));else b.Append(c);break;}
            }
            b.Append('"');
        }
        static void Write(StringBuilder b,object value,int depth,ref int items)
        {
            if(depth>MaxDepth||++items>MaxItems||b.Length>MaxBytes)throw Bad();
            if(value==null){b.Append("null");return;}
            if(value is string){String(b,(string)value);return;}
            if(value is bool){b.Append((bool)value?"true":"false");return;}
            if(value is int||value is long||value is uint||value is short||value is byte)
            {b.Append(Convert.ToString(value,CultureInfo.InvariantCulture));return;}
            var map=value as IDictionary;
            if(map!=null)
            {
                b.Append('{');bool comma=false;
                foreach(DictionaryEntry pair in map)
                {
                    var key=pair.Key as string;if(key==null)throw Bad();
                    if(comma)b.Append(',');comma=true;String(b,key);b.Append(':');Write(b,pair.Value,depth+1,ref items);
                }
                b.Append('}');return;
            }
            var array=value as IEnumerable;
            if(array!=null)
            {
                b.Append('[');bool comma=false;foreach(var v in array){if(comma)b.Append(',');comma=true;Write(b,v,depth+1,ref items);}b.Append(']');return;
            }
            b.Append('{');bool separator=false;
            foreach(var m in Members(value.GetType()))
            {if(separator)b.Append(',');separator=true;String(b,m.Name);b.Append(':');Write(b,m.Field.GetValue(value),depth+1,ref items);}
            b.Append('}');
        }
        public static byte[] Encode<T>(T value)
        {int count=0;var b=new StringBuilder();Write(b,value,0,ref count);var result=Utf8.GetBytes(b.ToString());if(result.Length>MaxBytes)throw Bad();return result;}
        sealed class Number{public string Text;}
        sealed class Parser
        {
            readonly string text;int at,count;
            public Parser(string s){text=s;}
            void Space(){while(at<text.Length&&(text[at]==' '||text[at]=='\n'||text[at]=='\t'||text[at]=='\r'))at++;}
            bool Eat(char c){Space();if(at<text.Length&&text[at]==c){at++;return true;}return false;}
            string Quoted()
            {
                if(!Eat('"'))throw Bad();var b=new StringBuilder();
                while(at<text.Length)
                {
                    char c=text[at++];if(c=='"'){var result=b.ToString();Utf8.GetByteCount(result);return result;}
                    if(c<32)throw Bad();if(c!='\\'){b.Append(c);continue;}
                    if(at==text.Length)throw Bad();c=text[at++];
                    switch(c){case '"':case '\\':case '/':b.Append(c);break;case 'b':b.Append('\b');break;case 'f':b.Append('\f');break;
                    case 'n':b.Append('\n');break;case 'r':b.Append('\r');break;case 't':b.Append('\t');break;
                    case 'u':
                        if(at+4>text.Length)throw Bad();ushort v;if(!ushort.TryParse(text.Substring(at,4),NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out v))throw Bad();b.Append((char)v);at+=4;break;
                    default:throw Bad();}
                }
                throw Bad();
            }
            object Value(int depth)
            {
                if(depth>MaxDepth||++count>MaxItems)throw Bad();Space();if(at==text.Length)throw Bad();char c=text[at];
                if(c=='"')return Quoted();
                if(c=='{')
                {
                    at++;var d=new Dictionary<string,object>(StringComparer.Ordinal);if(Eat('}'))return d;
                    do{var k=Quoted();if(!Eat(':')||d.ContainsKey(k))throw Bad();d.Add(k,Value(depth+1));if(Eat('}'))return d;}while(Eat(','));throw Bad();
                }
                if(c=='[')
                {
                    at++;var a=new List<object>();if(Eat(']'))return a;
                    do{a.Add(Value(depth+1));if(Eat(']'))return a;}while(Eat(','));throw Bad();
                }
                foreach(var word in new[]{"null","true","false"})
                    if(at+word.Length<=text.Length&&string.CompareOrdinal(text,at,word,0,word.Length)==0)
                    {at+=word.Length;return word=="null"?null:(object)(word=="true");}
                int start=at;if(c=='-')at++;
                if(at==text.Length||text[at]<'0'||text[at]>'9')throw Bad();
                if(text[at]=='0')at++;else while(at<text.Length&&text[at]>='0'&&text[at]<='9')at++;
                if(at<text.Length&&text[at]=='.'){at++;int from=at;while(at<text.Length&&text[at]>='0'&&text[at]<='9')at++;if(from==at)throw Bad();}
                if(at<text.Length&&(text[at]=='e'||text[at]=='E')){at++;if(at<text.Length&&(text[at]=='+'||text[at]=='-'))at++;int from=at;while(at<text.Length&&text[at]>='0'&&text[at]<='9')at++;if(from==at)throw Bad();}
                if(at-start>128)throw Bad();return new Number{Text=text.Substring(start,at-start)};
            }
            public object Read(){var value=Value(0);Space();if(at!=text.Length)throw Bad();return value;}
        }
        static object ConvertValue(object value,Type type,int depth)
        {
            if(depth>MaxDepth)throw Bad();
            if(value==null){if(type.IsValueType)throw Bad();return null;}
            if(type==typeof(string)){if(!(value is string))throw Bad();return value;}
            if(type==typeof(bool)){if(!(value is bool))throw Bad();return value;}
            if(type==typeof(int)||type==typeof(long))
            {
                var n=value as Number;long v;
                if(n==null||!long.TryParse(n.Text,NumberStyles.AllowLeadingSign,CultureInfo.InvariantCulture,out v))throw Bad();
                if(type==typeof(long))return v;if(v<int.MinValue||v>int.MaxValue)throw Bad();return (int)v;
            }
            if(type.IsArray)
            {
                var a=value as List<object>;if(a==null)throw Bad();var element=type.GetElementType();var result=Array.CreateInstance(element,a.Count);
                for(int i=0;i<a.Count;i++)result.SetValue(ConvertValue(a[i],element,depth+1),i);return result;
            }
            var map=value as Dictionary<string,object>;if(map==null)throw Bad();
            if(type.IsGenericType&&type.GetGenericTypeDefinition()==typeof(Dictionary<,>))
            {
                var args=type.GetGenericArguments();if(args[0]!=typeof(string))throw Bad();var d=(IDictionary)Activator.CreateInstance(type);
                foreach(var pair in map)d.Add(pair.Key,ConvertValue(pair.Value,args[1],depth+1));return d;
            }
            var known=Members(type);var target=Activator.CreateInstance(type,true);
            foreach(var m in known){object v;if(map.TryGetValue(m.Name,out v))m.Field.SetValue(target,ConvertValue(v,m.Field.FieldType,depth+1));}
            return target;
        }
        public static T Decode<T>(byte[] raw)
        {if(raw==null||raw.Length>MaxBytes)throw Bad();return (T)ConvertValue(new Parser(Utf8.GetString(raw)).Read(),typeof(T),0);}
    }
}
