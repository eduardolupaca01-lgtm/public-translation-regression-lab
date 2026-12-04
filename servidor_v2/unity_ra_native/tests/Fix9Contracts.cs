using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using UnityRA.Native;
static class Fix9Contracts
{
    [WireObject] public sealed class Sample
    {
        [WireField(Name="label")] public string Label;
        [WireField(Name="count")] public int Count;
        [WireField(Name="enabled")] public bool Enabled;
        [WireField(Name="values")] public string[] Values;
        [WireField(Name="pins")] public Dictionary<string,string> Pins;
    }
    sealed class AnimatedSurface:ISurface,IRevealReadiness
    {
        public string Raw;public int Writes;
        public string Slot{get{return "animated";}}public string Kind{get{return "tmp";}}public string Context{get{return "scene/1";}}
        public bool Alive{get{return true;}}public bool EditableOrSensitive{get;set;}
        public bool CanApplyNow{get{return !AnimatedCaption.Revealing(Raw);}}
        public string Read(){return AnimatedCaption.Source(Raw);}public bool CanRender(string s){return true;}
        public void Set(string value){Raw=value;Writes++;}public Unit PreparedProof(string s){return null;}
    }
    static void Need(bool value,string code){if(!value)throw new Exception("RA08_FIX9_"+code);}
    static void Bad(Action action){bool rejected=false;try{action();}catch(Exception){rejected=true;}Need(rejected,"malformed_wire_accepted");}
    static void Codec()
    {
        var s=new Sample{Label="Español 日本語 \"texto\"\n",Count=17,Enabled=true,Values=new[]{"á",null,"\\"},Pins=new Dictionary<string,string>{{"one","a"},{"two","b"}}};
        var d=Wire.Decode<Sample>(Wire.Encode(s));
        Need(d.Label==s.Label&&d.Count==17&&d.Enabled&&d.Values.SequenceEqual(s.Values)&&d.Pins["two"]=="b","wire_roundtrip");
        foreach(var raw in new[]{"{\"count\":1,\"count\":2}","{\"count\":2147483648}","{\"count\":1.0}","{\"count\":true}","{\"enabled\":1}","{\"label\":\"\\uD800\"}","{\"values\":[1]}","{\"count\":01}","{} trailing","{\"x\":[1,]}","{\"label\":null,}"})
            Bad(()=>Wire.Decode<Sample>(Encoding.UTF8.GetBytes(raw)));
        Bad(()=>Wire.Decode<Sample>(new byte[]{0xff,0xfe}));
        var unknown=Wire.Decode<Sample>(Encoding.UTF8.GetBytes("{\"count\":2,\"future\":{\"value\":1.5}}"));Need(unknown.Count==2,"bounded_future_fields");
        string deep=new string('[',60)+"0"+new string(']',60);Bad(()=>Wire.Decode<Sample>(Encoding.UTF8.GetBytes("{\"future\":"+deep+"}")));
        var refs=typeof(Wire).Assembly.GetReferencedAssemblies().Select(x=>x.Name).ToArray();
        Need(!refs.Contains("System.Net.Http")&&!refs.Contains("System.Runtime.Serialization"),"stripped_dependencies_retained");
    }
    static void Transport()
    {
        var listener=new System.Net.Sockets.TcpListener(System.Net.IPAddress.Loopback,0);listener.Start();
        int port=((System.Net.IPEndPoint)listener.LocalEndpoint).Port;Exception serverError=null;var token=new string('a',64);
        var thread=new System.Threading.Thread(()=>{
            try
            {
                using(var client=listener.AcceptTcpClient())using(var stream=client.GetStream())
                {
                    stream.ReadTimeout=5000;var header=new StringBuilder();int b;
                    while((b=stream.ReadByte())>=0){header.Append((char)b);if(header.ToString().EndsWith("\r\n\r\n",StringComparison.Ordinal))break;if(header.Length>8192)throw new Exception("header limit");}
                    Need(header.ToString().StartsWith("GET /status HTTP/1.1",StringComparison.Ordinal),"transport_route");
                    Need(header.ToString().IndexOf("X-IA-Token: "+token,StringComparison.OrdinalIgnoreCase)>=0,"transport_token");
                    var body=Encoding.UTF8.GetBytes("{\"state\":\"ready\",\"text\":\"Español\",\"origin\":\"opus\"}");
                    var response=Encoding.ASCII.GetBytes("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "+body.Length+"\r\nConnection: close\r\n\r\n");
                    stream.Write(response,0,response.Length);stream.Write(body,0,body.Length);
                }
            }catch(Exception error){serverError=error;}
        }){IsBackground=true};thread.Start();
        try
        {
            var r=Wire.Decode<Reply>(MonoTransport.Request(port,token,"/status",null));
            Need(r.State=="ready"&&r.Text=="Español","transport_utf8");
            Need(thread.Join(6000)&&serverError==null,"transport_server");
        }finally{listener.Stop();}
        Bad(()=>MonoTransport.Request(80,token,"/status",null));
        Bad(()=>MonoTransport.Request(port,token,"http://example.test/",null));
        Bad(()=>MonoTransport.Request(port,"bad","/status",null));
    }
    static void Animated()
    {
        const string source="We arrive at the harbor.";
        double now=30;var b=new FakeBridge{StartupReleased=true};var p=new Presentation(b,()=>now,"en");var s=new AnimatedSurface();
        for(int i=0;i<source.Length;i++)
        {
            s.Raw=source.Substring(0,i)+"<color=#FFFFFF00>"+source.Substring(i)+"</color>";
            p.Observe(s);
            Need(b.Requests.Count==1,"every_character_enqueued");
            b.Ready(b.Requests.Values.Single(),"Llegamos al puerto.");p.PumpPending(()=>true);
            Need(s.Writes==0,"hidden_animation_overwritten");now+=.1;
        }
        s.Raw=source+"<color=#FFFFFF00></color>";p.PumpPending(()=>true);
        Need(s.Raw=="Llegamos al puerto."&&s.Writes==1&&p.Observed==1,"complete_caption_not_applied");
        s.Raw="Next scene.";p.PumpPending(()=>true);Need(s.Raw=="Next scene.","stale_caption_written");
        string whole;bool revealing;
        Need(!AnimatedCaption.TryRead("<color=red>Warning</color>",out whole,out revealing),"normal_color_removed");
        Need(!AnimatedCaption.TryRead("<b>W</b><color=#FFFFFF00>elcome</color>",out whole,out revealing),"complex_markup_guessed");
        Need(SourceLanguage.Infer("<You arrive at the harbor.>")=="en","literal_prose_excluded");
        Need(RichTextLexicon.Visible("<b>Hello</b>")=="Hello","real_tags_lost");
        Need(RichTextLexicon.Visible("<You arrive at the harbor.>")=="<You arrive at the harbor.>","narration_stripped");
    }
    static void Preparation()
    {
        var gate=new UsefulPreparation();var v=new HudView{Discovering=true,Elapsed=1,Worker=new WorkerView{Connected=true,State="idle",AgeSeconds=0}};
        Need(gate.Visible(v)&&gate.Remaining(1)==25,"empty_plan_discovery_hidden");
        v.Discovering=false;v.Elapsed=2;Need(gate.Visible(v),"discovery_flash_closed");
        v.Elapsed=3;v.Worker.Pending=1;Need(gate.Visible(v),"first_work_lost");
        v.Elapsed=4;v.Worker.Pending=0;Need(gate.Visible(v),"queue_flash_closed");
        v.Elapsed=6;Need(!gate.Visible(v),"settled_window_stuck");
        v.Elapsed=7;v.Worker.Pending=4;Need(!gate.Visible(v),"restarted_window");
    }
    public static void Run(){Codec();Transport();Animated();Preparation();Console.WriteLine("RA08_FIX9_LITERAL_ANIMATED_CAPTION_AND_STRIPPED_MONO_WIRE_PASS");}
}
