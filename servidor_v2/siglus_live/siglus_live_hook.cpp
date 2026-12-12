#include "signature.h"
#include "pipe_bridge.h"

#include <windows.h>
#include <intrin.h>
#include <MinHook.h>

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cwchar>
#include <iomanip>
#include <sstream>
#include <string>
#include <vector>

#if !defined(_M_IX86)
#error SIGLUS LIVE RA01 currently supports 32-bit SiglusEngine only.
#endif

namespace {

constexpr std::size_t kMaxTextChars = 2048;
constexpr std::size_t kQueueCapacity = 128;

struct MsvcWString32 {
    union Storage {
        wchar_t local[8];
        const wchar_t* heap;
    } storage;
    std::uint32_t size;
    std::uint32_t capacity;
};

static_assert(sizeof(MsvcWString32) == 24,
              "Unexpected x86 MSVC std::wstring layout");

struct CaptureEvent {
    std::uint32_t sequence = 0;
    std::uint32_t callsite_rva = 0;
    std::uint32_t dropped_before = 0;
    std::uint16_t length = 0;
    std::uint8_t role = 0;
    std::uint8_t truncated = 0;
    std::uint8_t translated = 0;
    wchar_t text[kMaxTextChars + 1]{};
};

using AddMsgFunction = void(__thiscall*)(void*, const void*, void*);

std::uintptr_t g_image_base = 0;
ia::siglus_live::ScanResult g_scan;
AddMsgFunction g_original = nullptr;
ia::siglus_live::LiveBridge g_live;
HANDLE g_log_file = INVALID_HANDLE_VALUE;
SRWLOCK g_file_lock = SRWLOCK_INIT;
SRWLOCK g_queue_lock = SRWLOCK_INIT;
CONDITION_VARIABLE g_queue_changed = CONDITION_VARIABLE_INIT;
CaptureEvent g_queue[kQueueCapacity]{};
std::size_t g_queue_head = 0;
std::size_t g_queue_tail = 0;
std::size_t g_queue_count = 0;
volatile LONG g_sequence = 0;
volatile LONG g_dropped = 0;
volatile LONG g_stop = 0;
volatile LONG g_first_line_wait_done = 0;
std::wstring g_log_path;

bool ReadMemory(const void* source, void* destination, std::size_t size) {
    if (!source || !destination || size == 0) return false;
    SIZE_T read = 0;
    return ReadProcessMemory(GetCurrentProcess(), source, destination,
                             size, &read) != FALSE && read == size;
}

bool ReadEngineString(const void* object, CaptureEvent& event) {
    MsvcWString32 value{};
    if (!ReadMemory(object, &value, sizeof(value))) return false;
    if (value.size == 0 || value.size > 65536 || value.capacity < value.size) {
        return false;
    }

    const std::size_t copied = (std::min)(
        static_cast<std::size_t>(value.size), kMaxTextChars);
    if (value.capacity <= 7) {
        if (copied > 7) return false;
        std::memcpy(event.text, value.storage.local, copied * sizeof(wchar_t));
    } else {
        if (!value.storage.heap || value.capacity > 1'000'000) return false;
        if (!ReadMemory(value.storage.heap, event.text,
                        copied * sizeof(wchar_t))) return false;
    }

    event.text[copied] = L'\0';
    event.length = static_cast<std::uint16_t>(copied);
    event.truncated = copied != value.size ? 1 : 0;
    return true;
}

void WriteLine(const std::string& line) {
    if (g_log_file == INVALID_HANDLE_VALUE) return;
    AcquireSRWLockExclusive(&g_file_lock);
    DWORD written = 0;
    WriteFile(g_log_file, line.data(), static_cast<DWORD>(line.size()),
              &written, nullptr);
    ReleaseSRWLockExclusive(&g_file_lock);
}

void WriteStatus(const char* status, const char* reason,
                 std::uint32_t target_rva, std::size_t callers) {
    std::ostringstream row;
    row << "{\"type\":\"status\",\"schema\":\"ia-siglus-live-ra01\","
        << "\"pid\":" << GetCurrentProcessId()
        << ",\"status\":\"" << (status ? status : "unknown") << "\""
        << ",\"reason\":\"" << (reason ? reason : "") << "\""
        << ",\"target_rva\":\"0x" << std::hex << std::setw(8)
        << std::setfill('0') << target_rva << std::dec << "\""
        << ",\"callers\":" << callers
        << ",\"mode\":\"async_cache_replace\"}\n";
    WriteLine(row.str());
}

void WriteCapture(const CaptureEvent& event) {
    const auto role = static_cast<ia::siglus_live::TextRole>(event.role);
    std::ostringstream row;
    row << "{\"type\":\"text\",\"seq\":" << event.sequence
        << ",\"dropped_before\":" << event.dropped_before
        << ",\"translated\":" << (event.translated ? "true" : "false")
        << ",\"caller_rva\":\"0x" << std::hex << std::setw(8)
        << std::setfill('0') << event.callsite_rva << std::dec << "\""
        << ",\"role\":\"" << ia::siglus_live::RoleName(role) << "\""
        << ",\"length\":" << event.length
        << ",\"truncated\":" << (event.truncated ? "true" : "false")
        << "}\n";
    WriteLine(row.str());
}

void QueueCapture(const CaptureEvent& event) {
    if (!TryAcquireSRWLockExclusive(&g_queue_lock)) {
        InterlockedIncrement(&g_dropped);
        return;
    }
    if (g_queue_count == kQueueCapacity) {
        InterlockedIncrement(&g_dropped);
        ReleaseSRWLockExclusive(&g_queue_lock);
        return;
    }
    CaptureEvent queued = event;
    queued.dropped_before = static_cast<std::uint32_t>(InterlockedExchange(&g_dropped, 0));
    g_queue[g_queue_head] = queued;
    g_queue_head = (g_queue_head + 1) % kQueueCapacity;
    ++g_queue_count;
    ReleaseSRWLockExclusive(&g_queue_lock);
    WakeConditionVariable(&g_queue_changed);
}

DWORD WINAPI WriterThread(void*) {
    for (;;) {
        CaptureEvent event{};
        AcquireSRWLockExclusive(&g_queue_lock);
        while (g_queue_count == 0 && InterlockedCompareExchange(&g_stop, 0, 0) == 0) {
            SleepConditionVariableSRW(&g_queue_changed, &g_queue_lock, INFINITE, 0);
        }
        if (g_queue_count == 0 &&
            InterlockedCompareExchange(&g_stop, 0, 0) != 0) {
            ReleaseSRWLockExclusive(&g_queue_lock);
            break;
        }
        event = g_queue[g_queue_tail];
        g_queue_tail = (g_queue_tail + 1) % kQueueCapacity;
        --g_queue_count;
        ReleaseSRWLockExclusive(&g_queue_lock);
        WriteCapture(event);
    }
    return 0;
}

bool OpenDiagnosticLog() {
    wchar_t temporary[MAX_PATH]{};
    const DWORD length = GetTempPathW(MAX_PATH, temporary);
    if (length == 0 || length >= MAX_PATH) return false;

    wchar_t filename[96]{};
    swprintf_s(filename, L"IA-SIGLUS-LIVE-%lu.jsonl",
               static_cast<unsigned long>(GetCurrentProcessId()));
    g_log_path = temporary;
    g_log_path += filename;

    g_log_file = CreateFileW(g_log_path.c_str(), FILE_APPEND_DATA,
        FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, CREATE_ALWAYS,
        FILE_ATTRIBUTE_NORMAL, nullptr);
    return g_log_file != INVALID_HANDLE_VALUE;
}

bool GetExecutableRanges(HMODULE module,
                         std::vector<ia::siglus_live::CodeRange>& ranges,
                         std::uintptr_t& image_base) {
    if (!module) return false;
    const auto base = reinterpret_cast<std::uintptr_t>(module);
    const auto dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0) return false;

