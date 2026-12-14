#pragma once

#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cwchar>
#include <string>
#include <sstream>

namespace ia::siglus_live {

struct GameWindowSearch {
    DWORD process_id = 0;
    HWND window = nullptr;
    RECT bounds{};
    long long area = 0;
};

inline BOOL CALLBACK FindGameWindow(HWND window, LPARAM parameter) {
    auto* search = reinterpret_cast<GameWindowSearch*>(parameter);
    if (!search || !IsWindowVisible(window) || GetWindow(window, GW_OWNER)) {
        return TRUE;
    }

    DWORD process_id = 0;
    GetWindowThreadProcessId(window, &process_id);
    if (process_id != search->process_id) return TRUE;

    RECT bounds{};
    if (!GetWindowRect(window, &bounds)) return TRUE;
    const long long width = static_cast<long long>(bounds.right) - bounds.left;
    const long long height = static_cast<long long>(bounds.bottom) - bounds.top;
    if (width < 160 || height < 100) return TRUE;

    const long long area = width * height;
    if (area > search->area) {
        search->area = area;
        search->window = window;
        search->bounds = bounds;
    }
    return TRUE;
}

inline RECT SiglusOverlayBounds() {
    GameWindowSearch search{};
    search.process_id = GetCurrentProcessId();
    EnumWindows(&FindGameWindow, reinterpret_cast<LPARAM>(&search));

    if (search.window) {
        RECT client{};
        POINT origin{0, 0};
        if (GetClientRect(search.window, &client) &&
            ClientToScreen(search.window, &origin)) {
            return RECT{
                origin.x, origin.y,
                origin.x + client.right, origin.y + client.bottom
            };
        }
        return search.bounds;
    }

    return RECT{
        0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN)
    };
}

struct SiglusOverlaySnapshot {
    bool panel_open = false;
    std::wstring label = L"IA Traductora | F10";
    std::wstring hook = L"Buscando";
    std::wstring opus = L"Conectando";
    std::uint32_t captured = 0;
    std::uint32_t shown = 0;
    std::uint32_t pending = 0;
    std::uint32_t errors = 0;
    std::uint32_t cache_entries = 0;
    std::uint32_t translated = 0;
    std::uint32_t cache_hits = 0;
    std::uint32_t unclassified = 0;
    std::uint32_t ui_captured = 0;
    std::uint32_t ui_shown = 0;
    std::uint32_t ui_calls = 0;
    std::uint32_t gcp_calls = 0;
    std::uint32_t glyph_render_calls = 0;
    std::uint32_t d3dx_factories = 0;
    std::uint32_t d3dx_fonts = 0;
    std::uint32_t d3dx_preloads = 0;
    std::uint32_t d3dx_draws = 0;
    std::uint32_t choice_seen = 0;
    std::uint32_t choice_displayed = 0;
    bool selbtn_builder_active = false;
    std::uint32_t selbtn_builder_calls = 0;
    std::uint32_t pck_patched_scenes = 0;
    std::uint32_t pck_patched_strings = 0;
};

inline std::wstring FormatStatusOverlayText(const SiglusOverlaySnapshot& snapshot) {
    if (!snapshot.panel_open) {
        return snapshot.label.empty() ? L"IA Traductora | F10" : snapshot.label;
    }
    std::wostringstream output;
    output << L"IA Traductora - SIGLUS LIVE\n"
           << L"Hook: " << snapshot.hook << L"   OPUS: " << snapshot.opus << L"\n"
           << L"Capturados: " << snapshot.captured
           << L"   Mostrados: " << snapshot.shown << L"\n"
           << L"UI: " << snapshot.ui_captured << L" capturados / "
           << snapshot.ui_shown << L" mostrados; llamadas: " << snapshot.ui_calls << L"\n"
           << L"GCP: llamadas " << snapshot.gcp_calls << L"\n"
           << L"RENDER: llamadas " << snapshot.glyph_render_calls << L"\n"
           << L"D3DX: fábricas " << snapshot.d3dx_factories
           << L" / fuentes " << snapshot.d3dx_fonts
           << L" / precargas " << snapshot.d3dx_preloads
           << L" / dibujos " << snapshot.d3dx_draws << L"\n"
           << L"SELBTN LIVE: hook "
           << (snapshot.selbtn_builder_active ? L"activo" : L"no confirmado")
           << L" / llamadas " << snapshot.selbtn_builder_calls
           << L" / detectados " << snapshot.choice_seen
           << L" / mostrados " << snapshot.choice_displayed << L"\n";
    output << L"Pendientes: " << snapshot.pending
           << L"   Errores: " << snapshot.errors << L"\n"
           << L"Memoria: " << snapshot.cache_entries
           << L"   Nuevas: " << snapshot.translated << L"\n"
           << L"Desde caché: " << snapshot.cache_hits
           << L"   Otros: " << snapshot.unclassified << L"\n"
           << L"F10: cerrar";
    return output.str();
}

