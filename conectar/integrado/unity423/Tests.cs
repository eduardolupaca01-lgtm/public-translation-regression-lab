using System;
using System.IO;
using System.Linq;
using System.Text;
using UnityRA.R23;
class Tests {
 static void Check(bool ok){if(!ok)throw new Exception("test failed");}
 static void Str(BinaryWriter w,string s){var b=Encoding.UTF8.GetBytes(s);w.Write(b.Length);w.Write(b);while(w.BaseStream.Position%4!=0)w.Write((byte)0);}
 static void Main(){
  using var m=new MemoryStream();using var w=new BinaryWriter(m);w.Write(new byte[28]);Str(w,"MasterTextTable_EN");w.Write(2);Str(w,"MENU_NEW");Str(w,"New journey");Str(w,"DIALOG_1");Str(w,"Hello there.\nContinue?");var rows=Tables.Rows(m.ToArray(),"EN");Check(rows.Count==2&&rows[1].value=="Hello there.\nContinue?");
  try{Tables.Rows(m.ToArray(),"JA");throw new Exception("wrong locale accepted");}catch(InvalidDataException){}
  try{Tables.Rows(m.ToArray().Take((int)m.Length-1).ToArray(),"EN");throw new Exception("truncated table accepted");}catch(InvalidDataException){}
  Check(Encoding.ASCII.GetString(Tables.Lz4(new byte[]{0x30,65,66,67},3,2))=="ABC");
  Check(Encoding.ASCII.GetString(Tables.Lz4(new byte[]{0x10,65,1,0},5,2))=="AAAAA");
  try{Tables.Lz4(new byte[]{0,0,0},4,2);throw new Exception("invalid match accepted");}catch(InvalidDataException){}
  Console.WriteLine("R23_TYPED_TABLE_AND_LZ4_TESTS_OK");
 }
}
