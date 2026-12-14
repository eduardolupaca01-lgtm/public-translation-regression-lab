#include <atomic>
#include <memory>
#include <mutex>
#include <unordered_set>
#include "signature.h"
#include "pipe_bridge.h"
#include "siglus_countdown.h"
#include "text_filter.h"
#include "text_object_layout.h"

#include <windows.h>
#include <intrin.h>
#include <MinHook.h>

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cwchar>
#include <cwctype>
#include <climits>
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

using ia::siglus_live::MsvcWString32;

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
using TextRenderFunction = void(__thiscall*)(void*, const void*, BOOL);
using TextOutWFunction = BOOL(WINAPI*)(HDC, int, int, LPCWSTR, int);
using TextOutAFunction = BOOL(WINAPI*)(HDC, int, int, LPCSTR, int);
using ExtTextOutWFunction = BOOL(WINAPI*)(
    HDC, int, int, UINT, const RECT*, LPCWSTR, UINT, const INT*);
using ExtTextOutAFunction = BOOL(WINAPI*)(
    HDC, int, int, UINT, const RECT*, LPCSTR, UINT, const INT*);
using DrawTextWFunction = int(WINAPI*)(HDC, LPCWSTR, int, LPRECT, UINT);
using DrawTextAFunction = int(WINAPI*)(HDC, LPCSTR, int, LPRECT, UINT);
using DrawTextExWFunction = int(WINAPI*)(HDC, LPWSTR, int, LPRECT, UINT, LPDRAWTEXTPARAMS);
using DrawTextExAFunction = int(WINAPI*)(HDC, LPSTR, int, LPRECT, UINT, LPDRAWTEXTPARAMS);
using TabbedTextOutWFunction = LONG(WINAPI*)(HDC, int, int, LPCWSTR, int, int, const INT*, int);
using TabbedTextOutAFunction = LONG(WINAPI*)(HDC, int, int, LPCSTR, int, int, const INT*, int);
struct D3DXFontDescW {
    INT height; UINT width; UINT weight; UINT mip_levels; BOOL italic;
    DWORD char_set; DWORD output_precision; DWORD quality; DWORD pitch_and_family;
    WCHAR face_name[LF_FACESIZE];
};
using D3DXCreateFontWFunction = HRESULT(WINAPI*)(
    void*, INT, UINT, UINT, UINT, BOOL, DWORD, DWORD, DWORD, DWORD, LPCWSTR, void**);
using D3DXCreateFontIndirectWFunction = HRESULT(WINAPI*)(
    void*, const D3DXFontDescW*, void**);
using D3DXDrawTextWFunction = INT(WINAPI*)(
    void*, void*, LPCWSTR, INT, LPRECT, DWORD, DWORD);
struct D3DXFontDescA {
    INT height; UINT width; UINT weight; UINT mip_levels; BOOL italic;
    DWORD char_set; DWORD output_precision; DWORD quality; DWORD pitch_and_family;
    CHAR face_name[LF_FACESIZE];
};
using D3DXCreateFontAFunction = HRESULT(WINAPI*)(
    void*, INT, UINT, UINT, UINT, BOOL, DWORD, DWORD, DWORD, DWORD, LPCSTR, void**);
using D3DXCreateFontIndirectAFunction = HRESULT(WINAPI*)(
    void*, const D3DXFontDescA*, void**);
using D3DXPreloadTextAFunction = HRESULT(WINAPI*)(void*, LPCSTR, INT);
using D3DXPreloadTextWFunction = HRESULT(WINAPI*)(void*, LPCWSTR, INT);
using D3DXDrawTextAFunction = INT(WINAPI*)(
    void*, void*, LPCSTR, INT, LPRECT, DWORD, DWORD);

std::uintptr_t g_image_base = 0;
ia::siglus_live::ScanResult g_scan;
ia::siglus_live::TextRenderScanResult g_text_render_scan;
AddMsgFunction g_original = nullptr;
TextRenderFunction g_text_render_original = nullptr;
TextOutWFunction g_text_out_original = nullptr;
TextOutAFunction g_text_out_a_original = nullptr;
ExtTextOutWFunction g_ext_text_out_original = nullptr;
ExtTextOutAFunction g_ext_text_out_a_original = nullptr;
DrawTextWFunction g_draw_text_w_original = nullptr;
DrawTextAFunction g_draw_text_a_original = nullptr;
DrawTextExWFunction g_draw_text_ex_w_original = nullptr;
DrawTextExAFunction g_draw_text_ex_a_original = nullptr;
TabbedTextOutWFunction g_tabbed_text_out_w_original = nullptr;
TabbedTextOutAFunction g_tabbed_text_out_a_original = nullptr;
D3DXCreateFontAFunction g_d3dx_create_font_a_original = nullptr;
D3DXCreateFontIndirectAFunction g_d3dx_create_font_indirect_a_original = nullptr;
D3DXPreloadTextAFunction g_d3dx_preload_text_a_original = nullptr;
D3DXPreloadTextWFunction g_d3dx_preload_text_w_original = nullptr;
D3DXDrawTextAFunction g_d3dx_draw_text_a_original = nullptr;
D3DXCreateFontWFunction g_d3dx_create_font_w_original = nullptr;
D3DXCreateFontIndirectWFunction g_d3dx_create_font_indirect_w_original = nullptr;
D3DXDrawTextWFunction g_d3dx_draw_text_w_original = nullptr;
volatile LONG g_d3dx_create_hooks_installed = 0;
volatile LONG g_d3dx_text_hook_installed = 0;
volatile LONG g_d3dx_install_lock = 0;
volatile LONG g_d3dx_object_hook_lock = 0;
volatile LONG g_d3dx_factory_hooks = 0;
volatile LONG g_d3dx_font_objects = 0;
volatile LONG g_d3dx_preload_calls = 0;
volatile LONG g_d3dx_draw_calls = 0;
volatile LONG g_choice_seen = 0;
volatile LONG g_choice_displayed = 0;
volatile LONG g_pck_patched_scenes = 0;
volatile LONG g_pck_patched_strings = 0;
volatile LONG g_choice_seen_likes = 0;
volatile LONG g_choice_seen_dislikes = 0;
volatile LONG g_choice_displayed_likes = 0;
volatile LONG g_choice_displayed_dislikes = 0;
thread_local unsigned g_gdi_hook_depth = 0;
void InstallD3DXFontHooks();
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
volatile LONG g_unknown_role_reported = 0;
volatile LONG g_unknown_role_count = 0;
volatile LONG g_unreadable_string_reported = 0;
volatile LONG g_captured = 0;
volatile LONG g_displayed = 0;
volatile LONG g_overlay_errors = 0;
volatile LONG g_hook_installed = 0;
volatile LONG g_text_render_hook_installed = 0;
volatile LONG g_gdi_text_hook_installed = 0;
volatile LONG g_text_render_unreadable_reported = 0;
volatile LONG g_ui_captured = 0;
volatile LONG g_ui_displayed = 0;
volatile LONG g_ui_api_calls = 0;
std::wstring g_log_path;


DWORD ReadEnvironmentCounter(const wchar_t* name) {
    wchar_t buffer[32]{};
    const DWORD copied = GetEnvironmentVariableW(name, buffer,
        static_cast<DWORD>(sizeof(buffer) / sizeof(buffer[0])));
    if (copied == 0 || copied >= sizeof(buffer) / sizeof(buffer[0])) return 0;
    DWORD value = 0;
    for (DWORD index = 0; index < copied; ++index) {
        if (buffer[index] < L'0' || buffer[index] > L'9') return 0;
        value = value * 10 + static_cast<DWORD>(buffer[index] - L'0');
        if (value > 1000000) return 0;
    }
    return value;
}

void LoadPckPatchCounters() {
    InterlockedExchange(&g_pck_patched_scenes,
        static_cast<LONG>(ReadEnvironmentCounter(L"IA_SIGLUS_LIVE_PCK_PATCHED_SCENES")));
    InterlockedExchange(&g_pck_patched_strings,
        static_cast<LONG>(ReadEnvironmentCounter(L"IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS")));
}

void RefreshStatusOverlay() {
    const auto stats = g_live.GetStats();
    const LONG captured = InterlockedCompareExchange(&g_captured, 0, 0);
    const LONG displayed = InterlockedCompareExchange(&g_displayed, 0, 0);
    const LONG local_errors = InterlockedCompareExchange(&g_overlay_errors, 0, 0);
    ia::siglus_live::SetStatusOverlayHook(
        InterlockedCompareExchange(&g_hook_installed, 0, 0) != 0,
        InterlockedCompareExchange(&g_text_render_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_gdi_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_d3dx_text_hook_installed, 0, 0) != 0);
    ia::siglus_live::SetStatusOverlayWorker(stats.connected);
    ia::siglus_live::SetStatusOverlayCounters(
        static_cast<std::uint32_t>((std::max)(0L, captured)),
        static_cast<std::uint32_t>((std::max)(0L, displayed)),
        stats.pending,
        static_cast<std::uint32_t>((std::max)(0L, local_errors)) +
            static_cast<std::uint32_t>((std::max)(0L, stats.rejected)),
        stats.cache_entries,
        static_cast<std::uint32_t>((std::max)(0L, stats.translated)),
        static_cast<std::uint32_t>((std::max)(0L, stats.cache_hits)),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_unknown_role_count, 0, 0))));
    ia::siglus_live::SetStatusOverlayUiCounters(
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_ui_captured, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_ui_displayed, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_ui_api_calls, 0, 0))));
    ia::siglus_live::SetStatusOverlayPckCounters(
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_pck_patched_scenes, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_pck_patched_strings, 0, 0))));
    ia::siglus_live::SetStatusOverlayD3DXCounters(
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_d3dx_factory_hooks, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_d3dx_font_objects, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_d3dx_preload_calls, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_d3dx_draw_calls, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_choice_seen, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_choice_displayed, 0, 0))));
}

