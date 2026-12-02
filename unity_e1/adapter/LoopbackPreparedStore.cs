// Read-only loopback client for the Unity E1 prepared-only service.
// Uses .NET 3.5-compatible WebRequest and DataContractJsonSerializer APIs.
using System;
using System.IO;
using System.Net;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;

namespace Servidor.UnityE1
{
    [DataContract]
    internal sealed class PreparedLookupRequest
    {
        [DataMember(Name = "language")] public string Language;
        [DataMember(Name = "source")] public string Source;
    }

    [DataContract]
    internal sealed class PreparedLookupReply
    {
        [DataMember(Name = "found")] public bool Found;
        [DataMember(Name = "translated")] public string Translated;
    }

    public sealed class LoopbackPreparedStore : IPreparedTranslationStore
    {
        private readonly int port;
        private readonly string token;

        public LoopbackPreparedStore(int loopbackPort, string sessionToken)
        {
            if (loopbackPort < 1024 || loopbackPort > 65535 ||
                String.IsNullOrEmpty(sessionToken) || sessionToken.Length != 64)
                throw new ArgumentException("invalid E1 session");
            port = loopbackPort;
            token = sessionToken;
        }

        public bool TryGetPrepared(string lineId, string context, string sourceLanguage,
            string sourceText, out string translatedText)
        {
            translatedText = null;
            if ((sourceLanguage != "en" && sourceLanguage != "ja") ||
                String.IsNullOrEmpty(sourceText) || sourceText.Length > 100000 ||
                sourceText.IndexOf('\0') >= 0)
                return false;

            try
            {
                HttpWebRequest request = (HttpWebRequest)WebRequest.Create(
                    "http://127.0.0.1:" + port.ToString() + "/v1/prepared-lookup");
                request.Method = "POST";
                request.ContentType = "application/json; charset=utf-8";
                request.Headers["X-IA-Token"] = token;
                request.AllowAutoRedirect = false;
                request.Timeout = 1500;
                request.ReadWriteTimeout = 1500;

                PreparedLookupRequest body = new PreparedLookupRequest();
                body.Language = sourceLanguage;
                body.Source = sourceText;
                DataContractJsonSerializer serializer =
                    new DataContractJsonSerializer(typeof(PreparedLookupRequest));
                byte[] payload;
                using (MemoryStream buffer = new MemoryStream())
                {
                    serializer.WriteObject(buffer, body);
                    payload = buffer.ToArray();
                }
                if (payload.Length > 65536) return false;
                request.ContentLength = payload.Length;
                using (Stream output = request.GetRequestStream())
                    output.Write(payload, 0, payload.Length);

                using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
                {
                    if (response.StatusCode != HttpStatusCode.OK ||
                        response.ResponseUri == null ||
                        response.ResponseUri.Host != "127.0.0.1")
                        return false;
                    if (response.ContentLength > 65536) return false;
                    DataContractJsonSerializer replySerializer =
                        new DataContractJsonSerializer(typeof(PreparedLookupReply));
                    PreparedLookupReply reply =
                        (PreparedLookupReply)replySerializer.ReadObject(response.GetResponseStream());
                    if (reply == null || !reply.Found || String.IsNullOrEmpty(reply.Translated))
                        return false;
                    translatedText = reply.Translated;
                    return true;
                }
            }
            catch (WebException) { return false; }
            catch (SerializationException) { return false; }
            catch (IOException) { return false; }
            catch (InvalidOperationException) { return false; }
        }
    }
}
