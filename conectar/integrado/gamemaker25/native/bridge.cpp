// GAME MAKER V0.3: local, game-owned TextData ABI only. No frame capture,
// no mutation of the game files, and never enqueue arbitrary screen strings.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdint>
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
using Original=const char* (__thiscall*)(void*,const char*);
Original original=nullptr;
struct Entry {uint32_t id;std::unique_ptr<std::string> target;};
std::mutex gate;
std::unordered_map<std::string,Entry> catalog;
std::unordered_set<uint32_t> requested;
std::vector<uint32_t> todo;
std::atomic<unsigned> seen{0},applied{0},missed{0},ready{0},errors{0};
std::wstring side,token;const char* phase="starting";FILETIME current{};
bool initialized=false;
std::wstring env(const wchar_t* n){DWORD z=GetEnvironmentVariableW(n,nullptr,0);if(!z||z>32768)return L"";std::wstring s(z,L'\0');DWORD q=GetEnvironmentVariableW(n,&s[0],z);if(!q||q>=z)return L"";s.resize(q);return s;}
std::wstring path(const wchar_t* name){return side+L"\\"+name;}
bool validToken(const std::wstring& s){if(s.size()!=32)return false;for(wchar_t c:s)if(!((c>=L'0'&&c<=L'9')||(c>=L'a'&&c<=L'f')))return false;return true;}
bool readFile(const std::wstring& p,std::vector<unsigned char>& bytes,FILETIME& ft){
 HANDLE h=CreateFileW(p.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(h==INVALID_HANDLE_VALUE)return false;LARGE_INTEGER len{};
 bool ok=GetFileSizeEx(h,&len)&&len.QuadPart>=12&&len.QuadPart<=32*1024*1024&&GetFileTime(h,nullptr,nullptr,&ft);
 if(ok){bytes.resize((size_t)len.QuadPart);DWORD got=0;ok=ReadFile(h,bytes.data(),(DWORD)bytes.size(),&got,nullptr)&&got==bytes.size();}
 CloseHandle(h);return ok;
}
bool readU(const std::vector<unsigned char>& b,size_t& i,uint32_t& x){if(i>b.size()||b.size()-i<4)return false;memcpy(&x,b.data()+i,4);i+=4;return true;}
struct Row{uint32_t id;std::string src,dst;};
bool load(){
 std::vector<unsigned char> data;FILETIME ft{};
 // Check timestamp before reading the catalogue, to keep steady-state I/O small.
 WIN32_FILE_ATTRIBUTE_DATA a{};
 auto p=path(L"map-v3.bin");if(!GetFileAttributesExW(p.c_str(),GetFileExInfoStandard,&a))return false;
 if(initialized&&CompareFileTime(&a.ftLastWriteTime,&current)==0)return true;
 if(!readFile(p,data,ft)||memcmp(data.data(),"IAPG1\0\0\0",8)!=0)return false;
 size_t pos=8;uint32_t count=0;if(!readU(data,pos,count)||count>50000)return false;
 std::vector<Row> rows;rows.reserve(count);
 for(uint32_t k=0;k<count;k++){uint32_t id,n,m;if(!readU(data,pos,id)||!readU(data,pos,n)||!readU(data,pos,m)||!n||n>65536||m>65536||pos>data.size()||n+m>data.size()-pos)return false;
  Row r{id,std::string((const char*)data.data()+pos,n),std::string((const char*)data.data()+pos+n,m)};pos+=n+m;
  if(r.src.find('\0')!=std::string::npos||r.dst.find('\0')!=std::string::npos)return false;
  rows.push_back(std::move(r));
 }
 if(pos!=data.size())return false;
 // Existing target buffers are never resized or freed while the process is
 // alive; any engine caller retaining a const char* therefore remains safe.
 {std::lock_guard<std::mutex> hold(gate);
  for(auto& r:rows){auto it=catalog.find(r.src);
   if(it==catalog.end()){if(catalog.size()>=50000)continue;auto v=catalog.emplace(r.src,Entry{r.id,nullptr});it=v.first;}
   if(!r.dst.empty()&&!it->second.target){it->second.target=std::make_unique<std::string>(std::move(r.dst));++ready;}
  }
 }
 current=ft;initialized=true;return true;
}
void flushRequests(){
 std::vector<uint32_t> local;{std::lock_guard<std::mutex> hold(gate);local.swap(todo);}if(local.empty())return;
 auto file=path((L"requests-"+token+L".bin").c_str());
 HANDLE h=CreateFileW(file.c_str(),FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(h!=INVALID_HANDLE_VALUE){DWORD n;WriteFile(h,local.data(),(DWORD)(local.size()*4),&n,nullptr);CloseHandle(h);}
}
void report(){
 unsigned total=0;{std::lock_guard<std::mutex> hold(gate);total=(unsigned)catalog.size();}
 char msg[768];int n=snprintf(msg,sizeof(msg),"{\"schema\":\"ia-pgmm-native-v1\",\"pid\":%lu,\"hook\":\"%s\",\"catalog\":%u,\"ready\":%u,\"seen\":%u,\"applied\":%u,\"missing\":%u,\"errors\":%u}\n",GetCurrentProcessId(),phase,total,ready.load(),seen.load(),applied.load(),missed.load(),errors.load());
 if(n<=0||n>=sizeof(msg))return;
 auto f=path((L"native-"+token+L".json").c_str()),tmp=f+L".tmp";
 HANDLE h=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);if(h==INVALID_HANDLE_VALUE)return;DWORD w;WriteFile(h,msg,n,&w,nullptr);CloseHandle(h);
 MoveFileExW(tmp.c_str(),f.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH);
}
const char* __fastcall translate(void* self,void*,const char* locale){
 const char* source=original(self,locale);
 if(!source||!*source)return source;
 size_t len=strnlen_s(source,65536);if(!len||len==65536)return source;
 try{
  std::lock_guard<std::mutex> hold(gate);auto it=catalog.find(std::string(source,len));
  if(it==catalog.end())return source;seen++;
  if(it->second.target){applied++;return it->second.target->c_str();}
  missed++;if(requested.size()<50000&&requested.insert(it->second.id).second)todo.push_back(it->second.id);
 }catch(...){errors++;}
 return source;
}
DWORD WINAPI run(void*){
 side=env(L"IA_PGMM_SIDE");token=env(L"IA_PGMM_TOKEN");if(side.empty()||!validToken(token))return 0;
 try{
  load();HMODULE exe=GetModuleHandleW(nullptr);
  auto target=GetProcAddress(exe,"?getText@TextData@data@agtk@@QAEPBDPBD@Z");
  if(!target){phase="unsupported-abi";report();return 0;}
  if(MH_Initialize()!=MH_OK){phase="hook-init-error";report();return 0;}
  if(MH_CreateHook((LPVOID)target,(LPVOID)&translate,(LPVOID*)&original)!=MH_OK||MH_EnableHook((LPVOID)target)!=MH_OK){phase="hook-install-error";report();return 0;}
  phase="connected";report();
  for(;;){Sleep(220);try{load();flushRequests();report();}catch(...){errors++;}}
 }catch(...){phase="bridge-error";errors++;report();}
 return 0;
}
}
BOOL WINAPI DllMain(HINSTANCE self,DWORD why,LPVOID){
 if(why==DLL_PROCESS_ATTACH){DisableThreadLibraryCalls(self);auto t=CreateThread(nullptr,0,run,nullptr,0,nullptr);if(t)CloseHandle(t);}
 return TRUE;
}