DWORD WINAPI OverlayStatsThread(void*) {
    while (InterlockedCompareExchange(&g_stop, 0, 0) == 0) {
        InstallD3DXFontHooks();
        RefreshStatusOverlay();
        Sleep(InterlockedCompareExchange(&g_d3dx_create_hooks_installed, 0, 0) == 0
            ? 50 : 500);
    }
    return 0;
}

bool ReadMemory(const void* source, void* destination, std::size_t size) {
    if (!source || !destination || size == 0) return false;
    SIZE_T read = 0;
    return ReadProcessMemory(GetCurrentProcess(), source, destination,
                             size, &read) != FALSE && read == size;
}

bool ReadTextObjectString(const void* context, CaptureEvent& event,
                          MsvcWString32& value_copy,
                          MsvcWString32*& value_slot) {
    if (!context) return false;
    __try {
        // The verified renderer receives a context object as arg1. Its
        // +0x44 field points to the MSVC std::wstring being rendered.
        // The renderer's this+0x28 field is glyph stride, not a string.
        value_slot = ia::siglus_live::TextRenderStringSlot(context);
        if (!value_slot) return false;
        value_copy = *value_slot;
        if (value_copy.size == 0 || value_copy.size > 65536 ||
            value_copy.capacity < value_copy.size ||
            value_copy.capacity > 1'000'000) return false;

        const std::size_t copied =
            value_copy.size < kMaxTextChars ? value_copy.size : kMaxTextChars;
        const wchar_t* source = nullptr;
        if (value_copy.capacity <= 7) {
            if (copied > 7) return false;
            source = value_copy.storage.local;
        } else {
            if (!value_copy.storage.heap) return false;
            source = value_copy.storage.heap;
        }
        std::memcpy(event.text, source, copied * sizeof(wchar_t));
        event.text[copied] = L'\0';
        event.length = static_cast<std::uint16_t>(copied);
        event.truncated = copied != value_copy.size ? 1 : 0;
        for (std::size_t i = 0; i < copied; ++i) {
            if (event.text[i] == L'\0') return false;
        }
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        value_slot = nullptr;
        return false;
    }
}

