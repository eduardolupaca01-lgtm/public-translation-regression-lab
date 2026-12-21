#if RA_LIVE_HUD && !RA_IL2CPP
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
namespace UnityRA.Native
{
    // One diagnostic window only. No dialogue, OCR, subtitle or game drawing.
    // Win32 is used because stripped builds can remove UnityEngine.GUI.Label,
    // Button and DrawTexture, even when rendering of the game is intact.
    internal sealed class LiveHud
    {
        const int W=386,H=276,BadgeW=210,BadgeH=30;
        const string ClassName="IAUnityDiagnostic415";
        static bool registered,closing;
        static LiveHud active;
        static IntPtr window, instance;
        static readonly WindowProc callback=Procedure;
        bool pressed,expanded;
        int lastX=int.MinValue,lastY=int.MinValue,lastW,lastH;
        bool shown;
        string summary="";
        Action<string> locale;
        public bool Expanded{get{return expanded;}}
        [StructLayout(LayoutKind.Sequential)] struct RECT {public int left,top,right,bottom;}
        [StructLayout(LayoutKind.Sequential)] struct POINT {public int x,y;}
        [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
        struct WNDCLASS {public uint style;public WindowProc proc;public int cls,extra;public IntPtr inst,icon,cursor,brush;public string menu,name;}
        [StructLayout(LayoutKind.Sequential)] struct PAINTSTRUCT {public IntPtr hdc;public int erase;public RECT paint;public int restore,update;[MarshalAs(UnmanagedType.ByValArray,SizeConst=32)]public byte[] reserved;}
        [UnmanagedFunctionPointer(CallingConvention.Winapi)]
        delegate IntPtr WindowProc(IntPtr hwnd,uint msg,IntPtr wp,IntPtr lp);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern ushort RegisterClass(ref WNDCLASS c);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string name,uint style,int x,int y,int w,int h,IntPtr owner,IntPtr menu,IntPtr inst,IntPtr param);
        [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool UnregisterClass(string cls,IntPtr inst);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr DefWindowProc(IntPtr h,uint msg,IntPtr w,IntPtr l);
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern short GetAsyncKeyState(int v);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h,out RECT r);
        [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref POINT p);
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h,int n);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h,IntPtr z,int x,int y,int w,int ht,uint f);
        [DllImport("user32.dll")] static extern bool InvalidateRect(IntPtr h,IntPtr r,bool erase);
        [DllImport("user32.dll")] static extern IntPtr BeginPaint(IntPtr h,out PAINTSTRUCT p);
        [DllImport("user32.dll")] static extern bool EndPaint(IntPtr h,ref PAINTSTRUCT p);
        [DllImport("user32.dll")] static extern int FillRect(IntPtr dc,ref RECT r,IntPtr b);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int DrawText(IntPtr dc,string s,int n,ref RECT r,uint fmt);
        [DllImport("gdi32.dll")] static extern IntPtr CreateSolidBrush(uint rgb);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr p);
        [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc,IntPtr p);
        [DllImport("gdi32.dll")] static extern int SetBkMode(IntPtr dc,int mode);
        [DllImport("gdi32.dll")] static extern uint SetTextColor(IntPtr dc,uint c);
        [DllImport("gdi32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateFont(int h,int w,int e,int o,int weight,uint italic,uint underline,uint strike,uint charset,uint outprecision,uint clip,uint quality,uint family,string face);
        [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern IntPtr GetModuleHandle(string s);
        [DllImport("user32.dll")] static extern bool OpenClipboard(IntPtr h);
        [DllImport("user32.dll")] static extern bool EmptyClipboard();
        [DllImport("user32.dll")] static extern IntPtr SetClipboardData(uint fmt,IntPtr h);
        [DllImport("user32.dll")] static extern bool CloseClipboard();
        [DllImport("kernel32.dll")] static extern IntPtr GlobalAlloc(uint f,UIntPtr n);
        [DllImport("kernel32.dll")] static extern IntPtr GlobalLock(IntPtr h);
        [DllImport("kernel32.dll")] static extern bool GlobalUnlock(IntPtr h);
        [DllImport("kernel32.dll")] static extern IntPtr GlobalFree(IntPtr h);
        static uint RGB(int r,int g,int b){return (uint)(r|(g<<8)|(b<<16));}
        static RECT R(int x,int y,int w,int h){return new RECT{left=x,top=y,right=x+w,bottom=y+h};}
        static void Fill(IntPtr dc,RECT r,uint color){IntPtr b=CreateSolidBrush(color);try{if(b!=IntPtr.Zero)FillRect(dc,ref r,b);}finally{if(b!=IntPtr.Zero)DeleteObject(b);}}
        static void Text(IntPtr dc,RECT r,string s,uint color,uint fmt){SetTextColor(dc,color);DrawText(dc,s,s.Length,ref r,fmt|0x800);}
        static void Copy(string s)
        {
            if(!OpenClipboard(window))return;
            IntPtr mem=IntPtr.Zero;
            try{
                byte[] bytes=Encoding.Unicode.GetBytes(s+"\0");
                mem=GlobalAlloc(2,new UIntPtr((uint)bytes.Length));if(mem==IntPtr.Zero)return;
                IntPtr ptr=GlobalLock(mem);if(ptr==IntPtr.Zero)return;
                try{Marshal.Copy(bytes,0,ptr,bytes.Length);}finally{GlobalUnlock(mem);}
                if(EmptyClipboard()&&SetClipboardData(13,mem)!=IntPtr.Zero)mem=IntPtr.Zero;
            }finally{if(mem!=IntPtr.Zero)GlobalFree(mem);CloseClipboard();}
        }
        static IntPtr Procedure(IntPtr h,uint message,IntPtr w,IntPtr l)
        {
            try
            {
                if(closing)return DefWindowProc(h,message,w,l);
                if(message==0x21)return new IntPtr(3); // MA_NOACTIVATE
                if(message==0x201||message==0x202){
                    if(message==0x202&&active!=null&&active.expanded){
                        int x=(short)(l.ToInt64()&0xffff), y=(short)((l.ToInt64()>>16)&0xffff);
                        if(y>=H-32&&y<H-5){
                            if(x<88&&active.locale!=null)active.locale("auto");
                            else if(x<148&&active.locale!=null)active.locale("en");
                            else if(x<208&&active.locale!=null)active.locale("ja");
                            else if(x>=208)Copy(active.summary);
                        }
                    }
                    return IntPtr.Zero;
                }
                if(message==0x14)return new IntPtr(1);
                if(message==0x0f){
                    PAINTSTRUCT ps;IntPtr dc=BeginPaint(h,out ps);
                    try{
                        bool open=active!=null&&active.expanded;int width=open?W:BadgeW,height=open?H:BadgeH;
                        Fill(dc,R(0,0,width,height),RGB(34,25,49));Fill(dc,R(0,0,4,height),RGB(173,118,224));
                        SetBkMode(dc,1);
                        IntPtr font=CreateFont(-15,0,0,0,400,0,0,0,1,0,0,5,0,"Segoe UI");
                        IntPtr old=font==IntPtr.Zero?IntPtr.Zero:SelectObject(dc,font);
                        try{
                            if(!open){Text(dc,R(10,6,BadgeW-16,22),"IA Traductora | Unity | F10",RGB(241,231,251),0);return IntPtr.Zero;}
                            Text(dc,R(13,9,W-26,H-47),active.summary,RGB(241,231,251),0x10);
                            Fill(dc,R(12,H-32,W-24,25),RGB(63,44,84));
                            Text(dc,R(19,H-29,62,21),"Auto",RGB(237,220,251),0);
                            Text(dc,R(94,H-29,50,21),"EN",RGB(237,220,251),0);
                            Text(dc,R(154,H-29,50,21),"JA",RGB(237,220,251),0);
                            Text(dc,R(220,H-29,155,21),"Copiar diagnóstico",RGB(237,220,251),0);
                        }finally{if(old!=IntPtr.Zero)SelectObject(dc,old);if(font!=IntPtr.Zero)DeleteObject(font);}
                    }finally{EndPaint(h,ref ps);}
                    return IntPtr.Zero;
                }
            }catch(Exception){} // diagnostics must not affect translation or gameplay
            return DefWindowProc(h,message,w,l);
        }
        static void Ensure(IntPtr owner)
        {
            if(window!=IntPtr.Zero)return;
            instance=GetModuleHandle(null);
            var c=new WNDCLASS{name=ClassName,proc=callback,inst=instance};
            if(!registered){registered=RegisterClass(ref c)!=0;if(!registered)throw new InvalidOperationException("IA_HUD_CLASS");}
            window=CreateWindowEx(0x08000088,ClassName,"IA Traductora Unity",0x80000000,0,0,W,H,owner,IntPtr.Zero,instance,IntPtr.Zero);
            if(window==IntPtr.Zero)throw new InvalidOperationException("IA_HUD_WINDOW");
        }
        public void Draw(HudView v,Action<string> setLocale)
        {
            if(closing)return;
            IntPtr game=GetForegroundWindow();
            uint pid;GetWindowThreadProcessId(game,out pid);
            uint self;using(var proc=Process.GetCurrentProcess())self=(uint)proc.Id;
            bool front=game!=IntPtr.Zero&&game!=window&&pid==self&&!IsIconic(game);
            bool down=(GetAsyncKeyState(0x79)&0x8000)!=0;
            bool toggled=front&&down&&!pressed;if(toggled)expanded=!expanded;
            pressed=down;
            if(!front){if(window!=IntPtr.Zero&&shown){ShowWindow(window,0);shown=false;}return;}
            active=this;locale=setLocale;
            Ensure(game);
            RECT r;POINT p=new POINT();
            if(!GetClientRect(game,out r)||!ClientToScreen(game,ref p)||r.right<160||r.bottom<100){ShowWindow(window,0);shown=false;return;}
            string next=v.Summary().Replace("IA Traductora - Unity RA08 Fix11 | F10","IA Traductora | Unity | F10").Replace("IA Traductora - Unity RA08 | F10","IA Traductora | Unity | F10");
            bool dirty=summary!=next;summary=next;
            int width=expanded?W:BadgeW,height=expanded?H:BadgeH;int x=p.x+Math.Max(0,r.right-width-12),y=p.y+12;
            if(!shown||x!=lastX||y!=lastY||width!=lastW||height!=lastH){SetWindowPos(window,new IntPtr(-1),x,y,width,height,0x10|0x40);lastX=x;lastY=y;lastW=width;lastH=height;shown=true;}
            if(toggled||dirty)InvalidateRect(window,IntPtr.Zero,false);
        }
        public static void Close(){if(closing)return;closing=true;active=null;if(window!=IntPtr.Zero){DestroyWindow(window);window=IntPtr.Zero;}if(registered){UnregisterClass(ClassName,instance);registered=false;}}
    }
}
#endif