struct SiglusOverlayState {
    SRWLOCK lock = SRWLOCK_INIT;
    std::wstring text = L"IA Traductora | F10";
    std::wstring hook = L"Buscando";
    std::wstring opus = L"Conectando";
    std::uint32_t captured = 0;
    std::uint32_t shown = 0;
    std::uint32_t pending = 0;
    std::uint32_t errors = 0;
    std::uint32_t cache_entries = 0;
    std::uint32_t translated = 0;
    std::uint32_t cache_hits = 0;
    std::uint32_t unclassified = 0;
    std::uint32_t ui_captured = 0;
    std::uint32_t ui_shown = 0;
    std::uint32_t ui_calls = 0;
    std::uint32_t gcp_calls = 0;
    std::uint32_t glyph_render_calls = 0;
    std::uint32_t d3dx_factories = 0;
    std::uint32_t d3dx_fonts = 0;
    std::uint32_t d3dx_preloads = 0;
    std::uint32_t d3dx_draws = 0;
    std::uint32_t choice_seen = 0;
    std::uint32_t choice_displayed = 0;
    bool selbtn_builder_active = false;
    std::uint32_t selbtn_builder_calls = 0;
    std::uint32_t pck_patched_scenes = 0;
    std::uint32_t pck_patched_strings = 0;
    HWND window = nullptr;
    volatile LONG started = 0;
    bool panel_open = false;
};

inline SiglusOverlayState& SiglusOverlay() {
    static SiglusOverlayState state;
    return state;
}

inline SiglusOverlaySnapshot SnapshotStatusOverlay() {
    auto& state = SiglusOverlay();
    SiglusOverlaySnapshot snapshot{};
    AcquireSRWLockShared(&state.lock);
    snapshot.panel_open = state.panel_open;
    snapshot.label = state.text;
    snapshot.hook = state.hook;
    snapshot.opus = state.opus;
    snapshot.captured = state.captured;
    snapshot.shown = state.shown;
    snapshot.pending = state.pending;
    snapshot.errors = state.errors;
    snapshot.cache_entries = state.cache_entries;
    snapshot.translated = state.translated;
    snapshot.cache_hits = state.cache_hits;
    snapshot.unclassified = state.unclassified;
    snapshot.ui_captured = state.ui_captured;
    snapshot.ui_shown = state.ui_shown;
    snapshot.ui_calls = state.ui_calls;
    snapshot.gcp_calls = state.gcp_calls;
    snapshot.glyph_render_calls = state.glyph_render_calls;
    snapshot.d3dx_factories = state.d3dx_factories;
    snapshot.d3dx_fonts = state.d3dx_fonts;
    snapshot.d3dx_preloads = state.d3dx_preloads;
    snapshot.d3dx_draws = state.d3dx_draws;
    snapshot.choice_seen = state.choice_seen;
    snapshot.choice_displayed = state.choice_displayed;
    snapshot.selbtn_builder_active = state.selbtn_builder_active;
    snapshot.selbtn_builder_calls = state.selbtn_builder_calls;
    snapshot.pck_patched_scenes = state.pck_patched_scenes;
    snapshot.pck_patched_strings = state.pck_patched_strings;
    ReleaseSRWLockShared(&state.lock);
    return snapshot;
}

