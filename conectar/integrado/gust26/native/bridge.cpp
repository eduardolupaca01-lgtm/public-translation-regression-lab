// GUST ENGINE: exact FT profile, native string lookup / actual text pane setter.
// No frame capture, overlays, persistent changes, or licensing operations.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdint>
#include <cstddef>
#include <string>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <memory>
#include <mutex>
#include <atomic>
#include <cstdio>
#include <cstring>
#include "MinHook.h"
namespace {
struct NativeString { union {char buf[16]; const char* ptr;}; uint64_t size,capacity; };
static_assert(sizeof(NativeString)==32 && offsetof(NativeString,size)==16);
using Lookup1=const NativeString*(*)(void*);
using Lookup2=const NativeString*(*)(void*,uint32_t);
using Set=void(*)(void*,const char*,bool);
using Measure=void*(*)(void*,void*);
using Tick=void(*)(void*,float);
Lookup1 orig1=nullptr;Lookup2 orig2=nullptr;Set origSet=nullptr;Measure origMeasure=nullptr;Tick origTick=nullptr,origTweetTick=nullptr,origBalloonTick=nullptr;
struct Target{
 std::string text;NativeString abi{};
 explicit Target(std::string s):text(std::move(s)){
  abi.size=text.size();if(text.size()<16){abi.capacity=15;memcpy(abi.buf,text.c_str(),text.size()+1);}else{abi.capacity=text.size();abi.ptr=text.c_str();}
 }
};
struct Entry{uint32_t id;std::unique_ptr<Target> target;};
std::mutex gate;std::unordered_map<std::string,Entry> catalog;std::unordered_set<uint32_t> requested;std::vector<uint32_t> requests;
struct Pending{std::string source;std::wstring wide;void* widget;DWORD tid;ULONGLONG until;bool flag;};
std::unordered_map<void*,Pending> pending;
std::atomic<unsigned> seen{0},applied{0},missing{0},ready{0},errors{0},refreshes{0},nativeSets{0},setCalls{0},bubbleTicks{0},dialogTicks{0},probeRefreshes{0};
std::wstring side,token;const char* phase="starting";FILETIME current{};bool initialized=false,fixture=false;
uintptr_t module=0;size_t image=0;thread_local bool refreshing=false;
std::wstring env(const wchar_t* n){DWORD z=GetEnvironmentVariableW(n,nullptr,0);if(!z||z>32768)return L"";std::wstring s(z,L'\0');DWORD q=GetEnvironmentVariableW(n,s.data(),z);if(!q||q>=z)return L"";s.resize(q);return s;}
std::wstring path(const wchar_t* n){return side+L"\\"+n;}
bool validToken(const std::wstring& s){if(s.size()!=32)return false;for(wchar_t c:s)if(!((c>=L'0'&&c<=L'9')||(c>=L'a'&&c<=L'f')))return false;return true;}
bool u32(const std::vector<unsigned char>& b,size_t& i,uint32_t& x){if(i>b.size()||b.size()-i<4)return false;memcpy(&x,b.data()+i,4);i+=4;return true;}
bool load(){
 auto p=path(L"live-map-v2.bin");WIN32_FILE_ATTRIBUTE_DATA a{};
 if(!GetFileAttributesExW(p.c_str(),GetFileExInfoStandard,&a))return false;
 if(initialized&&CompareFileTime(&a.ftLastWriteTime,&current)==0)return true;
 HANDLE h=CreateFileW(p.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(h==INVALID_HANDLE_VALUE)return false;LARGE_INTEGER len{};FILETIME ft{};
 bool ok=GetFileSizeEx(h,&len)&&len.QuadPart>=12&&len.QuadPart<=32*1024*1024&&GetFileTime(h,nullptr,nullptr,&ft);
 std::vector<unsigned char> data;if(ok){data.resize((size_t)len.QuadPart);DWORD got=0;ok=ReadFile(h,data.data(),(DWORD)data.size(),&got,nullptr)&&got==data.size();}
 CloseHandle(h);if(!ok||memcmp(data.data(),"IAGU2\0\0\0",8)!=0)return false;
 struct Row{uint32_t id;std::string src,dst;};std::vector<Row> rows;size_t pos=8;uint32_t count;
 if(!u32(data,pos,count)||count>50000)return false;rows.reserve(count);
 for(uint32_t i=0;i<count;i++){uint32_t id,n,m;if(!u32(data,pos,id)||!u32(data,pos,n)||!u32(data,pos,m)||!id||!n||n>16384||m>16384||pos>data.size()||n+m>data.size()-pos)return false;
  Row r{id,{(const char*)data.data()+pos,n},{(const char*)data.data()+pos+n,m}};pos+=n+m;
  if(r.src.find('\0')!=std::string::npos||r.dst.find('\0')!=std::string::npos)return false;rows.push_back(std::move(r));
 }
 if(pos!=data.size())return false;
 // Buffers never moved/changed/freed until process exit, even when a caller
 // holds a borrowed game-string pointer. Render path uses try_lock, never waits.
 {std::lock_guard<std::mutex> lock(gate);
  for(auto& r:rows){auto it=catalog.find(r.src);
   if(it==catalog.end()){if(catalog.size()>=50000)continue;it=catalog.emplace(std::move(r.src),Entry{r.id,nullptr}).first;}
   if(!r.dst.empty()&&!it->second.target){it->second.target=std::make_unique<Target>(std::move(r.dst));++ready;}
  }
 }
 current=ft;initialized=true;return true;
}
void flushRequests(){
 std::vector<uint32_t> local;{std::lock_guard<std::mutex> lock(gate);local.swap(requests);}if(local.empty())return;
 HANDLE h=CreateFileW(path(L"requests-live-v2.bin").c_str(),FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(h!=INVALID_HANDLE_VALUE){LARGE_INTEGER n{};if(GetFileSizeEx(h,&n)&&n.QuadPart<1024*1024){DWORD got;WriteFile(h,local.data(),(DWORD)(local.size()*4),&got,nullptr);}CloseHandle(h);}
}
void report(){
 unsigned size=0;{std::lock_guard<std::mutex> l(gate);size=(unsigned)catalog.size();}
 char msg[900];int n=snprintf(msg,sizeof(msg),"{\"schema\":\"ia-gust-native-v2\",\"pid\":%lu,\"hook\":\"%s\",\"catalog\":%u,\"ready\":%u,\"seen\":%u,\"applied\":%u,\"missing\":%u,\"set\":%u,\"refreshed\":%u,\"set_calls\":%u,\"bubble_ticks\":%u,\"dialog_ticks\":%u,\"probe_refreshes\":%u,\"errors\":%u}\n",GetCurrentProcessId(),phase,size,ready.load(),seen.load(),applied.load(),missing.load(),nativeSets.load(),refreshes.load(),setCalls.load(),bubbleTicks.load(),dialogTicks.load(),probeRefreshes.load(),errors.load());
 if(n<=0||n>=sizeof(msg))return;auto f=path((L"native-"+token+L".json").c_str()),tmp=f+L".tmp";
 HANDLE h=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return;DWORD w;WriteFile(h,msg,n,&w,nullptr);CloseHandle(h);MoveFileExW(tmp.c_str(),f.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH);
}
bool getString(const NativeString* p,char* out,size_t* len){
 __try{
  if(!p||p->size==0||p->size>16384||p->capacity<p->size||p->capacity>0x1000000)return false;
  const char* s=p->capacity<16?p->buf:p->ptr;if(!s||s[p->size]!=0)return false;
  *len=(size_t)p->size;memcpy(out,s,*len);out[*len]=0;return !memchr(out,0,*len);
 }__except(EXCEPTION_EXECUTE_HANDLER){return false;}
}
bool copyC(const char* s,char* out,size_t* n){
 __try{if(!s)return false;size_t i=0;while(i<16384&&s[i]){out[i]=s[i];++i;}if(!i||i==16384)return false;out[i]=0;*n=i;return true;}__except(EXCEPTION_EXECUTE_HANDLER){return false;}
}
const Target* find(const std::string& s,bool ask,bool* known=nullptr){
 std::unique_lock<std::mutex> l(gate,std::try_to_lock);if(!l.owns_lock())return nullptr;
 auto it=catalog.find(s);if(it==catalog.end())return nullptr;if(known)*known=true;
 if(ask)seen++;
 if(it->second.target){if(ask)applied++;return it->second.target.get();}
 if(ask){missing++;if(requested.size()<50000&&requested.insert(it->second.id).second)requests.push_back(it->second.id);}return nullptr;
}
const NativeString* substitute(const NativeString* orig){
 char buf[16385];size_t n=0;if(!getString(orig,buf,&n))return orig;
 try{if(auto t=find(std::string(buf,n),true))return &t->abi;}catch(...){errors++;}return orig;
}
const NativeString* hook1(void* label){return substitute(orig1(label));}
const NativeString* hook2(void* ctx,uint32_t i){return substitute(orig2(ctx,i));}
bool inside(uintptr_t p){return p>=module&&p-module<image;}
bool codeptr(uintptr_t p){return p>=module+0x1000&&p-module<(fixture?image:0xfe0000);}
bool currentWide(void* pane,wchar_t* out,size_t* n,void** widget){
 // Same live widget getter used by the native text-measurement routine.
 // Never dereference a saved widget address; derive it from the active pane.
 __try{
  if(!pane)return false;
  if(!fixture&&*(uintptr_t*)pane!=module+0x10897d8)return false;
  auto owner=*(uintptr_t*)((char*)pane+8);if(!owner)return false;
  auto obj=*(uintptr_t*)owner;if(!obj)return false;
  auto vt=*(uintptr_t*)obj;if(!inside(vt))return false;
  auto f=*(uintptr_t*)(vt+0x170);if(!codeptr(f))return false;
  auto s=((const wchar_t*(*)(void*))f)((void*)obj);if(!s)return false;
  size_t i=0;while(i<16384&&s[i]){out[i]=s[i];++i;}
  if(!i||i==16384)return false;out[i]=0;*n=i;*widget=(void*)obj;return true;
 }__except(EXCEPTION_EXECUTE_HANDLER){return false;}
}
void hookSet(void* pane,const char* src,bool flag){
 if(refreshing){origSet(pane,src,flag);return;}
 setCalls++;
 char buf[16385];size_t n=0;const Target* t=nullptr;bool known=false;std::string source;
 // Any new setter invalidates the old pending content for that pane.
 {std::unique_lock<std::mutex> l(gate,std::try_to_lock);if(l.owns_lock())pending.erase(pane);}
 try{if(copyC(src,buf,&n)){source.assign(buf,n);t=find(source,true,&known);}}
 catch(...){errors++;}
 if(t){nativeSets++;origSet(pane,t->text.c_str(),flag);return;}
 origSet(pane,src,flag);
 if(!known)return;
 try{
  wchar_t wide[16385];size_t z=0;void* widget=nullptr;
  if(!currentWide(pane,wide,&z,&widget))return;
  std::unique_lock<std::mutex> l(gate,std::try_to_lock);if(!l.owns_lock())return;
  if(pending.size()>=512)pending.clear();
  pending.insert_or_assign(pane,Pending{std::move(source),std::wstring(wide,z),widget,GetCurrentThreadId(),GetTickCount64()+60000,flag});
 }catch(...){errors++;}
}
void refresh(void* pane){
 if(refreshing||!pane)return;
 try{
  const Target* t=nullptr;Pending old;
  {std::unique_lock<std::mutex> l(gate,std::try_to_lock);if(!l.owns_lock())return;
   auto p=pending.find(pane);if(p==pending.end())return;
   if(p->second.until<GetTickCount64()){pending.erase(p);return;}
   if(p->second.tid!=GetCurrentThreadId())return;
   auto c=catalog.find(p->second.source);if(c==catalog.end()||!c->second.target)return;
   t=c->second.target.get();old=std::move(p->second);pending.erase(p);
  }
  wchar_t wide[16385];size_t n=0;void* widget=nullptr;
  if(!currentWide(pane,wide,&n,&widget)||widget!=old.widget||old.wide.size()!=n||memcmp(old.wide.data(),wide,n*sizeof(wchar_t)))return;
  // Only on the actual native UI call thread and while that exact content
  // still belongs to the active pane. No asynchronous dereference, no box.
  refreshing=true;origSet(pane,t->text.c_str(),old.flag);refreshing=false;refreshes++;applied++;
 }catch(...){refreshing=false;errors++;}
}
// The pending setter pathway works even during text-measure callbacks.
// On confirmed active dialog/tweet/balloon ticks additionally inspect the
// current pane, without retaining/dereferencing any pointer asynchronously.
// Only exact whole plain messages are eligible, and only on the UI thread.
void probeActive(void* pane){
 if(refreshing||!pane)return;
 try{
  wchar_t wide[16385];size_t n=0;void* widget=nullptr;
  if(!currentWide(pane,wide,&n,&widget)||n<8)return;
  for(size_t i=0;i<n;i++)if(wide[i]<32&&wide[i]!=L'\n'&&wide[i]!=L'\r')return;
  char src[16385];int bytes=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,wide,(int)n,src,16384,nullptr,nullptr);
  if(bytes<=0)return;
  std::string source(src,bytes);bool known=false;
  const Target* t=find(source,true,&known);
  if(!t||t->text==source)return;
  // The exact active pane has not advanced, and this callback runs in the
  // same game thread. Native setter performs its own layout and font work.
  refreshing=true;origSet(pane,t->text.c_str(),true);refreshing=false;
  refreshes++;probeRefreshes++;
 }catch(...){refreshing=false;errors++;}
}
void active(void* pane,bool probe){
 if(!pane)return;
 refresh(pane);
 if(probe)probeActive(pane);
}
void* hookMeasure(void* pane,void* out){refresh(pane);return origMeasure(pane,out);}
// All offsets and vtables are derived from the verified executable's
// native state handlers. In inactive/closing states never touch the pane.
void* activePane(void* self,int kind,int part=0){
 __try{
  if(fixture)return self;
  if(!self)return nullptr;
  auto vt=*(uintptr_t*)self;auto b=(char*)self;
  if(kind==0&&vt==module+0x104c168){
   unsigned state=*(unsigned*)(b+0xc4);
   return state>=1&&state<=3?*(void**)(b+0x88):nullptr;
  }
  if(kind==1&&vt==module+0x10606c8){
   unsigned state=*(unsigned*)(b+0x148);
   if(state<1||state>3)return nullptr;
   auto group=*(char**)(b+0x138);
   if(group!=b+0xa8&&group!=b+0xf0)return nullptr;
   return *(void**)(group+0x30);
  }
  if(kind==2&&vt==module+0x10578c0){
   unsigned state=*(unsigned*)(b+0x1b8);
   if(state<1||state>3)return nullptr;
   return *(void**)(b+(part==0?0xa8:0xb0));
  }
  return nullptr;
 }__except(EXCEPTION_EXECUTE_HANDLER){return nullptr;}
}
// Throttle additional exact-text probes to once every 200ms per component
// type. The existing pending refresh remains eligible every game tick.
bool due(int i){static thread_local ULONGLONG last[3]{};auto now=GetTickCount64();if(now-last[i]<200)return false;last[i]=now;return true;}
void hookTick(void* self,float dt){dialogTicks++;active(activePane(self,0),due(0));origTick(self,dt);}
void hookTweetTick(void* self,float dt){bubbleTicks++;active(activePane(self,1),due(1));origTweetTick(self,dt);}
void hookBalloonTick(void* self,float dt){bubbleTicks++;bool check=due(2);active(activePane(self,2),check);if(!fixture)active(activePane(self,2,1),check);origBalloonTick(self,dt);}
bool matches(uintptr_t address,const unsigned char* sig,size_t n){
 __try{return inside(address)&&inside(address+n-1)&&memcmp((const void*)address,sig,n)==0;}__except(EXCEPTION_EXECUTE_HANDLER){return false;}
}
bool add(void* address,void* hook,void** orig){return address&&MH_CreateHook(address,hook,orig)==MH_OK&&MH_QueueEnableHook(address)==MH_OK;}
DWORD WINAPI run(void*){
 side=env(L"IA_GUST_SIDE");token=env(L"IA_GUST_TOKEN");if(side.empty()||!validToken(token))return 0;
 try{
  load();HMODULE exe=GetModuleHandleW(nullptr);module=(uintptr_t)exe;
  auto dos=(IMAGE_DOS_HEADER*)exe;auto nt=(IMAGE_NT_HEADERS64*)(module+dos->e_lfanew);image=nt->OptionalHeader.SizeOfImage;
  wchar_t name[32768]{};GetModuleFileNameW(exe,name,32768);const wchar_t* base=wcsrchr(name,L'\\');base=base?base+1:name;
  fixture=env(L"IA_GUST_FIXTURE")==L"1"&&!_wcsicmp(base,L"gust-fixture.exe");
  uintptr_t p1=module+0x20e050,p2=module+0x20d9d0,ps=module+0x527da0,pm=module+0x5279f0,pt=module+0x34bb40,pTweet=module+0x3cbb50,pBalloon=module+0x38ced0;
  const unsigned char s1[]={0x40,0x53,0x48,0x83,0xec,0x20,0x48,0x8b,0xd9,0x48,0x8b,0x0d,0xf0,0xc4,0x3d,0x01};
  const unsigned char s2[]={0x40,0x53,0x48,0x83,0xec,0x20,0x48,0x8b,0x0d,0x73,0xcb,0x3d,0x01,0x8b,0xda};
  const unsigned char ss[]={0x40,0x57,0x48,0x83,0xec,0x40,0x48,0xc7,0x44,0x24,0x20,0xfe,0xff,0xff,0xff};
  const unsigned char sm[]={0x48,0x89,0x5c,0x24,0x08,0x57,0x48,0x83,0xec,0x30,0x48,0x8b,0xf9};
  const unsigned char st[]={0x48,0x89,0x5c,0x24,0x10,0x57,0x48,0x83,0xec,0x30,0x48,0x8b,0xd9,0x0f,0x29,0x74,0x24,0x20};
  const unsigned char sb[]={0x48,0x89,0x5c,0x24,0x08,0x57,0x48,0x83,0xec,0x30,0x48,0x8b,0xf9,0x0f,0x29,0x74,0x24,0x20};
  const unsigned char sTweet[]={0x48,0x81,0xc1,0x48,0x01,0x00,0x00};
  const unsigned char sBalloon[]={0x48,0x81,0xc1,0xb8,0x01,0x00,0x00};
  if(fixture){p1=(uintptr_t)GetProcAddress(exe,"FixtureLookup1");p2=(uintptr_t)GetProcAddress(exe,"FixtureLookup2");ps=(uintptr_t)GetProcAddress(exe,"FixtureSet");pm=(uintptr_t)GetProcAddress(exe,"FixtureMeasure");pt=(uintptr_t)GetProcAddress(exe,"FixtureTick");pTweet=(uintptr_t)GetProcAddress(exe,"FixtureTweetTick");pBalloon=(uintptr_t)GetProcAddress(exe,"FixtureBalloonTick");}
  else if(image!=0x17de000||nt->FileHeader.TimeDateStamp!=0x5f111667||!matches(p1,s1,sizeof(s1))||!matches(p2,s2,sizeof(s2))||!matches(ps,ss,sizeof(ss))||!matches(pm,sm,sizeof(sm))||!matches(pt,st,sizeof(st))||!matches(pTweet,sb,sizeof(sb))||!matches(pTweet+18,sTweet,sizeof(sTweet))||!matches(pBalloon,sb,sizeof(sb))||!matches(pBalloon+18,sBalloon,sizeof(sBalloon))){phase="unsupported-abi";report();return 0;}
  if(MH_Initialize()!=MH_OK){phase="hook-init-error";report();return 0;}
  if(!add((void*)p1,(void*)hook1,(void**)&orig1)||!add((void*)p2,(void*)hook2,(void**)&orig2)||!add((void*)ps,(void*)hookSet,(void**)&origSet)||!add((void*)pm,(void*)hookMeasure,(void**)&origMeasure)||!add((void*)pt,(void*)hookTick,(void**)&origTick)||!add((void*)pTweet,(void*)hookTweetTick,(void**)&origTweetTick)||!add((void*)pBalloon,(void*)hookBalloonTick,(void**)&origBalloonTick)||MH_ApplyQueued()!=MH_OK){MH_Uninitialize();phase="hook-install-error";report();return 0;}
  phase="connected";report();
  for(;;){Sleep(120);try{load();flushRequests();report();}catch(...){errors++;}}
 }catch(...){phase="bridge-error";errors++;report();}
 return 0;
}
}
BOOL WINAPI DllMain(HINSTANCE self,DWORD why,LPVOID){
 if(why==DLL_PROCESS_ATTACH){DisableThreadLibraryCalls(self);auto t=CreateThread(nullptr,0,run,nullptr,0,nullptr);if(t)CloseHandle(t);}
 return TRUE;
}
