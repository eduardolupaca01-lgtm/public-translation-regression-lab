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
#include <unordered_map>
#include <utility>
#include <vector>

#if !defined(_M_IX86)
#error SIGLUS LIVE RA01 currently supports 32-bit SiglusEngine only.
#endif

namespace {

constexpr std::size_t kMaxTextChars = 2048;
constexpr DWORD kSelbtnTranslationWaitMs = 6000;
// Rewrite's verified glyph-layout renderer allocates 36 GCP slots.
constexpr std::size_t kRewriteGlyphRendererMaxChars = 36;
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
using GlyphTextRendererFunction = HRESULT(__thiscall*)(
    void*, void*, const void*, int, DWORD, DWORD, DWORD, DWORD, DWORD);
using SelbtnBuilderFunction = std::uintptr_t(__thiscall*)(
    void*, const void*, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD,
    DWORD, DWORD, DWORD, DWORD, DWORD);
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
using GetCharacterPlacementWFunction = DWORD(WINAPI*)(
    HDC, LPCWSTR, int, int, LPGCP_RESULTSW, DWORD);
using GetCharacterPlacementAFunction = DWORD(WINAPI*)(
    HDC, LPCSTR, int, int, LPGCP_RESULTSA, DWORD);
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
using ScriptStringAnalyseFunction = HRESULT(WINAPI*)(
    HDC, LPCWSTR, int, int, int, DWORD, int, void*, void*, int*,
    void*, const BYTE*, void**);
using ScriptStringOutFunction = HRESULT(WINAPI*)(
    void*, int, int, UINT, const RECT*, int, int, BOOL);
using ScriptStringFreeFunction = HRESULT(WINAPI*)(void**);

std::uintptr_t g_image_base = 0;
ia::siglus_live::ScanResult g_scan;
ia::siglus_live::TextRenderScanResult g_text_render_scan;
ia::siglus_live::GlyphTextRenderScanResult g_glyph_text_render_scan;
ia::siglus_live::SelbtnBuilderScanResult g_selbtn_builder_scan;
AddMsgFunction g_original = nullptr;
TextRenderFunction g_text_render_original = nullptr;
GlyphTextRendererFunction g_glyph_text_renderer_original = nullptr;
SelbtnBuilderFunction g_selbtn_builder_original = nullptr;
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
GetCharacterPlacementWFunction g_get_character_placement_w_original = nullptr;
GetCharacterPlacementAFunction g_get_character_placement_a_original = nullptr;
D3DXCreateFontAFunction g_d3dx_create_font_a_original = nullptr;
D3DXCreateFontIndirectAFunction g_d3dx_create_font_indirect_a_original = nullptr;
D3DXPreloadTextAFunction g_d3dx_preload_text_a_original = nullptr;
D3DXPreloadTextWFunction g_d3dx_preload_text_w_original = nullptr;
D3DXDrawTextAFunction g_d3dx_draw_text_a_original = nullptr;
D3DXCreateFontWFunction g_d3dx_create_font_w_original = nullptr;
D3DXCreateFontIndirectWFunction g_d3dx_create_font_indirect_w_original = nullptr;
D3DXDrawTextWFunction g_d3dx_draw_text_w_original = nullptr;
ScriptStringAnalyseFunction g_script_string_analyse_original = nullptr;
ScriptStringOutFunction g_script_string_out_original = nullptr;
ScriptStringFreeFunction g_script_string_free_original = nullptr;
struct UniscribeRenderEvent {
    std::wstring source;
    bool translated = false;
    bool displayed = false;
};
SRWLOCK g_uniscribe_event_lock = SRWLOCK_INIT;
std::unordered_map<void*, UniscribeRenderEvent> g_uniscribe_events;
volatile LONG g_uniscribe_install_lock = 0;
volatile LONG g_uniscribe_text_hook_installed = 0;
volatile LONG g_gcp_text_hook_installed = 0;
volatile LONG g_gcp_calls = 0;
volatile LONG g_selbtn_displayed_once[2] = {0, 0};
volatile LONG g_selbtn_seen_once[2] = {0, 0};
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
volatile LONG g_choice_seen_likes = 0;
volatile LONG g_choice_seen_dislikes = 0;
volatile LONG g_choice_displayed_likes = 0;
volatile LONG g_choice_displayed_dislikes = 0;
thread_local unsigned g_gdi_hook_depth = 0;
void InstallD3DXFontHooks();
void InstallUniscribeTextHooks();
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
volatile LONG g_glyph_text_renderer_hook_installed = 0;
volatile LONG g_selbtn_builder_hook_installed = 0;
volatile LONG g_selbtn_builder_calls = 0;
volatile LONG g_selbtn_builder_unreadable_reported = 0;
volatile LONG g_glyph_text_renderer_calls = 0;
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


void RefreshStatusOverlay() {
    const auto stats = g_live.GetStats();
    const LONG captured = InterlockedCompareExchange(&g_captured, 0, 0);
    const LONG displayed = InterlockedCompareExchange(&g_displayed, 0, 0);
    const LONG local_errors = InterlockedCompareExchange(&g_overlay_errors, 0, 0);
    ia::siglus_live::SetStatusOverlayHook(
        InterlockedCompareExchange(&g_hook_installed, 0, 0) != 0,
        InterlockedCompareExchange(&g_text_render_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_glyph_text_renderer_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_selbtn_builder_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_gdi_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_d3dx_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_uniscribe_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_gcp_text_hook_installed, 0, 0) != 0,
        InterlockedCompareExchange(&g_uniscribe_text_hook_installed, 0, 0) != 0,
        InterlockedCompareExchange(&g_gcp_text_hook_installed, 0, 0) != 0,
        InterlockedCompareExchange(&g_glyph_text_renderer_hook_installed, 0, 0) != 0);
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
            InterlockedCompareExchange(&g_ui_api_calls, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_gcp_calls, 0, 0))),
        static_cast<std::uint32_t>((std::max)(0L,
            InterlockedCompareExchange(&g_glyph_text_renderer_calls, 0, 0))));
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
    ia::siglus_live::SetStatusOverlaySelbtnBuilderStatus(
        InterlockedCompareExchange(&g_selbtn_builder_hook_installed, 0, 0) != 0,
        static_cast<std::uint32_t>(
            InterlockedCompareExchange(&g_selbtn_builder_calls, 0, 0)));
}

