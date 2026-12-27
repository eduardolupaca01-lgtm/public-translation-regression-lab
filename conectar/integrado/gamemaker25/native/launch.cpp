// Starts only the requested child executable. The helper does not attach to
// unrelated processes, modify the original DLLs, or change any OS setting.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <tlhelp32.h>
#include <string>
#include <cstdio>
#include <vector>
#include <cwchar>
#include <cstdint>
std::wstring base(const std::wstring& p){auto i=p.find_last_of(L"\\/");return i==std::wstring::npos?p:p.substr(i+1);}
std::wstring dir(const std::wstring& p){auto i=p.find_last_of(L"\\/");return i==std::wstring::npos?L".":p.substr(0,i);}
uintptr_t remoteModule(DWORD pid,const wchar_t* name){
 HANDLE snap=CreateToolhelp32Snapshot(TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32,pid);if(snap==INVALID_HANDLE_VALUE)return 0;
 MODULEENTRY32W m{};m.dwSize=sizeof(m);uintptr_t r=0;
 if(Module32FirstW(snap,&m)){do{if(!_wcsicmp(m.szModule,name)){r=(uintptr_t)m.modBaseAddr;break;}}while(Module32NextW(snap,&m));}
 CloseHandle(snap);return r;
}
int attach(PROCESS_INFORMATION& p,const std::wstring& dll){
 auto f=GetProcAddress(GetModuleHandleW(L"kernel32.dll"),"LoadLibraryW");if(!f)return 11;
 HMODULE own=nullptr;if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,(LPCWSTR)f,&own))return 12;
 wchar_t filename[32768];DWORD m=GetModuleFileNameW(own,filename,32768);if(!m||m>=32768)return 13;auto mod=base(filename);uintptr_t remote=0;
 for(int j=0;j<100;j++){if(WaitForSingleObject(p.hProcess,0)==WAIT_OBJECT_0)return 14;remote=remoteModule(p.dwProcessId,mod.c_str());if(remote)break;Sleep(15);}
 if(!remote)return 15;auto addr=(LPTHREAD_START_ROUTINE)(remote+((uintptr_t)f-(uintptr_t)own));
 SIZE_T n=(dll.size()+1)*sizeof(wchar_t);void* mem=VirtualAllocEx(p.hProcess,nullptr,n,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);if(!mem)return 16;
 SIZE_T wrote=0;if(!WriteProcessMemory(p.hProcess,mem,dll.c_str(),n,&wrote)||wrote!=n){VirtualFreeEx(p.hProcess,mem,0,MEM_RELEASE);return 17;}
 HANDLE t=CreateRemoteThread(p.hProcess,nullptr,0,addr,mem,0,nullptr);if(!t){VirtualFreeEx(p.hProcess,mem,0,MEM_RELEASE);return 18;}
 DWORD status=WaitForSingleObject(t,3000),code=0;if(status==WAIT_OBJECT_0){GetExitCodeThread(t,&code);VirtualFreeEx(p.hProcess,mem,0,MEM_RELEASE);}CloseHandle(t);
 return status!=WAIT_OBJECT_0?19:code?0:20;
}
int wmain(int argc,wchar_t** argv){
 if(argc!=3)return 2;std::wstring exe=argv[1],dll=argv[2],cwd=dir(exe),cmd=L"\""+exe+L"\"";if(exe.find(L'"')!=std::wstring::npos||dll.find(L'"')!=std::wstring::npos)return 3;
 SetDllDirectoryW(nullptr);
 STARTUPINFOW s{};s.cb=sizeof(s);PROCESS_INFORMATION p{};
 // Normal launch lets the Windows loader initialize; inject immediately
 // into this exact child while its large project is being read.
 if(!CreateProcessW(exe.c_str(),&cmd[0],nullptr,nullptr,FALSE,0,nullptr,cwd.c_str(),&s,&p)){printf("{\"pid\":0,\"attach\":%lu}\n",GetLastError());fflush(stdout);return 4;}
 CloseHandle(p.hThread);int a=attach(p,dll);printf("{\"pid\":%lu,\"attach\":%d}\n",p.dwProcessId,a);fflush(stdout);
 WaitForSingleObject(p.hProcess,INFINITE);DWORD exit=0;GetExitCodeProcess(p.hProcess,&exit);CloseHandle(p.hProcess);return (int)exit;
}
