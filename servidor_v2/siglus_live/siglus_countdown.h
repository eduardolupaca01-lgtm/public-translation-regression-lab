#pragma once

#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cwchar>
#include <string>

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

struct SiglusOverlayState {
    SRWLOCK lock = SRWLOCK_INIT;
    std::wstring text = L"IA Traductora | F10";
    HWND window = nullptr;
    volatile LONG started = 0;
    bool visible = true;
};

inline SiglusOverlayState& SiglusOverlay() {
    static SiglusOverlayState state;
    return state;
}

inline std::wstring SiglusOverlayText() {
    auto& state = SiglusOverlay();
    AcquireSRWLockShared(&state.lock);
    std::wstring text = state.text;
    ReleaseSRWLockShared(&state.lock);
    return text;
}

inline void SetStatusOverlayText(const wchar_t* text) {
    auto& state = SiglusOverlay();
    AcquireSRWLockExclusive(&state.lock);
    state.text = (text && *text) ? text : L"IA Traductora | F10";
    HWND window = state.window;
    ReleaseSRWLockExclusive(&state.lock);
    if (window && IsWindow(window)) {
        PostMessageW(window, WM_APP + 0x51, 0, 0);
    }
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
            -16, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE,
            DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
            CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
        HGDIOBJ previous = font ? SelectObject(dc, font) : nullptr;
        std::wstring label = SiglusOverlayText();
        DrawTextW(dc, label.c_str(), static_cast<int>(label.size()), &client,
                  DT_CENTER | DT_VCENTER | DT_SINGLELINE |
                      DT_END_ELLIPSIS | DT_NOPREFIX);
        if (previous) SelectObject(dc, previous);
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

    constexpr int width = 232;
    constexpr int height = 30;
    const RECT bounds = SiglusOverlayBounds();
    const int left = static_cast<int>(bounds.left) + 8;
    const int right = static_cast<int>(bounds.right) - width - 8;
    const int x = (std::max)(left, right);
    const int y = static_cast<int>(bounds.top) + 8;

    HWND window = CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED,
        class_name, L"", WS_POPUP | WS_BORDER,
        x, y, width, height, nullptr, nullptr, instance, nullptr);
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
    SetWindowPos(window, HWND_TOPMOST, x, y, width, height,
                 SWP_NOACTIVATE | SWP_SHOWWINDOW);

    bool f10_was_down = false;
    ULONGLONG last_position_update = 0;
    bool running = true;
    while (running) {
        const SHORT key_state = GetAsyncKeyState(VK_F10);
        const bool f10_is_down = (key_state & 0x8000) != 0;
        if (f10_is_down && !f10_was_down) {
            state.visible = !state.visible;
            ShowWindow(window, state.visible ? SW_SHOWNOACTIVATE : SW_HIDE);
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
        if (running && state.visible && now - last_position_update >= 250) {
            const RECT current = SiglusOverlayBounds();
            const int current_left = static_cast<int>(current.left) + 8;
            const int current_right = static_cast<int>(current.right) - width - 8;
            const int current_x = (std::max)(current_left, current_right);
            const int current_y = static_cast<int>(current.top) + 8;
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

template <typename Event, typename TryGet>
bool WaitForFirstDialogueTranslation(const Event& event,
                                     std::wstring& translated,
                                     TryGet try_get) {
    if (event.length == 0) return false;

    StartStatusOverlay();
    SetStatusOverlayText(L"IA Traductora: 25 s");

    const ULONGLONG started = GetTickCount64();
    const ULONGLONG deadline = started + 25000;
    const ULONGLONG minimum_visible_until = started + 1200;
    DWORD previous_remaining = 0xffffffff;
    bool found = false;

    while (GetTickCount64() < deadline) {
        if (try_get(event.text, event.length, translated)) {
            found = true;
            break;
        }
        if ((GetAsyncKeyState(VK_ESCAPE) & 0x8000) != 0) break;

        const ULONGLONG now = GetTickCount64();
        const DWORD remaining = static_cast<DWORD>(
            (deadline > now ? deadline - now : 0) / 1000 + 1);
        if (remaining != previous_remaining) {
            previous_remaining = remaining;
            wchar_t label[96]{};
            swprintf_s(label, L"IA Traductora: %lu s",
                       static_cast<unsigned long>(remaining));
            SetStatusOverlayText(label);
        }
        Sleep(50);
    }

    if (!found) found = try_get(event.text, event.length, translated);
    while (GetTickCount64() < minimum_visible_until) Sleep(25);

    SetStatusOverlayText(found ? L"IA Traductora | F10"
                               : L"IA Traductora: pendiente | F10");
    return found;
}

template <typename Event, typename TryGet>
bool WaitForLiveTranslation(const Event& event, std::wstring& translated,
                            TryGet try_get, DWORD timeout_ms) {
    if (event.length == 0) return false;
    const ULONGLONG deadline = GetTickCount64() + timeout_ms;
    while (GetTickCount64() < deadline) {
        if (try_get(event.text, event.length, translated)) return true;
        if ((GetAsyncKeyState(VK_ESCAPE) & 0x8000) != 0) break;
        Sleep(40);
    }
    return try_get(event.text, event.length, translated);
}

} // namespace ia::siglus_live
