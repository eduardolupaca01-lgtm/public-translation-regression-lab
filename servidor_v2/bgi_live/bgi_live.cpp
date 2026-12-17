#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>
#include <string>
#include <vector>
#include <unordered_map>
#include <mutex>
#include <fstream>
#include <algorithm>
#include <cstdint>
#include <cwchar>
#include <cstring>
#include <array>

#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "user32.lib")

using TextOutAFn = BOOL (WINAPI*)(HDC, int, int, LPCSTR, int);
using TextOutWFn = BOOL (WINAPI*)(HDC, int, int, LPCWSTR, int);

static HMODULE g_module = nullptr;
static TextOutAFn g_original_text_out_a = nullptr;
static TextOutWFn g_text_out_w = nullptr;
static std::wstring g_bridge_path;
static std::string g_token;
static INTERNET_PORT g_port = 0;
static HINTERNET g_http_session = nullptr;
static std::mutex g_http_session_lock;
static std::mutex g_state_lock;
static std::unordered_map<std::string, std::wstring> g_cache;
static std::wstring g_last_translation;
static volatile LONG g_captured = 0;
static volatile LONG g_engine_captured = 0;
static volatile LONG g_engine_hooked = 0;
static volatile LONG g_engine_skipped = 0;
static volatile LONG g_translated = 0;
static volatile LONG g_failed = 0;
static volatile LONG g_hooked = 0;
static volatile LONG g_connected = 0;
static thread_local bool g_inside_hook = false;
static HWND g_game_window = nullptr;
static HWND g_overlay_window = nullptr;
static bool g_show_details = false;

static std::string utf8_from_wide(const std::wstring& value) {
    if (value.empty()) return {};
    int size = WideCharToMultiByte(CP_UTF8, 0, value.data(), (int)value.size(), nullptr, 0, nullptr, nullptr);
    if (size <= 0) return {};
    std::string result((size_t)size, '\0');
    if (WideCharToMultiByte(CP_UTF8, 0, value.data(), (int)value.size(), &result[0], size, nullptr, nullptr) != size)
        return {};
    return result;
}

static std::wstring wide_from_utf8(const std::string& value) {
    if (value.empty()) return {};
    int size = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.data(), (int)value.size(), nullptr, 0);
    if (size <= 0) return {};
    std::wstring result((size_t)size, L'\0');
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.data(), (int)value.size(), &result[0], size) != size)
        return {};
    return result;
}

static bool json_string(const std::string& json, const char* key, std::string& value) {
    std::string marker = "\"";
    marker += key;
    marker += "\"";
    size_t at = json.find(marker);
    if (at == std::string::npos) return false;
    at = json.find(':', at + marker.size());
    if (at == std::string::npos) return false;
    ++at;
    while (at < json.size() && (json[at] == ' ' || json[at] == '\t' || json[at] == '\r' || json[at] == '\n')) ++at;
    if (at >= json.size() || json[at] != '"') return false;
    ++at;
    value.clear();
    while (at < json.size()) {
        unsigned char c = (unsigned char)json[at++];
        if (c == '"') return true;
        if (c != '\\') {
            if (c < 0x20) return false;
            value.push_back((char)c);
            continue;
        }
        if (at >= json.size()) return false;
        char escaped = json[at++];
        switch (escaped) {
        case '"': value.push_back('"'); break;
        case '\\': value.push_back('\\'); break;
        case '/': value.push_back('/'); break;
        case 'b': value.push_back('\b'); break;
        case 'f': value.push_back('\f'); break;
        case 'n': value.push_back('\n'); break;
        case 'r': value.push_back('\r'); break;
        case 't': value.push_back('\t'); break;
        case 'u': {
            if (at + 4 > json.size()) return false;
            unsigned int code = 0;
            for (int i = 0; i < 4; ++i) {
                char h = json[at++];
                code <<= 4;
                if (h >= '0' && h <= '9') code |= (unsigned int)(h - '0');
                else if (h >= 'a' && h <= 'f') code |= (unsigned int)(h - 'a' + 10);
                else if (h >= 'A' && h <= 'F') code |= (unsigned int)(h - 'A' + 10);
                else return false;
            }
            wchar_t wide = (wchar_t)code;
            std::wstring one(1, wide);
            value += utf8_from_wide(one);
            break;
        }
        default: return false;
        }
    }
    return false;
}

