using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
namespace UnityRA.R18 {
internal static class Hud {
 delegate IntPtr Proc(IntPtr h,uint m,IntPtr w,IntPtr l);
 delegate bool EnumProc(IntPtr h,IntPtr l);
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct WC {public uint style;public Proc proc;public int cbCls,cbWnd;public IntPtr instance,icon,cursor,background;public string menu,cls;}
 [StructLayout(LayoutKind.Sequential)] struct RECT{public int left,top,right,bottom;}
 [StructLayout(LayoutKind.Sequential)] struct PT{public int x,y;}
 [StructLayout(LayoutKind.Sequential)] struct MSG{public IntPtr hwnd;public uint msg;public IntPtr w,l;public uint time;public PT pt;}
 [StructLayout(LayoutKind.Sequential)] struct PS{public IntPtr hdc;public int erase;public RECT rect;public int restore,incUpdate;[MarshalAs(UnmanagedType.ByValArray,SizeConst=32)]public byte[] reserved;}
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern ushort RegisterClassW(ref WC wc);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern IntPtr CreateWindowExW(uint ex,string cls,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr inst,IntPtr param);
 [DllImport("user32.dll")]static extern bool DestroyWindow(IntPtr h);
 [DllImport("user32.dll")]static extern IntPtr DefWindowProcW(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")]static extern bool EnumWindows(EnumProc cb,IntPtr p);
 [DllImport("user32.dll")]static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")]static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")]static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")]static extern bool GetClientRect(IntPtr h,out RECT r);
 [DllImport("user32.dll")]static extern bool ClientToScreen(IntPtr h,ref PT p);
 [DllImport("user32.dll")]static extern bool SetWindowPos(IntPtr h,IntPtr z,int x,int y,int w,int he,uint flags);
 [DllImport("user32.dll")]static extern bool ShowWindow(IntPtr h,int cmd);
 [DllImport("user32.dll")]static extern short GetAsyncKeyState(int vk);
 [DllImport("user32.dll")]static extern IntPtr SetTimer(IntPtr h,IntPtr id,uint ms,IntPtr cb);
 [DllImport("user32.dll")]static extern bool InvalidateRect(IntPtr h,IntPtr rect,bool erase);
 [DllImport("user32.dll")]static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")]static extern int GetMessageW(out MSG m,IntPtr h,uint a,uint b);
 [DllImport("user32.dll")]static extern bool TranslateMessage(ref MSG m);
 [DllImport("user32.dll")]static extern IntPtr DispatchMessageW(ref MSG m);
 [DllImport("user32.dll")]static extern void PostQuitMessage(int code);
 [DllImport("user32.dll")]static extern IntPtr BeginPaint(IntPtr h,out PS p);
 [DllImport("user32.dll")]static extern bool EndPaint(IntPtr h,ref PS p);
 [DllImport("user32.dll")]static extern int FillRect(IntPtr h,ref RECT r,IntPtr brush);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern int DrawTextW(IntPtr h,string s,int n,ref RECT r,uint f);
 [DllImport("gdi32.dll")]static extern IntPtr CreateSolidBrush(uint color);
 [DllImport("gdi32.dll")]static extern bool DeleteObject(IntPtr p);
 [DllImport("gdi32.dll")]static extern uint SetTextColor(IntPtr h,uint c);
 [DllImport("gdi32.dll")]static extern int SetBkMode(IntPtr h,int mode);
 [DllImport("gdi32.dll")]static extern IntPtr GetStockObject(int id);
 [DllImport("gdi32.dll")]static extern IntPtr SelectObject(IntPtr dc,IntPtr obj);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode)]static extern IntPtr GetModuleHandleW(string name);
 static IntPtr window,game;static bool expanded,held;static volatile bool available,visible;static Func<string> summary;static Proc proc=Wnd;static int pid=Process.GetCurrentProcess().Id;static int height=23;
 public static bool Available=>available&&visible;
 public static void Start(Func<string> get){summary=get;new Thread(Run){IsBackground=true,Name="IA Unity F10"}.Start();}
 public static void Stop(){if(window!=IntPtr.Zero)PostMessageW(window,16,IntPtr.Zero,IntPtr.Zero);}
 static void Run(){try{var inst=GetModuleHandleW(null);var cls="IAUnityR18Hud"+pid;var wc=new WC{proc=proc,instance=inst,cls=cls};if(RegisterClassW(ref wc)==0)return;window=CreateWindowExW(0x08000080|0x20|8,cls,"IA Traductora Unity",0x80000000,0,0,270,23,IntPtr.Zero,IntPtr.Zero,inst,IntPtr.Zero);if(window==IntPtr.Zero)return;SetTimer(window,(IntPtr)1,100,IntPtr.Zero);available=true;MSG m;while(GetMessageW(out m,IntPtr.Zero,0,0)>0){TranslateMessage(ref m);DispatchMessageW(ref m);}}catch{}finally{available=false;}}
 static void Update(IntPtr h){if(game==IntPtr.Zero||!IsWindowVisible(game)){game=IntPtr.Zero;int best=0;EnumWindows((w,p)=>{GetWindowThreadProcessId(w,out uint id);if(id==(uint)pid&&w!=window&&IsWindowVisible(w)&&GetClientRect(w,out RECT r)){int a=r.right*r.bottom;if(a>best){best=a;game=w;}}return true;},IntPtr.Zero);}if(game==IntPtr.Zero||IsIconic(game)||GetForegroundWindow()!=game||!GetClientRect(game,out RECT c)){ShowWindow(h,0);visible=false;held=false;return;}bool key=(GetAsyncKeyState(0x79)&0x8000)!=0;if(key&&!held)expanded=!expanded;held=key;height=expanded?148:23;int width=expanded?330:220;var pnt=new PT{x=c.right-width-8,y=8};if(!ClientToScreen(game,ref pnt))return;visible=SetWindowPos(h,new IntPtr(-1),pnt.x,pnt.y,width,height,0x0010|0x0040);InvalidateRect(h,IntPtr.Zero,false);}
 static IntPtr Wnd(IntPtr h,uint m,IntPtr w,IntPtr l){try{if(m==0x113){Update(h);return IntPtr.Zero;}if(m==0x84)return new IntPtr(-1);if(m==0x21)return new IntPtr(3);if(m==16){DestroyWindow(h);return IntPtr.Zero;}if(m==2){PostQuitMessage(0);return IntPtr.Zero;}if(m==15){var dc=BeginPaint(h,out PS ps);try{GetClientRect(h,out RECT r);var bg=CreateSolidBrush(0x29182a);FillRect(dc,ref r,bg);DeleteObject(bg);var accent=new RECT{right=3,bottom=r.bottom};var br=CreateSolidBrush(0xde69a0);FillRect(dc,ref accent,br);DeleteObject(br);SetBkMode(dc,1);SetTextColor(dc,0xf4e9fa);SelectObject(dc,GetStockObject(17));r.left+=9;r.top+=4;r.right-=4;string s=expanded?summary():"IA Traductora | UNITY | F10";DrawTextW(dc,s,-1,ref r,0x10|0x800);}finally{EndPaint(h,ref ps);}return IntPtr.Zero;}}catch{}return DefWindowProcW(h,m,w,l);}
}
}
