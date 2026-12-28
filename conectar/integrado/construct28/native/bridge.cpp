// Construct Classic x86, pinned Text.csx native draw slot. No overlay,
// gameplay mutation, file patch, generic process attachment or renderer stalls.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <tlhelp32.h>
#include <bcrypt.h>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <memory>
#include <mutex>
#include <atomic>
#include <cstdio>
#include <algorithm>
#pragma comment(lib,"bcrypt.lib")
static_assert(sizeof(void*)==4,"32-bit game ABI required");
namespace {
constexpr size_t OBJ=0x1e0,TEXT=0x100,FULL=0x1c8,ACTIVE=0x1d8,MAX_TEXT=16384;
using Draw=void (__thiscall*)(void*);
Draw original=nullptr;
std::mutex gate;std::unordered_map<std::string,std::unique_ptr<std::string>> table;
std::unordered_map<std::string,std::unique_ptr<std::string>> prefixes;
std::unordered_set<std::string> requested;std::vector<std::string> requests;
std::atomic<unsigned> seen{0},applied{0},missing{0},errors{0},ready{0},refreshed{0};
std::atomic<bool> hooked{false};std::atomic<bool> spriteDetected{false};
std::wstring side,token;FILETIME mapTime{};bool mapRead=false;size_t bytesHeld=0,prefixBytes=0;
std::wstring env(const wchar_t* n){DWORD z=GetEnvironmentVariableW(n,nullptr,0);if(!z||z>32768)return L"";std::wstring s(z,L'\0');DWORD q=GetEnvironmentVariableW(n,s.data(),z);if(!q||q>=z)return L"";s.resize(q);return s;}
bool validToken(const std::wstring& s){if(s.size()!=32)return false;for(wchar_t c:s)if(!((c>=L'0'&&c<=L'9')||(c>=L'a'&&c<=L'f')))return false;return true;}
std::wstring path(const wchar_t* pre,const wchar_t* ext){return side+L"\\"+pre+token+ext;}
bool read32(const std::vector<unsigned char>& b,size_t& i,uint32_t& x){if(i>b.size()||b.size()-i<4)return false;memcpy(&x,b.data()+i,4);i+=4;return true;}
bool loadMap(){
 auto p=path(L"map-",L".bin");WIN32_FILE_ATTRIBUTE_DATA a{};
 if(!GetFileAttributesExW(p.c_str(),GetFileExInfoStandard,&a))return false;
 if(mapRead&&CompareFileTime(&mapTime,&a.ftLastWriteTime)==0)return true;
 HANDLE f=CreateFileW(p.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(f==INVALID_HANDLE_VALUE)return false;
 LARGE_INTEGER n{};FILETIME ft{};bool ok=GetFileSizeEx(f,&n)&&n.QuadPart>=12&&n.QuadPart<=64*1024*1024&&GetFileTime(f,nullptr,nullptr,&ft);
 std::vector<unsigned char> b;if(ok){b.resize((size_t)n.QuadPart);DWORD got=0;ok=ReadFile(f,b.data(),(DWORD)b.size(),&got,nullptr)&&got==b.size();}CloseHandle(f);
 if(!ok||memcmp(b.data(),"IACC2\0\0\0",8))return false;
 uint32_t count;size_t i=8;if(!read32(b,i,count)||count>100000)return false;
 std::vector<std::pair<std::string,std::string>> rows;rows.reserve(count);
 for(uint32_t j=0;j<count;j++){uint32_t s,t;if(!read32(b,i,s)||!read32(b,i,t)||!s||!t||s>MAX_TEXT||t>MAX_TEXT||i>b.size()||s+t>b.size()-i)return false;
  std::string a((char*)b.data()+i,s),z((char*)b.data()+i+s,t);i+=s+t;if(a.find('\0')!=std::string::npos||z.find('\0')!=std::string::npos)return false;rows.emplace_back(std::move(a),std::move(z));}
 if(i!=b.size())return false;
 // Entries and their character buffers are immutable until process exit.
 // The game's drawing thread uses try_lock and falls back instantly if busy.
 {std::lock_guard<std::mutex> l(gate);for(auto& r:rows){
  if(table.size()>=100000||bytesHeld+r.first.size()+r.second.size()>64*1024*1024)break;
  if(table.find(r.first)!=table.end())continue;
  bytesHeld+=r.first.size()+r.second.size();table.emplace(std::move(r.first),std::make_unique<std::string>(std::move(r.second)));++ready;
 }}
 mapTime=ft;mapRead=true;return true;
}
bool readable(const void* p,size_t n){
 MEMORY_BASIC_INFORMATION m{};if(!p||!VirtualQuery(p,&m,sizeof(m))||m.State!=MEM_COMMIT||(m.Protect&(PAGE_GUARD|PAGE_NOACCESS)))return false;
 uintptr_t a=(uintptr_t)p,b=(uintptr_t)m.BaseAddress;
 return a>=b&&n<=m.RegionSize-(a-b);
}
bool copyObj(const void* obj,unsigned char* dst) {
 __try {memcpy(dst,obj,OBJ);return true;}__except(EXCEPTION_EXECUTE_HANDLER){return false;}
}
bool copyString(const char* p,char* dst,size_t& n) {
 if(!p)return false;
 __try {for(n=0;n<MAX_TEXT;n++){char c=p[n];dst[n]=c;if(!c)return true;}return false;}
 __except(EXCEPTION_EXECUTE_HANDLER){return false;}
}
bool candidate(const std::string& s){
 if(s.size()<2||s.size()>MAX_TEXT)return false;bool letters=false;
 for(unsigned char c:s){if((c>='a'&&c<='z')||(c>='A'&&c<='Z')||c>=0xc0)letters=true;if(c<32&&c!='\n'&&c!='\r'&&c!='\t')return false;}return letters;
}
const std::string* lookup(const std::string& src,size_t prefix,bool writing){
 std::unique_lock<std::mutex> l(gate,std::try_to_lock);if(!l.owns_lock())return nullptr;
 auto it=table.find(src);
 if(it==table.end()){
  ++missing;
  if(candidate(src)&&requested.size()<85000&&requests.size()<1024&&requested.insert(src).second)requests.push_back(src);
  return nullptr;
 }
 const std::string* t=it->second.get();if(*t==src)return nullptr;
 if(!writing||prefix>=src.size())return t;
 // Preserve typewriter pacing without touching the object's logical text.
 size_t n=src.empty()?0:std::min(t->size(),(prefix*t->size()+src.size()/2)/src.size());
 if(n==t->size())return t;
 std::string v=t->substr(0,n);
 auto j=prefixes.find(v);if(j!=prefixes.end())return j->second.get();
 if(prefixes.size()>=80000||prefixBytes+v.size()>20*1024*1024)return nullptr;
 prefixBytes+=v.size();auto r=prefixes.emplace(v,std::make_unique<std::string>(v));return r.first->second.get();
}
void __fastcall hookDraw(void* obj,void*){
 // The disassembled method uses only a read of object fields and invokes
 // the renderer with the char pointer; it never writes/retains the object.
 // A stack shadow is sufficient. The genuine object remains byte-identical.
 alignas(16) unsigned char shadow[OBJ];
 if(!original)return;
 if(!copyObj(obj,shadow)){original(obj);return;}
 const char* p=nullptr;memcpy(&p,shadow+TEXT,sizeof(p));char raw[MAX_TEXT+1];size_t n=0;
 if(!copyString(p,raw,n)){original(obj);return;}
 ++seen;
 const std::string* translated=nullptr;
 try {
  std::string visible(raw,n),source=visible;bool typing=false;
  if(shadow[ACTIVE]){
   const char* full=nullptr;memcpy(&full,shadow+FULL,sizeof(full));char all[MAX_TEXT+1];size_t m=0;
   if(copyString(full,all,m)&&m>=n&&!memcmp(all,raw,n)){source.assign(all,m);typing=true;}
  }
  translated=lookup(source,n,typing);
 }catch(...){++errors;}
 if(translated){const char* target=translated->c_str();memcpy(shadow+TEXT,&target,sizeof(target));++applied;original(shadow);return;}
 original(obj);
}
bool sha256(const unsigned char* p,ULONG n,unsigned char result[32]){
 BCRYPT_ALG_HANDLE a=nullptr;BCRYPT_HASH_HANDLE h=nullptr;DWORD len=0,got=0;bool ok=false;
 if(BCryptOpenAlgorithmProvider(&a,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0)return false;
 if(BCryptGetProperty(a,BCRYPT_OBJECT_LENGTH,(PUCHAR)&len,sizeof(len),&got,0)>=0&&len&&len<1024*1024){
  std::vector<unsigned char> mem(len);if(BCryptCreateHash(a,&h,mem.data(),len,nullptr,0,0)>=0){ok=BCryptHashData(h,(PUCHAR)p,n,0)>=0&&BCryptFinishHash(h,result,32,0)>=0;BCryptDestroyHash(h);}
 }BCryptCloseAlgorithmProvider(a,0);return ok;
}
bool exactHash(const unsigned char* p,ULONG n,const char* hex){
 unsigned char d[32];if(!sha256(p,n,d))return false;char out[65];for(int i=0;i<32;i++)sprintf_s(out+2*i,3,"%02x",d[i]);return strcmp(out,hex)==0;
}
bool slot(void** address,void* expected){
 DWORD prot=0;if(!VirtualProtect(address,sizeof(void*),PAGE_READWRITE,&prot))return false;
 original=reinterpret_cast<Draw>(expected);
 void* was=InterlockedCompareExchangePointer((PVOID volatile*)address,(PVOID)hookDraw,expected);
 DWORD old=0;VirtualProtect(address,sizeof(void*),prot,&old);
 if(was!=expected){original=nullptr;return false;}return true;
}
bool tryModule(HMODULE m){
 auto b=(unsigned char*)m;
 if(!readable(b,0x1000))return false;
 auto dos=(IMAGE_DOS_HEADER*)b;if(dos->e_magic!=IMAGE_DOS_SIGNATURE||dos->e_lfanew<0||dos->e_lfanew>0x800)return false;
 auto pe=(IMAGE_NT_HEADERS32*)(b+dos->e_lfanew);
 if(pe->Signature!=IMAGE_NT_SIGNATURE||pe->FileHeader.Machine!=IMAGE_FILE_MACHINE_I386||pe->OptionalHeader.Magic!=IMAGE_NT_OPTIONAL_HDR32_MAGIC)return false;
 // Also report the verified SpriteFont family; it creates/manages glyph
 // objects instead of this Text draw slot. No unsafe glyph-state mutation.
 if(pe->FileHeader.TimeDateStamp==0x4aada569&&pe->OptionalHeader.SizeOfImage==0x2a000&&GetProcAddress(m,"RTCreateObject")==reinterpret_cast<FARPROC>(b+0x10360))spriteDetected=true;
 if(pe->FileHeader.TimeDateStamp!=0x4f2dc517||pe->OptionalHeader.SizeOfImage!=0x44000||pe->OptionalHeader.CheckSum!=0x44544)return false;
 if(GetProcAddress(m,"RTCreateObject")!=reinterpret_cast<FARPROC>(b+0x6072))return false;
 if(!readable(b+0x4467,128)||!exactHash(b+0x4467,128,"28a12294cc6a1ead8ab3d6280bacc2f86196c6cc22231c817092608ac64348de"))return false;
 void** v=(void**)(b+0x29e1c);
 if(!readable(v,14*sizeof(void*))||v[0]!=b+0x42f6||v[1]!=b+0x854f||v[2]!=b+0x4467)return false;
 // Keep the validated module loaded through process lifetime. Only its
 // exact virtual Draw entry is replaced, atomically, after verification.
 HMODULE pinned=nullptr;if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_PIN,(LPCWSTR)b,&pinned))return false;
 if(!slot(v+2,b+0x4467))return false;hooked=true;return true;
}
void inspectModules(){
 HANDLE h=CreateToolhelp32Snapshot(TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32,GetCurrentProcessId());
 if(h==INVALID_HANDLE_VALUE)return;
 MODULEENTRY32W e{};e.dwSize=sizeof(e);
 if(Module32FirstW(h,&e)){do{
  HMODULE m=nullptr;
  if(GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,(LPCWSTR)e.modBaseAddr,&m)){
   if(!hooked)tryModule(m);
   else if(!spriteDetected){
    auto b=(unsigned char*)m; if(readable(b,0x1000)){auto d=(IMAGE_DOS_HEADER*)b;if(d->e_magic==IMAGE_DOS_SIGNATURE&&d->e_lfanew>0&&d->e_lfanew<0x800){auto p=(IMAGE_NT_HEADERS32*)(b+d->e_lfanew);if(p->Signature==IMAGE_NT_SIGNATURE&&p->FileHeader.TimeDateStamp==0x4aada569&&p->OptionalHeader.SizeOfImage==0x2a000)spriteDetected=true;}}
   }
   FreeLibrary(m);
  }
 }while(Module32NextW(h,&e));}
 CloseHandle(h);
}
void flushRequests(){
 std::vector<std::string> local;{std::lock_guard<std::mutex> l(gate);local.swap(requests);}if(local.empty())return;
 HANDLE h=CreateFileW(path(L"requests-",L".bin").c_str(),FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(h==INVALID_HANDLE_VALUE)return;
 LARGE_INTEGER n{};if(GetFileSizeEx(h,&n)&&n.QuadPart<64*1024*1024){std::vector<unsigned char> b;for(auto& s:local){uint32_t z=(uint32_t)s.size();auto p=(unsigned char*)&z;b.insert(b.end(),p,p+4);b.insert(b.end(),s.begin(),s.end());}DWORD wrote=0;WriteFile(h,b.data(),(DWORD)b.size(),&wrote,nullptr);}
 CloseHandle(h);
}
void report(){
 char s[600];int n=sprintf_s(s,sizeof(s),"{\"schema\":\"ia-construct-classic-v2\",\"pid\":%lu,\"phase\":\"%s\",\"text\":%s,\"spritefont_detected\":%s,\"seen\":%u,\"applied\":%u,\"ready\":%u,\"missing\":%u,\"errors\":%u}",GetCurrentProcessId(),hooked?"text-hooked":"waiting-text",hooked?"true":"false",spriteDetected?"true":"false",seen.load(),applied.load(),ready.load(),missing.load(),errors.load());
 if(n<=0)return;auto p=path(L"native-",L".json"),tmp=p+L".tmp";HANDLE h=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(h!=INVALID_HANDLE_VALUE){DWORD z=0;BOOL ok=WriteFile(h,s,n,&z,nullptr);CloseHandle(h);if(ok&&z==(DWORD)n)MoveFileExW(tmp.c_str(),p.c_str(),MOVEFILE_REPLACE_EXISTING);}
}
HWND gameWindow=nullptr;std::wstring originalTitle,lastTitleText;bool detailed=false,pressed=false;
BOOL CALLBACK findWindow(HWND h,LPARAM){DWORD pid=0;GetWindowThreadProcessId(h,&pid);if(pid==GetCurrentProcessId()&&IsWindowVisible(h)&&!GetWindow(h,GW_OWNER)){gameWindow=h;return FALSE;}return TRUE;}
void title(){
 if(!IsWindow(gameWindow)){gameWindow=nullptr;originalTitle.clear();lastTitleText.clear();EnumWindows(findWindow,0);}
 if(!gameWindow)return;
 if(originalTitle.empty()){wchar_t b[512]{};GetWindowTextW(gameWindow,b,512);originalTitle=b;if(originalTitle.empty())return;}
 bool fg=GetForegroundWindow()==gameWindow;bool down=(GetAsyncKeyState(VK_F10)&0x8000)!=0;
 if(fg&&down&&!pressed)detailed=!detailed;pressed=down;
 std::wstring t=originalTitle+L" | IA Traductora | CONSTRUCT | F10";
 if(detailed){t+=L" | ";t+=hooked?L"Nativo: activo":L"Nativo: esperando";t+=L" | Aplicados "+std::to_wstring(applied.load())+L" | Listos "+std::to_wstring(ready.load());}
 if(t!=lastTitleText){DWORD_PTR ignored=0;if(SendMessageTimeoutW(gameWindow,WM_SETTEXT,0,(LPARAM)t.c_str(),SMTO_ABORTIFHUNG|SMTO_BLOCK,40,&ignored))lastTitleText=t;}
}
DWORD WINAPI run(void*){
 side=env(L"IA_CC_SIDE");token=env(L"IA_CC_TOKEN");if(side.empty()||!validToken(token))return 0;
 ULONGLONG last=0,lastMap=0,lastTitle=0;for(;;){try{
  auto now=GetTickCount64();if(!hooked||!spriteDetected)inspectModules();
  if(now-lastMap>=150){loadMap();flushRequests();lastMap=now;}
  if(now-last>=600){report();last=now;}
  if(now-lastTitle>=150){title();lastTitle=now;}
 }catch(...){++errors;}Sleep(hooked?100:25);}
}
}
#ifndef IA_CC_TEST
BOOL WINAPI DllMain(HINSTANCE mod,DWORD reason,LPVOID){
 if(reason==DLL_PROCESS_ATTACH){DisableThreadLibraryCalls(mod);HANDLE h=CreateThread(nullptr,0,run,nullptr,0,nullptr);if(h)CloseHandle(h);}return TRUE;
}
#else
// Pure native fixture: synthetic object ABI + real draw detour entry. No game
// content, no external processes, no license/resource/graphics dependencies.
std::string displayed;void* drawn=nullptr;
void __fastcall fakeDraw(void* obj,void*){const char* p=nullptr;memcpy(&p,(unsigned char*)obj+TEXT,4);displayed=p?p:"";drawn=obj;}
int main(){
 alignas(16) unsigned char obj[OBJ]{};const char* s="Start",*full="Start";
 memcpy(obj+TEXT,&s,4);void* vt[3]={nullptr,nullptr,(void*)fakeDraw};
 if(!slot(vt+2,(void*)fakeDraw))return 1;
 auto draw=reinterpret_cast<Draw>(vt[2]);
 draw(obj);if(displayed!="Start"||requested.count("Start")!=1)return 2;
 table.emplace("Start",std::make_unique<std::string>("Iniciar"));
 draw(obj);if(displayed!="Iniciar"||drawn==obj)return 3;
 const char* originalPointer=nullptr;memcpy(&originalPointer,obj+TEXT,4);if(originalPointer!=s)return 4;
 const char* part="Sta";memcpy(obj+TEXT,&part,4);memcpy(obj+FULL,&full,4);obj[ACTIVE]=1;
 draw(obj);if(displayed!="Inic"||drawn==obj)return 5;
 memcpy(&originalPointer,obj+TEXT,4);if(originalPointer!=part)return 6;
 printf("CLASSIC_NATIVE_DRAW_LIVE_REFRESH_ORIGINAL_UNCHANGED_TYPEWRITER_OK\n");return 0;
}
#endif