static bool json_number(const std::string& json, const char* key, unsigned long& value) {
    std::string marker = "\"";
    marker += key;
    marker += "\"";
    size_t at = json.find(marker);
    if (at == std::string::npos) return false;
    at = json.find(':', at + marker.size());
    if (at == std::string::npos) return false;
    ++at;
    while (at < json.size() && (json[at] == ' ' || json[at] == '\t' || json[at] == '\r' || json[at] == '\n')) ++at;
    if (at >= json.size() || json[at] < '0' || json[at] > '9') return false;
    value = 0;
    while (at < json.size() && json[at] >= '0' && json[at] <= '9') {
        value = value * 10 + (unsigned long)(json[at++] - '0');
        if (value > 65535) return false;
    }
    return value > 0;
}

static std::string json_escape(const std::string& value) {
    std::string out;
    out.reserve(value.size() + 16);
    for (unsigned char c : value) {
        switch (c) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (c < 0x20) return {};
            out.push_back((char)c);
        }
    }
    return out;
}

static bool load_bridge() {
    std::lock_guard<std::mutex> guard(g_state_lock);
    if (!g_token.empty() && g_port != 0) return true;
    wchar_t override_path[MAX_PATH] = {};
    DWORD override_len = GetEnvironmentVariableW(L"IA_BGI_BRIDGE_PATH", override_path, MAX_PATH);
    if (override_len > 0 && override_len < MAX_PATH) {
        g_bridge_path.assign(override_path, override_len);
    }
    if (g_bridge_path.empty()) {
        wchar_t module_path[MAX_PATH] = {};
        DWORD length = GetModuleFileNameW(g_module, module_path, MAX_PATH);
        if (!length || length >= MAX_PATH) return false;
        std::wstring path(module_path, length);
        size_t slash = path.find_last_of(L"\\/");
        if (slash == std::wstring::npos) return false;
        path.resize(slash);
        slash = path.find_last_of(L"\\/");
        if (slash == std::wstring::npos) return false;
        path.resize(slash);
        path += L"\\bridge.json";
        g_bridge_path = path;
    }
    HANDLE file = CreateFileW(g_bridge_path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    DWORD size = GetFileSize(file, nullptr);
    if (size == INVALID_FILE_SIZE || size == 0 || size > 4096) {
        CloseHandle(file);
        return false;
    }
    std::string raw(size, '\0');
    DWORD read = 0;
    BOOL ok = ReadFile(file, &raw[0], size, &read, nullptr);
    CloseHandle(file);
    if (!ok || read != size) return false;
    std::string schema, token;
    unsigned long port = 0;
    if (!json_string(raw, "schema", schema) || schema != "ia-traductora-bridge-v1" ||
        !json_string(raw, "token", token) || token.size() != 64 ||
        !json_number(raw, "port", port)) return false;
    if (!std::all_of(token.begin(), token.end(), [](char c) {
        return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
    })) return false;
    g_token = token;
    g_port = (INTERNET_PORT)port;
    return true;
}

static std::string classify_source(const std::wstring& text) {
    bool latin = false;
    for (wchar_t c : text) {
        if ((c >= 0x3040 && c <= 0x30ff) || (c >= 0x3400 && c <= 0x9fff) ||
            (c >= 0xf900 && c <= 0xfaff)) return "ja";
        if ((c >= L'A' && c <= L'Z') || (c >= L'a' && c <= L'z')) latin = true;
    }
    return latin ? "en" : "";
}

static bool http_translate(const std::string& source, const std::string& text, std::wstring& translated) {
    if (!load_bridge()) return false;
    std::string body = "{\"source\":\"" + source + "\",\"target\":\"es\",\"text\":\"" + json_escape(text) + "\"}";
    if (body.size() > 8192) return false;
    HINTERNET session = nullptr;
    {
        std::lock_guard<std::mutex> guard(g_http_session_lock);
        if (!g_http_session) {
            HINTERNET created = WinHttpOpen(L"IA Traductora BGI/1.0", WINHTTP_ACCESS_TYPE_NO_PROXY,
                WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
            if (!created) return false;
            WinHttpSetTimeouts(created, 1500, 1500, 15000, 15000);
            g_http_session = created;
        }
        session = g_http_session;
    }
    HINTERNET connection = WinHttpConnect(session, L"127.0.0.1", g_port, 0);
    if (!connection) return false;
    HINTERNET request = WinHttpOpenRequest(connection, L"POST", L"/translate", nullptr,
        WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, 0);
    if (!request) {
        WinHttpCloseHandle(connection);
        return false;
    }
    std::wstring headers = L"Content-Type: application/json; charset=utf-8\r\nX-IA-Token: ";
    headers.append(g_token.begin(), g_token.end());
    headers += L"\r\n";
    BOOL ok = WinHttpSendRequest(request, headers.c_str(), (DWORD)-1,
        (LPVOID)body.data(), (DWORD)body.size(), (DWORD)body.size(), 0);
    if (ok) ok = WinHttpReceiveResponse(request, nullptr);
    DWORD status = 0, status_size = sizeof(status);
    if (ok) ok = WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
        WINHTTP_HEADER_NAME_BY_INDEX, &status, &status_size, WINHTTP_NO_HEADER_INDEX);
    std::string response;
    if (ok && status == 200) {
        DWORD available = 0;
        while (WinHttpQueryDataAvailable(request, &available) && available) {
            if (response.size() + available > 16384) { ok = FALSE; break; }
            std::vector<char> buffer(available);
            DWORD received = 0;
            if (!WinHttpReadData(request, buffer.data(), available, &received) || !received) { ok = FALSE; break; }
            response.append(buffer.data(), received);
        }
    } else {
        ok = FALSE;
    }
    WinHttpCloseHandle(request);
    WinHttpCloseHandle(connection);
    if (!ok) return false;
    std::string value;
    if (!json_string(response, "translated", value) || value.empty()) return false;
    translated = wide_from_utf8(value);
    if (translated.empty()) return false;
    InterlockedExchange(&g_connected, 1);
    return true;
}

static bool translate_text(const std::string& raw, const std::wstring& wide, std::wstring& translated) {
    if (raw.empty() || raw.size() > 1800 || wide.empty() || wide.size() > 1800) return false;
    if (wide.find(L'\r') != std::wstring::npos || wide.find(L'\n') != std::wstring::npos) return false;
    std::string language = classify_source(wide);
    if (language.empty()) return false;
    std::string text = utf8_from_wide(wide);
    if (text.empty()) return false;
    std::string key = language + "\x1f" + text;
    {
        std::lock_guard<std::mutex> guard(g_state_lock);
        auto found = g_cache.find(key);
        if (found != g_cache.end()) {
            translated = found->second;
            return !translated.empty();
        }
    }
    if (!http_translate(language, text, translated)) {
        InterlockedIncrement(&g_failed);
        return false;
    }
    {
        std::lock_guard<std::mutex> guard(g_state_lock);
        g_cache.emplace(key, translated);
        g_last_translation = translated;
    }
    InterlockedIncrement(&g_translated);
    return true;
}

// BGI 1.69 / Navel Shuffle! uses an internal scenario formatter. TextOutA
// receives cached individual glyphs, not full dialogue. The reference binary
// has SHA256 60077447...3f19cd and the BGI2 formatter entry at RVA 0x247a0.
// Attach ONLY after the exact function's bytes have been validated.
static void* g_bgi_original = nullptr;
static thread_local bool g_inside_engine = false;
static thread_local std::array<std::string, 64> g_bgi_buffers;
static thread_local unsigned g_bgi_buffer_cursor = 0;

static bool bgi_eligible_text(const std::wstring& value) {
    if (value.empty() || value.size() > 1536) return false;
    unsigned words = 0, japanese = 0;
    bool in_word = false;
    for (wchar_t c : value) {
        if ((c < 32 && c != L' ') || c == 127) return false; // BGI opcode/control data
        if (c >= 0x3040 && c <= 0x30ff) ++japanese;
        if (c >= 0x3400 && c <= 0x9fff) ++japanese;
        bool letter = (c >= L'A' && c <= L'Z') || (c >= L'a' && c <= L'z');
        if (letter && !in_word) ++words;
        in_word = letter;
    }
    // Single-word names such as Itsuki, MC, and scripted identifiers are NEVER
    // passed to OPUS. Japanese lines may contain no spaces between words.
    return japanese >= 4 || (value.size() >= 7 && words >= 2);
}

static bool bgi_decode_sjis(const std::string& raw, std::wstring& wide) {
    if (raw.size() < 7 || raw.size() > 1536) return false;
    int required = MultiByteToWideChar(932, MB_ERR_INVALID_CHARS,
                                       raw.data(), (int)raw.size(), nullptr, 0);
    if (required <= 0 || required > 1536) return false;
    wide.assign((size_t)required, L'\0');
    if (MultiByteToWideChar(932, MB_ERR_INVALID_CHARS, raw.data(),
                           (int)raw.size(), &wide[0], required) != required) return false;
    return bgi_eligible_text(wide);
}

static bool bgi_ascii_for_engine(const std::wstring& text, std::string& out) {
    // Ethornell 1.69 consumes CP932 bytes: Unicode Spanish accents cannot be
    // represented in that encoding. Emit safe ASCII equivalents rather than
    // replacing unsupported bytes with invalid multibyte sequences.
    out.clear();
    for (wchar_t ch : text) {
        char mapped = 0;
        switch (ch) {
        case L'á': case L'à': case L'ä': case L'â': mapped = 'a'; break;
        case L'é': case L'è': case L'ë': case L'ê': mapped = 'e'; break;
        case L'í': case L'ì': case L'ï': case L'î': mapped = 'i'; break;
        case L'ó': case L'ò': case L'ö': case L'ô': mapped = 'o'; break;
        case L'ú': case L'ù': case L'ü': case L'û': mapped = 'u'; break;
        case L'ñ': mapped = 'n'; break;
        case L'Á': case L'À': case L'Ä': case L'Â': mapped = 'A'; break;
        case L'É': case L'È': case L'Ë': case L'Ê': mapped = 'E'; break;
        case L'Í': case L'Ì': case L'Ï': case L'Î': mapped = 'I'; break;
        case L'Ó': case L'Ò': case L'Ö': case L'Ô': mapped = 'O'; break;
        case L'Ú': case L'Ù': case L'Ü': case L'Û': mapped = 'U'; break;
        case L'Ñ': mapped = 'N'; break;
        case L'¿': case L'¡': continue; // punctuation remains at phrase end
        case L'“': case L'”': mapped = '"'; break;
        case L'‘': case L'’': mapped = '\''; break;
        case L'–': case L'—': mapped = '-'; break;
        case L'…': out += "..."; continue;
        case L'\r': case L'\n': mapped = ' '; break;
        default:
            if (ch >= 32 && ch <= 126) mapped = (char)ch;
            else if (ch == L'\t') mapped = ' ';
            else return false; // unrepresentable: preserve original text
        }
        out.push_back(mapped);
        if (out.size() > 1536) return false;
    }
    return !out.empty();
}

static bool bgi_translate_scenario(const std::string& source, std::string& replacement) {
    std::wstring wide, translated;
    if (!bgi_decode_sjis(source, wide)) return false;
    if (!translate_text(source, wide, translated)) return false;
    return bgi_ascii_for_engine(translated, replacement);
}

static void __stdcall bgi_before_scenario(uintptr_t* entryStack) {
    if (g_inside_engine || !entryStack) return;
    // Verified 1.69 formatter reads its scenario pointer from argument #3.
    const uintptr_t pointer = entryStack[3];
    if (pointer < 0x10000) return;
    MEMORY_BASIC_INFORMATION page = {};
    if (VirtualQuery((LPCVOID)pointer, &page, sizeof(page)) != sizeof(page) ||
        page.State != MEM_COMMIT || (page.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return;
    uintptr_t end = (uintptr_t)page.BaseAddress + page.RegionSize;
    if (end <= pointer) return;
    size_t limit = std::min<size_t>(1537, (size_t)(end - pointer));
    if (limit < 8) return;
    std::array<char,1537> buffer = {};
    SIZE_T bytes = 0;
    if (!ReadProcessMemory(GetCurrentProcess(), (LPCVOID)pointer, buffer.data(), limit, &bytes) || bytes == 0) return;
    const void* stop = memchr(buffer.data(), 0, (size_t)bytes);
    if (!stop) return;
    size_t length = (const char*)stop - buffer.data();
    if (length < 7) return;
    InterlockedIncrement(&g_engine_captured);
    std::string source(buffer.data(), length), target;
    g_inside_engine = true;
    bool translated = bgi_translate_scenario(source, target);
    g_inside_engine = false;
    if (!translated || target == source) {
        InterlockedIncrement(&g_engine_skipped);
        return;
    }
    std::string& persistent = g_bgi_buffers[(g_bgi_buffer_cursor++) % g_bgi_buffers.size()];
    persistent = std::move(target);
    entryStack[3] = (uintptr_t)persistent.c_str();
}

__declspec(naked) static void bgi_scenario_detour() {
    __asm {
        pushfd
        pushad
        lea eax, [esp+36]
        push eax
        call bgi_before_scenario
        popad
        popfd
        jmp dword ptr [g_bgi_original]
    }
}

static bool bgi_patch_reference_scenario() {
    HMODULE module = GetModuleHandleW(nullptr);
    if (!module) return false;
    wchar_t path[MAX_PATH] = {};
    DWORD len = GetModuleFileNameW(module, path, MAX_PATH);
    if (!len || len >= MAX_PATH) return false;
    const wchar_t* file = wcsrchr(path, L'\\');
    file = file ? file + 1 : path;
    if (_wcsicmp(file, L"shuffle.exe") != 0) return false;
    BYTE* base = reinterpret_cast<BYTE*>(module);
    IMAGE_DOS_HEADER* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0) return false;
    IMAGE_NT_HEADERS32* nt = reinterpret_cast<IMAGE_NT_HEADERS32*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE ||
        nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR32_MAGIC ||
        nt->OptionalHeader.SizeOfImage < 0x24820) return false;
    BYTE* entry = base + 0x247a0;
    BYTE* signature = base + 0x24801;
    const BYTE expectedEntry[] = {0x6a,0xff,0x68,0x38,0x90,0x48,0x00};
    const BYTE expectedSignature[] = {0x0f,0xbe,0xc0,0x83,0xc0,0xfe,0x83,0xf8,0x06};
    if (memcmp(entry, expectedEntry, sizeof(expectedEntry)) ||
        memcmp(signature, expectedSignature, sizeof(expectedSignature))) return false;
    BYTE* trampoline = reinterpret_cast<BYTE*>(
        VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!trampoline) return false;
    memcpy(trampoline, entry, sizeof(expectedEntry));
    trampoline[7] = 0xe9;
    *reinterpret_cast<int32_t*>(trampoline + 8) =
        (int32_t)((intptr_t)(entry + sizeof(expectedEntry)) - (intptr_t)(trampoline + 12));
    trampoline[12] = 0xcc;
    DWORD old = 0;
    if (!VirtualProtect(entry, sizeof(expectedEntry), PAGE_EXECUTE_READWRITE, &old)) {
        VirtualFree(trampoline, 0, MEM_RELEASE);
        return false;
    }
    g_bgi_original = trampoline;
    entry[0] = 0xe9;
    *reinterpret_cast<int32_t*>(entry + 1) =
        (int32_t)((intptr_t)(reinterpret_cast<BYTE*>(&bgi_scenario_detour)) - (intptr_t)(entry + 5));
    entry[5] = entry[6] = 0x90;
    FlushInstructionCache(GetCurrentProcess(), entry, sizeof(expectedEntry));
    DWORD unused = 0;
    VirtualProtect(entry, sizeof(expectedEntry), old, &unused);
    InterlockedExchange(&g_engine_hooked, 1);
    return true;
}

extern "C" __declspec(dllexport) int WINAPI IA_BGI_TranslateScenarioTest(const char* source, char* output, int capacity) {
    if (!source || !output || capacity < 2 || capacity > 16384) return 0;
    output[0] = '\0';
    size_t n = 0;
    while (n <= 1536 && source[n]) ++n;
    if (n == 0 || n > 1536) return 0;
    std::string translated;
    if (!bgi_translate_scenario(std::string(source,n), translated) ||
        translated.size()+1 > (size_t)capacity) return 0;
    memcpy(output, translated.c_str(), translated.size()+1);
    return 1;
}

static BOOL WINAPI hook_text_out_a(HDC hdc, int x, int y, LPCSTR text, int count) {
    if (!g_original_text_out_a) return FALSE;
    if (g_inside_hook || !text || count <= 0 || count > 1800) {
        return g_original_text_out_a(hdc, x, y, text, count);
    }
    InterlockedIncrement(&g_captured);
    std::string raw(text, text + count);
    if (raw.find('\0') != std::string::npos) return g_original_text_out_a(hdc, x, y, text, count);
    int wide_count = MultiByteToWideChar(932, 0, raw.data(), (int)raw.size(), nullptr, 0);
    if (wide_count <= 0 || wide_count > 1800) return g_original_text_out_a(hdc, x, y, text, count);
    std::wstring wide((size_t)wide_count, L'\0');
    if (MultiByteToWideChar(932, 0, raw.data(), (int)raw.size(), &wide[0], wide_count) != wide_count)
        return g_original_text_out_a(hdc, x, y, text, count);
    std::wstring translated;
    if (!bgi_eligible_text(wide) || !translate_text(raw, wide, translated) || !g_text_out_w)
        return g_original_text_out_a(hdc, x, y, text, count);
    g_inside_hook = true;
    BOOL result = g_text_out_w(hdc, x, y, translated.c_str(), (int)translated.size());
    g_inside_hook = false;
    return result;
}

static bool install_text_hook() {
    HMODULE main_module = GetModuleHandleW(nullptr);
    HMODULE gdi = GetModuleHandleW(L"gdi32.dll");
    if (!main_module || !gdi) return false;
    g_text_out_w = (TextOutWFn)GetProcAddress(gdi, "TextOutW");
    TextOutAFn original = (TextOutAFn)GetProcAddress(gdi, "TextOutA");
    if (!g_text_out_w || !original) return false;
    BYTE* base = (BYTE*)main_module;
    IMAGE_DOS_HEADER* dos = (IMAGE_DOS_HEADER*)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0) return false;
    IMAGE_NT_HEADERS32* nt = (IMAGE_NT_HEADERS32*)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR32_MAGIC)
        return false;
    DWORD import_rva = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
    if (!import_rva) return false;
    IMAGE_IMPORT_DESCRIPTOR* descriptor = (IMAGE_IMPORT_DESCRIPTOR*)(base + import_rva);
    for (; descriptor->Name; ++descriptor) {
        const char* module_name = (const char*)(base + descriptor->Name);
        if (_stricmp(module_name, "gdi32.dll") != 0) continue;
        if (!descriptor->OriginalFirstThunk || !descriptor->FirstThunk) return false;
        IMAGE_THUNK_DATA32* names = (IMAGE_THUNK_DATA32*)(base + descriptor->OriginalFirstThunk);
        IMAGE_THUNK_DATA32* functions = (IMAGE_THUNK_DATA32*)(base + descriptor->FirstThunk);
        for (; names->u1.AddressOfData; ++names, ++functions) {
            if (IMAGE_SNAP_BY_ORDINAL32(names->u1.Ordinal)) continue;
            IMAGE_IMPORT_BY_NAME* imported = (IMAGE_IMPORT_BY_NAME*)(base + names->u1.AddressOfData);
            if (strcmp((const char*)imported->Name, "TextOutA") != 0) continue;
            DWORD old_protect = 0;
            if (!VirtualProtect(&functions->u1.Function, sizeof(functions->u1.Function), PAGE_READWRITE, &old_protect))
                return false;
            g_original_text_out_a = (TextOutAFn)(uintptr_t)functions->u1.Function;
            functions->u1.Function = (DWORD)(uintptr_t)&hook_text_out_a;
            DWORD ignored = 0;
            VirtualProtect(&functions->u1.Function, sizeof(functions->u1.Function), old_protect, &ignored);
            FlushInstructionCache(GetCurrentProcess(), &functions->u1.Function, sizeof(functions->u1.Function));
            InterlockedExchange(&g_hooked, 1);
            return true;
        }
    }
    return false;
}

