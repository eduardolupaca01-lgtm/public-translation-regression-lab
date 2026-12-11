#pragma once
#include "signature.h"
#include <windows.h>
#include <algorithm>
#include <cstdint>
#include <string>
#include <vector>
namespace ia::siglus_live {
constexpr std::uint32_t kLivePipeMaxBytes = 16 * 1024;
struct LiveRequestHeader { DWORD sequence; DWORD bytes; };
struct LiveResponseHeader { DWORD sequence; DWORD status; DWORD bytes; };
static_assert(sizeof(LiveRequestHeader) == 8, "SIGLUS request ABI changed");
static_assert(sizeof(LiveResponseHeader) == 12, "SIGLUS response ABI changed");
class LiveBridge {
public:
    bool Start() {
        std::wstring worker, cache;
        if (!ReadEnvironment(L"IA_SIGLUS_LIVE_WORKER", worker) ||
            !ReadEnvironment(L"IA_SIGLUS_LIVE_CACHE", cache)) return false;
        const DWORD wa = GetFileAttributesW(worker.c_str());
        const DWORD ca = GetFileAttributesW(cache.c_str());
        if (wa == INVALID_FILE_ATTRIBUTES ||
            (wa & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) != 0 ||
            ca == INVALID_FILE_ATTRIBUTES || (ca & FILE_ATTRIBUTE_DIRECTORY) == 0 ||
            (ca & FILE_ATTRIBUTE_REPARSE_POINT) != 0) return false;
        wchar_t suffix[64]{};
        swprintf_s(suffix, L"IA.SIGLUS.LIVE.%lu",
                   static_cast<unsigned long>(GetCurrentProcessId()));
        pipe_name_ = L"\\\\.\\pipe\\";
        pipe_name_ += suffix;
        pipe_ = CreateNamedPipeW(pipe_name_.c_str(),
            PIPE_ACCESS_DUPLEX | FILE_FLAG_FIRST_PIPE_INSTANCE,
            PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS,
            1, 65536, 65536, 0, nullptr);
        if (pipe_ == INVALID_HANDLE_VALUE) return false;
        connected_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        if (!connected_) return false;
        HANDLE connector = CreateThread(nullptr, 0, ConnectThread, this, 0, nullptr);
        if (!connector) return false;
        CloseHandle(connector);
        const std::wstring command = QuoteArgument(worker) +
            L" --siglus-live --siglus-live-pipe " + QuoteArgument(pipe_name_) +
            L" --siglus-cache-root " + QuoteArgument(cache);
        std::vector<wchar_t> mutable_command(command.begin(), command.end());
        mutable_command.push_back(L'\0');
        STARTUPINFOW startup{}; startup.cb = sizeof(startup);
        PROCESS_INFORMATION pi{};
        const std::wstring cwd = DirectoryOf(worker);
        if (!CreateProcessW(worker.c_str(), mutable_command.data(), nullptr, nullptr,
            FALSE, CREATE_NO_WINDOW, nullptr, cwd.empty() ? nullptr : cwd.c_str(),
            &startup, &pi)) return false;
        worker_process_ = pi.hProcess;
        CloseHandle(pi.hThread);
        enabled_ = true;
        return true;
    }
    bool Translate(std::uint32_t sequence, TextRole role, const wchar_t* source,
                   std::size_t source_length, std::wstring& translated) {
        if (!enabled_ || role == TextRole::unknown || !source ||
            source_length == 0 || source_length > 2048 ||
            pipe_ == INVALID_HANDLE_VALUE || !connected_ ||
            std::find(source, source + source_length, L'\0') != source + source_length)
            return false;
        const LONG first = InterlockedCompareExchange(&first_gate_used_, 1, 0);
        const DWORD timeout = first == 0 ? 25000 : 1200;
        const ULONGLONG deadline = GetTickCount64() + timeout;
        if (WaitForSingleObject(connected_, timeout) != WAIT_OBJECT_0 ||
            InterlockedCompareExchange(&pipe_ok_, 0, 0) == 0) return false;
        if (worker_process_ && WaitForSingleObject(worker_process_, 0) == WAIT_OBJECT_0)
            return false;
        std::string utf8;
        if (!WideToUtf8(source, source_length, utf8) ||
            utf8.empty() || utf8.size() > kLivePipeMaxBytes) return false;
        AcquireSRWLockExclusive(&pipe_lock_);
        struct Unlock { SRWLOCK* p; ~Unlock(){ ReleaseSRWLockExclusive(p); } } unlock{&pipe_lock_};
        const LiveRequestHeader request{static_cast<DWORD>(sequence),
                                        static_cast<DWORD>(utf8.size())};
        if (!WriteAll(&request, sizeof(request)) ||
            !WriteAll(utf8.data(), static_cast<DWORD>(utf8.size()))) return false;
        for (;;) {
            if (!WaitForBytes(sizeof(LiveResponseHeader), deadline)) return false;
            LiveResponseHeader response{};
            if (!ReadAll(&response, sizeof(response)) ||
                response.bytes > kLivePipeMaxBytes) return false;
            std::vector<char> payload(response.bytes);
            if (response.bytes &&
                (!WaitForBytes(response.bytes, deadline) ||
                 !ReadAll(payload.data(), response.bytes))) return false;
            if (response.sequence < sequence) continue;
            if (response.sequence != sequence || response.status != 0 ||
                response.bytes == 0) return false;
            const int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
                payload.data(), static_cast<int>(payload.size()), nullptr, 0);
            if (count <= 0 || count > 2048) return false;
            translated.resize(static_cast<std::size_t>(count));
            if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
                payload.data(), static_cast<int>(payload.size()), translated.data(),
                count) != count) { translated.clear(); return false; }
            if (translated.empty() || translated.find(L'\0') != std::wstring::npos ||
                translated.size() > 2048 ||
                translated == std::wstring(source, source_length)) {
                translated.clear(); return false;
            }
            return true;
        }
    }
