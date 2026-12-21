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
        // The native STATIC class owns its window procedure. No managed
        // delegate remains registered when Unity unloads Mono.
        static bool closing;
        static IntPtr window,owner;
        bool pressed,expanded,mouseDown,shown;
        int lastX=int.MinValue,lastY=int.MinValue,lastW,lastH;
        string summary="";
        public bool Expanded{get{return expanded;}}
        [StructLayout(LayoutKind.Sequential)] struct RECT {public int left,top,right,bottom;}
        [StructLayout(LayoutKind.Sequential)] struct POINT {public int x,y;}
        [StructLayout(LayoutKind.Sequential)] struct SIZE {public int cx,cy;}
        [StructLayout(LayoutKind.Sequential,Pack=1)] struct BLEND{public byte op,flags,alpha,format;}
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string name,uint style,int x,int y,int w,int h,IntPtr owner,IntPtr menu,IntPtr inst,IntPtr param);
        [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
        [DllImport("user32.dll")] static extern bool GetCursorPos(out POINT p);
        [DllImport("user32.dll")] static extern bool IsWindow(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
        [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h,IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleBitmap(IntPtr dc,int w,int h);
        [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
        [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h,IntPtr screen,ref POINT dest,ref SIZE size,IntPtr source,ref POINT origin,uint key,ref BLEND blend,uint flags);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern short GetAsyncKeyState(int v);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h,out RECT r);
        [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref POINT p);
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h,int n);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h,IntPtr z,int x,int y,int w,int ht,uint f);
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
        void Paint(int x,int y,int width,int height)
        {
            IntPtr screen=GetDC(IntPtr.Zero);if(screen==IntPtr.Zero)return;
            IntPtr dc=IntPtr.Zero,bitmap=IntPtr.Zero,old=IntPtr.Zero,font=IntPtr.Zero,oldFont=IntPtr.Zero;
            try{
                dc=CreateCompatibleDC(screen);if(dc==IntPtr.Zero)return;
                bitmap=CreateCompatibleBitmap(screen,width,height);if(bitmap==IntPtr.Zero)return;
                old=SelectObject(dc,bitmap);if(old==IntPtr.Zero||old==new IntPtr(-1))return;
                Fill(dc,R(0,0,width,height),RGB(34,25,49));Fill(dc,R(0,0,4,height),RGB(173,118,224));
                SetBkMode(dc,1);
                font=CreateFont(-15,0,0,0,400,0,0,0,1,0,0,5,0,"Segoe UI");
                if(font!=IntPtr.Zero)oldFont=SelectObject(dc,font);
                if(!expanded)Text(dc,R(10,6,BadgeW-16,22),"IA Traductora | Unity | F10",RGB(241,231,251),0);
                else{
                    Text(dc,R(13,9,W-26,H-47),summary,RGB(241,231,251),0x10);
                    Fill(dc,R(12,H-32,W-24,25),RGB(63,44,84));
                    Text(dc,R(19,H-29,62,21),"Auto",RGB(237,220,251),0);
                    Text(dc,R(94,H-29,50,21),"EN",RGB(237,220,251),0);
                    Text(dc,R(154,H-29,50,21),"JA",RGB(237,220,251),0);
                    Text(dc,R(220,H-29,155,21),"Copiar diagnóstico",RGB(237,220,251),0);
                }
                var dest=new POINT{x=x,y=y};var size=new SIZE{cx=width,cy=height};var origin=new POINT();
                var blend=new BLEND{op=0,alpha=255,format=0};
                if(!UpdateLayeredWindow(window,screen,ref dest,ref size,dc,ref origin,0,ref blend,2))return;
                SetWindowPos(window,new IntPtr(-1),x,y,width,height,0x10|0x40);shown=true;
                lastX=x;lastY=y;lastW=width;lastH=height;
            }finally{
                if(oldFont!=IntPtr.Zero&&oldFont!=new IntPtr(-1))SelectObject(dc,oldFont);
                if(font!=IntPtr.Zero)DeleteObject(font);
                if(old!=IntPtr.Zero&&old!=new IntPtr(-1))SelectObject(dc,old);
                if(bitmap!=IntPtr.Zero)DeleteObject(bitmap);if(dc!=IntPtr.Zero)DeleteDC(dc);ReleaseDC(IntPtr.Zero,screen);
            }
        }
        void Ensure(IntPtr game)
        {
            if(window!=IntPtr.Zero&&owner==game&&IsWindow(window))return;
            if(window!=IntPtr.Zero&&IsWindow(window))DestroyWindow(window);
            window=CreateWindowEx(0x08080088,"STATIC","IA Traductora Unity",0x80000000,0,0,W,H,game,IntPtr.Zero,GetModuleHandle(null),IntPtr.Zero);
            owner=game;shown=false;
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
            bool mouse=(GetAsyncKeyState(1)&0x8000)!=0;
            bool toggled=front&&down&&!pressed;if(toggled)expanded=!expanded;
            pressed=down;
            if(!front){mouseDown=mouse;if(window!=IntPtr.Zero&&shown){ShowWindow(window,0);shown=false;}return;}
            Ensure(game);
            RECT r;POINT p=new POINT();
            if(!GetClientRect(game,out r)||!ClientToScreen(game,ref p)||r.right<160||r.bottom<100){ShowWindow(window,0);shown=false;return;}
            POINT cursor;
            if(mouseDown&&!mouse&&shown&&GetCursorPos(out cursor)){
                int mx=cursor.x-lastX,my=cursor.y-lastY;
                if(mx>=0&&mx<lastW&&my>=0&&my<lastH){
                    if(!expanded){expanded=true;toggled=true;}
                    else if(my>=H-32&&my<H-5){
                        if(mx<88)setLocale("auto");else if(mx<148)setLocale("en");else if(mx<208)setLocale("ja");else Copy(summary);
                    }
                }
            }
            mouseDown=mouse;
            string next=v.Summary().Replace("IA Traductora - Unity RA08 Fix11 | F10","IA Traductora | Unity | F10").Replace("IA Traductora - Unity RA08 | F10","IA Traductora | Unity | F10");
            bool dirty=summary!=next;summary=next;
            int width=expanded?W:BadgeW,height=expanded?H:BadgeH;int x=p.x+Math.Max(0,r.right-width-12),y=p.y+12;
            if(!shown||toggled||expanded&&dirty||x!=lastX||y!=lastY||width!=lastW||height!=lastH)Paint(x,y,width,height);
        }
        public static void Close(){if(closing)return;closing=true;if(window!=IntPtr.Zero&&IsWindow(window))DestroyWindow(window);window=owner=IntPtr.Zero;}
    }
}
#endif
