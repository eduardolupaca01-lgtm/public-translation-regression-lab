using System;
using System.IO;
using System.Linq;
using System.Text;
using UnityRA.R23;
class Tests {
 static void Check(bool ok){if(!ok)throw new Exception("test failed");}
 static void Str(BinaryWriter w,string s){var b=Encoding.UTF8.GetBytes(s);w.Write(b.Length);w.Write(b);while(w.BaseStream.Position%4!=0)w.Write((byte)0);}
 static void BE32(BinaryWriter w,int v){w.Write(System.Buffers.Binary.BinaryPrimitives.ReverseEndianness(v));}
 static void BE64(BinaryWriter w,long v){w.Write(System.Buffers.Binary.BinaryPrimitives.ReverseEndianness(v));}
 static void Z(BinaryWriter w,string v){w.Write(Encoding.UTF8.GetBytes(v));w.Write((byte)0);}
 // Neutral serialized-v22 fixture. Only the typed table layout is modeled;
 // no commercial assets, identifiers, or game strings are embedded.
 static void FullFixture(byte[] obj){
  using var body=new MemoryStream();using var s=new BinaryWriter(body);
  s.Write(new byte[48]);Z(s,"2020.3.19f1");s.Write(19);s.Write(true);s.Write(1);
  s.Write(114);s.Write(false);s.Write((short)0);s.Write(new byte[32]);s.Write(0);s.Write(0);s.Write(0);
  s.Write(1);while(body.Position%4!=0)s.Write((byte)0);s.Write(1L);s.Write(0L);s.Write(obj.Length);s.Write(0);
  while(body.Position%16!=0)s.Write((byte)0);long data=body.Position;s.Write(obj);
  body.Position=8;BE32(s,22);body.Position=20;BE32(s,(int)data-48);BE64(s,body.Length);BE64(s,data);
  var serialized=body.ToArray();using var metadata=new MemoryStream();using var m=new BinaryWriter(metadata);
  m.Write(new byte[16]);BE32(m,1);BE32(m,serialized.Length);BE32(m,serialized.Length);m.Write((ushort)0);BE32(m,1);BE64(m,0);BE64(m,serialized.Length);BE32(m,0);Z(m,"CAB-neutral");
  byte[] meta=metadata.ToArray();using var outer=new MemoryStream();using var o=new BinaryWriter(outer);
  Z(o,"UnityFS");BE32(o,7);Z(o,"2020.3.19f1");Z(o,"2020.3.19f1");long totalPos=outer.Position;BE64(o,0);BE32(o,meta.Length);BE32(o,meta.Length);BE32(o,0);
  while(outer.Position%16!=0)o.Write((byte)0);o.Write(meta);o.Write(serialized);outer.Position=totalPos;BE64(o,outer.Length);
  string file=Path.Combine(Path.GetTempPath(),"ra23-fixture-"+Guid.NewGuid()+".bundle");try{File.WriteAllBytes(file,outer.ToArray());var found=Tables.Read(file).ToArray();Check(found.Length==2&&found[0]=="New journey"&&found[1]=="Hello there.\nContinue?");}finally{File.Delete(file);}
 }
 static void Main(){
  using var m=new MemoryStream();using var w=new BinaryWriter(m);w.Write(new byte[28]);Str(w,"MasterTextTable_EN");w.Write(2);Str(w,"MENU_NEW");Str(w,"New journey");Str(w,"DIALOG_1");Str(w,"Hello there.\nContinue?");var rows=Tables.Rows(m.ToArray(),"EN");Check(rows.Count==2&&rows[1].value=="Hello there.\nContinue?");
  try{Tables.Rows(m.ToArray(),"JA");throw new Exception("wrong locale accepted");}catch(InvalidDataException){}
  try{Tables.Rows(m.ToArray().Take((int)m.Length-1).ToArray(),"EN");throw new Exception("truncated table accepted");}catch(InvalidDataException){}
  Check(Encoding.ASCII.GetString(Tables.Lz4(new byte[]{0x30,65,66,67},3,2))=="ABC");
  Check(Encoding.ASCII.GetString(Tables.Lz4(new byte[]{0x10,65,1,0},5,2))=="AAAAA");
  try{Tables.Lz4(new byte[]{0,0,0},4,2);throw new Exception("invalid match accepted");}catch(InvalidDataException){}
  FullFixture(m.ToArray());
  Console.WriteLine("R23_TYPED_TABLE_AND_LZ4_TESTS_OK");
 }
}