static void signal_ready_event() {
    wchar_t name[128] = {};
    wsprintfW(name, L"Local\\IA_BGI_HOOK_READY_%lu", GetCurrentProcessId());
    HANDLE event_handle = OpenEventW(EVENT_MODIFY_STATE, FALSE, name);
    if (event_handle) {
        SetEvent(event_handle);
        CloseHandle(event_handle);
    }
}

extern "C" __declspec(dllexport) BOOL WINAPI IA_BGI_GetHooked() {
    return InterlockedCompareExchange(&g_hooked, 0, 0) != 0;
}

extern "C" __declspec(dllexport) const wchar_t* WINAPI IA_BGI_GetLastTranslation() {
    return g_last_translation.c_str();
}

static BOOL CALLBACK find_game_window(HWND hwnd, LPARAM parameter) {
    DWORD process_id = 0;
    GetWindowThreadProcessId(hwnd, &process_id);
    if (process_id != GetCurrentProcessId() || !IsWindowVisible(hwnd) || GetWindow(hwnd, GW_OWNER))
        return TRUE;
    LONG_PTR style = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
    if (style & WS_EX_TOOLWINDOW) return TRUE;
    RECT rect = {};
    if (!GetWindowRect(hwnd, &rect) || rect.right - rect.left < 320 || rect.bottom - rect.top < 200)
        return TRUE;
    g_game_window = hwnd;
    return FALSE;
}

