// Read-only loopback client for the Unity R1 prepared-only service.
// Uses .NET 3.5-compatible WebRequest APIs and a narrow JSON codec.
using System;
using System.IO;
using System.Net;
using System.Text;

namespace Servidor.UnityR1
{
    public sealed class LoopbackPreparedStore : IPreparedTranslationStore
    {
        private readonly int port;
        private readonly string token;

        public LoopbackPreparedStore(int loopbackPort, string sessionToken)
        {
            if (loopbackPort < 1024 || loopbackPort > 65535 ||
                String.IsNullOrEmpty(sessionToken) || sessionToken.Length != 64)
                throw new ArgumentException("invalid Unity R1 session");
            foreach (char c in sessionToken)
                if (!Uri.IsHexDigit(c))
                    throw new ArgumentException("invalid Unity R1 session token");
            port = loopbackPort;
            token = sessionToken;
        }

        private static string EscapeJson(string value)
        {
            StringBuilder result = new StringBuilder();
            foreach (char c in value)
            {
                switch (c)
                {
                    case '"': result.Append("\\\""); break;
                    case '\\': result.Append("\\\\"); break;
                    case '\b': result.Append("\\b"); break;
                    case '\f': result.Append("\\f"); break;
                    case '\n': result.Append("\\n"); break;
                    case '\r': result.Append("\\r"); break;
                    case '\t': result.Append("\\t"); break;
                    default:
                        if (c < 0x20) result.Append("\\u" + ((int)c).ToString("x4"));
                        else result.Append(c);
                        break;
                }
            }
            return result.ToString();
        }

        private static void SkipWhitespace(string json, ref int index)
        {
            while (index < json.Length && Char.IsWhiteSpace(json[index])) index++;
        }

        private static bool ReadJsonString(string json, ref int index, out string value)
        {
            value = null;
            if (index >= json.Length || json[index] != '"') return false;
            index++;
            StringBuilder result = new StringBuilder();
            while (index < json.Length)
            {
                char c = json[index++];
                if (c == '"')
                {
                    value = result.ToString();
                    return true;
                }
                if (c != '\\')
                {
                    if (c < 0x20) return false;
                    result.Append(c);
                    continue;
                }
                if (index >= json.Length) return false;
                char escape = json[index++];
                switch (escape)
                {
                    case '"': result.Append('"'); break;
                    case '\\': result.Append('\\'); break;
                    case '/': result.Append('/'); break;
                    case 'b': result.Append('\b'); break;
                    case 'f': result.Append('\f'); break;
                    case 'n': result.Append('\n'); break;
                    case 'r': result.Append('\r'); break;
                    case 't': result.Append('\t'); break;
                    case 'u':
                        if (index + 4 > json.Length) return false;
                        int code;
                        if (!Int32.TryParse(json.Substring(index, 4),
                            System.Globalization.NumberStyles.HexNumber,
                            System.Globalization.CultureInfo.InvariantCulture, out code))
                            return false;
                        result.Append((char)code);
                        index += 4;
                        break;
                    default: return false;
                }
            }
            return false;
        }

        private static bool ParseReply(string json, out bool found, out string translated)
        {
            found = false;
            translated = null;
            if (String.IsNullOrEmpty(json)) return false;
            int index = 0;
            SkipWhitespace(json, ref index);
            if (index >= json.Length || json[index++] != '{') return false;
            bool hasFound = false;
            bool hasTranslated = false;
            while (index < json.Length)
            {
                SkipWhitespace(json, ref index);
                if (index < json.Length && json[index] == '}')
                {
                    index++;
                    SkipWhitespace(json, ref index);
                    return index == json.Length && hasFound && hasTranslated;
                }
                string key;
                if (!ReadJsonString(json, ref index, out key)) return false;
                SkipWhitespace(json, ref index);
                if (index >= json.Length || json[index++] != ':') return false;
                SkipWhitespace(json, ref index);
                if (key == "found")
                {
                    if (json.Substring(index).StartsWith("true", StringComparison.Ordinal))
                    {
                        found = true; index += 4;
                    }
                    else if (json.Substring(index).StartsWith("false", StringComparison.Ordinal))
                    {
                        found = false; index += 5;
                    }
                    else return false;
                    hasFound = true;
                }
                else if (key == "translated")
                {
                    if (json.Substring(index).StartsWith("null", StringComparison.Ordinal))
                    {
                        translated = null; index += 4;
                    }
                    else if (!ReadJsonString(json, ref index, out translated))
                        return false;
                    hasTranslated = true;
                }
                else return false;

                SkipWhitespace(json, ref index);
                if (index < json.Length && json[index] == ',')
                {
                    index++;
                    continue;
                }
                if (index < json.Length && json[index] == '}')
                    continue;
                return false;
            }
            return false;
        }

        public bool TryGetPrepared(string sourceLanguage, string sourceText,
            out string translatedText)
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
                request.Proxy = null;
                request.Timeout = 1500;
                request.ReadWriteTimeout = 1500;

                string json = "{\"language\":\"" + EscapeJson(sourceLanguage) +
                    "\",\"source\":\"" + EscapeJson(sourceText) + "\"}";
                byte[] payload = Encoding.UTF8.GetBytes(json);
                if (payload.Length > 65536) return false;
                request.ContentLength = payload.Length;
                using (Stream output = request.GetRequestStream())
                    output.Write(payload, 0, payload.Length);

                using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
                {
                    if (response.StatusCode != HttpStatusCode.OK ||
                        response.ResponseUri == null ||
                        response.ResponseUri.Host != "127.0.0.1" ||
                        response.ContentLength > 65536)
                        return false;
                    using (Stream input = response.GetResponseStream())
                    using (MemoryStream buffer = new MemoryStream())
                    {
                        byte[] chunk = new byte[4096];
                        int read;
                        while ((read = input.Read(chunk, 0, chunk.Length)) > 0)
                        {
                            if (buffer.Length + read > 65536) return false;
                            buffer.Write(chunk, 0, read);
                        }
                        string reply = Encoding.UTF8.GetString(buffer.ToArray());
                        bool found;
                        string translated;
                        if (!ParseReply(reply, out found, out translated) ||
                            !found || String.IsNullOrEmpty(translated))
                            return false;
                        translatedText = translated;
                        return true;
                    }
                }
            }
            catch (WebException) { return false; }
            catch (IOException) { return false; }
            catch (InvalidOperationException) { return false; }
            catch (ArgumentException) { return false; }
        }
    }
}
