using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
namespace UnityRA.R23 {
public static class Tables {
 static readonly UTF8Encoding Strict=new UTF8Encoding(false,true);
 static void Ensure(bool b){if(!b)throw new InvalidDataException("unrecognized typed table");}
 static int BE32(BinaryReader r){return System.Buffers.Binary.BinaryPrimitives.ReverseEndianness(r.ReadInt32());}
 static long BE64(BinaryReader r){return System.Buffers.Binary.BinaryPrimitives.ReverseEndianness(r.ReadInt64());}
 static int BE16(BinaryReader r){return System.Buffers.Binary.BinaryPrimitives.ReverseEndianness(r.ReadUInt16());}
 static string Z(BinaryReader r){var data=new List<byte>();while(data.Count<512){byte c=r.ReadByte();if(c==0)return Strict.GetString(data.ToArray());data.Add(c);}throw new InvalidDataException();}
 static void Skip(BinaryReader r,long n){Ensure(n>=0&&n<=r.BaseStream.Length-r.BaseStream.Position);r.BaseStream.Position+=n;}
 static void Align(BinaryReader r,int n){Skip(r,(-r.BaseStream.Position)&(n-1));}
 static byte[] Exact(BinaryReader r,int n){Ensure(n>=0&&n<=64*1024*1024);var x=r.ReadBytes(n);Ensure(x.Length==n);return x;}
 public static byte[] Lz4(byte[] src,int size,int kind){Ensure(size>=0&&size<=32*1024*1024);if(kind==0){Ensure(src.Length==size);return src;}Ensure(kind==2||kind==3);var dst=new byte[size];int a=0,b=0;
  int Length(int x){if(x==15){int t;do{Ensure(a<src.Length);t=src[a++];x=checked(x+t);}while(t==255);}return x;}
  while(a<src.Length){int token=src[a++],literal=Length(token>>4);Ensure(literal<=src.Length-a&&literal<=dst.Length-b);Buffer.BlockCopy(src,a,dst,b,literal);a+=literal;b+=literal;if(a==src.Length)break;
   Ensure(a+2<=src.Length);int gap=src[a]|src[a+1]<<8;a+=2;Ensure(gap>0&&gap<=b);int len=checked(Length(token&15)+4);Ensure(len<=dst.Length-b);for(int i=0;i<len;i++){dst[b]=dst[b-gap];b++;}}
  Ensure(b==size);return dst;
 }
 static byte[] Bundle(string path){using var r=new BinaryReader(File.OpenRead(path));Ensure(r.BaseStream.Length<=16*1024*1024&&Z(r)=="UnityFS");int v=BE32(r);Ensure(v>=6&&v<=8);Z(r);Z(r);long fs=BE64(r);Ensure(fs==r.BaseStream.Length);int cs=BE32(r),us=BE32(r),flags=BE32(r);Ensure(cs>0&&us>=20&&us<=1024*1024);if(v>=7)Align(r,16);long start=r.BaseStream.Position;if((flags&128)!=0)r.BaseStream.Position=fs-cs;
  var meta=Lz4(Exact(r,cs),us,flags&63);if((flags&128)!=0)r.BaseStream.Position=start;if((flags&512)!=0)Align(r,16);
  using var m=new BinaryReader(new MemoryStream(meta));Skip(m,16);int blocks=BE32(m);Ensure(blocks>0&&blocks<=1024);using var output=new MemoryStream();
  for(int i=0;i<blocks;i++){int u=BE32(m),c=BE32(m),f=BE16(m);Ensure(u>=0&&c>=0&&output.Length+u<=32*1024*1024);var buf=Lz4(Exact(r,c),u,f&63);output.Write(buf,0,buf.Length);}
  int entries=BE32(m);Ensure(entries>0&&entries<=16);byte[] serialized=null;for(int i=0;i<entries;i++){long off=BE64(m),size=BE64(m);BE32(m);var name=Z(m);Ensure(off>=0&&size>=0&&off<=output.Length-size);if(name.StartsWith("CAB-",StringComparison.Ordinal)&&!name.Contains(".")){Ensure(serialized==null&&size<=16*1024*1024);serialized=new byte[(int)size];output.Position=off;Ensure(output.Read(serialized,0,(int)size)==size);}}
  Ensure(serialized!=null);return serialized;
 }
 static string Str(BinaryReader r,int limit){int n=r.ReadInt32();Ensure(n>=0&&n<=limit);string s=Strict.GetString(Exact(r,n));Align(r,4);return s;}
 public static List<(string key,string value)> Rows(byte[] bytes,string locale){using var r=new BinaryReader(new MemoryStream(bytes));Skip(r,28);string name=Str(r,128);Ensure(name=="MasterTextTable_"+locale);int count=r.ReadInt32();Ensure(count>0&&count<=10000);var rows=new List<(string,string)>();var keys=new HashSet<string>(StringComparer.Ordinal);
  for(int j=0;j<count;j++){string key=Str(r,256),value=Str(r,16384);Ensure(key.Length>0&&key.All(c=>char.IsLetterOrDigit(c)||c=='_')&&keys.Add(key));rows.Add((key,value));}
  Ensure(r.BaseStream.Position==r.BaseStream.Length);return rows;
 }
 static int Rank(string s){if(s.StartsWith("SYSTEM_",StringComparison.Ordinal)||s.StartsWith("MENU_",StringComparison.Ordinal)||s.StartsWith("POPUP_",StringComparison.Ordinal)||s.StartsWith("TUTORIAL_",StringComparison.Ordinal))return 0;if(s.StartsWith("INGAME_",StringComparison.Ordinal)||s.StartsWith("DIALOG_",StringComparison.Ordinal)||s.StartsWith("BOSS_",StringComparison.Ordinal))return 1;return 2;}
 public static IEnumerable<string> Read(string path){var b=Bundle(path);using var r=new BinaryReader(new MemoryStream(b));Skip(r,8);Ensure(BE32(r)==22);Skip(r,4);Ensure(r.ReadByte()==0);Skip(r,3);BE32(r);Ensure(BE64(r)==b.Length);long data=BE64(r);Skip(r,8);Ensure(r.BaseStream.Position==48&&data>=48&&data<b.Length);Z(r);r.ReadInt32();Ensure(r.ReadBoolean());int types=r.ReadInt32();Ensure(types>0&&types<=128);int[] classes=new int[types];
  for(int i=0;i<types;i++){int cls=r.ReadInt32();classes[i]=cls;r.ReadBoolean();r.ReadInt16();if(cls==114)Skip(r,16);Skip(r,16);int nodes=r.ReadInt32(),strings=r.ReadInt32();Ensure(nodes>=0&&nodes<=8192&&strings>=0&&strings<=1024*1024);Skip(r,checked(nodes*32L+strings));int deps=r.ReadInt32();Ensure(deps>=0&&deps<=256);Skip(r,deps*4L);}
  int n=r.ReadInt32();Ensure(n>0&&n<=4096);var all=new List<(string key,string value,int lang)>();
  for(int i=0;i<n;i++){Align(r,4);r.ReadInt64();long off=r.ReadInt64();int len=r.ReadInt32(),type=r.ReadInt32();Ensure(off>=0&&len>=0&&data+off<=b.Length-len&&type>=0&&type<classes.Length);if(classes[type]!=114||len<64||len>2*1024*1024)continue;
   long pos=r.BaseStream.Position;r.BaseStream.Position=data+off;var obj=Exact(r,len);r.BaseStream.Position=pos;
   foreach(var locale in new[]{"EN","JA"})try{var rows=Rows(obj,locale);all.AddRange(rows.Where(row=>!row.key.StartsWith("CHARACTER_",StringComparison.Ordinal)).Select(row=>(row.key,row.value,locale=="EN"?0:1)));}catch(InvalidDataException){}catch(DecoderFallbackException){}
  }
  Ensure(all.Count>0);return all.OrderBy(x=>x.lang).ThenBy(x=>Rank(x.key)).Select(x=>x.value).Where(x=>!string.IsNullOrWhiteSpace(x)).Distinct(StringComparer.Ordinal).ToArray();
 }
}
}