bool WriteTextObjectString(MsvcWString32* value_slot,
                           const MsvcWString32& value) {
    if (!value_slot) return false;
    __try {
        *value_slot = value;
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

void WriteStatus(const char* status, const char* reason,
                 std::uint32_t target_rva, std::size_t callers);

int SelectionSourceIndex(const wchar_t* source, std::size_t length) {
    if (!source || length == 0 || length > kMaxTextChars) return -1;
    std::size_t left = 0;
    std::size_t right = length;
    while (left < right && std::iswspace(static_cast<wint_t>(source[left]))) ++left;
    while (right > left && std::iswspace(static_cast<wint_t>(source[right - 1]))) --right;
    if (left == right) return -1;
    const std::wstring core(source + left, right - left);
    if (core == L"Use something she likes") return 0;
    if (core == L"Use something she dislikes") return 1;
    return -1;
}

void RecordSelectionSourceSeen(const wchar_t* source, std::size_t length) {
    const int index = SelectionSourceIndex(source, length);
    if (index < 0) return;
    volatile LONG* flag = index == 0 ? &g_choice_seen_likes : &g_choice_seen_dislikes;
    if (InterlockedCompareExchange(flag, 1, 0) != 0) return;
    InterlockedIncrement(&g_choice_seen);
    WriteStatus("selbtn_source_seen",
        "selection_text_seen_by_shared_live_renderer", 0, 0);
}

void RecordSelectionTranslationDisplayed(const wchar_t* source, std::size_t length) {
    const int index = SelectionSourceIndex(source, length);
    if (index < 0) return;
    volatile LONG* flag = index == 0 ? &g_choice_displayed_likes : &g_choice_displayed_dislikes;
    if (InterlockedCompareExchange(flag, 1, 0) != 0) return;
    InterlockedIncrement(&g_choice_displayed);
    WriteStatus("selbtn_translation_displayed",
        "selection_translation_returned_by_shared_opus_cache", 0, 0);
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

void __fastcall CaptureAddMsg(void* self, void* /*edx*/,
                   const void* source, void* overflow) {
    const auto caller = reinterpret_cast<std::uintptr_t>(_ReturnAddress());
    CaptureEvent event{};
    if (ReadEngineString(source, event)) {
        InterlockedIncrement(&g_captured);
        RefreshStatusOverlay();
        event.sequence = static_cast<std::uint32_t>(
            InterlockedIncrement(&g_sequence));

        ia::siglus_live::TextRole role = ia::siglus_live::TextRole::unknown;
        if (caller >= g_image_base) {
            const auto return_rva =
                static_cast<std::uint32_t>(caller - g_image_base);
            event.callsite_rva = return_rva;
            role = ia::siglus_live::RoleForReturn(g_scan, return_rva);
        }

        // Salvation Project and other supported game builds can add call
        // sites around msg::add_msg that are not in the original role table.
        // They are still dialogue payloads: do not silently discard them.
        if (role == ia::siglus_live::TextRole::unknown) {
            InterlockedIncrement(&g_unknown_role_count);
            role = ia::siglus_live::TextRole::line;
            if (InterlockedCompareExchange(&g_unknown_role_reported, 1, 0) == 0) {
                WriteStatus("role_fallback_line",
                    "unclassified_add_msg_callsite_treated_as_dialogue",
                    event.callsite_rva, g_scan.callers.size());
            }
        }
        event.role = static_cast<std::uint8_t>(role);

        const bool translatable = !event.truncated &&
            ia::siglus_live::HasTranslatableText(event.text, event.length);
        // All uncached prose is submitted asynchronously. The game thread
        // never waits for OPUS, including on the first line or quoted text.
        // Punctuation-only and control-only strings were filtered above.
        std::wstring translated;
        const bool translated_ready = translatable &&
            g_live.TryGet(event.text, event.length, translated);
        if (translatable && !translated_ready) {
            g_live.Submit(event.sequence, role, event.text, event.length);
        }

        if (translated_ready) {
            ReplacementString replacement;
            if (g_original && replacement.Initialize(translated)) {
                event.translated = 1;
                InterlockedIncrement(&g_displayed);
                RefreshStatusOverlay();
                QueueCapture(event);
                g_original(self, &replacement.value, overflow);
                return;
            }
        }
        QueueCapture(event);
    } else {
        InterlockedIncrement(&g_overlay_errors);
        RefreshStatusOverlay();
        if (InterlockedCompareExchange(&g_unreadable_string_reported, 1, 0) == 0) {
            WriteStatus("capture_string_unreadable",
                "add_msg_argument_not_readable_as_msvc_x86_wstring",
                0, g_scan.callers.size());
        }
    }

    if (g_original) g_original(self, source, overflow);
}

void __fastcall CaptureTextRender(void* self, void* /*edx*/,
                                  const void* context, BOOL draw_mode) {
    if (!g_text_render_original || !self) return;

    CaptureEvent event{};
    MsvcWString32 previous{};
    MsvcWString32* string_slot = nullptr;
    if (!ReadTextObjectString(context, event, previous, string_slot)) {
        if (InterlockedCompareExchange(&g_text_render_unreadable_reported, 1, 0) == 0) {
            WriteStatus("text_render_context_unreadable",
                "context_plus_0x44_not_a_valid_msvc_wstring_pointer",
                g_text_render_scan.text_render_rva, 0);
        }
        g_text_render_original(self, context, draw_mode);
        return;
    }
    if (event.truncated ||
        !ia::siglus_live::HasTranslatableText(event.text, event.length)) {
        g_text_render_original(self, context, draw_mode);
        return;
    }
    InterlockedIncrement(&g_ui_api_calls);
    if (g_live.IsKnownTranslation(event.text, event.length)) {
        g_text_render_original(self, context, draw_mode);
        return;
    }

    event.callsite_rva = g_text_render_scan.text_render_rva;
    event.role = static_cast<std::uint8_t>(ia::siglus_live::TextRole::ui);

    RecordSelectionSourceSeen(event.text, event.length);
    std::wstring translated;
    const bool cache_hit =
        g_live.TryGetForRender(event.text, event.length, translated);
    if (cache_hit) {
        ReplacementString replacement;
        if (replacement.Initialize(translated) &&
            WriteTextObjectString(string_slot, replacement.value)) {
            if (g_live.MarkRendered(event.text, event.length)) {
                event.translated = 1;
                InterlockedIncrement(&g_ui_displayed);
                InterlockedIncrement(&g_displayed);
                RecordSelectionTranslationDisplayed(event.text, event.length);
                QueueCapture(event);
                RefreshStatusOverlay();
            }
            g_text_render_original(self, context, draw_mode);
            if (!WriteTextObjectString(string_slot, previous)) {
                // Do not free a heap buffer that may still be referenced by
                // the engine if restoring its original string ever fails.
                replacement.allocated = nullptr;
                WriteStatus("text_render_restore_failed",
                    "engine_wstring_restore_failed_after_translation",
                    g_text_render_scan.text_render_rva, 0);
            }
            return;
        }
    } else {
        event.sequence = static_cast<std::uint32_t>(
            InterlockedIncrement(&g_sequence));
        if (g_live.Submit(event.sequence, ia::siglus_live::TextRole::ui,
                          event.text, event.length)) {
            InterlockedIncrement(&g_ui_captured);
            InterlockedIncrement(&g_captured);
            QueueCapture(event);
            RefreshStatusOverlay();
        }
    }

    g_text_render_original(self, context, draw_mode);
}


std::size_t BoundedWideLength(LPCWSTR text, int count) {
    if (!text) return 0;
    if (count >= 0) {
        const auto length = static_cast<std::size_t>(count);
        return length <= kMaxTextChars ? length : 0;
    }
    std::size_t length = 0;
    while (length <= kMaxTextChars) {
        wchar_t value = L'\\0';
        if (!ReadMemory(text + length, &value, sizeof(value))) return 0;
        if (value == L'\\0') return length;
        ++length;
    }
    return 0;
}

std::size_t BoundedAnsiLength(LPCSTR text, int count) {
    if (!text) return 0;
    if (count >= 0) {
        const auto length = static_cast<std::size_t>(count);
        return length <= kMaxTextChars ? length : 0;
    }
    std::size_t length = 0;
    while (length <= kMaxTextChars) {
        char value = '\\0';
        if (!ReadMemory(text + length, &value, sizeof(value))) return 0;
        if (value == '\\0') return length;
        ++length;
    }
    return 0;
}

bool AnsiToWideText(LPCSTR source, std::size_t length, std::wstring& output) {
    if (!source || length == 0 || length > kMaxTextChars) return false;
    std::string bytes(length, '\\0');
    if (!ReadMemory(source, bytes.data(), length)) return false;
    const int needed = MultiByteToWideChar(CP_ACP, 0, bytes.data(),
        static_cast<int>(length), nullptr, 0);
    if (needed <= 0 || needed > static_cast<int>(kMaxTextChars)) return false;
    output.resize(static_cast<std::size_t>(needed));
    return MultiByteToWideChar(CP_ACP, 0, bytes.data(),
        static_cast<int>(length), output.data(), needed) == needed;
}

bool WideToAnsiText(const std::wstring& source, std::string& output) {
    if (source.empty() || source.size() > kMaxTextChars) return false;
    BOOL used_default = FALSE;
    const int needed = WideCharToMultiByte(
        CP_ACP, WC_NO_BEST_FIT_CHARS, source.data(),
        static_cast<int>(source.size()), nullptr, 0, nullptr, &used_default);
    if (needed <= 0 || needed > static_cast<int>(kMaxTextChars) || used_default)
        return false;
    output.resize(static_cast<std::size_t>(needed));
    used_default = FALSE;
    const int written = WideCharToMultiByte(
        CP_ACP, WC_NO_BEST_FIT_CHARS, source.data(),
        static_cast<int>(source.size()), output.data(), needed, nullptr, &used_default);
    if (written != needed || used_default) {
        output.clear();
        return false;
    }
    return true;
}

bool IsStatusOverlayDC(HDC dc) {
    return ia::siglus_live::IsStatusOverlayWindow(WindowFromDC(dc));
}

bool CaptureGdiText(LPCWSTR source, std::size_t length,
                    bool replacement_allowed, std::wstring& translated) {
    if (!source || length == 0 || length > kMaxTextChars) return false;

    CaptureEvent event{};
    if (!ReadMemory(source, event.text, length * sizeof(wchar_t))) return false;
    event.text[length] = L'\\0';
    event.length = static_cast<std::uint16_t>(length);
    event.role = static_cast<std::uint8_t>(ia::siglus_live::TextRole::ui);

    if (!ia::siglus_live::HasTranslatableText(event.text, event.length)) return false;
    InterlockedIncrement(&g_ui_api_calls);
    RecordSelectionSourceSeen(event.text, event.length);
    if (g_live.IsKnownTranslation(event.text, event.length)) return false;

    event.sequence = static_cast<std::uint32_t>(
        InterlockedIncrement(&g_sequence));

    if (replacement_allowed &&
        g_live.TryGetForRender(event.text, event.length, translated)) {
        return !translated.empty();
    }

    if (g_live.Submit(event.sequence, ia::siglus_live::TextRole::ui,
                      event.text, event.length)) {
        InterlockedIncrement(&g_ui_captured);
        InterlockedIncrement(&g_captured);
        QueueCapture(event);
        RefreshStatusOverlay();
    }
    return false;
}

void RecordGdiTextDisplayed(LPCWSTR source, std::size_t length) {
    if (!source || length == 0 || length > kMaxTextChars) return;
    CaptureEvent event{};
    if (!ReadMemory(source, event.text, length * sizeof(wchar_t))) return;
    event.text[length] = L'\\0';
    event.length = static_cast<std::uint16_t>(length);
    event.role = static_cast<std::uint8_t>(ia::siglus_live::TextRole::ui);
    event.translated = 1;
    event.sequence = static_cast<std::uint32_t>(InterlockedIncrement(&g_sequence));
    if (!g_live.MarkRendered(event.text, event.length)) return;
    RecordSelectionTranslationDisplayed(event.text, event.length);
    InterlockedIncrement(&g_ui_displayed);
    InterlockedIncrement(&g_displayed);
    QueueCapture(event);
    RefreshStatusOverlay();
}

bool RecalculateWideAdvances(HDC dc, const std::wstring& translated,
                             std::vector<INT>& advances) {
    if (translated.empty() ||
        translated.size() > static_cast<std::size_t>(INT_MAX)) return false;
    std::vector<INT> cumulative(translated.size());
    INT fit = 0;
    SIZE measured{};
    if (!GetTextExtentExPointW(
            dc, translated.c_str(), static_cast<int>(translated.size()),
            INT_MAX, &fit, cumulative.data(), &measured) ||
        fit != static_cast<INT>(translated.size())) return false;
    advances.resize(cumulative.size());
    INT previous = 0;
    for (std::size_t index = 0; index < cumulative.size(); ++index) {
        advances[index] = cumulative[index] - previous;
        previous = cumulative[index];
    }
    return true;
}


INT WINAPI CaptureD3DXDrawTextA(void* self, void* sprite, LPCSTR text,
    INT count, LPRECT rect, DWORD format, DWORD color);
INT WINAPI CaptureD3DXDrawTextW(void* self, void* sprite, LPCWSTR text,
    INT count, LPRECT rect, DWORD format, DWORD color);
HRESULT WINAPI CaptureD3DXPreloadTextA(void* self, LPCSTR text, INT count);
HRESULT WINAPI CaptureD3DXPreloadTextW(void* self, LPCWSTR text, INT count);

// D3DX9 ID3DXFont vtable order (after IUnknown):
// PreloadTextA/W are slots 12/13; DrawTextA/W are slots 14/15.
constexpr std::size_t kD3DXFontPreloadTextASlot = 12;
constexpr std::size_t kD3DXFontPreloadTextWSlot = 13;
constexpr std::size_t kD3DXFontDrawTextASlot = 14;
constexpr std::size_t kD3DXFontDrawTextWSlot = 15;

HRESULT WINAPI CaptureD3DXPreloadTextA(void* self, LPCSTR text, INT count) {
    if (!g_d3dx_preload_text_a_original) return E_FAIL;
    InterlockedIncrement(&g_d3dx_preload_calls);
    if (text && g_gdi_hook_depth == 0) {
        const std::size_t length = BoundedAnsiLength(text, count);
        std::wstring wide;
        if (length > 0 && AnsiToWideText(text, length, wide)) {
            ++g_gdi_hook_depth;
            std::wstring ignored;
            CaptureGdiText(wide.c_str(), wide.size(), false, ignored);
            --g_gdi_hook_depth;
        }
    }
    return g_d3dx_preload_text_a_original(self, text, count);
}

HRESULT WINAPI CaptureD3DXPreloadTextW(void* self, LPCWSTR text, INT count) {
    if (!g_d3dx_preload_text_w_original) return E_FAIL;
    InterlockedIncrement(&g_d3dx_preload_calls);
    if (text && g_gdi_hook_depth == 0) {
        const std::size_t length = BoundedWideLength(text, count);
        if (length > 0) {
            ++g_gdi_hook_depth;
            std::wstring ignored;
            CaptureGdiText(text, length, false, ignored);
            --g_gdi_hook_depth;
        }
    }
    return g_d3dx_preload_text_w_original(self, text, count);
}

void HookD3DXFontObject(void* font) {
    if (!font || InterlockedCompareExchange(&g_d3dx_object_hook_lock, 1, 0) != 0)
        return;
    void** vtable = nullptr;
    int installed = 0;
    if (ReadMemory(font, &vtable, sizeof(vtable)) && vtable) {
        if (!g_d3dx_preload_text_a_original) {
            void* target = nullptr;
            if (ReadMemory(vtable + kD3DXFontPreloadTextASlot, &target, sizeof(target)) && target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target, reinterpret_cast<LPVOID>(&CaptureD3DXPreloadTextA),
                                  &original) == MH_OK) {
                    if (MH_EnableHook(target) == MH_OK) {
                        g_d3dx_preload_text_a_original =
                            reinterpret_cast<D3DXPreloadTextAFunction>(original);
                        ++installed;
                    } else MH_RemoveHook(target);
                }
            }
        }
        if (!g_d3dx_preload_text_w_original) {
            void* target = nullptr;
            if (ReadMemory(vtable + kD3DXFontPreloadTextWSlot, &target, sizeof(target)) && target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target, reinterpret_cast<LPVOID>(&CaptureD3DXPreloadTextW),
                                  &original) == MH_OK) {
                    if (MH_EnableHook(target) == MH_OK) {
                        g_d3dx_preload_text_w_original =
                            reinterpret_cast<D3DXPreloadTextWFunction>(original);
                        ++installed;
                    } else MH_RemoveHook(target);
                }
            }
        }
        if (!g_d3dx_draw_text_a_original) {
            void* target = nullptr;
            if (ReadMemory(vtable + kD3DXFontDrawTextASlot, &target, sizeof(target)) && target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target, reinterpret_cast<LPVOID>(&CaptureD3DXDrawTextA),
                                  &original) == MH_OK) {
                    if (MH_EnableHook(target) == MH_OK) {
                        g_d3dx_draw_text_a_original =
                            reinterpret_cast<D3DXDrawTextAFunction>(original);
                        ++installed;
                    } else MH_RemoveHook(target);
                }
            }
        }
        if (!g_d3dx_draw_text_w_original) {
            void* target = nullptr;
            if (ReadMemory(vtable + kD3DXFontDrawTextWSlot, &target, sizeof(target)) && target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target, reinterpret_cast<LPVOID>(&CaptureD3DXDrawTextW),
                                  &original) == MH_OK) {
                    if (MH_EnableHook(target) == MH_OK) {
                        g_d3dx_draw_text_w_original =
                            reinterpret_cast<D3DXDrawTextWFunction>(original);
                        ++installed;
                    } else MH_RemoveHook(target);
                }
            }
        }
    }
    if (installed > 0) {
        InterlockedExchange(&g_d3dx_text_hook_installed, 1);
        InterlockedIncrement(&g_d3dx_font_objects);
        WriteStatus("d3dx_font_text_hooks_installed",
            "id3dxfont_preloadtexta_slot12_preloadtextw_slot13_drawtexta_slot14_drawtextw_slot15_enabled",
            0, static_cast<std::size_t>(installed));
        RefreshStatusOverlay();
    }
    InterlockedExchange(&g_d3dx_object_hook_lock, 0);
}

