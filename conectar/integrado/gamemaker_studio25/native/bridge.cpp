// GameMaker Studio VM x64: verified presentation-only calls to YYGetString.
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
static_assert(sizeof(void*)==8,"x64 only");
namespace {
constexpr unsigned GET=0x28fd00,MAX=16384;
constexpr unsigned spots[]={0x1f2825,0x1f2b76,0x1f28c3,0x1f2c29,0x1f266e,0x1f270e,0x1f2a5a,0x1f2b13,0x1f2d22,0x1f2e92,0x1f3066,0x1f31a6};
const unsigned char signature[]={0x48,0x89,0x5c,0x24,0x20,0x57,0x48,0x83,0xec,0x20,0x48,0x63,0xfa,0x48,0x8b,0xdf};
constexpr char pin[]="37151bae1a6be56d304a6faf4a3434141603705ecfe000806230b3af74593711";
using Get=const char* (__fastcall*)(void*,int);
Get original=nullptr;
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
bool candidate(const std::string&s){bool letters=false;for(unsigned char c:s){if((c>='a'&&c<='z')||(c>='A'&&c<='Z'))letters=true;if(c<32&&c!='\n'&&c!='\r'&&c!='\t')return false;}return letters;}
const char* __fastcall convert(void* args,int index){
 // All call sites are read-only render/measurement paths. The original
 // return is not released by the caller; translated storage is immutable.
 const char* p=original(args,index);char raw[MAX+1];unsigned n=0;if(!rawString(p,raw,n))return p;
 ++seen;
 try{
  std::string s(raw,n);std::unique_lock<std::mutex> l(gate,std::try_to_lock);if(!l.owns_lock())return p;
  auto it=table.find(s);if(it!=table.end()){++applied;return it->second->c_str();}
  ++missing;if(asked.size()<50000&&queue.size()<2048&&candidate(s)&&asked.insert(s).second)queue.push_back(std::move(s));
 }catch(...){++errors;}
 return p;
}
bool read32(const std::vector<unsigned char>&b,size_t&i,uint32_t&v){if(i>b.size()||b.size()-i<4)return false;memcpy(&v,b.data()+i,4);i+=4;return true;}
bool loadMap(){
 auto p=name(L"map-",L".bin");WIN32_FILE_ATTRIBUTE_DATA d{};if(!GetFileAttributesExW(p.c_str(),GetFileExInfoStandard,&d))return false;
 if(loaded&&CompareFileTime(&stamp,&d.ftLastWriteTime)==0)return true;
 HANDLE f=CreateFileW(p.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);if(f==INVALID_HANDLE_VALUE)return false;
 LARGE_INTEGER n{};FILETIME t{};bool ok=GetFileSizeEx(f,&n)&&n.QuadPart>=12&&n.QuadPart<=32*1024*1024&&GetFileTime(f,nullptr,nullptr,&t);
 std::vector<unsigned char>b;if(ok){b.resize((size_t)n.QuadPart);DWORD got=0;ok=ReadFile(f,b.data(),(DWORD)b.size(),&got,nullptr)&&got==b.size();}CloseHandle(f);
 if(!ok||memcmp(b.data(),"IAGMS2\0\0",8))return false;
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
 LARGE_INTEGER sz{};bool ok=GetFileSizeEx(f,&sz)&&sz.QuadPart==12284928;std::vector<unsigned char>b;if(ok){b.resize((size_t)sz.QuadPart);DWORD got;ok=ReadFile(f,b.data(),(DWORD)b.size(),&got,nullptr)&&got==b.size();}CloseHandle(f);if(!ok)return false;
 BCRYPT_ALG_HANDLE a=nullptr;BCRYPT_HASH_HANDLE h=nullptr;DWORD len=0,w=0;unsigned char hash[32]{};ok=false;
 if(BCryptOpenAlgorithmProvider(&a,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0)return false;
 if(BCryptGetProperty(a,BCRYPT_OBJECT_LENGTH,(PUCHAR)&len,sizeof(len),&w,0)>=0&&len&&len<1024*1024){std::vector<unsigned char>o(len);if(BCryptCreateHash(a,&h,o.data(),len,nullptr,0,0)>=0){ok=BCryptHashData(h,b.data(),(ULONG)b.size(),0)>=0&&BCryptFinishHash(h,hash,32,0)>=0;BCryptDestroyHash(h);}}BCryptCloseAlgorithmProvider(a,0);
 char hex[65]{};for(int i=0;i<32;i++)sprintf_s(hex+i*2,3,"%02x",hash[i]);return ok&&!strcmp(hex,pin);
}
bool rel(uintptr_t a,uintptr_t b,int32_t& out){int64_t d=(int64_t)b-(int64_t)(a+5);if(d<INT32_MIN||d>INT32_MAX)return false;out=(int32_t)d;return true;}
void* nearPage(uintptr_t x){SYSTEM_INFO si{};GetSystemInfo(&si);uintptr_t g=si.dwAllocationGranularity,base=x&~(g-1);for(uintptr_t d=g;d<0x70000000;d+=g){for(int sign:{1,-1}){if(sign<0&&d>=base)continue;uintptr_t a=sign>0?base+d:base-d;MEMORY_BASIC_INFORMATION m{};if(!VirtualQuery((void*)a,&m,sizeof(m))||m.State!=MEM_FREE)continue;void*p=VirtualAlloc((void*)a,4096,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);if(p)return p;}}return nullptr;}

// Structural resolver for this Win64 VM17 runner family. Registration is
// LEA RDX,wrapper; LEA RCX,name; CALL register, with all 12 registrations
// sharing a register routine. The exception table bounds each wrapper.
bool family(unsigned char*b,unsigned&get,std::vector<unsigned>&sites){
 auto*dos=reinterpret_cast<IMAGE_DOS_HEADER*>(b);
 if(dos->e_magic!=IMAGE_DOS_SIGNATURE||dos->e_lfanew<64||dos->e_lfanew>4096)return false;
 auto*nt=reinterpret_cast<IMAGE_NT_HEADERS64*>(b+dos->e_lfanew);
 if(nt->Signature!=IMAGE_NT_SIGNATURE||nt->FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64||nt->FileHeader.NumberOfSections>96)return false;
 unsigned image=nt->OptionalHeader.SizeOfImage;
 struct Range{unsigned a=0,z=0;};Range t,r,p;
 auto*sec=IMAGE_FIRST_SECTION(nt);
 for(unsigned j=0;j<nt->FileHeader.NumberOfSections;j++){
  auto&v=sec[j];unsigned a=v.VirtualAddress,n=v.Misc.VirtualSize;
  if(a>image||n>image-a) return false;
  if(!memcmp(v.Name,".text\0",6))t={a,a+n};
  if(!memcmp(v.Name,".rdata\0",7))r={a,a+n};
  if(!memcmp(v.Name,".pdata\0",7))p={a,a+n};
 }
 if(t.a>=t.z||r.a>=r.z||p.a>=p.z)return false;
 if(t.z-t.a>32*1024*1024||r.z-r.a>32*1024*1024||p.z-p.a>8*1024*1024)return false;
 unsigned count=0;
 for(unsigned i=t.a;i+sizeof(signature)<=t.z;i++)if(!memcmp(b+i,signature,sizeof(signature))){get=i;count++;}
 if(count!=1)return false;
 const char*names[]={"string_width","string_height","string_width_ext","string_height_ext","draw_text","draw_text_ext","draw_text_transformed","draw_text_ext_transformed","draw_text_color","draw_text_transformed_color","draw_text_ext_color","draw_text_ext_transformed_color"};
 std::unordered_map<unsigned,unsigned> nmap,ends;
 for(unsigned k=0;k<12;k++){
  size_t len=strlen(names[k])+1;unsigned hits=0,where=0;
  for(unsigned i=r.a+1;i+len<=r.z;i++)if(b[i-1]==0&&b[i]==names[k][0]&&!memcmp(b+i,names[k],len)){hits++;where=i;}
  if(hits!=1)return false;nmap.emplace(where,k);
 }
 for(unsigned i=p.a;i+12<=p.z;i+=12){unsigned a,z;memcpy(&a,b+i,4);memcpy(&z,b+i+4,4);if(a<z)ends.emplace(a,z);}
 auto relTarget=[&](unsigned i,unsigned len)->int64_t{int32_t d;memcpy(&d,b+i+len-4,4);return int64_t(i)+len+d;};
 unsigned seenNames=0;int64_t reg=-1;std::unordered_set<unsigned> unique;
 for(unsigned i=t.a;i+19<=t.z;i++){
  if(b[i]!=0x48||b[i+1]!=0x8d||b[i+2]!=0x15||b[i+7]!=0x48||b[i+8]!=0x8d||b[i+9]!=0x0d||b[i+14]!=0xe8)continue;
  int64_t nr=relTarget(i,14);if(nr<r.a||nr>=r.z)continue;
  auto at=nmap.find((unsigned)nr);if(at==nmap.end())continue;
  unsigned bit=1u<<at->second;if(seenNames&bit)return false;seenNames|=bit;
  int64_t rg=relTarget(i,19);if(reg<0)reg=rg;if(rg!=reg||rg<t.a||rg>=t.z)return false;
  int64_t fn=relTarget(i,7);if(fn<t.a||fn>=t.z)return false;
  auto end=ends.find((unsigned)fn);if(end==ends.end()||end->second<=fn||end->second>t.z||end->second-fn>4096)return false;
  unsigned hits=0,hit=0;for(unsigned j=(unsigned)fn;j+5<=end->second;j++)if(b[j]==0xe8&&relTarget(j,5)==get){hits++;hit=j;}
  if(hits!=1||!unique.insert(hit).second)return false;sites.push_back(hit);
 }
 return seenNames==4095&&sites.size()==12;
}

bool install(){
 auto* b=(unsigned char*)GetModuleHandleW(nullptr);if(!b)return false;
 unsigned get=0;std::vector<unsigned> locations;
 if(!family(b,get,locations)){
  // Previously verified runner remains supported, independently of the new route.
  if(!fingerprint()||memcmp(b+GET,signature,sizeof(signature)))return false;
  get=GET;locations.assign(spots,spots+12);
 }
 if(locations.size()!=12)return false;
 for(unsigned r:locations){int32_t d=0;memcpy(&d,b+r+1,4);if(b[r]!=0xe8||int64_t(r)+5+d!=get)return false;}
 original=reinterpret_cast<Get>(b+get);
 auto*p=(unsigned char*)nearPage((uintptr_t)b+locations[0]);if(!p)return false;
 // JMP [RIP+0] then 64-bit target, preserving all Win64 arguments.
 unsigned char stub[14]={0xff,0x25,0,0,0,0};auto hook=(uintptr_t)&convert;memcpy(stub+6,&hook,8);memcpy(p,stub,sizeof(stub));DWORD old;
 if(!VirtualProtect(p,4096,PAGE_EXECUTE_READ,&old)){VirtualFree(p,0,MEM_RELEASE);return false;}FlushInstructionCache(GetCurrentProcess(),p,14);
 int32_t ds[12];DWORD protect[12];unsigned acquired=0;
 for(unsigned i=0;i<12;i++)if(!rel((uintptr_t)b+locations[i],(uintptr_t)p,ds[i])){VirtualFree(p,0,MEM_RELEASE);return false;}
 // All sites share one code page or adjacent pages. Acquire rights before
 // replacing any displacement; the original target stays valid on failure.
 for(;acquired<12;acquired++)if(!VirtualProtect(b+locations[acquired]+1,4,PAGE_EXECUTE_READWRITE,&protect[acquired]))break;
 if(acquired==12){for(unsigned i=0;i<12;i++)memcpy(b+locations[i]+1,&ds[i],4);FlushInstructionCache(GetCurrentProcess(),nullptr,0);hooks=12;}
 while(acquired){--acquired;DWORD o;VirtualProtect(b+locations[acquired]+1,4,protect[acquired],&o);}
 if(hooks.load()!=12){VirtualFree(p,0,MEM_RELEASE);return false;}return true;
}
DWORD WINAPI worker(void*){side=env(L"IA_GMS_SIDE");token=env(L"IA_GMS_TOKEN");if(side.empty()||!validToken())return 0;try{loadMap();if(!install()){++errors;report();return 0;}report();for(;;){Sleep(200);loadMap();flushRequests();report();}}catch(...){++errors;report();}return 0;}
}
#ifdef IA_GMS_TEST
const char* __fastcall fake(void*,int){return "New Game";}
int main(){original=fake;table.emplace("New Game",std::make_unique<std::string>("Nueva partida"));if(strcmp(convert(nullptr,0),"Nueva partida")||applied!=1)return 1;int32_t d;if(!rel(100,120,d)||d!=15)return 2;puts("GMS_NATIVE_MAP_AND_REL32_OK");return 0;}
#else
BOOL WINAPI DllMain(HINSTANCE h,DWORD reason,LPVOID){if(reason==DLL_PROCESS_ATTACH){DisableThreadLibraryCalls(h);HANDLE t=CreateThread(nullptr,0,worker,nullptr,0,nullptr);if(t)CloseHandle(t);}return TRUE;}
#endif

