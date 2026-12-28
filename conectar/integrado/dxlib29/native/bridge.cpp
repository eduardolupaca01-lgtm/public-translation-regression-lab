// DxLib x86: verified presentation-only draw call after varargs formatting.
// No game object, bytecode, source file, save or image is changed.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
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
#include <climits>
#pragma comment(lib,"bcrypt.lib")
static_assert(sizeof(void*)==4,"x86 only");
namespace {
constexpr unsigned GET=0xb0500,SPOT=0xb08d6,MAX=2048;
const unsigned char signature[]={0x83,0xec,0x18,0x53,0x8b,0x5c,0x24,0x30,0x83,0xfb,0xfe,0x55,0x56,0x57,0x75,0x10};
const unsigned char originalCall[]={0xe8,0x25,0xfc,0xff,0xff};
constexpr char pin[]="be283dd3f349b63f7e944bafa92898f9fc02b4fc58de229b41e282532fef8d4f";
using Draw=int (__cdecl*)(int,int,const char*,unsigned,int,unsigned,int);
Draw original=nullptr;
std::mutex gate;
std::unordered_map<std::string,std::unique_ptr<std::string>> table;
std::unordered_set<std::string> asked;
std::vector<std::string> queue;
std::atomic<unsigned> hooks{0},seen{0},applied{0},missing{0},errors{0},ready{0};
size_t bytesHeld=0;std::wstring side,token;FILETIME stamp{};bool loaded=false;
std::wstring env(const wchar_t*n){DWORD n0=GetEnvironmentVariableW(n,nullptr,0);if(!n0||n0>32768)return L"";std::wstring s(n0,0);DWORD n1=GetEnvironmentVariableW(n,s.data(),n0);if(!n1||n1>=n0)return L"";s.resize(n1);return s;}
bool validToken(){if(token.size()!=32)return false;for(wchar_t c:token)if(!((c>=L'0'&&c<=L'9')||(c>=L'a'&&c<=L'f')))return false;return true;}
std::wstring name(const wchar_t*p,const wchar_t*s){return side+L"\\"+p+token+s;}
bool rawString(const char*p,char*out,unsigned& n){if(!p)return false;__try{for(n=0;n<MAX;n++){out[n]=p[n];if(!out[n])return n>1;}return false;}__except(EXCEPTION_EXECUTE_HANDLER){return false;}}
bool candidate(const std::string&s){bool letters=false;for(unsigned char c:s){if((c>='a'&&c<='z')||(c>='A'&&c<='Z')||c>=0x80)letters=true;if(c<32&&c!='\n'&&c!='\r'&&c!='\t')return false;}return letters;}
const char* translated(const char* p){
 char raw[MAX+1];unsigned n=0;if(!rawString(p,raw,n))return p;
 ++seen;
 try{
  std::string s(raw,n);std::unique_lock<std::mutex> l(gate,std::try_to_lock);if(!l.owns_lock())return p;
  auto it=table.find(s);if(it!=table.end()){++applied;return it->second->c_str();}
  ++missing;if(asked.size()<50000&&queue.size()<2048&&candidate(s)&&asked.insert(s).second)queue.push_back(std::move(s));
 }catch(...){++errors;}
 return p;
}
int __cdecl convert(int x,int y,const char*p,unsigned color,int font,unsigned edge,int vertical){
 return original(x,y,translated(p),color,font,edge,vertical);
}
bool read32(const std::vector<unsigned char>&b,size_t&i,uint32_t&v){if(i>b.size()||b.size()-i<4)return false;memcpy(&v,b.data()+i,4);i+=4;return true;}
bool loadMap(){
 auto p=name(L"map-",L".bin");WIN32_FILE_ATTRIBUTE_DATA d{};if(!GetFileAttributesExW(p.c_str(),GetFileExInfoStandard,&d))return false;
 if(loaded&&CompareFileTime(&stamp,&d.ftLastWriteTime)==0)return true;
 HANDLE f=CreateFileW(p.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);if(f==INVALID_HANDLE_VALUE)return false;
 LARGE_INTEGER n{};FILETIME t{};bool ok=GetFileSizeEx(f,&n)&&n.QuadPart>=12&&n.QuadPart<=32*1024*1024&&GetFileTime(f,nullptr,nullptr,&t);
 std::vector<unsigned char>b;if(ok){b.resize((size_t)n.QuadPart);DWORD got=0;ok=ReadFile(f,b.data(),(DWORD)b.size(),&got,nullptr)&&got==b.size();}CloseHandle(f);
 if(!ok||memcmp(b.data(),"IADXL1\0\0",8))return false;
 size_t i=8;uint32_t count;if(!read32(b,i,count)||count>50000)return false;
 std::vector<std::pair<std::string,std::string>> rows;rows.reserve(count);
 for(uint32_t j=0;j<count;j++){uint32_t a,z;if(!read32(b,i,a)||!read32(b,i,z)||!a||!z||a>MAX||z>MAX||i>b.size()||a+z>b.size()-i)return false;
  std::string s((char*)b.data()+i,a),v((char*)b.data()+i+a,z);i+=a+z;if(s.find('\0')!=std::string::npos||v.find('\0')!=std::string::npos)return false;rows.emplace_back(std::move(s),std::move(v));
 }if(i!=b.size())return false;
 {std::lock_guard<std::mutex>l(gate);for(auto&r:rows){if(table.size()>=50000||bytesHeld+r.first.size()+r.second.size()>48*1024*1024)break;if(table.find(r.first)!=table.end())continue;bytesHeld+=r.first.size()+r.second.size();table.emplace(std::move(r.first),std::make_unique<std::string>(std::move(r.second)));++ready;}}
 stamp=t;loaded=true;return true;
}
void flushRequests(){
 std::vector<std::string>q;{std::lock_guard<std::mutex>l(gate);q.swap(queue);}if(q.empty())return;
 auto p=name(L"requests-",L".bin");HANDLE f=CreateFileW(p.c_str(),FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE,nullptr,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);if(f==INVALID_HANDLE_VALUE)return;
 LARGE_INTEGER size{};if(GetFileSizeEx(f,&size)&&size.QuadPart<31*1024*1024){std::vector<unsigned char>b;for(auto&s:q){uint32_t n=(uint32_t)s.size();auto*p=(unsigned char*)&n;b.insert(b.end(),p,p+4);b.insert(b.end(),s.begin(),s.end());}DWORD w=0;WriteFile(f,b.data(),(DWORD)b.size(),&w,nullptr);}CloseHandle(f);
}
void report(){auto f=name(L"native-",L".json"),tmp=f+L".tmp";FILE*h=nullptr;if(_wfopen_s(&h,tmp.c_str(),L"wb")||!h)return;fprintf(h,"{\"hooks\":%u,\"seen\":%u,\"applied\":%u,\"missing\":%u,\"ready\":%u,\"errors\":%u}",hooks.load(),seen.load(),applied.load(),missing.load(),ready.load(),errors.load());fclose(h);MoveFileExW(tmp.c_str(),f.c_str(),MOVEFILE_REPLACE_EXISTING);}
bool fingerprint(){
 wchar_t exe[32768];DWORD n=GetModuleFileNameW(nullptr,exe,32768);if(!n||n>=32768)return false;
 HANDLE f=CreateFileW(exe,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);if(f==INVALID_HANDLE_VALUE)return false;
 LARGE_INTEGER sz{};bool ok=GetFileSizeEx(f,&sz)&&sz.QuadPart==3974656;std::vector<unsigned char>b;if(ok){b.resize((size_t)sz.QuadPart);DWORD got;ok=ReadFile(f,b.data(),(DWORD)b.size(),&got,nullptr)&&got==b.size();}CloseHandle(f);if(!ok)return false;
 BCRYPT_ALG_HANDLE a=nullptr;BCRYPT_HASH_HANDLE h=nullptr;DWORD len=0,w=0;unsigned char hash[32]{};ok=false;
 if(BCryptOpenAlgorithmProvider(&a,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0)return false;
 if(BCryptGetProperty(a,BCRYPT_OBJECT_LENGTH,(PUCHAR)&len,sizeof(len),&w,0)>=0&&len&&len<1024*1024){std::vector<unsigned char>o(len);if(BCryptCreateHash(a,&h,o.data(),len,nullptr,0,0)>=0){ok=BCryptHashData(h,b.data(),(ULONG)b.size(),0)>=0&&BCryptFinishHash(h,hash,32,0)>=0;BCryptDestroyHash(h);}}BCryptCloseAlgorithmProvider(a,0);
 char hex[65]{};for(int i=0;i<32;i++)sprintf_s(hex+i*2,3,"%02x",hash[i]);return ok&&!strcmp(hex,pin);
}
bool install(){
 if(!fingerprint())return false;
 auto* b=(unsigned char*)GetModuleHandleW(nullptr);if(!b||memcmp(b+GET,signature,sizeof(signature))||memcmp(b+SPOT,originalCall,sizeof(originalCall)))return false;
 original=reinterpret_cast<Draw>(b+GET);
 // x86 rel32 spans the complete 32-bit address space modulo 2^32.
 uint32_t d=(uint32_t)(uintptr_t)&convert-(uint32_t)(uintptr_t)(b+SPOT+5);
 DWORD old=0;if(!VirtualProtect(b+SPOT+1,4,PAGE_EXECUTE_READWRITE,&old))return false;
 memcpy(b+SPOT+1,&d,4);FlushInstructionCache(GetCurrentProcess(),b+SPOT,5);
 DWORD ignored;VirtualProtect(b+SPOT+1,4,old,&ignored);hooks=1;return true;
}
DWORD WINAPI worker(void*){side=env(L"IA_DXL_SIDE");token=env(L"IA_DXL_TOKEN");if(side.empty()||!validToken())return 0;try{loadMap();if(!install()){++errors;report();return 0;}report();for(;;){Sleep(200);loadMap();flushRequests();report();}}catch(...){++errors;report();}return 0;}
}
#ifdef IA_DXL_TEST
int __cdecl fake(int x,int y,const char*p,unsigned color,int font,unsigned edge,int vertical){return x==7&&y==8&&color==9&&font==10&&edge==11&&vertical==0&&!strcmp(p,"Nueva partida")?123:0;}
int main(){original=fake;table.emplace("New Game",std::make_unique<std::string>("Nueva partida"));if(convert(7,8,"New Game",9,10,11,0)!=123||applied!=1)return 1;if(strcmp(translated("Not cached"),"Not cached")||queue.size()!=1)return 2;puts("DXLIB_NATIVE_DRAW_AND_MAP_OK");return 0;}
#else
BOOL WINAPI DllMain(HINSTANCE h,DWORD reason,LPVOID){if(reason==DLL_PROCESS_ATTACH){DisableThreadLibraryCalls(h);HANDLE t=CreateThread(nullptr,0,worker,nullptr,0,nullptr);if(t)CloseHandle(t);}return TRUE;}
#endif