    const auto nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE ||
        nt->FileHeader.Machine != IMAGE_FILE_MACHINE_I386 ||
        nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR32_MAGIC ||
        nt->OptionalHeader.SizeOfImage == 0) {
        return false;
    }

    image_base = base;
    const auto sections = IMAGE_FIRST_SECTION(nt);
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        const auto& section = sections[i];
        if ((section.Characteristics & IMAGE_SCN_MEM_EXECUTE) == 0) continue;
        const std::uint32_t rva = section.VirtualAddress;
        if (rva >= nt->OptionalHeader.SizeOfImage) continue;
        std::size_t size = section.Misc.VirtualSize;
        if (size == 0) size = section.SizeOfRawData;
        size = (std::min)(size,
            static_cast<std::size_t>(nt->OptionalHeader.SizeOfImage - rva));
        if (size == 0) continue;
        ranges.push_back({
            rva,
            reinterpret_cast<const std::uint8_t*>(base + rva),
            size
        });
    }
    return !ranges.empty();
}

void SignalLauncherReady() {
    wchar_t event_name[96]{};
    swprintf_s(event_name, L"Local\\IA_SIGLUS_LIVE_READY_%lu",
               static_cast<unsigned long>(GetCurrentProcessId()));
    HANDLE ready = OpenEventW(EVENT_MODIFY_STATE, FALSE, event_name);
    if (ready) {
        SetEvent(ready);
        CloseHandle(ready);
    }
}