HRESULT WINAPI CaptureD3DXCreateFontA(
    void* device, INT height, UINT width, UINT weight, UINT mip_levels,
    BOOL italic, DWORD char_set, DWORD output_precision, DWORD quality,
    DWORD pitch_and_family, LPCSTR face_name, void** font) {
    if (!g_d3dx_create_font_a_original) return E_FAIL;
    const HRESULT result = g_d3dx_create_font_a_original(
        device, height, width, weight, mip_levels, italic, char_set,
        output_precision, quality, pitch_and_family, face_name, font);
    if (SUCCEEDED(result) && font && *font) HookD3DXFontObject(*font);
    return result;
}

HRESULT WINAPI CaptureD3DXCreateFontIndirectA(
    void* device, const D3DXFontDescA* description, void** font) {
    if (!g_d3dx_create_font_indirect_a_original) return E_FAIL;
    const HRESULT result = g_d3dx_create_font_indirect_a_original(device, description, font);
    if (SUCCEEDED(result) && font && *font) HookD3DXFontObject(*font);
    return result;
}

HRESULT WINAPI CaptureD3DXCreateFontW(
    void* device, INT height, UINT width, UINT weight, UINT mip_levels,
    BOOL italic, DWORD char_set, DWORD output_precision, DWORD quality,
    DWORD pitch_and_family, LPCWSTR face_name, void** font) {
    if (!g_d3dx_create_font_w_original) return E_FAIL;
    const HRESULT result = g_d3dx_create_font_w_original(
        device, height, width, weight, mip_levels, italic, char_set,
        output_precision, quality, pitch_and_family, face_name, font);
    if (SUCCEEDED(result) && font && *font) HookD3DXFontObject(*font);
    return result;
}

HRESULT WINAPI CaptureD3DXCreateFontIndirectW(
    void* device, const D3DXFontDescW* description, void** font) {
    if (!g_d3dx_create_font_indirect_w_original) return E_FAIL;
    const HRESULT result = g_d3dx_create_font_indirect_w_original(device, description, font);
    if (SUCCEEDED(result) && font && *font) HookD3DXFontObject(*font);
    return result;
}

INT WINAPI CaptureD3DXDrawTextA(
    void* self, void* sprite, LPCSTR text, INT count,
    LPRECT rect, DWORD format, DWORD color) {
    if (!g_d3dx_draw_text_a_original) return 0;
    InterlockedIncrement(&g_d3dx_draw_calls);
    if (!text || g_gdi_hook_depth != 0)
        return g_d3dx_draw_text_a_original(self, sprite, text, count, rect, format, color);
    const std::size_t length = BoundedAnsiLength(text, count);
    std::wstring wide;
    if (length == 0 || !AnsiToWideText(text, length, wide))
        return g_d3dx_draw_text_a_original(self, sprite, text, count, rect, format, color);
    ++g_gdi_hook_depth;
    std::wstring translated;
    const bool replace = CaptureGdiText(wide.c_str(), wide.size(), true, translated);
    std::string ansi;
    const bool encodable = replace && WideToAnsiText(translated, ansi);
    const INT result = encodable
        ? g_d3dx_draw_text_a_original(self, sprite, ansi.c_str(),
            static_cast<INT>(ansi.size()), rect, format, color)
        : g_d3dx_draw_text_a_original(self, sprite, text, count, rect, format, color);
    if (encodable && result > 0) RecordGdiTextDisplayed(wide.c_str(), wide.size());
    --g_gdi_hook_depth;
    return result;
}

INT WINAPI CaptureD3DXDrawTextW(
    void* self, void* sprite, LPCWSTR text, INT count,
    LPRECT rect, DWORD format, DWORD color) {
    if (!g_d3dx_draw_text_w_original) return 0;
    InterlockedIncrement(&g_d3dx_draw_calls);
    if (!text || g_gdi_hook_depth != 0)
        return g_d3dx_draw_text_w_original(self, sprite, text, count, rect, format, color);
    ++g_gdi_hook_depth;
    const std::size_t length = BoundedWideLength(text, count);
    std::wstring translated;
    const bool replace = length > 0 && CaptureGdiText(text, length, true, translated);
    const INT result = replace
        ? g_d3dx_draw_text_w_original(self, sprite, translated.c_str(),
            static_cast<INT>(translated.size()), rect, format, color)
        : g_d3dx_draw_text_w_original(self, sprite, text, count, rect, format, color);
    if (replace && result > 0) RecordGdiTextDisplayed(text, length);
    --g_gdi_hook_depth;
    return result;
}

void InstallD3DXFontHooks() {
    if (InterlockedCompareExchange(&g_d3dx_install_lock, 1, 0) != 0) return;
    static const int versions[] = {
        43,42,41,40,39,38,37,36,35,34,33,32,31,30,29,28,27,26,25,24
    };
    int installed = 0;
    for (int version : versions) {
        const std::wstring module_name = L"d3dx9_" + std::to_wstring(version) + L".dll";
        HMODULE module = GetModuleHandleW(module_name.c_str());
        if (!module) continue;
        if (!g_d3dx_create_font_a_original) {
            LPVOID target = reinterpret_cast<LPVOID>(GetProcAddress(module, "D3DXCreateFontA"));
            if (target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target, reinterpret_cast<LPVOID>(&CaptureD3DXCreateFontA),
                                  &original) == MH_OK && MH_EnableHook(target) == MH_OK) {
                    g_d3dx_create_font_a_original =
                        reinterpret_cast<D3DXCreateFontAFunction>(original);
                    ++installed;
                } else if (original) MH_RemoveHook(target);
            }
        }
        if (!g_d3dx_create_font_indirect_a_original) {
            LPVOID target = reinterpret_cast<LPVOID>(
                GetProcAddress(module, "D3DXCreateFontIndirectA"));
            if (target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target,
                        reinterpret_cast<LPVOID>(&CaptureD3DXCreateFontIndirectA),
                        &original) == MH_OK && MH_EnableHook(target) == MH_OK) {
                    g_d3dx_create_font_indirect_a_original =
                        reinterpret_cast<D3DXCreateFontIndirectAFunction>(original);
                    ++installed;
                } else if (original) MH_RemoveHook(target);
            }
        }
        if (!g_d3dx_create_font_w_original) {
            LPVOID target = reinterpret_cast<LPVOID>(GetProcAddress(module, "D3DXCreateFontW"));
            if (target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target, reinterpret_cast<LPVOID>(&CaptureD3DXCreateFontW),
                                  &original) == MH_OK && MH_EnableHook(target) == MH_OK) {
                    g_d3dx_create_font_w_original =
                        reinterpret_cast<D3DXCreateFontWFunction>(original);
                    ++installed;
                } else if (original) MH_RemoveHook(target);
            }
        }
        if (!g_d3dx_create_font_indirect_w_original) {
            LPVOID target = reinterpret_cast<LPVOID>(
                GetProcAddress(module, "D3DXCreateFontIndirectW"));
            if (target) {
                LPVOID original = nullptr;
                if (MH_CreateHook(target,
                        reinterpret_cast<LPVOID>(&CaptureD3DXCreateFontIndirectW),
                        &original) == MH_OK && MH_EnableHook(target) == MH_OK) {
                    g_d3dx_create_font_indirect_w_original =
                        reinterpret_cast<D3DXCreateFontIndirectWFunction>(original);
                    ++installed;
                } else if (original) MH_RemoveHook(target);
            }
        }
    }
    if (installed > 0) {
        InterlockedExchange(&g_d3dx_create_hooks_installed, 1);
        InterlockedExchangeAdd(&g_d3dx_factory_hooks, installed);
        WriteStatus("d3dx_font_factory_hooks_installed",
            "d3dxcreatefonta_indirecta_w_and_indirectw_intercepted", 0,
            static_cast<std::size_t>(installed));
    }
    InterlockedExchange(&g_d3dx_install_lock, 0);
}

