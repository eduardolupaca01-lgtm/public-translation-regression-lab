package pe.conectar;

import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.security.*;
import java.security.cert.*;
import javax.net.ssl.*;
import java.nio.charset.StandardCharsets;

final class Link implements Closeable {
    private final String ip;
    private final int port;
    private final byte[] pin;
    private String auth;
    private volatile SSLSocket socket;
    private DataOutputStream out;
    private DataInputStream in;
    static final int LIMIT=24*1024*1024;

    Link(String qr) throws Exception {
        JSONObject q=new JSONObject(qr);
        ip=q.getString("ip");
        port=q.getInt("port");
        auth=q.getString("auth");
        String fingerprint=q.getString("pin");
        if(q.getInt("v")!=1 || port<1024 || port>65535 || !ip.matches("[0-9.]{7,15}") ||
           !ip.equals(InetAddress.getByName(ip).getHostAddress()) || !InetAddress.getByName(ip).isSiteLocalAddress() ||
           !auth.matches("[0-9a-f]{48}") || !fingerprint.matches("[0-9a-f]{64}"))throw new IOException();
        pin=new byte[32];
        for(int i=0;i<32;i++)pin[i]=(byte)Integer.parseInt(fingerprint.substring(2*i,2*i+2),16);
    }
    JSONObject open() throws Exception {
        close();
        SSLContext ctx=SSLContext.getInstance("TLSv1.3");
        ctx.init(null,new TrustManager[]{new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] c,String a)throws CertificateException{throw new CertificateException();}
            public void checkServerTrusted(X509Certificate[] chain,String type)throws CertificateException{
                if(chain==null||chain.length!=1)throw new CertificateException();
                try{
                    byte[] actual=MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded());
                    if(!MessageDigest.isEqual(actual,pin))throw new CertificateException("Equipo diferente");
                    chain[0].checkValidity();
                }catch(GeneralSecurityException e){throw new CertificateException(e);}
            }
        }},new SecureRandom());
        SSLSocket s=(SSLSocket)ctx.getSocketFactory().createSocket();
        socket=s;
        s.setEnabledProtocols(new String[]{"TLSv1.3"});
        s.connect(new InetSocketAddress(ip, port),4000);
        s.setTcpNoDelay(true);
        s.setSoTimeout(6500);
        s.startHandshake();
        out=new DataOutputStream(s.getOutputStream());
        in=new DataInputStream(s.getInputStream());
        write(new JSONObject().put("v",1).put("auth",auth));
        JSONObject obj=read();
        if(obj.getInt("v")!=1)throw new IOException();
        auth=obj.getString("token");
        return obj;
    }
    private void write(JSONObject obj)throws Exception{
        byte[] bytes=obj.toString().getBytes(StandardCharsets.UTF_8);
        if(bytes.length>LIMIT)throw new IOException();
        out.writeInt(bytes.length);out.write(bytes);out.flush();
    }
    private JSONObject read()throws Exception{
        int n=in.readInt();
        if(n<=0||n>LIMIT) throw new IOException();
        byte[] bytes=new byte[n];in.readFully(bytes);
        return new JSONObject(new String(bytes,StandardCharsets.UTF_8));
    }
    JSONObject exchange(JSONObject obj)throws Exception{
        String op=obj.getString("op");
        socket.setSoTimeout(op.equals("import")||op.equals("close")?90000:op.equals("start")||op.equals("export")?30000:8500);
        if(op.equals("import")){
            write(new JSONObject().put("op",op));
            write(obj);
        }else write(obj);
        return read();
    }
    public void close(){
        SSLSocket s=socket;
        if(s!=null)try{s.close();}catch(IOException ignored){}
    }
}