void SignalLauncherInstalled() {
    wchar_t event_name[96]{};
    swprintf_s(event_name, L"Local\\IA_SIGLUS_LIVE_INSTALLED_%lu",
               static_cast<unsigned long>(GetCurrentProcessId()));
    HANDLE installed = OpenEventW(EVENT_MODIFY_STATE, FALSE, event_name);
    if (installed) {
        SetEvent(installed);
        CloseHandle(installed);
    }
}
void SignalLauncherWorkerReady() {
    wchar_t event_name[96]{};
    swprintf_s(event_name, L"Local\\IA_SIGLUS_LIVE_WORKER_READY_%lu",
               static_cast<unsigned long>(GetCurrentProcessId()));
    HANDLE ready = OpenEventW(EVENT_MODIFY_STATE, FALSE, event_name);
    if (ready) {
        SetEvent(ready);
        CloseHandle(ready);
    }
}

void SignalLauncherWorkerStarted() {
    wchar_t event_name[96]{};
    swprintf_s(event_name, L"Local\\IA_SIGLUS_LIVE_WORKER_STARTED_%lu",
               static_cast<unsigned long>(GetCurrentProcessId()));
    HANDLE started = OpenEventW(EVENT_MODIFY_STATE, FALSE, event_name);
    if (started) {
        SetEvent(started);
        CloseHandle(started);
    }
}

struct ReplacementString {
    MsvcWString32 value{};
    wchar_t* allocated = nullptr;

    bool Initialize(const std::wstring& source) {
        if (source.empty() || source.size() > kMaxTextChars ||
            source.find(L'\0') != std::wstring::npos) return false;
        value.size = static_cast<std::uint32_t>(source.size());
        if (source.size() <= 7) {
            value.capacity = 7;
            std::memcpy(value.storage.local, source.data(),
                        source.size() * sizeof(wchar_t));
            value.storage.local[source.size()] = L'\0';
            return true;
        }
        value.capacity = value.size;
        allocated = static_cast<wchar_t*>(HeapAlloc(
            GetProcessHeap(), HEAP_ZERO_MEMORY,
            (source.size() + 1) * sizeof(wchar_t)));
        if (!allocated) return false;
        std::memcpy(allocated, source.data(), source.size() * sizeof(wchar_t));
        allocated[source.size()] = L'\0';
        value.storage.heap = allocated;
        return true;
    }

    ~ReplacementString() {
        if (allocated) HeapFree(GetProcessHeap(), 0, allocated);
    }
};

bool WaitForTranslation(const CaptureEvent& event, std::wstring& translated,
                         DWORD timeout_ms, bool show_countdown) {
    if (timeout_ms == 0 || event.length == 0) return false;
    const ULONGLONG deadline = GetTickCount64() + timeout_ms;
    HWND overlay = nullptr;
    if (show_countdown) {
        const int width = 360;
        const int height = 58;
        const int x = (GetSystemMetrics(SM_CXSCREEN) - width) / 2;
        overlay = CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            L"STATIC", L"Preparando IA: 25s\\r\\nESC para continuar",
            WS_POPUP | WS_BORDER | SS_CENTER | SS_CENTERIMAGE,
            x, 28, width, height, nullptr, nullptr,
            GetModuleHandleW(nullptr), nullptr);
        if (overlay) {
            ShowWindow(overlay, SW_SHOWNOACTIVATE);
            UpdateWindow(overlay);
        }
    }

    bool found = false;
    while (GetTickCount64() < deadline) {
        if (g_live.TryGet(event.text, event.length, translated)) {
            found = true;
            break;
        }
        if (show_countdown) {
            if ((GetAsyncKeyState(VK_ESCAPE) & 0x8000) != 0) break;
            const ULONGLONG now = GetTickCount64();
            const DWORD remaining = static_cast<DWORD>(
                (deadline > now ? deadline - now : 0) / 1000 + 1);
            wchar_t label[96]{};
            swprintf_s(label, L"Preparando IA: %lus\\r\\nESC para continuar",
                       static_cast<unsigned long>(remaining));
            if (overlay) {
                SetWindowTextW(overlay, label);
                UpdateWindow(overlay);
            }
        }
        Sleep(100);
    }
    if (overlay) DestroyWindow(overlay);
    if (!found) found = g_live.TryGet(event.text, event.length, translated);
    return found;
}

