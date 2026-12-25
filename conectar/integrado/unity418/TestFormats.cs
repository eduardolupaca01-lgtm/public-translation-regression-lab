using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityRA.R18;
class TestFormats {
 static void W(Stream s,int v){s.Write(BitConverter.GetBytes(v));}
 static byte[] STXT(){using var m=new MemoryStream();m.Write(Encoding.ASCII.GetBytes("STXTJPLL"));W(m,1);W(m,32);W(m,8);W(m,2);W(m,0);W(m,0);W(m,7);W(m,48);W(m,9);W(m,62);m.Write(Encoding.Unicode.GetBytes("Hello!\0"));m.Write(Encoding.Unicode.GetBytes("Try again.\0"));return m.ToArray();}
 static void Assert(bool f,string m){if(!f)throw new Exception(m);}
 static void Main(){var src=STXT();var list=new List<string>();Formats.VisitFile(src,list.Add);Assert(list.Count==2&&list[0]=="Hello!"&&list[1]=="Try again.","STXT parse");var result=Formats.ReplaceFile(src,s=>s=="Hello!"?"¡Hola, viajero!":s);list.Clear();Formats.VisitFile(result,list.Add);Assert(list[0]=="¡Hola, viajero!"&&list[1]=="Try again.","variable length");Assert(src.Length!=result.Length,"length");Assert(BitConverter.ToInt32(result,32)==7&&BitConverter.ToInt32(result,40)==9,"IDs");list.Clear();Formats.VisitCsv("KEY,JP,US\r\na,\u65e5,Hello\r\nb,\u672c,\r\nc,\u65e5,\"One, two\"\r\n",list.Add);Assert(list.Count==3&&list[0]=="Hello"&&list[1]=="\u672c"&&list[2]=="One, two","CSV");bool denied=false;try{Formats.VisitFile(new byte[]{83,84,88,84,74,80,76,76},list.Add);}catch(InvalidDataException){denied=true;}Assert(denied,"truncated");Console.WriteLine("R18_SYNTHETIC_STXT_CSV_OK");}
}
