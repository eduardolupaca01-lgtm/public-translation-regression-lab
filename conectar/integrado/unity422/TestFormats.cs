using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityRA.R18;
class TestFormats {
 static void W(Stream s,int v){s.Write(BitConverter.GetBytes(v));}
 static byte[] STXT(){using var m=new MemoryStream();m.Write(Encoding.ASCII.GetBytes("STXTJPLL"));W(m,1);W(m,32);W(m,8);W(m,2);W(m,0);W(m,0);W(m,7);W(m,48);W(m,9);W(m,62);m.Write(Encoding.Unicode.GetBytes("Hello!\0"));m.Write(Encoding.Unicode.GetBytes("Try again.\0"));return m.ToArray();}
 static byte[] SPC(byte[] stxt){using var m=new MemoryStream();var head=new byte[80];Encoding.ASCII.GetBytes("CPS.").CopyTo(head,0);BitConverter.GetBytes(1).CopyTo(head,40);m.Write(head);var h=new byte[32];BitConverter.GetBytes((short)2).CopyTo(h,0);using var enc=new MemoryStream();for(int i=0;i<stxt.Length;i+=8){enc.WriteByte(255);enc.Write(stxt,i,Math.Min(8,stxt.Length-i));}var packed=enc.ToArray();BitConverter.GetBytes(packed.Length).CopyTo(h,4);BitConverter.GetBytes(stxt.Length).CopyTo(h,8);BitConverter.GetBytes(5).CopyTo(h,12);m.Write(h);m.Write(Encoding.ASCII.GetBytes("a.stx\0"));while(m.Position%16!=0)m.WriteByte(0);m.Write(packed);while(m.Position%16!=0)m.WriteByte(0);return m.ToArray();}
 static void Assert(bool f,string m){if(!f)throw new Exception(m);}
 static void Main(){TestPolicy.Run();TestRuntime.Run();var src=STXT();var list=new List<string>();Formats.VisitFile(src,list.Add);Assert(list.Count==2&&list[0]=="Hello!"&&list[1]=="Try again.","STXT parse");var result=Formats.ReplaceFile(src,s=>s=="Hello!"?"¡Hola, viajero!":s);list.Clear();Formats.VisitFile(result,list.Add);Assert(list[0]=="¡Hola, viajero!"&&list[1]=="Try again.","variable length");Assert(src.Length!=result.Length,"length");var spc=SPC(src);list.Clear();Formats.VisitFile(spc,list.Add);Assert(list.Count==2&&list[0]=="Hello!","SPC LZSS");var changed=Formats.ReplaceFile(spc,t=>t=="Hello!"?"¡Hola, viajero!":t);list.Clear();Formats.VisitFile(changed,list.Add);Assert(list[0]=="¡Hola, viajero!"&&list[1]=="Try again.","SPC replacement");Assert(BitConverter.ToInt32(result,32)==7&&BitConverter.ToInt32(result,40)==9,"IDs");list.Clear();Formats.VisitCsv("KEY,JP,US\r\na,\u65e5,Hello\r\nb,\u672c,\r\nc,\u65e5,\"One, two\"\r\n",list.Add);Assert(list.Count==3&&list[0]=="Hello"&&list[1]=="\u672c"&&list[2]=="One, two","CSV");bool denied=false;try{Formats.VisitFile(new byte[]{83,84,88,84,74,80,76,76},list.Add);}catch(InvalidDataException){denied=true;}Assert(denied,"truncated");Console.WriteLine("R18_SYNTHETIC_STXT_CSV_OK");}
}