private:
    static bool ReadEnvironment(const wchar_t* name, std::wstring& value) {
        std::vector<wchar_t> b(32768);
        const DWORD n = GetEnvironmentVariableW(name, b.data(), static_cast<DWORD>(b.size()));
        if (n == 0 || n >= b.size()) return false;
        value.assign(b.data(), n); return !value.empty();
    }
    static std::wstring QuoteArgument(const std::wstring& value) {
        if (value.empty()) return L"\"\"";
        if (value.find_first_of(L" \t\n\v\"") == std::wstring::npos) return value;
        std::wstring q=L"\""; std::size_t slashes=0;
        for (wchar_t c:value) {
            if (c==L'\\') ++slashes;
            else if (c==L'"') { q.append(slashes*2+1,L'\\'); q+=L'"'; slashes=0; }
            else { q.append(slashes,L'\\'); slashes=0; q+=c; }
        }
        q.append(slashes*2,L'\\'); q+=L'"'; return q;
    }
    static std::wstring DirectoryOf(const std::wstring& path) {
        const auto p=path.find_last_of(L"\\/");
        return p==std::wstring::npos ? std::wstring{} : path.substr(0,p);
    }
    static DWORD WINAPI ConnectThread(void* context) {
        auto* self=static_cast<LiveBridge*>(context);
        const BOOL ok=ConnectNamedPipe(self->pipe_,nullptr);
        if (!ok && GetLastError()!=ERROR_PIPE_CONNECTED)
            InterlockedExchange(&self->pipe_ok_,0);
        else InterlockedExchange(&self->pipe_ok_,1);
        SetEvent(self->connected_); return 0;
    }
    bool WideToUtf8(const wchar_t* s,std::size_t n,std::string& out) const {
        const int need=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,
            static_cast<int>(n),nullptr,0,nullptr,nullptr);
        if (need<=0 || need>static_cast<int>(kLivePipeMaxBytes)) return false;
        out.resize(static_cast<std::size_t>(need));
        return WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,
            static_cast<int>(n),out.data(),need,nullptr,nullptr)==need;
    }
    bool WriteAll(const void* data,DWORD size) {
        auto* p=static_cast<const std::uint8_t*>(data);
        while(size){DWORD n=0;if(!WriteFile(pipe_,p,size,&n,nullptr)||!n)return false;p+=n;size-=n;}
        return true;
    }
    bool ReadAll(void* data,DWORD size) {
        auto* p=static_cast<std::uint8_t*>(data);
        while(size){DWORD n=0;if(!ReadFile(pipe_,p,size,&n,nullptr)||!n)return false;p+=n;size-=n;}
        return true;
    }
    bool WaitForBytes(DWORD required,ULONGLONG deadline) const {
        for(;;){DWORD available=0;
            if(!PeekNamedPipe(pipe_,nullptr,0,nullptr,&available,nullptr))return false;
            if(available>=required)return true;
            if(GetTickCount64()>=deadline)return false;
            if(worker_process_&&WaitForSingleObject(worker_process_,0)==WAIT_OBJECT_0)return false;
            Sleep(5);
        }
    }
    std::wstring pipe_name_;
    HANDLE pipe_=INVALID_HANDLE_VALUE;
    HANDLE connected_=nullptr;
    HANDLE worker_process_=nullptr;
    SRWLOCK pipe_lock_=SRWLOCK_INIT;
    volatile LONG pipe_ok_=0;
    volatile LONG first_gate_used_=0;
    bool enabled_=false;
};
} // namespace ia::siglus_live
