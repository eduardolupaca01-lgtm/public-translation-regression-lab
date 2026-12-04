using System;
using System.IO;
using System.Net;
namespace UnityRA.Native
{
    // Background bridge only; no System.Net.Http dependency in stripped players.
    internal static class MonoTransport
    {
        internal sealed class Session:IDisposable{public void Dispose(){}}
        public static byte[] Request(int port,string token,string route,byte[] body)
        {
            if(port<1024||port>65535||!Identity.IsSha(token)||
                (route!="/status"&&route!="/request"&&route!="/lookup"&&route!="/prepared"&&route!="/presentation"))throw new IOException("RA09_LOCAL_ARGUMENT");
            if(body!=null&&body.Length>32768)throw new IOException("RA09_LOCAL_BODY_LIMIT");
            var request=(HttpWebRequest)WebRequest.Create("http://127.0.0.1:"+port+route);
            request.Proxy=null;request.AllowAutoRedirect=false;request.UseDefaultCredentials=false;
            request.KeepAlive=false;request.Timeout=2000;request.ReadWriteTimeout=2000;
            request.Method=body==null?"GET":"POST";request.Headers["X-IA-Token"]=token;
            try
            {
                if(body!=null){request.ContentType="application/json";request.ContentLength=body.Length;using(var s=request.GetRequestStream())s.Write(body,0,body.Length);}
                using(var response=(HttpWebResponse)request.GetResponse())
                {
                    if(response.StatusCode!=HttpStatusCode.OK||response.ContentLength>32768)throw new IOException("RA09_LOCAL_RESPONSE");
                    using(var stream=response.GetResponseStream())using(var outStream=new MemoryStream())
                    {
                        var buffer=new byte[4096];int read;
                        while((read=stream.Read(buffer,0,buffer.Length))>0){if(outStream.Length+read>32768)throw new IOException("RA09_LOCAL_RESPONSE_LIMIT");outStream.Write(buffer,0,read);}
                        return outStream.ToArray();
                    }
                }
            }
            catch(WebException error)
            {
                using(var response=error.Response as HttpWebResponse)
                {
                    if(response!=null&&response.StatusCode==HttpStatusCode.BadRequest&&route=="/request")
                        return Wire.Encode(new Reply{State="rejected",Text="",Origin="invalid-request"});
                }
                throw new IOException("RA09_LOCAL_UNAVAILABLE");
            }
            finally{request.Abort();}
        }
    }
}
