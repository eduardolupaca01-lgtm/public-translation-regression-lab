using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
namespace UnityRA.R18 {
public static class Formats {
 static readonly Encoding U8=new UTF8Encoding(false,true), U16=new UnicodeEncoding(false,false,true);
 static int I(byte[] b,int p){if(p<0||p>b.Length-4)throw new InvalidDataException();return BitConverter.ToInt32(b,p);}
 static int H(byte[] b,int p){if(p<0||p>b.Length-2)throw new InvalidDataException();return BitConverter.ToUInt16(b,p);}
 static int A(int v,int a){return checked((v+a-1)&~(a-1));}
 static byte[] Slice(byte[] b,int p,int n){if(p<0||n<0||p>b.Length-n)throw new InvalidDataException();var r=new byte[n];Buffer.BlockCopy(b,p,r,0,n);return r;}
 static bool Magic(byte[] b,string s){return b.Length>=s.Length&&Encoding.ASCII.GetString(b,0,s.Length)==s;}
 static void W(Stream s,int v){var b=BitConverter.GetBytes(v);s.Write(b,0,4);}
 static void Pad(Stream s,int a){while(s.Position%a!=0)s.WriteByte(0);}
 sealed class Entry {public int Id;public string Text;}
 static List<Entry> Stxt(byte[] b){if(!Magic(b,"STXTJPLL")&&!Magic(b,"STXT JPLL")){if(!Magic(b,"STXT")||b.Length<8||Encoding.ASCII.GetString(b,4,4)!="JPLL")throw new InvalidDataException("STXT");}if(I(b,8)!=1||I(b,16)!=8)throw new InvalidDataException("STXT_LAYOUT");int o=I(b,12),n=I(b,20);if(o<24||n<0||n>100000||(long)o+8L*n>b.Length)throw new InvalidDataException();var rows=new List<Entry>();for(int i=0;i<n;i++){int id=I(b,o+8*i),p=I(b,o+8*i+4),e=p;if(p<o+n*8||p>=b.Length||p%2!=0)throw new InvalidDataException();while(e<=b.Length-2&&(b[e]!=0||b[e+1]!=0))e+=2;if(e>b.Length-2)throw new InvalidDataException();rows.Add(new Entry{Id=id,Text=U16.GetString(b,p,e-p)});}return rows;}
 static byte[] ReplaceSTXT(byte[] b,Func<string,string> trans){var rows=Stxt(b);int o=I(b,12);bool changed=false;foreach(var r in rows){var t=trans(r.Text);if(t!=null&&t!=r.Text&&t.IndexOf('\0')<0){r.Text=t;changed=true;}}if(!changed)return b;var bytes=rows.Select(r=>U16.GetBytes(r.Text+"\0")).ToList();using(var m=new MemoryStream()){m.Write(b,0,o);int pos=checked(o+rows.Count*8);for(int i=0;i<rows.Count;i++){W(m,rows[i].Id);W(m,pos);pos=checked(pos+bytes[i].Length);}foreach(var t in bytes)m.Write(t,0,t.Length);return m.ToArray();}}
 static byte[] Lz(byte[] b,int expected){if(expected<0||expected>16*1024*1024)throw new InvalidDataException();var r=new byte[expected];int p=0,q=0;while(q<r.Length){if(p>=b.Length)throw new InvalidDataException();int flag=b[p++];for(int bit=7;bit>=0&&q<r.Length;bit--){if((flag&(1<<bit))!=0){if(p>=b.Length)throw new InvalidDataException();r[q++]=b[p++];}else{int word=H(b,p);p+=2;int dist=1024-(word&1023),n=(word>>10)+2;if(dist>q||n>r.Length-q)throw new InvalidDataException();while(n-->0){r[q]=r[q-dist];q++;}}}}if(p!=b.Length)throw new InvalidDataException();return r;}
 // SPC: unchanged binary entries are copied byte-for-byte; translated STXT
 // entries are re-encoded with literal-only LZSS retaining the original flag.
 static byte[] EncodeLz(byte[] raw){using(var m=new MemoryStream()){for(int p=0;p<raw.Length;p+=8){m.WriteByte(255);m.Write(raw,p,Math.Min(8,raw.Length-p));}return m.ToArray();}}
 static byte[] SPC(byte[] b,Func<byte[],byte[]> visit){if(b.Length<80||!Magic(b,"CPS."))throw new InvalidDataException();int n=I(b,40),p=80; if(n<0||n>40000)throw new InvalidDataException();bool changed=false;using(var m=new MemoryStream()){m.Write(b,0,p);for(int i=0;i<n;i++){int flag=H(b,p),packed=I(b,p+4),raw=I(b,p+8),len=I(b,p+12);if(len<1||len>512||packed<0||raw<0||p>b.Length-32-len-1)throw new InvalidDataException();string name=U8.GetString(b,p+32,len);int data=A(p+32+len+1,16),end=A(checked(data+packed),16);if(end>b.Length||b[p+32+len]!=0)throw new InvalidDataException();byte[] v=null, repl=null;if(name.EndsWith(".stx",StringComparison.OrdinalIgnoreCase)&&raw<=16*1024*1024){try{var orig=Slice(b,data,packed);v=flag==2?Lz(orig,raw):flag==1&&packed==raw?orig:null;if(v!=null&&Magic(v,"STXT"))repl=visit(v);}catch(InvalidDataException){}}if(repl!=null&&repl!=v){var enc=flag==2?EncodeLz(repl):repl;var hdr=Slice(b,p,data-p);Buffer.BlockCopy(BitConverter.GetBytes(enc.Length),0,hdr,4,4);Buffer.BlockCopy(BitConverter.GetBytes(repl.Length),0,hdr,8,4);m.Write(hdr,0,hdr.Length);m.Write(enc,0,enc.Length);Pad(m,16);changed=true;}else m.Write(b,p,end-p);p=end;}if(p<b.Length)m.Write(b,p,b.Length-p);return changed?m.ToArray():b;}}
 public static byte[] ReplaceFile(byte[] b,Func<string,string> trans){if(Magic(b,"STXT"))return ReplaceSTXT(b,trans);if(Magic(b,"CPS."))return SPC(b,x=>ReplaceSTXT(x,trans));return b;}
 public static void VisitFile(byte[] b,Action<string> visit){if(Magic(b,"STXT")){foreach(var e in Stxt(b))visit(e.Text);}else if(Magic(b,"CPS."))SPC(b,x=>{foreach(var e in Stxt(x))visit(e.Text);return x;});}
 public static void VisitCsv(string csv,Action<string> visit){if(string.IsNullOrEmpty(csv)||csv.Length>8*1024*1024)return;var row=new List<string>();var field=new StringBuilder();bool quoted=false;int us=-1,jp=-1,rows=0;Action end=()=>{row.Add(field.ToString());field.Clear();if(rows++==0){for(int k=0;k<row.Count;k++){string h=row[k].Trim().TrimStart('\ufeff');if(h=="US")us=k;if(h=="JP")jp=k;}}else if(us>=0&&us<row.Count){string v=row[us];if(string.IsNullOrWhiteSpace(v)&&jp>=0&&jp<row.Count)v=row[jp];visit(v);}row.Clear();};for(int i=0;i<csv.Length;i++){char c=csv[i];if(c=='"'){if(quoted&&i+1<csv.Length&&csv[i+1]=='"'){field.Append('"');i++;}else quoted=!quoted;}else if(!quoted&&c==','){row.Add(field.ToString());field.Clear();}else if(!quoted&&(c=='\r'||c=='\n')){if(c=='\r'&&i+1<csv.Length&&csv[i+1]=='\n')i++;end();if(rows==1&&us<0)return;}else field.Append(c);}if(!quoted&&(row.Count>0||field.Length>0))end();}
 // RSCT v0 uses a keyed offset table and counted NUL-terminated UTF-16LE strings.
 // Validate every entry, including the last offset, before using any string.
 public static string[] ReadRsct(byte[] b){
  if(!Magic(b,"RSCT")||I(b,4)!=0||I(b,12)!=20)throw new InvalidDataException("RSCT_HEADER");
  int n=I(b,8),at=I(b,16);
  if(n<0||n>100000||20+8*n!=at||at>b.Length)throw new InvalidDataException("RSCT_TABLE");
  var rows=new string[n];
  for(int i=0;i<n;i++){
   if(I(b,24+i*8)!=at)throw new InvalidDataException("RSCT_OFFSET");
   int len=I(b,at);at+=4;
   if(len<2||len>65536||(len&1)!=0||len>b.Length-at||H(b,at+len-2)!=0)throw new InvalidDataException("RSCT_LENGTH");
   rows[i]=U16.GetString(b,at,len-2);if(rows[i].IndexOf('\0')>=0)throw new InvalidDataException("RSCT_NUL");
   at+=len;
  }
  if(at!=b.Length)throw new InvalidDataException("RSCT_TAIL");return rows;
 }
 public static int VisitRsctPack(byte[] b,Action<string,string[]> visit){
  if(!Magic(b,"CPS.")||b.Length<80)throw new InvalidDataException("RSCT_SPC");
  int n=I(b,40),at=80,total=0;long size=0;
  if(n<0||n>2048)throw new InvalidDataException("RSCT_COUNT");
  var tables=new List<Tuple<string,string[]>>();
  for(int i=0;i<n;i++){
   int flag=H(b,at),packed=I(b,at+4),raw=I(b,at+8),len=I(b,at+12);
   if(len<1||len>512||at>b.Length-len-33||b[at+32+len]!=0||packed<0||raw<0)throw new InvalidDataException("RSCT_ENTRY");
   string name=U8.GetString(b,at+32,len);int data=A(at+33+len,16);
   at=A(checked(data+packed),16);if(at>b.Length)throw new InvalidDataException("RSCT_PACKED");
   if(!name.EndsWith(".rsct",StringComparison.OrdinalIgnoreCase))continue;
   if((size+=raw)>32*1024*1024||raw>8*1024*1024)throw new InvalidDataException("RSCT_BUDGET");
   var bytes=Slice(b,data,packed);
   if(flag==2)bytes=Lz(bytes,raw);else if(flag!=1||packed!=raw)throw new InvalidDataException("RSCT_CODEC");
   var rows=ReadRsct(bytes);total=checked(total+rows.Length);tables.Add(Tuple.Create(name,rows));
  }
  foreach(var t in tables.OrderBy(t=>t.Item1=="Dra_RscText_story.rsct"?0:t.Item1.EndsWith("_story.rsct")?1:2))visit(t.Item1,t.Item2);
  return total;
 }
 public static void ReadTP(string path,Action<string,byte[]> read,Func<string,bool> select=null){using(var f=File.OpenRead(path))using(var br=new BinaryReader(f,U8)){if(br.ReadByte()!=84||br.ReadByte()!=80||br.ReadByte()!=1)throw new InvalidDataException("TP_VERSION");long end=br.ReadUInt32()+7L;uint count=br.ReadUInt32();if(count>200000||end>f.Length||end>64*1024*1024)throw new InvalidDataException();var entries=new List<Tuple<string,uint,uint>>();for(int i=0;i<count;i++){int n=br.ReadByte();string name=U8.GetString(br.ReadBytes(n));uint offset=br.ReadUInt32(),size=br.ReadUInt32();if(br.ReadBytes(16).Length!=16||(long)offset+size>f.Length||offset<end)throw new InvalidDataException();if((select==null||select(name))&&size<=32*1024*1024&&(name.EndsWith(".stx",StringComparison.OrdinalIgnoreCase)||name.EndsWith(".spc",StringComparison.OrdinalIgnoreCase))&&(name.IndexOf("_US.",StringComparison.OrdinalIgnoreCase)>=0||name.IndexOf("_JP.",StringComparison.OrdinalIgnoreCase)<0&&name.IndexOf("_ZH.",StringComparison.OrdinalIgnoreCase)<0))entries.Add(Tuple.Create(name,offset,size));}if(f.Position!=end)throw new InvalidDataException();foreach(var e in entries){f.Position=e.Item2;var buf=br.ReadBytes((int)e.Item3);if(buf.Length!=e.Item3)throw new InvalidDataException();read(e.Item1,buf);}}}
 static string CString(BinaryReader b){var a=new List<byte>();while(a.Count<4096){byte c=b.ReadByte();if(c==0)return U8.GetString(a.ToArray());a.Add(c);}throw new InvalidDataException();}
 static int B32(BinaryReader b){var r=b.ReadBytes(4);if(r.Length!=4)throw new EndOfStreamException();Array.Reverse(r);return BitConverter.ToInt32(r,0);}
 static long B64(BinaryReader b){var r=b.ReadBytes(8);if(r.Length!=8)throw new EndOfStreamException();Array.Reverse(r);return BitConverter.ToInt64(r,0);}
 static int B16(BinaryReader b){return b.ReadByte()*256+b.ReadByte();}
 static void Align(BinaryReader b,int a){b.BaseStream.Position=(b.BaseStream.Position+a-1)&~(a-1L);}
 static byte[] Lz4(byte[] b,int expected,int mode){if(expected<0||expected>128*1024*1024)throw new InvalidDataException();if(mode==0){if(b.Length!=expected)throw new InvalidDataException();return b;}if(mode!=2&&mode!=3)throw new InvalidDataException("UNITYFS_CODEC");var r=new byte[expected];int p=0,q=0;while(p<b.Length){int tag=b[p++],n=tag>>4;if(n==15){int x;do{x=b[p++];n=checked(n+x);}while(x==255);}if(n>b.Length-p||n>r.Length-q)throw new InvalidDataException();Buffer.BlockCopy(b,p,r,q,n);p+=n;q+=n;if(p==b.Length)break;int d=H(b,p);p+=2;n=(tag&15)+4;if((tag&15)==15){int x;do{x=b[p++];n=checked(n+x);}while(x==255);}if(d==0||d>q||n>r.Length-q)throw new InvalidDataException();while(n-->0){r[q]=r[q-d];q++;}}if(q!=r.Length)throw new InvalidDataException();return r;}
 static byte[] UnityFS(string path){using(var f=File.OpenRead(path))using(var b=new BinaryReader(f,U8)){if(f.Length>128*1024*1024||CString(b)!="UnityFS")throw new InvalidDataException();int version=B32(b);CString(b);CString(b);long length=B64(b);int packed=B32(b),raw=B32(b),flags=B32(b);if(length!=f.Length||packed<=0||packed>16*1024*1024||raw<=0||raw>16*1024*1024)throw new InvalidDataException();if(version>=7)Align(b,16);long start=f.Position;if((flags&128)!=0)f.Position=length-packed;var info=Lz4(b.ReadBytes(packed),raw,flags&63);f.Position=(flags&128)!=0?start:start+packed;if((flags&512)!=0)Align(b,16);using(var m=new MemoryStream(info))using(var i=new BinaryReader(m,U8)){m.Position=16;int n=B32(i);if(n<=0||n>32768)throw new InvalidDataException();var blocks=new List<Tuple<int,int,int>>();long sum=0;for(int j=0;j<n;j++){int u=B32(i),c=B32(i),mode=B16(i);if(u<0||c<0||c>32*1024*1024||(sum+=u)>128*1024*1024)throw new InvalidDataException();blocks.Add(Tuple.Create(u,c,mode&63));}int count=B32(i);if(count<1||count>128)throw new InvalidDataException();long off=-1,size=0;for(int j=0;j<count;j++){long o=B64(i),s=B64(i);B32(i);string name=CString(i);if(name.StartsWith("CAB-")&&!name.Contains(".")){if(off>=0)throw new InvalidDataException();off=o;size=s;}}if(off<0||size<20||off+size>sum)throw new InvalidDataException();using(var outp=new MemoryStream()){foreach(var block in blocks){var data=Lz4(b.ReadBytes(block.Item2),block.Item1,block.Item3);outp.Write(data,0,data.Length);}return Slice(outp.ToArray(),(int)off,(int)size);}}}}
 static string Str(BinaryReader b,int cap){int n=b.ReadInt32();if(n<0||n>cap||n>b.BaseStream.Length-b.BaseStream.Position)throw new InvalidDataException();var s=U8.GetString(b.ReadBytes(n));Align(b,4);return s;}
 static string NodeName(byte[] s,uint offset){if((offset&0x80000000)!=0)return "";if(offset>=s.Length)throw new InvalidDataException();int k=(int)offset,e=k;while(e<s.Length&&s[e]!=0)e++;if(e==s.Length)throw new InvalidDataException();return U8.GetString(s,k,e-k);}
 public static Dictionary<string,Dictionary<string,string>> Localize(string path){return LocalizeSerialized(UnityFS(path));}
 public static Dictionary<string,Dictionary<string,string>> LocalizeSerialized(byte[] raw){using(var f=new MemoryStream(raw))using(var b=new BinaryReader(f,U8)){int meta=B32(b),size=B32(b),version=B32(b),data=B32(b);if(version!=21||size!=raw.Length||data<20||data>raw.Length||b.ReadByte()!=0||meta<20||meta>data)throw new InvalidDataException("SERIALIZED_PROFILE");f.Position=20;CString(b);b.ReadInt32();if(b.ReadByte()!=1)throw new InvalidDataException();int n=b.ReadInt32();if(n<1||n>2048)throw new InvalidDataException();var selected=new HashSet<int>();for(int t=0;t<n;t++){int cid=b.ReadInt32();b.ReadByte();b.ReadInt16();if(cid==114)b.ReadBytes(16);b.ReadBytes(16);int nodes=b.ReadInt32(),strings=b.ReadInt32();if(nodes<0||nodes>100000||strings<0||strings>8*1024*1024)throw new InvalidDataException();var node=b.ReadBytes(checked(nodes*32));var names=b.ReadBytes(strings);int deps=b.ReadInt32();if(deps<0||deps>100000)throw new InvalidDataException();f.Position+=deps*4;var fields=new List<string>();for(int j=0;j<nodes;j++){int p=j*32;if(node[p+2]==1||node[p+2]==4)fields.Add(NodeName(names,BitConverter.ToUInt32(node,p+8)));}if(cid==114&&fields.Contains("Name")&&fields.Contains("Items")&&fields.Contains("key")&&fields.Contains("value")&&fields.Contains("OutlineMaterial")&&fields.Contains("EnemyFont"))selected.Add(t);}
 int count=b.ReadInt32();if(count<0||count>1000000)throw new InvalidDataException();var objs=new List<Tuple<int,int>>();for(int j=0;j<count;j++){Align(b,4);b.ReadInt64();uint rel=b.ReadUInt32(),sz=b.ReadUInt32();int t=b.ReadInt32();if((long)data+rel+sz>raw.Length)throw new InvalidDataException();if(selected.Contains(t)&&sz<=4*1024*1024)objs.Add(Tuple.Create(checked(data+(int)rel),(int)sz));}var result=new Dictionary<string,Dictionary<string,string>>();foreach(var obj in objs){using(var m=new MemoryStream(Slice(raw,obj.Item1,obj.Item2)))using(var r=new BinaryReader(m,U8)){m.Position=28;string name=Str(r,128),lang=Str(r,16);if(name!="Localized_"+lang||!new[]{"en","es","ja"}.Contains(lang))continue;m.Position+=60;int rows=r.ReadInt32();if(rows<1||rows>20000)throw new InvalidDataException();var map=new Dictionary<string,string>();for(int j=0;j<rows;j++){string k=Str(r,2048),v=Str(r,16384);if(!map.ContainsKey(k))map.Add(k,v);else throw new InvalidDataException("DUP_KEY");}result.Add(lang,map);}}if(result.Count!=3)throw new InvalidDataException("LOCALE_MISSING");return result;}}
}
}