inline std::wstring SiglusOverlayText() {
    return FormatStatusOverlayText(SnapshotStatusOverlay());
}

inline bool IsStatusOverlayWindow(HWND window) {
    auto& state = SiglusOverlay();
    AcquireSRWLockShared(&state.lock);
    const bool match = window && window == state.window;
    ReleaseSRWLockShared(&state.lock);
    return match;
}

inline bool SiglusOverlayPanelOpen() {
    auto& state = SiglusOverlay();
    AcquireSRWLockShared(&state.lock);
    const bool open = state.panel_open;
    ReleaseSRWLockShared(&state.lock);
    return open;
}

inline void NotifyStatusOverlayChanged(HWND window) {
    if (window && IsWindow(window)) PostMessageW(window, WM_APP + 0x51, 0, 0);
}

inline void SetStatusOverlayText(const wchar_t* text) {
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.text = (text && *text) ? text : L"IA Traductora | F10";
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}

inline void SetStatusOverlayHook(bool active, bool ui_text_active = false,
                                 bool uniscribe_active = false,
                                 bool gcp_active = false,
                                 bool glyph_renderer_active = false) {
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    if (!active) {
        state.hook = L"No confirmado";
    } else if (glyph_renderer_active && gcp_active && uniscribe_active) {
        state.hook = L"Activo + UI/RENDER/GCP/USP10";
    } else if (glyph_renderer_active && gcp_active) {
        state.hook = L"Activo + UI/RENDER/GCP";
    } else if (glyph_renderer_active) {
        state.hook = L"Activo + UI/RENDER";
    } else if (gcp_active && uniscribe_active) {
        state.hook = L"Activo + UI/GCP/USP10";
    } else if (gcp_active) {
        state.hook = L"Activo + UI/GCP";
    } else if (uniscribe_active) {
        state.hook = L"Activo + UI/USP10";
    } else {
        state.hook = ui_text_active ? L"Activo + UI" : L"Activo";
    }
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    if (window) InvalidateRect(window, nullptr, FALSE);
}

inline void SetStatusOverlayWorker(bool ready) {
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.opus = ready ? L"Conectado" : L"Iniciando / sin conexión";
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}

inline void SetStatusOverlayCounters(std::uint32_t captured,
                                     std::uint32_t shown,
                                     std::uint32_t pending,
                                     std::uint32_t errors,
                                     std::uint32_t cache_entries,
                                     std::uint32_t translated,
                                     std::uint32_t cache_hits,
                                     std::uint32_t unclassified) {
    constexpr std::uint32_t maximum = 1000000;
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.captured = (std::min)(captured, maximum);
    state.shown = (std::min)(shown, maximum);
    state.pending = (std::min)(pending, maximum);
    state.errors = (std::min)(errors, maximum);
    state.cache_entries = (std::min)(cache_entries, maximum);
    state.translated = (std::min)(translated, maximum);
    state.cache_hits = (std::min)(cache_hits, maximum);
    state.unclassified = (std::min)(unclassified, maximum);
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}

inline void SetStatusOverlayUiCounters(std::uint32_t captured,
                                       std::uint32_t shown,
                                       std::uint32_t calls,
                                       std::uint32_t gcp_calls = 0,
                                       std::uint32_t glyph_render_calls = 0) {
    constexpr std::uint32_t maximum = 1000000;
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.ui_captured = (std::min)(captured, maximum);
    state.ui_shown = (std::min)(shown, maximum);
    state.ui_calls = (std::min)(calls, maximum);
    state.gcp_calls = (std::min)(gcp_calls, maximum);
    state.glyph_render_calls = (std::min)(glyph_render_calls, maximum);
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}


inline void SetStatusOverlayPckCounters(std::uint32_t scenes,
                                           std::uint32_t strings) {
    constexpr std::uint32_t maximum = 1000000;
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.pck_patched_scenes = (std::min)(scenes, maximum);
    state.pck_patched_strings = (std::min)(strings, maximum);
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}