BOOL WINAPI CaptureTextOutW(HDC dc, int x, int y,
                            LPCWSTR text, int count) {
    if (!g_text_out_original) return FALSE;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0) return g_text_out_original(dc, x, y, text, count);
    ++g_gdi_hook_depth;

    const std::size_t length = BoundedWideLength(text, count);
    std::wstring translated;
    const bool replace = length > 0 &&
        CaptureGdiText(text, length, true, translated);
    const BOOL result = replace
        ? g_text_out_original(dc, x, y, translated.c_str(),
                              static_cast<int>(translated.size()))
        : g_text_out_original(dc, x, y, text, count);
    if (replace && result) RecordGdiTextDisplayed(text, length);
    --g_gdi_hook_depth;
    return result;
}

BOOL WINAPI CaptureTextOutA(HDC dc, int x, int y,
                            LPCSTR text, int count) {
    if (!g_text_out_a_original) return FALSE;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0) return g_text_out_a_original(dc, x, y, text, count);
    ++g_gdi_hook_depth;

    std::wstring wide;
    const bool decoded = count > 0 && AnsiToWideText(
        text, static_cast<std::size_t>(count), wide);
    std::wstring translated;
    const bool replace = decoded &&
        CaptureGdiText(wide.c_str(), wide.size(), true, translated) &&
        g_text_out_original != nullptr;
    const BOOL result = replace
        ? g_text_out_original(dc, x, y, translated.c_str(),
                              static_cast<int>(translated.size()))
        : g_text_out_a_original(dc, x, y, text, count);
    if (replace && result) RecordGdiTextDisplayed(wide.c_str(), wide.size());
    --g_gdi_hook_depth;
    return result;
}

BOOL WINAPI CaptureExtTextOutW(HDC dc, int x, int y, UINT options,
                               const RECT* rect, LPCWSTR text, UINT count,
                               const INT* dx) {
    if (!g_ext_text_out_original) return FALSE;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_ext_text_out_original(dc, x, y, options, rect, text, count, dx);
    ++g_gdi_hook_depth;

    // Glyph-index and two-dimensional PDY draws are not ordinary prose.
    const bool textual = (options & ETO_GLYPH_INDEX) == 0;
    const bool pdy = (options & ETO_PDY) != 0;
    const std::size_t length = count <= kMaxTextChars
        ? static_cast<std::size_t>(count) : 0;
    std::wstring translated;
    bool replace = textual && length > 0 &&
        CaptureGdiText(text, length, !pdy, translated);

    std::vector<INT> translated_dx;
    const INT* draw_dx = dx;
    if (replace && dx != nullptr &&
        !RecalculateWideAdvances(dc, translated, translated_dx)) {
        replace = false;
    }
    if (replace && dx != nullptr) draw_dx = translated_dx.data();

    const BOOL result = replace
        ? g_ext_text_out_original(dc, x, y, options, rect, translated.c_str(),
                                  static_cast<UINT>(translated.size()), draw_dx)
        : g_ext_text_out_original(dc, x, y, options, rect, text, count, dx);
    if (replace && result) RecordGdiTextDisplayed(text, length);
    --g_gdi_hook_depth;
    return result;
}

BOOL WINAPI CaptureExtTextOutA(HDC dc, int x, int y, UINT options,
                               const RECT* rect, LPCSTR text, UINT count,
                               const INT* dx) {
    if (!g_ext_text_out_a_original) return FALSE;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_ext_text_out_a_original(dc, x, y, options, rect, text, count, dx);
    ++g_gdi_hook_depth;

    const bool textual = (options & ETO_GLYPH_INDEX) == 0;
    const bool pdy = (options & ETO_PDY) != 0;
    std::wstring wide;
    const bool decoded = textual && count > 0 && count <= kMaxTextChars &&
        AnsiToWideText(text, static_cast<std::size_t>(count), wide);
    std::wstring translated;
    bool replace = decoded && g_ext_text_out_original != nullptr &&
        CaptureGdiText(wide.c_str(), wide.size(), !pdy, translated);
    std::vector<INT> translated_dx;
    const INT* draw_dx = dx;
    if (replace && dx != nullptr &&
        !RecalculateWideAdvances(dc, translated, translated_dx)) {
        replace = false;
    }
    if (replace && dx != nullptr) draw_dx = translated_dx.data();

    const BOOL result = replace
        ? g_ext_text_out_original(dc, x, y, options, rect, translated.c_str(),
                                  static_cast<UINT>(translated.size()), draw_dx)
        : g_ext_text_out_a_original(dc, x, y, options, rect, text, count, dx);
    if (replace && result) RecordGdiTextDisplayed(wide.c_str(), wide.size());
    --g_gdi_hook_depth;
    return result;
}

int WINAPI CaptureDrawTextW(HDC dc, LPCWSTR text, int count,
                            LPRECT rect, UINT format) {
    if (!g_draw_text_w_original) return 0;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_draw_text_w_original(dc, text, count, rect, format);
    ++g_gdi_hook_depth;

    const std::size_t length = BoundedWideLength(text, count);
    std::wstring translated;
    const bool replace = length > 0 &&
        CaptureGdiText(text, length, true, translated);
    std::vector<wchar_t> buffer;
    int result = 0;
    if (replace) {
        const std::size_t extra = (format & DT_MODIFYSTRING) != 0 ? 5 : 1;
        buffer.assign(translated.begin(), translated.end());
        buffer.resize(translated.size() + extra, L'\\0');
        result = g_draw_text_w_original(dc, buffer.data(),
            static_cast<int>(translated.size()), rect, format);
        if (result > 0 && (format & DT_CALCRECT) == 0) RecordGdiTextDisplayed(text, length);
    } else {
        result = g_draw_text_w_original(dc, text, count, rect, format);
    }
    --g_gdi_hook_depth;
    return result;
}

int WINAPI CaptureDrawTextA(HDC dc, LPCSTR text, int count,
                            LPRECT rect, UINT format) {
    if (!g_draw_text_a_original) return 0;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_draw_text_a_original(dc, text, count, rect, format);
    ++g_gdi_hook_depth;

    std::wstring wide;
    const std::size_t length = BoundedAnsiLength(text, count);
    const bool decoded = length > 0 && AnsiToWideText(text, length, wide);
    std::wstring translated;
    const bool replace = decoded && g_draw_text_w_original != nullptr &&
        CaptureGdiText(wide.c_str(), wide.size(), true, translated);
    std::vector<wchar_t> buffer;
    int result = 0;
    if (replace) {
        const std::size_t extra = (format & DT_MODIFYSTRING) != 0 ? 5 : 1;
        buffer.assign(translated.begin(), translated.end());
        buffer.resize(translated.size() + extra, L'\\0');
        result = g_draw_text_w_original(dc, buffer.data(),
            static_cast<int>(translated.size()), rect, format);
        if (result > 0 && (format & DT_CALCRECT) == 0) RecordGdiTextDisplayed(wide.c_str(), wide.size());
    } else {
        result = g_draw_text_a_original(dc, text, count, rect, format);
    }
    --g_gdi_hook_depth;
    return result;
}

int WINAPI CaptureDrawTextExW(HDC dc, LPWSTR text, int count,
                              LPRECT rect, UINT format,
                              LPDRAWTEXTPARAMS params) {
    if (!g_draw_text_ex_w_original) return 0;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_draw_text_ex_w_original(dc, text, count, rect, format, params);
    ++g_gdi_hook_depth;

    const std::size_t length = BoundedWideLength(text, count);
    std::wstring translated;
    const bool replace = length > 0 &&
        CaptureGdiText(text, length, true, translated);
    std::vector<wchar_t> buffer;
    int result = 0;
    if (replace) {
        const std::size_t extra = (format & DT_MODIFYSTRING) != 0 ? 5 : 1;
        buffer.assign(translated.begin(), translated.end());
        buffer.resize(translated.size() + extra, L'\\0');
        result = g_draw_text_ex_w_original(dc, buffer.data(),
            static_cast<int>(translated.size()), rect, format, params);
        if (result > 0 && (format & DT_CALCRECT) == 0) RecordGdiTextDisplayed(text, length);
    } else {
        result = g_draw_text_ex_w_original(dc, text, count, rect, format, params);
    }
    --g_gdi_hook_depth;
    return result;
}

