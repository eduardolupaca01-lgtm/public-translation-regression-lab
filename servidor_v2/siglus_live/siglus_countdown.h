#pragma once

#include <windows.h>

#include <cwchar>
#include <string>

namespace ia::siglus_live {

template <typename Event, typename TryGet>
bool WaitForFirstDialogueTranslation(const Event& event,
                                     std::wstring& translated,
                                     TryGet try_get) {
    if (event.length == 0) return false;
    const ULONGLONG deadline = GetTickCount64() + 25000;
    constexpr int width = 430;
    constexpr int height = 66;
    const int x = (GetSystemMetrics(SM_CXSCREEN) - width) / 2;
    HWND overlay = CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        L"STATIC", L"Preparando IA: 25 s\r\nESC para continuar",
        WS_POPUP | WS_BORDER | SS_CENTER | SS_CENTERIMAGE,
        x, 28, width, height, nullptr, nullptr,
        GetModuleHandleW(nullptr), nullptr);
    if (!overlay) return false;

    ShowWindow(overlay, SW_SHOWNOACTIVATE);
    UpdateWindow(overlay);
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
            wchar_t label[128]{};
            swprintf_s(label, L"Preparando IA: %lu s\r\nESC para continuar",
                       static_cast<unsigned long>(remaining));
            SetWindowTextW(overlay, label);
            UpdateWindow(overlay);
        }
        Sleep(100);
    }
    if (!found) found = try_get(event.text, event.length, translated);
    DestroyWindow(overlay);
    return found;
}

} // namespace ia::siglus_live