DWORD WINAPI OverlayStatsThread(void*) {
    while (InterlockedCompareExchange(&g_stop, 0, 0) == 0) {
        InstallD3DXFontHooks();
        InstallUniscribeTextHooks();
        RefreshStatusOverlay();
        Sleep(InterlockedCompareExchange(&g_d3dx_create_hooks_installed, 0, 0) == 0 ||
              InterlockedCompareExchange(&g_uniscribe_text_hook_installed, 0, 0) == 0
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
    return ia::siglus_live::SelbtnSourceIndex(source, length);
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

void RecordSelectionSourceSeenOnce(const wchar_t* source,
                                   std::size_t length) {
    const int index = SelectionSourceIndex(source, length);
    if (index < 0 || index >= 2) return;
    if (InterlockedCompareExchange(&g_selbtn_seen_once[index], 1, 0) != 0) return;
    RecordSelectionSourceSeen(source, length);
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

void RecordSelectionTranslationDisplayedOnce(const wchar_t* source,
                                             std::size_t length) {
    const int index = SelectionSourceIndex(source, length);
    if (index < 0 || index >= 2) return;
    if (InterlockedCompareExchange(&g_selbtn_displayed_once[index], 1, 0) != 0) return;
    RecordSelectionTranslationDisplayed(source, length);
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
        // SELBTN labels can be submitted through msg::add_msg on some
        // Rewrite+ builds. Count them before role fallback or cache filtering.
        RecordSelectionSourceSeenOnce(event.text, event.length);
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
                RecordSelectionTranslationDisplayedOnce(event.text, event.length);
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
    // Record the exact SELBTN source before any cache/known-translation fast
    // path so F10 reports detection even when a value is already cached.
    RecordSelectionSourceSeenOnce(event.text, event.length);
    if (g_live.IsKnownTranslation(event.text, event.length)) {
        g_text_render_original(self, context, draw_mode);
        return;
    }

    event.callsite_rva = g_text_render_scan.text_render_rva;
    event.role = static_cast<std::uint8_t>(ia::siglus_live::TextRole::ui);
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
                RecordSelectionTranslationDisplayedOnce(event.text, event.length);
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
    RecordSelectionSourceSeenOnce(event.text, event.length);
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
    // SELBTN display is counted once even for a Scene*.pck-prewarmed cache hit.
    // MarkRendered still deduplicates the general UI counters for pending LIVE items.
    const bool newly_marked = g_live.MarkRendered(event.text, event.length);
    RecordSelectionTranslationDisplayedOnce(event.text, event.length);
    if (!newly_marked) return;
    InterlockedIncrement(&g_ui_displayed);
    InterlockedIncrement(&g_displayed);
    QueueCapture(event);
    RefreshStatusOverlay();
}


std::uintptr_t __fastcall CaptureSelbtnBuilder(
    void* self, void* /*edx*/, const void* source,
    DWORD arg2, DWORD arg3, DWORD arg4, DWORD arg5, DWORD arg6,
    DWORD arg7, DWORD arg8, DWORD arg9, DWORD arg10, DWORD arg11,
    DWORD arg12) {
    if (!g_selbtn_builder_original) return 0;
    InterlockedIncrement(&g_selbtn_builder_calls);

    CaptureEvent event{};
    if (!ReadEngineString(source, event) || event.truncated) {
        if (InterlockedCompareExchange(&g_selbtn_builder_unreadable_reported, 1, 0) == 0) {
            WriteStatus("selbtn_builder_source_unreadable",
                "original_option_string_preserved",
                g_selbtn_builder_scan.builder_rva, 0);
        }
        const std::uintptr_t original_result =
            g_selbtn_builder_original(self, source,
                arg2, arg3, arg4, arg5, arg6, arg7,
                arg8, arg9, arg10, arg11, arg12);
        RefreshStatusOverlay();
        return original_result;
    }

    const int choice_index =
        ia::siglus_live::SelbtnSourceIndex(event.text, event.length);
    RecordSelectionSourceSeenOnce(event.text, event.length);
    if (!ia::siglus_live::HasTranslatableText(event.text, event.length)) {
        const std::uintptr_t original_result =
            g_selbtn_builder_original(self, source,
                arg2, arg3, arg4, arg5, arg6, arg7,
                arg8, arg9, arg10, arg11, arg12);
        RefreshStatusOverlay();
        return original_result;
    }

    std::wstring translated;
    bool replace = false;
    try {
        replace = CaptureGdiText(event.text, event.length, true, translated);
        // These two confirmed Rewrite labels can be requested before the
        // background PCK prewarm reaches their scene. Wait only for these
        // anchors, and only while the shared LIVE queue reports them pending.
        if (!replace && choice_index >= 0 &&
            !g_live.IsKnownTranslation(event.text, event.length) &&
            g_live.IsPending(event.text, event.length)) {
            replace = ia::siglus_live::WaitForLiveTranslation(
                event, translated,
                [](const wchar_t* text, std::size_t length,
                   std::wstring& output) {
                    return g_live.TryGet(text, length, output);
                },
                [](const wchar_t* text, std::size_t length) {
                    return g_live.IsPending(text, length);
                },
                kSelbtnTranslationWaitMs);
        }
    } catch (...) {
        InterlockedIncrement(&g_overlay_errors);
        replace = false;
    }

    ReplacementString replacement;
    const void* draw_source = source;
    if (replace && replacement.Initialize(translated)) {
        draw_source = &replacement.value;
    } else {
        replace = false;
    }

    // The builder consumes the source synchronously and expands it into the
    // original glyph vector. Suppress nested render hooks to avoid queuing the
    // same option again; the selection indices/actions remain untouched.
    ++g_gdi_hook_depth;
    const std::uintptr_t original_result =
        g_selbtn_builder_original(self, draw_source,
            arg2, arg3, arg4, arg5, arg6, arg7,
            arg8, arg9, arg10, arg11, arg12);
    --g_gdi_hook_depth;

    if (replace) RecordGdiTextDisplayed(event.text, event.length);
    RefreshStatusOverlay();
    return original_result;
}

HRESULT WINAPI CaptureScriptStringAnalyse(
    HDC dc, LPCWSTR text, int count, int glyph_count, int charset,
    DWORD flags, int requested_width, void* control, void* state,
    int* advances, void* tab_definition, const BYTE* input_class,
    void** analysis) {
    if (!g_script_string_analyse_original) return E_FAIL;
    if (!text || !analysis || IsStatusOverlayDC(dc) || g_gdi_hook_depth != 0) {
        return g_script_string_analyse_original(
            dc, text, count, glyph_count, charset, flags, requested_width,
            control, state, advances, tab_definition, input_class, analysis);
    }

    const std::size_t length = BoundedWideLength(text, count);
    std::wstring translated;
    const bool replace = length > 0 &&
        CaptureGdiText(text, length, true, translated);
    const LPCWSTR draw_text = replace ? translated.c_str() : text;
    const int draw_count = replace ? static_cast<int>(translated.size()) : count;
    int draw_glyph_count = glyph_count;
    if (replace && glyph_count > 0) {
        const std::size_t required = translated.size() * 2 + 16;
        if (required <= static_cast<std::size_t>(INT_MAX)) {
            draw_glyph_count = (std::max)(glyph_count, static_cast<int>(required));
        }
    }

    ++g_gdi_hook_depth;
    const HRESULT result = g_script_string_analyse_original(
        dc, draw_text, draw_count, draw_glyph_count, charset, flags,
        requested_width, control, state, advances, tab_definition,
        input_class, analysis);
    --g_gdi_hook_depth;

    if (SUCCEEDED(result) && replace && analysis) {
        void* key = nullptr;
        if (ReadMemory(analysis, &key, sizeof(key)) && key) {
            try {
                std::wstring source;
                source.resize(length);
                if (ReadMemory(text, source.data(), length * sizeof(wchar_t))) {
                    AcquireSRWLockExclusive(&g_uniscribe_event_lock);
                    try {
                        if (g_uniscribe_events.size() < 4096 ||
                            g_uniscribe_events.find(key) != g_uniscribe_events.end()) {
                            g_uniscribe_events.insert_or_assign(key,
                                UniscribeRenderEvent{std::move(source), true, false});
                        }
                    } catch (...) {
                        // Diagnostics must never disrupt the game's render thread.
                    }
                    ReleaseSRWLockExclusive(&g_uniscribe_event_lock);
                }
            } catch (...) {
                // A failed bookkeeping allocation must not affect text rendering.
            }
        }
    }
    return result;
}

HRESULT WINAPI CaptureScriptStringOut(
    void* analysis, int x, int y, UINT options, const RECT* rect,
    int min_selection, int max_selection, BOOL disabled) {
    if (!g_script_string_out_original) return E_FAIL;
    if (g_gdi_hook_depth != 0) {
        return g_script_string_out_original(
            analysis, x, y, options, rect, min_selection, max_selection, disabled);
    }
    ++g_gdi_hook_depth;
    const HRESULT result = g_script_string_out_original(
        analysis, x, y, options, rect, min_selection, max_selection, disabled);
    --g_gdi_hook_depth;

    if (SUCCEEDED(result) && analysis) {
        std::wstring source;
        AcquireSRWLockExclusive(&g_uniscribe_event_lock);
        try {
            const auto found = g_uniscribe_events.find(analysis);
            if (found != g_uniscribe_events.end() &&
                found->second.translated && !found->second.displayed) {
                found->second.displayed = true;
                source = found->second.source;
            }
        } catch (...) {
            // A failed diagnostics copy must not affect the game's draw call.
        }
        ReleaseSRWLockExclusive(&g_uniscribe_event_lock);
        if (!source.empty()) RecordGdiTextDisplayed(source.c_str(), source.size());
    }
    return result;
}

HRESULT WINAPI CaptureScriptStringFree(void** analysis) {
    if (!g_script_string_free_original) return E_FAIL;
    if (g_gdi_hook_depth != 0) return g_script_string_free_original(analysis);
    void* key = nullptr;
    if (analysis) ReadMemory(analysis, &key, sizeof(key));
    const HRESULT result = g_script_string_free_original(analysis);
    if (key) {
        AcquireSRWLockExclusive(&g_uniscribe_event_lock);
        g_uniscribe_events.erase(key);
        ReleaseSRWLockExclusive(&g_uniscribe_event_lock);
    }
    return result;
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




DWORD WINAPI CaptureGetCharacterPlacementW(
    HDC dc, LPCWSTR text, int count, int max_extent,
    LPGCP_RESULTSW results, DWORD flags) {
    if (!g_get_character_placement_w_original) return 0;
    if (IsStatusOverlayDC(dc)) {
        return g_get_character_placement_w_original(
            dc, text, count, max_extent, results, flags);
    }
    InterlockedIncrement(&g_gcp_calls);
    // GetCharacterPlacement only prepares glyph ordering. The Rewrite method
    // rebuilds its draw buffer from the original source pointer, so replace
    // at the higher-level renderer and keep this API as a diagnostic counter.
    return g_get_character_placement_w_original(
        dc, text, count, max_extent, results, flags);
}

DWORD WINAPI CaptureGetCharacterPlacementA(
    HDC dc, LPCSTR text, int count, int max_extent,
    LPGCP_RESULTSA results, DWORD flags) {
    if (!g_get_character_placement_a_original) return 0;
    if (IsStatusOverlayDC(dc)) {
        return g_get_character_placement_a_original(
            dc, text, count, max_extent, results, flags);
    }
    InterlockedIncrement(&g_gcp_calls);
    return g_get_character_placement_a_original(
        dc, text, count, max_extent, results, flags);
}

HRESULT __fastcall CaptureGlyphTextRenderer(
    void* self, void* /*edx*/, void* context, const void* text, int count,
    DWORD arg4, DWORD flags, DWORD arg6, DWORD is_wide, DWORD arg8) {
    if (!g_glyph_text_renderer_original) return E_FAIL;
    if (g_gdi_hook_depth != 0) {
        return g_glyph_text_renderer_original(
            self, context, text, count, arg4, flags, arg6, is_wide, arg8);
    }

    const void* draw_text = text;
    int draw_count = count;
    bool replaced = false;
    std::wstring source_wide;
    std::wstring translated;
    std::string translated_ansi;
    std::size_t source_length = 0;

    if (is_wide != 0) {
        source_length = BoundedWideLength(static_cast<LPCWSTR>(text), count);
        if (source_length > 0 &&
            CaptureGdiText(static_cast<LPCWSTR>(text), source_length,
                           true, translated) &&
            !translated.empty() && translated.size() <= kRewriteGlyphRendererMaxChars) {
            draw_text = translated.c_str();
            draw_count = static_cast<int>(translated.size());
            replaced = true;
        }
    } else {
        source_length = BoundedAnsiLength(static_cast<LPCSTR>(text), count);
        if (source_length > 0 &&
            AnsiToWideText(static_cast<LPCSTR>(text), source_length, source_wide) &&
            CaptureGdiText(source_wide.c_str(), source_wide.size(),
                           true, translated) &&
            !translated.empty() && translated.size() <= kRewriteGlyphRendererMaxChars &&
            WideToAnsiText(translated, translated_ansi) &&
            translated_ansi.size() <= kRewriteGlyphRendererMaxChars) {
            draw_text = translated_ansi.c_str();
            draw_count = static_cast<int>(translated_ansi.size());
            replaced = true;
        }
    }

    InterlockedIncrement(&g_glyph_text_renderer_calls);
    ++g_gdi_hook_depth;
    const HRESULT result = g_glyph_text_renderer_original(
        self, context, draw_text, draw_count, arg4, flags, arg6, is_wide, arg8);
    --g_gdi_hook_depth;

    if (replaced && SUCCEEDED(result)) {
        if (is_wide != 0) {
            RecordGdiTextDisplayed(static_cast<LPCWSTR>(text), source_length);
        } else {
            RecordGdiTextDisplayed(source_wide.c_str(), source_wide.size());
        }
    }
    return result;
}

void InstallUniscribeTextHooks() {
    if (InterlockedCompareExchange(&g_uniscribe_install_lock, 1, 0) != 0) return;
    HMODULE module = GetModuleHandleW(L"usp10.dll");
    if (!module) {
        InterlockedExchange(&g_uniscribe_install_lock, 0);
        return;
    }

    const bool analyse = g_script_string_analyse_original != nullptr ||
        InstallGdiExport(module, "ScriptStringAnalyse",
            reinterpret_cast<LPVOID>(&CaptureScriptStringAnalyse),
            reinterpret_cast<LPVOID*>(&g_script_string_analyse_original));
    const bool draw = g_script_string_out_original != nullptr ||
        InstallGdiExport(module, "ScriptStringOut",
            reinterpret_cast<LPVOID>(&CaptureScriptStringOut),
            reinterpret_cast<LPVOID*>(&g_script_string_out_original));
    const bool release = g_script_string_free_original != nullptr ||
        InstallGdiExport(module, "ScriptStringFree",
            reinterpret_cast<LPVOID>(&CaptureScriptStringFree),
            reinterpret_cast<LPVOID*>(&g_script_string_free_original));

    if (analyse && draw) {
        InterlockedExchange(&g_uniscribe_text_hook_installed, 1);
        WriteStatus("uniscribe_text_hooks_installed",
            release
                ? "scriptstringanalyse_scriptstringout_scriptstringfree_intercepted"
                : "scriptstringanalyse_and_scriptstringout_intercepted",
            0, 0);
    }
    InterlockedExchange(&g_uniscribe_install_lock, 0);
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

    const bool gcp_w = InstallGdiExport(gdi, "GetCharacterPlacementW",
        reinterpret_cast<LPVOID>(&CaptureGetCharacterPlacementW),
        reinterpret_cast<LPVOID*>(&g_get_character_placement_w_original));
    const bool gcp_a = InstallGdiExport(gdi, "GetCharacterPlacementA",
        reinterpret_cast<LPVOID>(&CaptureGetCharacterPlacementA),
        reinterpret_cast<LPVOID*>(&g_get_character_placement_a_original));
    installed += gcp_w ? 1 : 0;
    installed += gcp_a ? 1 : 0;
    if (gcp_w || gcp_a) {
        InterlockedExchange(&g_gcp_text_hook_installed, 1);
        WriteStatus("gcp_text_hooks_installed",
            "getcharacterplacementw_and_a_intercepted", 0,
            static_cast<std::size_t>((gcp_w ? 1 : 0) + (gcp_a ? 1 : 0)));
    }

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
            "textout_exttextout_drawtext_drawtextex_tabbedtextout_and_getcharacterplacement_ansi_unicode",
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

DWORD WINAPI WorkerReadyMonitorThread(void*) {
    if (g_live.WaitReady(120000)) {
        SignalLauncherWorkerReady();
        WriteStatus("worker_ready", "private_pipe_connected_and_opus_cache_ready",
                    g_scan.add_msg_rva, g_scan.callers.size());
    } else {
        WriteStatus("worker_warming", "game_kept_running_without_waiting_for_opus",
                    g_scan.add_msg_rva, g_scan.callers.size());
    }
    RefreshStatusOverlay();
    return 0;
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

    g_selbtn_builder_scan = ia::siglus_live::FindSelbtnBuilder(ranges, g_scan);
    if (g_selbtn_builder_scan.ok) {
        auto builder_target = reinterpret_cast<void*>(
            g_image_base + g_selbtn_builder_scan.builder_rva);
        LPVOID builder_original = nullptr;
        if (MH_CreateHook(builder_target,
                          reinterpret_cast<void*>(&CaptureSelbtnBuilder),
                          &builder_original) == MH_OK) {
            g_selbtn_builder_original =
                reinterpret_cast<SelbtnBuilderFunction>(builder_original);
            if (MH_EnableHook(builder_target) == MH_OK) {
                InterlockedExchange(&g_selbtn_builder_hook_installed, 1);
                WriteStatus("selbtn_builder_hook_installed",
                    "option_source_replaced_before_glyph_vector_construction",
                    g_selbtn_builder_scan.builder_rva,
                    g_selbtn_builder_scan.stack_bytes / sizeof(DWORD));
            } else {
                MH_RemoveHook(builder_target);
                g_selbtn_builder_original = nullptr;
                WriteStatus("selbtn_builder_hook_failed",
                    "minhook_selbtn_builder_enable_failed",
                    g_selbtn_builder_scan.builder_rva, 0);
            }
        } else {
            WriteStatus("selbtn_builder_hook_failed",
                "minhook_selbtn_builder_create_failed",
                g_selbtn_builder_scan.builder_rva, 0);
        }
    } else {
        WriteStatus("selbtn_builder_signature_unavailable",
            g_selbtn_builder_scan.reason, g_scan.add_msg_rva,
            g_scan.callers.size());
    }
    RefreshStatusOverlay();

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

    g_glyph_text_render_scan = ia::siglus_live::FindGlyphTextRenderer(ranges);
    if (g_glyph_text_render_scan.ok) {
        auto glyph_target = reinterpret_cast<void*>(
            g_image_base + g_glyph_text_render_scan.glyph_text_render_rva);
        LPVOID glyph_original = nullptr;
        if (MH_CreateHook(glyph_target,
                          reinterpret_cast<void*>(&CaptureGlyphTextRenderer),
                          &glyph_original) == MH_OK) {
            g_glyph_text_renderer_original =
                reinterpret_cast<GlyphTextRendererFunction>(glyph_original);
            if (MH_EnableHook(glyph_target) == MH_OK) {
                InterlockedExchange(&g_glyph_text_renderer_hook_installed, 1);
                WriteStatus("glyph_text_renderer_hook_installed",
                    "rewrite_source_string_replaced_before_glyph_layout",
                    g_glyph_text_render_scan.glyph_text_render_rva, 0);
            } else {
                MH_RemoveHook(glyph_target);
                g_glyph_text_renderer_original = nullptr;
                WriteStatus("glyph_text_renderer_hook_failed",
                    "minhook_glyph_text_renderer_enable_failed",
                    g_glyph_text_render_scan.glyph_text_render_rva, 0);
            }
        } else {
            WriteStatus("glyph_text_renderer_hook_failed",
                "minhook_glyph_text_renderer_create_failed",
                g_glyph_text_render_scan.glyph_text_render_rva, 0);
        }
    } else {
        WriteStatus("glyph_text_renderer_signature_unavailable",
            g_glyph_text_render_scan.reason, g_scan.add_msg_rva,
            g_scan.callers.size());
    }

    InstallGdiTextHooks();
    InstallD3DXFontHooks();
    InstallUniscribeTextHooks();
    InterlockedExchange(&g_hook_installed, 1);
    RefreshStatusOverlay();
    SignalLauncherInstalled();
    if (worker_started) {
        HANDLE monitor = CreateThread(nullptr, 0, WorkerReadyMonitorThread, nullptr, 0, nullptr);
        if (monitor) CloseHandle(monitor);
        WriteStatus("worker_warming", "game_runs_while_opus_loads_and_scene_choices_are_prepared",
                    g_scan.add_msg_rva, g_scan.callers.size());
    } else {
        WriteStatus("worker_start_failed", "game_runs_without_live_translation_worker",
                    g_scan.add_msg_rva, g_scan.callers.size());
    }

    const bool ui_text_hook =
        InterlockedCompareExchange(&g_text_render_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_glyph_text_renderer_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_selbtn_builder_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_gdi_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_d3dx_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_uniscribe_text_hook_installed, 0, 0) != 0 ||
        InterlockedCompareExchange(&g_gcp_text_hook_installed, 0, 0) != 0;
    WriteStatus("installed",
        ui_text_hook
            ? "addmsg_selbtn_builder_and_async_ui_render_rewrite_glyph_renderer_gcp_uniscribe_gdi_d3dx_f10_panel"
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