int WINAPI CaptureDrawTextExA(HDC dc, LPSTR text, int count,
                              LPRECT rect, UINT format,
                              LPDRAWTEXTPARAMS params) {
    if (!g_draw_text_ex_a_original) return 0;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_draw_text_ex_a_original(dc, text, count, rect, format, params);
    ++g_gdi_hook_depth;

    std::wstring wide;
    const std::size_t length = BoundedAnsiLength(text, count);
    const bool decoded = length > 0 && AnsiToWideText(text, length, wide);
    std::wstring translated;
    const bool replace = decoded && g_draw_text_ex_w_original != nullptr &&
        CaptureGdiText(wide.c_str(), wide.size(), true, translated);
    std::vector<wchar_t> buffer;
    int result = 0;
    if (replace) {
        const std::size_t extra = (format & DT_MODIFYSTRING) != 0 ? 5 : 1;
        buffer.assign(translated.begin(), translated.end());
        buffer.resize(translated.size() + extra, L'\\0');
        result = g_draw_text_ex_w_original(dc, buffer.data(),
            static_cast<int>(translated.size()), rect, format, params);
        if (result > 0 && (format & DT_CALCRECT) == 0) RecordGdiTextDisplayed(wide.c_str(), wide.size());
    } else {
        result = g_draw_text_ex_a_original(dc, text, count, rect, format, params);
    }
    --g_gdi_hook_depth;
    return result;
}

LONG WINAPI CaptureTabbedTextOutW(HDC dc, int x, int y, LPCWSTR text,
                                  int count, int tabStopCount,
                                  const INT* tabStops, int tabOrigin) {
    if (!g_tabbed_text_out_w_original) return 0;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_tabbed_text_out_w_original(
            dc, x, y, text, count, tabStopCount, tabStops, tabOrigin);
    ++g_gdi_hook_depth;

    const std::size_t length = BoundedWideLength(text, count);
    std::wstring translated;
    const bool replace = length > 0 &&
        CaptureGdiText(text, length, true, translated);
    const LONG result = replace
        ? g_tabbed_text_out_w_original(dc, x, y, translated.c_str(),
              static_cast<int>(translated.size()), tabStopCount, tabStops, tabOrigin)
        : g_tabbed_text_out_w_original(
              dc, x, y, text, count, tabStopCount, tabStops, tabOrigin);
    if (replace && result != GDI_ERROR) RecordGdiTextDisplayed(text, length);
    --g_gdi_hook_depth;
    return result;
}

LONG WINAPI CaptureTabbedTextOutA(HDC dc, int x, int y, LPCSTR text,
                                  int count, int tabStopCount,
                                  const INT* tabStops, int tabOrigin) {
    if (!g_tabbed_text_out_a_original) return 0;
    if (IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0)
        return g_tabbed_text_out_a_original(
            dc, x, y, text, count, tabStopCount, tabStops, tabOrigin);
    ++g_gdi_hook_depth;

    std::wstring wide;
    const std::size_t length = BoundedAnsiLength(text, count);
    const bool decoded = length > 0 && AnsiToWideText(text, length, wide);
    std::wstring translated;
    const bool replace = decoded && g_tabbed_text_out_w_original != nullptr &&
        CaptureGdiText(wide.c_str(), wide.size(), true, translated);
    const LONG result = replace
        ? g_tabbed_text_out_w_original(dc, x, y, translated.c_str(),
              static_cast<int>(translated.size()), tabStopCount, tabStops, tabOrigin)
        : g_tabbed_text_out_a_original(
              dc, x, y, text, count, tabStopCount, tabStops, tabOrigin);
    if (replace && result != GDI_ERROR) RecordGdiTextDisplayed(wide.c_str(), wide.size());
    --g_gdi_hook_depth;
    return result;
}

bool InstallGdiExport(HMODULE module, const char* name,
                      LPVOID detour, LPVOID* original) {
    if (!module || !name || !detour || !original) return false;
    const auto target = reinterpret_cast<LPVOID>(GetProcAddress(module, name));
    if (!target) return false;
    if (MH_CreateHook(target, detour, original) != MH_OK) return false;
    if (MH_EnableHook(target) != MH_OK) {
        MH_RemoveHook(target);
        *original = nullptr;
        return false;
    }
    return true;
}


using SelectionItemCtorFunction = void(__thiscall*)(void*);
using SelectionItemCopyCtorFunction = void(__thiscall*)(void*, const void*);
using SelectionItemDtorFunction = void(__thiscall*)(void*);
using MsvcWStringAssignFunction = MsvcWString32*(__thiscall*)(
    MsvcWString32*, const MsvcWString32*, int, int);

SelectionItemCtorFunction g_original_selection_item_ctor = nullptr;
SelectionItemCopyCtorFunction g_original_selection_item_copy_ctor = nullptr;
SelectionItemDtorFunction g_original_selection_item_dtor = nullptr;
MsvcWStringAssignFunction g_original_msvc_wstring_assign_substr = nullptr;

std::mutex g_selection_item_slots_mutex;
std::unordered_set<std::uintptr_t> g_selection_item_text_slots;
std::atomic<std::uint32_t> g_selection_item_text_seen{0};
std::atomic<std::uint32_t> g_selection_item_text_translated{0};
std::atomic<std::uint32_t> g_selection_item_text_timeouts{0};
thread_local unsigned g_selection_item_assign_depth = 0;
std::atomic<bool> g_selection_item_hooks_ready{false};

void PublishSelectionItemCounters() {
    SetStatusOverlaySelectionCounters(
        g_selection_item_text_seen.load(std::memory_order_relaxed),
        g_selection_item_text_translated.load(std::memory_order_relaxed),
        g_selection_item_text_timeouts.load(std::memory_order_relaxed),
        g_selection_item_hooks_ready.load(std::memory_order_acquire));
}


void RegisterSelectionItemTextSlots(void* item) {
    if (!item) return;
    const auto base = reinterpret_cast<std::uintptr_t>(item);
    std::lock_guard<std::mutex> lock(g_selection_item_slots_mutex);
    // +0x260 is base_file and +0x278 is filter_file: resource paths.
    // Only +0x290 contains the visible choice label that belongs in OPUS.
    g_selection_item_text_slots.insert(base + 0x290);
}

void UnregisterSelectionItemTextSlots(void* item) {
    if (!item) return;
    const auto base = reinterpret_cast<std::uintptr_t>(item);
    std::lock_guard<std::mutex> lock(g_selection_item_slots_mutex);
    g_selection_item_text_slots.erase(base + 0x290);
}

bool IsSelectionItemTextSlot(const MsvcWString32* value) {
    const auto address = reinterpret_cast<std::uintptr_t>(value);
    std::lock_guard<std::mutex> lock(g_selection_item_slots_mutex);
    return g_selection_item_text_slots.find(address) != g_selection_item_text_slots.end();
}

static_assert(sizeof(void*) == 4, "SIGLUS native hook must be built for x86");
static_assert(sizeof(wchar_t) == 2, "SIGLUS engine requires UTF-16 wchar_t");
static_assert(sizeof(MsvcWString32) == 24, "Unexpected MSVC wstring layout");

class TemporaryMsvcWString32 {
public:
    explicit TemporaryMsvcWString32(const std::wstring& text) {
        auto* raw = reinterpret_cast<std::uint8_t*>(&value_);
        const auto size = static_cast<std::uint32_t>(text.size());
        std::memset(raw, 0, sizeof(value_));
        if (text.size() < 8) {
            if (!text.empty()) {
                std::memcpy(raw, text.data(), text.size() * sizeof(wchar_t));
            }
            const wchar_t zero = L'\0';
            std::memcpy(raw + text.size() * sizeof(wchar_t), &zero, sizeof(zero));
            const std::uint32_t capacity = 7;
            std::memcpy(raw + 16, &size, sizeof(size));
            std::memcpy(raw + 20, &capacity, sizeof(capacity));
        } else {
            heap_.reset(new wchar_t[text.size() + 1]);
            std::memcpy(heap_.get(), text.data(), text.size() * sizeof(wchar_t));
            heap_[text.size()] = L'\0';
            wchar_t* pointer = heap_.get();
            const std::uint32_t capacity = size;
            std::memcpy(raw, &pointer, sizeof(pointer));
            std::memcpy(raw + 16, &size, sizeof(size));
            std::memcpy(raw + 20, &capacity, sizeof(capacity));
        }
    }

    const MsvcWString32* get() const noexcept { return &value_; }

private:
    MsvcWString32 value_{};
    std::unique_ptr<wchar_t[]> heap_;
};

bool ReadMsvcWString32Slice(const MsvcWString32* source, int start, int count,
                            std::wstring& result) {
    std::wstring full;
    if (!source || !ReadMsvcWString32(source, full)) return false;
    const auto begin = static_cast<std::size_t>(std::max(0, start));
    if (begin > full.size()) return false;
    const auto available = full.size() - begin;
    const auto length = count < 0
        ? available
        : std::min<std::size_t>(available, static_cast<std::size_t>(count));
    result.assign(full, begin, length);
    return true;
}

bool HasSelectionText(const std::wstring& text) {
    if (text.empty() || text.size() > 4096) return false;

    // Remove engine control tokens only from the detection copy. OPUS receives
    // the exact original label so formatting and placeholders are preserved.
    std::wstring visible;
    visible.reserve(text.size());
    for (std::size_t i = 0; i < text.size(); ++i) {
        const wchar_t ch = text[i];
        if (ch == L'\\') {
            ++i;
            while (i < text.size() &&
                   ((text[i] >= L'a' && text[i] <= L'z') ||
                    (text[i] >= L'A' && text[i] <= L'Z'))) {
                ++i;
            }
            if (i < text.size() && text[i] == L'[') {
                while (i < text.size() && text[i] != L']') ++i;
            }
            continue;
        }
        if (ch == L'{' || ch == L'<') {
            const wchar_t close = ch == L'{' ? L'}' : L'>';
            while (i < text.size() && text[i] != close) ++i;
            continue;
        }
        visible.push_back(ch);
    }

    return std::any_of(visible.begin(), visible.end(),
        [](wchar_t ch) {
            return !std::iswspace(static_cast<wint_t>(ch));
        });
}