static void position_overlay() {
    if (!g_overlay_window) return;
    if (!g_game_window || !IsWindow(g_game_window)) {
        g_game_window = nullptr;
        EnumWindows(find_game_window, 0);
    }
    if (!g_game_window || IsIconic(g_game_window)) {
        ShowWindow(g_overlay_window, SW_HIDE);
        return;
    }
    RECT client = {};
    POINT origin = {0, 0};
    if (!GetClientRect(g_game_window, &client) || !ClientToScreen(g_game_window, &origin)) return;
    int height = g_show_details ? 120 : 30;
    int width = g_show_details ? 272 : 210;
    int x = origin.x + (client.right > width + 20 ? client.right - width - 10 : 10);
    int y = origin.y + 10;
    SetWindowPos(g_overlay_window, HWND_TOPMOST, x, y, width, height,
        SWP_NOACTIVATE | SWP_SHOWWINDOW);
}

static LRESULT CALLBACK overlay_proc(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam) {
    switch (message) {
    case WM_HOTKEY:
        if (wparam == 1) {
            g_show_details = !g_show_details;
            position_overlay();
            InvalidateRect(hwnd, nullptr, TRUE);
            return 0;
        }
        break;
    case WM_TIMER:
        position_overlay();
        InvalidateRect(hwnd, nullptr, TRUE);
        return 0;
    case WM_NCHITTEST:
        return HTTRANSPARENT;
    case WM_PAINT: {
        PAINTSTRUCT paint = {};
        HDC dc = BeginPaint(hwnd, &paint);
        RECT rect = {};
        GetClientRect(hwnd, &rect);
        HBRUSH brush = CreateSolidBrush(RGB(8, 16, 30));
        FillRect(dc, &rect, brush);
        DeleteObject(brush);
        SetBkMode(dc, TRANSPARENT);
        SetTextColor(dc, RGB(235, 242, 252));
        HFONT font = CreateFontW(-15, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE,
            DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
            DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
        HGDIOBJ old_font = SelectObject(dc, font);
        std::wstring text = L"IA Traductora | BGI | F10";
        if (g_show_details) {
            wchar_t details[300] = {};
            wsprintfW(details, L"\nHook GDI: %s | Texto BGI: %s\nOPUS: %s\nFrases BGI: %ld | GDI: %ld\nTraducidas: %ld | Errores: %ld",
                InterlockedCompareExchange(&g_hooked,0,0) ? L"Activo" : L"Inactivo",
                InterlockedCompareExchange(&g_engine_hooked,0,0) ? L"Activo" : L"No admitido",
                InterlockedCompareExchange(&g_connected,0,0) ? L"Conectado" : L"Esperando",
                InterlockedCompareExchange(&g_engine_captured,0,0),
                InterlockedCompareExchange(&g_captured,0,0),
                InterlockedCompareExchange(&g_translated,0,0),
                InterlockedCompareExchange(&g_failed,0,0));
            text += details;
        }
        RECT padded = rect;
        padded.left += 5;
        padded.right -= 5;
        if (g_show_details) {
            padded.top += 5;
            DrawTextW(dc, text.c_str(), (int)text.size(), &padded, DT_LEFT|DT_TOP|DT_NOPREFIX|DT_WORDBREAK);
        } else {
            DrawTextW(dc, text.c_str(), (int)text.size(), &padded, DT_CENTER|DT_VCENTER|DT_SINGLELINE|DT_NOPREFIX);
        }
        SelectObject(dc, old_font);
        DeleteObject(font);
        EndPaint(hwnd, &paint);
        return 0;
    }
    case WM_DESTROY:
        UnregisterHotKey(hwnd, 1);
        KillTimer(hwnd, 1);
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, message, wparam, lparam);
}

static DWORD WINAPI overlay_thread(void*) {
    // The launcher injects this DLL while the game's primary thread is
    // suspended. Wait for the actual game window after the launcher resumes it.
    for (int attempt = 0; attempt < 300 && !g_game_window; ++attempt) {
        EnumWindows(find_game_window, 0);
        if (!g_game_window) Sleep(100);
    }
    if (!g_game_window) return 0;
    const wchar_t* class_name = L"IA_BGI_STATUS_OVERLAY";
    WNDCLASSW cls = {};
    cls.lpfnWndProc = overlay_proc;
    cls.hInstance = g_module;
    cls.lpszClassName = class_name;
    RegisterClassW(&cls);
    g_overlay_window = CreateWindowExW(WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TRANSPARENT |
        WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, class_name, L"IA Traductora BGI", WS_POPUP,
        0, 0, 210, 30, nullptr, nullptr, g_module, nullptr);
    if (!g_overlay_window) return 0;
    SetLayeredWindowAttributes(g_overlay_window, 0, 226, LWA_ALPHA);
    RegisterHotKey(g_overlay_window, 1, 0, VK_F10);
    SetTimer(g_overlay_window, 1, 500, nullptr);
    position_overlay();
    MSG message;
    while (GetMessageW(&message, nullptr, 0, 0) > 0) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_module = instance;
        DisableThreadLibraryCalls(instance);
        bool gdi = install_text_hook();
        bool bgi = bgi_patch_reference_scenario();
        if (gdi || bgi) {
            signal_ready_event();
            wchar_t disable[8] = {};
            if (!GetEnvironmentVariableW(L"IA_BGI_DISABLE_OVERLAY", disable, 8)) {
                HANDLE thread = CreateThread(nullptr, 0, overlay_thread, nullptr, 0, nullptr);
                if (thread) CloseHandle(thread);
            }
        }
    }
    return TRUE;
}