void __fastcall CaptureAddMsg(void* self, void* /*edx*/,
                   const void* source, void* overflow) {
    const auto caller = reinterpret_cast<std::uintptr_t>(_ReturnAddress());
    CaptureEvent event{};
    if (ReadEngineString(source, event)) {
        event.sequence = static_cast<std::uint32_t>(
            InterlockedIncrement(&g_sequence));
        if (caller >= g_image_base) {
            const auto return_rva =
                static_cast<std::uint32_t>(caller - g_image_base);
            event.callsite_rva = return_rva;
            event.role = static_cast<std::uint8_t>(
                ia::siglus_live::RoleForReturn(g_scan, return_rva));
        }

        std::wstring translated;
        const auto role = static_cast<ia::siglus_live::TextRole>(event.role);
        const bool first_line = role == ia::siglus_live::TextRole::line &&
            InterlockedCompareExchange(&g_first_line_wait_done, 1, 0) == 0;
        if (!event.truncated &&
            g_live.TryGet(event.text, event.length, translated)) {
            ReplacementString replacement;
            if (g_original && replacement.Initialize(translated)) {
                event.translated = 1;
                QueueCapture(event);
                g_original(self, &replacement.value, overflow);
                return;
            }
        }
        if (!event.truncated &&
            (role == ia::siglus_live::TextRole::line ||
             role == ia::siglus_live::TextRole::name ||
             role == ia::siglus_live::TextRole::backlog)) {
            g_live.Submit(event.sequence, role, event.text, event.length);
            const DWORD wait_ms = first_line ? 25000 :
                (role == ia::siglus_live::TextRole::line ? 1500 : 500);
            if (WaitForTranslation(event, translated, wait_ms, first_line)) {
                ReplacementString replacement;
                if (g_original && replacement.Initialize(translated)) {
                    event.translated = 1;
                    QueueCapture(event);
                    g_original(self, &replacement.value, overflow);
                    return;
                }
            }
        }
        QueueCapture(event);
    }
    if (g_original) g_original(self, source, overflow);
}

DWORD WINAPI InstallThread(void*) {
    if (!OpenDiagnosticLog()) {
        SignalLauncherReady();
        return 0;
    }

    std::vector<ia::siglus_live::CodeRange> ranges;
    if (!GetExecutableRanges(GetModuleHandleW(nullptr), ranges, g_image_base)) {
        WriteStatus("off", "not_a_32_bit_pe_image", 0, 0);
        SignalLauncherReady();
        return 0;
    }

    g_scan = ia::siglus_live::FindAddMsg(ranges);
    if (!g_scan.ok) {
        WriteStatus("off", g_scan.reason, 0, 0);
        SignalLauncherReady();
        return 0;
    }

    WriteStatus("signature_verified", "awaiting_hook_install",
                g_scan.add_msg_rva, g_scan.callers.size());

    HANDLE writer = CreateThread(nullptr, 0, WriterThread, nullptr, 0, nullptr);
    if (!writer) {
        WriteStatus("off", "diagnostic_writer_unavailable",
                    g_scan.add_msg_rva, g_scan.callers.size());
        SignalLauncherReady();
        return 0;
    }
    CloseHandle(writer);

    if (g_live.Start()) {
        SignalLauncherWorkerStarted();
        const bool ready = g_live.WaitReady(8000);
        if (ready) SignalLauncherWorkerReady();
        WriteStatus(ready ? "worker_ready" : "worker_warming",
                    ready ? "warm_cache_loaded" : "background_worker_continues",
                    g_scan.add_msg_rva, g_scan.callers.size());
    } else {
        WriteStatus("capture_only", "live_worker_not_configured_or_start_failed",
                    g_scan.add_msg_rva, g_scan.callers.size());
    }

    const auto init = MH_Initialize();
    if (init != MH_OK) {
        WriteStatus("off", "minhook_initialize_failed",
                    g_scan.add_msg_rva, g_scan.callers.size());
        SignalLauncherReady();
        return 0;
    }

    auto target = reinterpret_cast<void*>(g_image_base + g_scan.add_msg_rva);
    LPVOID original = nullptr;
    if (MH_CreateHook(target, reinterpret_cast<void*>(&CaptureAddMsg),
                      &original) != MH_OK) {
        WriteStatus("off", "minhook_create_hook_failed",
                    g_scan.add_msg_rva, g_scan.callers.size());
        SignalLauncherReady();
        return 0;
    }
    g_original = reinterpret_cast<AddMsgFunction>(original);

    if (MH_EnableHook(target) != MH_OK) {
        MH_RemoveHook(target);
        g_original = nullptr;
        WriteStatus("off", "minhook_enable_hook_failed",
                    g_scan.add_msg_rva, g_scan.callers.size());
        SignalLauncherReady();
        return 0;
    }

    WriteStatus("installed", "async_cache_replace",
                g_scan.add_msg_rva, g_scan.callers.size());
    SignalLauncherInstalled();
    SignalLauncherReady();
    return 0;
}

} // namespace

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(instance);
        HANDLE thread = CreateThread(nullptr, 0, InstallThread, nullptr, 0, nullptr);
        if (thread) CloseHandle(thread);
    } else if (reason == DLL_PROCESS_DETACH) {
        InterlockedExchange(&g_stop, 1);
        g_live.Stop();
        WakeAllConditionVariable(&g_queue_changed);
    }
    return TRUE;
}
