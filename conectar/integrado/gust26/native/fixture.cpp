// Synthetic process to verify exact ABI, live native pane refresh and stale text rejection.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <string>
struct NativeString{union{char buf[16];const char* ptr;};uint64_t size,capacity;};
NativeString original{};
struct Widget{uintptr_t* vtable;wchar_t text[512];};
struct Pane{uintptr_t unused;Widget** owner;};
uintptr_t vt[64]{};Widget widget{},widget2{},widget3{},widget4{};Widget* owner=&widget;Widget* owner2=&widget2;Widget* owner3=&widget3;Widget* owner4=&widget4;Pane pane{0,&owner},pane2{0,&owner2},pane3{0,&owner3},pane4{0,&owner4};
extern "C" __declspec(dllexport) __declspec(noinline) const NativeString* FixtureLookup1(void*){volatile int a=1;if(a!=1)return nullptr;return &original;}
extern "C" __declspec(dllexport) __declspec(noinline) const NativeString* FixtureLookup2(void*,uint32_t idx){volatile uint32_t a=idx;if(a!=1)return nullptr;return &original;}
const wchar_t* getWide(void* p){return ((Widget*)p)->text;}
extern "C" __declspec(dllexport) __declspec(noinline) void FixtureSet(void* p,const char* text,bool){auto w=*((Pane*)p)->owner;MultiByteToWideChar(CP_UTF8,0,text,-1,w->text,512);}
extern "C" __declspec(dllexport) __declspec(noinline) void* FixtureMeasure(void* p,void* out){volatile size_t n=wcslen((*((Pane*)p)->owner)->text);if(n>511)return nullptr;return out;}
extern "C" __declspec(dllexport) __declspec(noinline) void FixtureTick(void* p,float f){volatile auto x=f;if(x>9999)printf("%p",p);}
extern "C" __declspec(dllexport) __declspec(noinline) void FixtureTweetTick(void* p,float f){volatile auto x=f;if(x>9998)printf("T%p",p);}
extern "C" __declspec(dllexport) __declspec(noinline) void FixtureBalloonTick(void* p,float f){volatile auto x=f;if(x>9997)printf("B%p",p);}
const char* s(const NativeString* p){return p->capacity<16?p->buf:p->ptr;}
int main(){
 vt[0x170/8]=(uintptr_t)getWide;widget.vtable=vt;widget2.vtable=vt;widget3.vtable=vt;widget4.vtable=vt;strcpy_s(original.buf,"Hello friend");original.size=12;original.capacity=15;
 // Delay lets bridge initialize; English appears first, then updates without
 // game restart, including the already active native pane on remeasurement.
 Sleep(1600);
 if(strcmp(s(FixtureLookup1(nullptr)),"Hello friend")||strcmp(s(FixtureLookup2(nullptr,1)),"Hello friend"))return 3;
 FixtureSet(&pane,"Hello friend",true);FixtureSet(&pane2,"Hello friend",true);
 FixtureSet(&pane2,"Another message",true);FixtureSet(&pane3,"Hello friend",true);wcscpy_s(widget4.text,L"Hello friend");
 wchar_t side[32768];if(!GetEnvironmentVariableW(L"IA_GUST_SIDE",side,32768))return 8;
 std::wstring marker=std::wstring(side)+L"\\fixture-ready.txt";
 FILE* file=nullptr;if(_wfopen_s(&file,marker.c_str(),L"wb")||!file)return 9;fputs("ready",file);fclose(file);
 for(int i=0;i<100;i++){
  Sleep(80);FixtureTick(&pane,0.1f);FixtureMeasure(&pane2,nullptr);FixtureTweetTick(&pane3,0.1f);FixtureBalloonTick(&pane4,0.1f);
  if(!strcmp(s(FixtureLookup1(nullptr)),"Hola amigo y amiga")&&!strcmp(s(FixtureLookup2(nullptr,1)),"Hola amigo y amiga")&&!wcscmp(widget.text,L"Hola amigo y amiga")&&!wcscmp(widget3.text,L"Hola amigo y amiga")&&!wcscmp(widget4.text,L"Hola amigo y amiga")){
    if(wcscmp(widget2.text,L"Another message"))return 5;
    std::wstring result=std::wstring(side)+L"\\fixture-result.txt";if(_wfopen_s(&file,result.c_str(),L"wb")||!file)return 10;fputs("LIVE_NATIVE_DIALOG_AND_BUBBLE_REFRESH_OK",file);fclose(file);return 0;
  }
 }
 fprintf(stderr,"map not applied\n");return 4;
}