bool WaitForSelectionItemTranslation(const std::wstring& source,
                                     std::wstring& translated,
                                     DWORD timeout_ms) {
    const ULONGLONG deadline = GetTickCount64() + timeout_ms;
    do {
        if (g_live.TryGetForRender(source.c_str(), source.size(), translated)) {
            return !translated.empty() && translated != source;
        }
        if (!g_live.IsPending(source.c_str(), source.size())) return false;
        Sleep(5);
    } while (GetTickCount64() < deadline);
    return g_live.TryGetForRender(source.c_str(), source.size(), translated) &&
           !translated.empty() && translated != source;
}

void __fastcall CaptureSelectionItemCtor(void* self, void* /*edx*/) {
    try { RegisterSelectionItemTextSlots(self); } catch (...) {}
    if (g_original_selection_item_ctor) g_original_selection_item_ctor(self);
}

void __fastcall CaptureSelectionItemCopyCtor(void* self, void* /*edx*/,
                                              const void* source) {
    try { RegisterSelectionItemTextSlots(self); } catch (...) {}
    if (g_original_selection_item_copy_ctor) {
        g_original_selection_item_copy_ctor(self, source);
    }
}

void __fastcall CaptureSelectionItemDtor(void* self, void* /*edx*/) {
    try { UnregisterSelectionItemTextSlots(self); } catch (...) {}
    if (g_original_selection_item_dtor) g_original_selection_item_dtor(self);
}

MsvcWString32* __fastcall CaptureMsvcWStringAssign(
    MsvcWString32* self, void* /*edx*/, const MsvcWString32* source,
    int start, int count) {
    if (!g_original_msvc_wstring_assign_substr) return self;
    if (g_selection_item_assign_depth != 0 || !IsSelectionItemTextSlot(self)) {
        return g_original_msvc_wstring_assign_substr(self, source, start, count);
    }

    try {
        std::wstring original;
        if (!ReadMsvcWString32Slice(source, start, count, original) ||
            original.empty() || original.size() > 4096 ||
            !HasSelectionText(original) ||
            g_live.IsKnownTranslation(original.c_str(), original.size())) {
            return g_original_msvc_wstring_assign_substr(self, source, start, count);
        }

        g_selection_item_text_seen.fetch_add(1, std::memory_order_relaxed);
        RecordSelectionSourceSeen(original);
        PublishSelectionItemCounters();

        std::wstring translated;
        bool ready = g_live.TryGetForRender(
            original.c_str(), original.size(), translated);
        if (!ready) {
            const auto sequence = static_cast<std::uint32_t>(
                InterlockedIncrement(&g_sequence));
            // SubmitPriority may return false when an identical option is
            // already queued by another item. Wait on that shared request too.
            g_live.SubmitPriority(sequence, TextRole::ui,
                                  original.c_str(), original.size());
            // The native item is still being built, before it is visible.
            ready = WaitForSelectionItemTranslation(original, translated, 3000);
        }

        if (!ready || translated.empty() || translated == original) {
            g_selection_item_text_timeouts.fetch_add(1, std::memory_order_relaxed);
            PublishSelectionItemCounters();
            return g_original_msvc_wstring_assign_substr(self, source, start, count);
        }

        TemporaryMsvcWString32 translated_source(translated);
        struct DepthGuard {
            DepthGuard() { ++g_selection_item_assign_depth; }
            ~DepthGuard() { --g_selection_item_assign_depth; }
        } depth_guard;
        auto* result = g_original_msvc_wstring_assign_substr(
            self, translated_source.get(), 0, -1);
        g_selection_item_text_translated.fetch_add(1, std::memory_order_relaxed);
        RecordSelectionTranslationDisplayed(original, translated);
        PublishSelectionItemCounters();
        return result;
    } catch (...) {
        // A diagnostic/translation failure must never prevent the engine
        // from constructing its original choice item.
        return g_original_msvc_wstring_assign_substr(self, source, start, count);
    }
}

void InstallSelectionItemHooks(
    const std::vector<ia::siglus_live::CodeRange>& executable_ranges) {
    static std::once_flag once;
    std::call_once(once, [&]() {
        const auto scan = ia::siglus_live::FindSelectionHookTargets(executable_ranges);
        if (!scan.complete()) {
            g_selection_item_hooks_ready.store(false, std::memory_order_release);
            PublishSelectionItemCounters();
            OutputDebugStringA("SELBTN_RUNTIME_HOOKS_UNAVAILABLE\n");
            WriteStatus("selbtn_runtime_hooks_unavailable",
                        "unique_item_ctor_copy_dtor_and_wstring_signatures_not_found_in_executable_sections",
                        0, 0);
            return;
        }

        const auto create = [](void* target, void* detour, void** original) {
            if (MH_CreateHook(target, detour, original) != MH_OK) return false;
            if (MH_EnableHook(target) != MH_OK) {
                MH_RemoveHook(target);
                *original = nullptr;
                return false;
            }
            return true;
        };
        const auto remove = [](void* target, bool installed, void** original) {
            if (!installed) return;
            MH_DisableHook(target);
            MH_RemoveHook(target);
            *original = nullptr;
        };

        void* ctor_target = reinterpret_cast<void*>(scan.item_ctor);
        void* copy_target = reinterpret_cast<void*>(scan.item_copy_ctor);
        void* dtor_target = reinterpret_cast<void*>(scan.item_dtor);
        void* assign_target = reinterpret_cast<void*>(scan.wstring_assign_substr);

        const bool ctor_ok = create(
            ctor_target, reinterpret_cast<void*>(&CaptureSelectionItemCtor),
            reinterpret_cast<void**>(&g_original_selection_item_ctor));
        const bool copy_ok = ctor_ok && create(
            copy_target, reinterpret_cast<void*>(&CaptureSelectionItemCopyCtor),
            reinterpret_cast<void**>(&g_original_selection_item_copy_ctor));
        const bool dtor_ok = copy_ok && create(
            dtor_target, reinterpret_cast<void*>(&CaptureSelectionItemDtor),
            reinterpret_cast<void**>(&g_original_selection_item_dtor));
        const bool assign_ok = dtor_ok && create(
            assign_target, reinterpret_cast<void*>(&CaptureMsvcWStringAssign),
            reinterpret_cast<void**>(&g_original_msvc_wstring_assign_substr));

        const bool ready = ctor_ok && copy_ok && dtor_ok && assign_ok;
        if (!ready) {
            // All four hooks are one contract. Never leave a partial SELBTN
            // interceptor active if one target could not be installed.
            remove(assign_target, assign_ok,
                   reinterpret_cast<void**>(&g_original_msvc_wstring_assign_substr));
            remove(dtor_target, dtor_ok,
                   reinterpret_cast<void**>(&g_original_selection_item_dtor));
            remove(copy_target, copy_ok,
                   reinterpret_cast<void**>(&g_original_selection_item_copy_ctor));
            remove(ctor_target, ctor_ok,
                   reinterpret_cast<void**>(&g_original_selection_item_ctor));
        }

        g_selection_item_hooks_ready.store(ready, std::memory_order_release);
        PublishSelectionItemCounters();
        OutputDebugStringA(ready
            ? "SELBTN_RUNTIME_HOOKS_READY\n"
            : "SELBTN_RUNTIME_HOOKS_UNAVAILABLE\n");
        WriteStatus(ready ? "selbtn_runtime_hooks_ready"
                          : "selbtn_runtime_hooks_unavailable",
                    ready ? "registered_visible_label_290_shared_opus_queue"
                          : "unique_signature_or_minhook_install_failed",
                    0, 0);
    });
}
void InstallGdiTextHooks() {
    HMODULE gdi = GetModuleHandleW(L"gdi32.dll");
    if (!gdi) gdi = LoadLibraryW(L"gdi32.dll");
    HMODULE user = GetModuleHandleW(L"user32.dll");
    if (!user) user = LoadLibraryW(L"user32.dll");
    if (!gdi || !user) {
        WriteStatus("ui_text_hook_unavailable", "gdi32_or_user32_not_loaded", 0, 0);
        return;
    }

    int installed = 0;
    installed += InstallGdiExport(gdi, "TextOutW",
        reinterpret_cast<LPVOID>(&CaptureTextOutW),
        reinterpret_cast<LPVOID*>(&g_text_out_original));
    installed += InstallGdiExport(gdi, "TextOutA",
        reinterpret_cast<LPVOID>(&CaptureTextOutA),
        reinterpret_cast<LPVOID*>(&g_text_out_a_original));
    installed += InstallGdiExport(gdi, "ExtTextOutW",
        reinterpret_cast<LPVOID>(&CaptureExtTextOutW),
        reinterpret_cast<LPVOID*>(&g_ext_text_out_original));
    installed += InstallGdiExport(gdi, "ExtTextOutA",
        reinterpret_cast<LPVOID>(&CaptureExtTextOutA),
        reinterpret_cast<LPVOID*>(&g_ext_text_out_a_original));

    installed += InstallGdiExport(user, "DrawTextW",
        reinterpret_cast<LPVOID>(&CaptureDrawTextW),
        reinterpret_cast<LPVOID*>(&g_draw_text_w_original));
    installed += InstallGdiExport(user, "DrawTextA",
        reinterpret_cast<LPVOID>(&CaptureDrawTextA),
        reinterpret_cast<LPVOID*>(&g_draw_text_a_original));
    installed += InstallGdiExport(user, "DrawTextExW",
        reinterpret_cast<LPVOID>(&CaptureDrawTextExW),
        reinterpret_cast<LPVOID*>(&g_draw_text_ex_w_original));
    installed += InstallGdiExport(user, "DrawTextExA",
        reinterpret_cast<LPVOID>(&CaptureDrawTextExA),
        reinterpret_cast<LPVOID*>(&g_draw_text_ex_a_original));

    bool tabbed = InstallGdiExport(user, "TabbedTextOutW",
        reinterpret_cast<LPVOID>(&CaptureTabbedTextOutW),
        reinterpret_cast<LPVOID*>(&g_tabbed_text_out_w_original));
    if (!tabbed) {
        tabbed = InstallGdiExport(gdi, "TabbedTextOutW",
            reinterpret_cast<LPVOID>(&CaptureTabbedTextOutW),
            reinterpret_cast<LPVOID*>(&g_tabbed_text_out_w_original));
    }
    installed += tabbed ? 1 : 0;
    tabbed = InstallGdiExport(user, "TabbedTextOutA",
        reinterpret_cast<LPVOID>(&CaptureTabbedTextOutA),
        reinterpret_cast<LPVOID*>(&g_tabbed_text_out_a_original));
    if (!tabbed) {
        tabbed = InstallGdiExport(gdi, "TabbedTextOutA",
            reinterpret_cast<LPVOID>(&CaptureTabbedTextOutA),
            reinterpret_cast<LPVOID*>(&g_tabbed_text_out_a_original));
    }
    installed += tabbed ? 1 : 0;

    if (installed > 0) {
        InterlockedExchange(&g_gdi_text_hook_installed, 1);
        WriteStatus("ui_text_hooks_installed",
            "textout_exttextout_drawtext_drawtextex_and_tabbedtextout_ansi_unicode",
            0, static_cast<std::size_t>(installed));
    } else {
        WriteStatus("ui_text_hook_unavailable",
            "no_supported_gdi_or_user32_text_export_was_hooked", 0, 0);
    }
}