inline void SetStatusOverlayD3DXCounters(std::uint32_t factories,
                                          std::uint32_t fonts,
                                          std::uint32_t preloads,
                                          std::uint32_t draws,
                                          std::uint32_t choice_seen,
                                          std::uint32_t choice_displayed) {
    constexpr std::uint32_t maximum = 1000000;
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.d3dx_factories = (std::min)(factories, maximum);
    state.d3dx_fonts = (std::min)(fonts, maximum);
    state.d3dx_preloads = (std::min)(preloads, maximum);
    state.d3dx_draws = (std::min)(draws, maximum);
    state.choice_seen = (std::min)(choice_seen, maximum);
    state.choice_displayed = (std::min)(choice_displayed, maximum);
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}



inline void SetStatusOverlaySelbtnBuilderStatus(bool active,
                                                  std::uint32_t calls) {
    constexpr std::uint32_t maximum = 1000000;
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.selbtn_builder_active = active;
    state.selbtn_builder_calls = (std::min)(calls, maximum);
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}

inline void ToggleStatusOverlayPanel() {
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.panel_open = !state.panel_open;
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    NotifyStatusOverlayChanged(window);
}

inline LRESULT CALLBACK SiglusOverlayWindowProc(
    HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    switch (message) {
    case WM_ERASEBKGND:
        return 1;
    case WM_MOUSEACTIVATE:
        return MA_NOACTIVATE;
    case WM_NCHITTEST:
        return HTTRANSPARENT;
    case WM_APP + 0x51:
        InvalidateRect(window, nullptr, TRUE);
        return 0;
    case WM_PAINT: {
        PAINTSTRUCT paint{};
        HDC dc = BeginPaint(window, &paint);
        RECT client{};
        GetClientRect(window, &client);

        HBRUSH background = CreateSolidBrush(RGB(16, 25, 43));
        FillRect(dc, &client, background);
        DeleteObject(background);

        SetBkMode(dc, TRANSPARENT);
        SetTextColor(dc, RGB(245, 248, 255));
        HFONT font = CreateFontW(
            -14, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE,
            DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
            CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
        HGDIOBJ previous = font ? SelectObject(dc, font) : nullptr;
        const auto snapshot = SnapshotStatusOverlay();
        const std::wstring label = FormatStatusOverlayText(snapshot);
        if (snapshot.panel_open) {
            client.left += 12;
            client.top += 8;
            client.right -= 12;
            client.bottom -= 8;
            DrawTextW(dc, label.c_str(), static_cast<int>(label.size()), &client,
                      DT_LEFT | DT_TOP | DT_WORDBREAK | DT_NOPREFIX);
        } else {
            DrawTextW(dc, label.c_str(), static_cast<int>(label.size()), &client,
                      DT_CENTER | DT_VCENTER | DT_SINGLELINE |
                          DT_END_ELLIPSIS | DT_NOPREFIX);
        }
        if (previous) SelectObject(dc, font);
        if (font) DeleteObject(font);

        EndPaint(window, &paint);
        return 0;
    }
    case WM_CLOSE:
        DestroyWindow(window);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    default:
        return DefWindowProcW(window, message, wparam, lparam);
    }
}

inline DWORD WINAPI SiglusOverlayThread(void*) {
    constexpr wchar_t class_name[] = L"IA_SIGLUS_LIVE_STATUS_RA16";
    HINSTANCE instance = GetModuleHandleW(nullptr);

    WNDCLASSEXW window_class{};
    window_class.cbSize = sizeof(window_class);
    window_class.lpfnWndProc = &SiglusOverlayWindowProc;
    window_class.hInstance = instance;
    window_class.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
    window_class.hbrBackground = static_cast<HBRUSH>(GetStockObject(BLACK_BRUSH));
    window_class.lpszClassName = class_name;

    if (!RegisterClassExW(&window_class) &&
        GetLastError() != ERROR_CLASS_ALREADY_EXISTS) {
        InterlockedExchange(&SiglusOverlay().started, 0);
        return 1;
    }

    constexpr int width = 330;
    constexpr int compact_height = 30;
    constexpr int expanded_height = 260;
    const RECT bounds = SiglusOverlayBounds();
    const int left = static_cast<int>(bounds.left) + 8;
    const int right = static_cast<int>(bounds.right) - width - 8;
    const int x = (std::max)(left, right);
    const int y = static_cast<int>(bounds.top) + 8;

    HWND window = CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED,
        class_name, L"", WS_POPUP | WS_BORDER,
        x, y, width, compact_height, nullptr, nullptr, instance, nullptr);
    if (!window) {
        InterlockedExchange(&SiglusOverlay().started, 0);
        return 2;
    }

    SetLayeredWindowAttributes(window, 0, 232, LWA_ALPHA);
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.window = window;
    ReleaseSRWLockExclusive(&state.lock);

    ShowWindow(window, SW_SHOWNOACTIVATE);
    UpdateWindow(window);
    SetWindowPos(window, HWND_TOPMOST, x, y, width, compact_height,
                 SWP_NOACTIVATE | SWP_SHOWWINDOW);

    bool f10_was_down = false;
    ULONGLONG last_position_update = 0;
    bool running = true;
    while (running) {
        const SHORT key_state = GetAsyncKeyState(VK_F10);
        const bool f10_is_down = (key_state & 0x8000) != 0;
        if (f10_is_down && !f10_was_down) {
            ToggleStatusOverlayPanel();
            last_position_update = 0;
        }
        f10_was_down = f10_is_down;

        MSG message{};
        while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
            if (message.message == WM_QUIT) {
                running = false;
                break;
            }
            TranslateMessage(&message);
            DispatchMessageW(&message);
        }

        const ULONGLONG now = GetTickCount64();
        if (running && now - last_position_update >= 250) {
            const RECT current = SiglusOverlayBounds();
            const int current_left = static_cast<int>(current.left) + 8;
            const int current_right = static_cast<int>(current.right) - width - 8;
            const int current_x = (std::max)(current_left, current_right);
            const int current_y = static_cast<int>(current.top) + 8;
            const int height = SiglusOverlayPanelOpen() ? expanded_height : compact_height;
            SetWindowPos(window, HWND_TOPMOST, current_x, current_y,
                         width, height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
            last_position_update = now;
        }

        if (WaitForSingleObject(GetCurrentProcess(), 0) == WAIT_OBJECT_0) {
            running = false;
        }
        if (running) Sleep(40);
    }

    if (IsWindow(window)) DestroyWindow(window);
    AcquireSRWLockExclusive(&state.lock);
    state.window = nullptr;
    ReleaseSRWLockExclusive(&state.lock);
    InterlockedExchange(&state.started, 0);
    UnregisterClassW(class_name, instance);
    return 0;
}

inline bool StartStatusOverlay() {
    auto& state = SiglusOverlay();
    if (InterlockedCompareExchange(&state.started, 1, 0) != 0) return true;

    HANDLE thread = CreateThread(nullptr, 0, SiglusOverlayThread, nullptr, 0, nullptr);
    if (!thread) {
        InterlockedExchange(&state.started, 0);
        return false;
    }
    CloseHandle(thread);
    return true;
}

template <typename Event, typename TryGet, typename IsPending>
bool WaitForLiveTranslation(const Event& event, std::wstring& translated,
                            TryGet try_get, IsPending is_pending,
                            DWORD timeout_ms) {
    if (event.length == 0) return false;
    const ULONGLONG deadline = GetTickCount64() + timeout_ms;
    while (GetTickCount64() < deadline) {
        if (try_get(event.text, event.length, translated)) return true;
        // Do not hold the game's message thread after the worker has rejected
        // or completed this request without a cacheable translation.
        if (!is_pending(event.text, event.length)) return false;
        if ((GetAsyncKeyState(VK_ESCAPE) & 0x8000) != 0) break;
        Sleep(40);
    }
    return try_get(event.text, event.length, translated);
}

} // namespace ia::siglus_live
