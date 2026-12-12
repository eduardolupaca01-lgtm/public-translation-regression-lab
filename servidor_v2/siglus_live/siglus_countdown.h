#pragma once

#include <windows.h>

#include <algorithm>
#include <cstdint>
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

template <typename Event, typename TryGet>
bool WaitForFirstDialogueTranslation(const Event& event,
                                     std::wstring& translated,
                                     TryGet try_get) {
    if (event.length == 0) return false;

    const ULONGLONG started = GetTickCount64();
    const ULONGLONG deadline = started + 25000;
    constexpr int width = 184;
    constexpr int height = 32;
    constexpr DWORD minimum_visible_ms = 1200;

    const RECT bounds = SiglusOverlayBounds();
    const int minimum_x = static_cast<int>(bounds.left) + 8;
    const int right_limit = static_cast<int>(bounds.right) - width - 8;
    const int x = (std::max)(minimum_x, right_limit);
    const int y = bounds.top + 8;

    HWND overlay = CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED,
        L"STATIC", L"IA Traductora: 25 s",
        WS_POPUP | WS_BORDER | SS_CENTER | SS_CENTERIMAGE,
        x, y, width, height, nullptr, nullptr,
        GetModuleHandleW(nullptr), nullptr);

    if (overlay) {
        SetLayeredWindowAttributes(overlay, 0, 235, LWA_ALPHA);
        SetWindowPos(overlay, HWND_TOPMOST, x, y, width, height,
                     SWP_NOACTIVATE | SWP_SHOWWINDOW);
        ShowWindow(overlay, SW_SHOWNOACTIVATE);
        UpdateWindow(overlay);
    }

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
        if (overlay && remaining != previous_remaining) {
            previous_remaining = remaining;
            wchar_t label[96]{};
            swprintf_s(label, L"IA Traductora: %lu s",
                       static_cast<unsigned long>(remaining));
            SetWindowTextW(overlay, label);
            UpdateWindow(overlay);
        }
        Sleep(100);
    }

    if (!found) found = try_get(event.text, event.length, translated);

    // Keep a successful preparation indicator visible long enough to be
    // noticed, even when OPUS responds almost immediately.
    if (found && overlay) {
        const ULONGLONG visible_until = started + minimum_visible_ms;
        while (GetTickCount64() < visible_until &&
               (GetAsyncKeyState(VK_ESCAPE) & 0x8000) == 0) {
            Sleep(25);
        }
    }

    if (overlay) DestroyWindow(overlay);
    return found;
}

} // namespace ia::siglus_live