bool RegisterPrivateGameFont() {
    wchar_t executable[MAX_PATH]{};
    const DWORD length = GetModuleFileNameW(nullptr, executable, MAX_PATH);
    if (length == 0 || length >= MAX_PATH) {
        WriteStatus("font_private_unavailable", "game_executable_path_unavailable", 0, 0);
        return false;
    }

    std::wstring game_root(executable, length);
    const auto separator = game_root.find_last_of(L"\\/");
    if (separator == std::wstring::npos) {
        WriteStatus("font_private_unavailable", "game_executable_directory_unavailable", 0, 0);
        return false;
    }
    game_root.resize(separator + 1);

    HMODULE gdi = GetModuleHandleW(L"gdi32.dll");
    if (!gdi) gdi = LoadLibraryW(L"gdi32.dll");
    if (!gdi) {
        WriteStatus("font_private_unavailable", "gdi32_unavailable", 0, 0);
        return false;
    }

    using AddFontResourceExWFunction = int (WINAPI*)(LPCWSTR, DWORD, PVOID);
    const auto add_font = reinterpret_cast<AddFontResourceExWFunction>(
        GetProcAddress(gdi, "AddFontResourceExW"));
    if (!add_font) {
        WriteStatus("font_private_unavailable", "addfontresourceexw_unavailable", 0, 0);
        return false;
    }

    const std::vector<std::wstring> candidates = {
        game_root + L"dat\\KosugiMaru-Regular-RSP.ttf",
        game_root + L"dat\\KosugiMaru-Regular.ttf"
    };
    for (const auto& path : candidates) {
        const DWORD attributes = GetFileAttributesW(path.c_str());
        if (attributes == INVALID_FILE_ATTRIBUTES ||
            (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0) {
            continue;
        }
        if (add_font(path.c_str(), FR_PRIVATE, nullptr) > 0) {
            WriteStatus("font_registered_private",
                "kosugi_maru_rsp_loaded_from_game_dat_with_fr_private", 0, 0);
            return true;
        }
    }

    WriteStatus("font_private_unavailable",
        "kosugi_maru_rsp_not_found_or_private_registration_failed", 0, 0);
    return false;
}

DWORD WINAPI InstallThread(void*) {
    if (!OpenDiagnosticLog()) {
        SignalLauncherReady();
        return 0;
    }

    const auto init = MH_Initialize();
    if (init != MH_OK) {
        WriteStatus("off", "minhook_initialize_failed", 0, 0);
        SignalLauncherReady();
        return 0;
    }
    InstallD3DXFontHooks();
    LoadPckPatchCounters();
    if (InterlockedCompareExchange(&g_pck_patched_strings, 0, 0) > 0) {
        WriteStatus("selbtn_pck_prepared", "reversible_scene_pck_patch",
            static_cast<std::size_t>(InterlockedCompareExchange(&g_pck_patched_scenes, 0, 0)),
            static_cast<std::size_t>(InterlockedCompareExchange(&g_pck_patched_strings, 0, 0)));
    }

    ia::siglus_live::StartStatusOverlay();
    ia::siglus_live::SetStatusOverlayHook(false, false);
    ia::siglus_live::SetStatusOverlayWorker(false);
    HANDLE overlay_stats = CreateThread(nullptr, 0, OverlayStatsThread, nullptr, 0, nullptr);
    if (overlay_stats) CloseHandle(overlay_stats);

    // The game already ships this font in dat/. Register it privately in
    // this process before the engine initializes its text renderer.
    RegisterPrivateGameFont();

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

    WriteStatus("signature_verified", "starting_worker_and_installing_capture_hook",
                g_scan.add_msg_rva, g_scan.callers.size());

    HANDLE writer = CreateThread(nullptr, 0, WriterThread, nullptr, 0, nullptr);
    if (!writer) {
        WriteStatus("off", "diagnostic_writer_unavailable",
                    g_scan.add_msg_rva, g_scan.callers.size());
        SignalLauncherReady();
        return 0;
    }
    CloseHandle(writer);

    const bool worker_started = g_live.Start();
    if (worker_started) {
        SignalLauncherWorkerStarted();
        WriteStatus("worker_starting", "private_pipe_and_warm_cache_initializing",
                    g_scan.add_msg_rva, g_scan.callers.size());
    } else {
        WriteStatus("capture_only", "live_worker_not_configured_or_start_failed",
                    g_scan.add_msg_rva, g_scan.callers.size());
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

    // This high-level text-object renderer receives a context object whose
    // +0x44 field points to the MSVC std::wstring being drawn. GDI TextOutW /
    // ExtTextOutW hooks below provide a fallback for other engine builds.
    g_text_render_scan = ia::siglus_live::FindTextRender(ranges);
    if (g_text_render_scan.ok) {
        auto text_target = reinterpret_cast<void*>(
            g_image_base + g_text_render_scan.text_render_rva);
        LPVOID text_original = nullptr;
        if (MH_CreateHook(text_target,
                          reinterpret_cast<void*>(&CaptureTextRender),
                          &text_original) == MH_OK) {
            g_text_render_original =
                reinterpret_cast<TextRenderFunction>(text_original);
            if (MH_EnableHook(text_target) == MH_OK) {
                InterlockedExchange(&g_text_render_hook_installed, 1);
                WriteStatus("text_render_hook_installed",
                    "async_selection_and_map_text_rendering_enabled",
                    g_text_render_scan.text_render_rva, 0);
            } else {
                MH_RemoveHook(text_target);
                g_text_render_original = nullptr;
                WriteStatus("text_render_hook_failed",
                    "minhook_text_render_enable_failed",
                    g_text_render_scan.text_render_rva, 0);
            }
        } else {
            WriteStatus("text_render_hook_failed",
                "minhook_text_render_create_failed",
                g_text_render_scan.text_render_rva, 0);
        }
    } else {
        WriteStatus("text_render_signature_unavailable",
            g_text_render_scan.reason, g_scan.add_msg_rva,
            g_scan.callers.size());
    }

    InstallGdiTextHooks();
    InstallSelectionItemHooks(ranges);
    InstallD3DXFontHooks();
    InterlockedExchange(&g_hook_installed, 1);
    RefreshStatusOverlay();
    SignalLauncherInstalled();
    bool worker_ready = false;
    if (worker_started) {
        worker_ready = g_live.WaitReady(15000);
        if (worker_ready) SignalLauncherWorkerReady();
        WriteStatus(worker_ready ? "worker_ready" : "worker_warming",
                    worker_ready ? "persistent_cache_loaded_and_pipe_connected"
                                 : "worker_not_ready_within_15s",
                    g_scan.add_msg_rva, g_scan.callers.size());
    }

    const bool ui_text_hook =
        InterlockedCompareExchange(&g_text_render_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_gdi_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_d3dx_text_hook_installed, 0, 0) != 0;
    WriteStatus("installed",
        ui_text_hook
            ? "addmsg_and_async_ui_render_gdi_or_d3dx_font_fallback_f10_panel"
            : "addmsg_live_translation_wait_f10_panel_all_ui_text_hooks_unavailable",
        g_scan.add_msg_rva, g_scan.callers.size());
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
