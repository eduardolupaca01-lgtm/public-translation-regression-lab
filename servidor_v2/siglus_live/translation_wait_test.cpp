#include "siglus_countdown.h"

#include <iostream>
#include <string>

struct WaitEvent {
    const wchar_t* text;
    std::size_t length;
};

int main() {
    const WaitEvent event{L"quoted", 6};
    std::wstring output;
    int lookups = 0;
    const ULONGLONG started = GetTickCount64();
    const bool result = ia::siglus_live::WaitForLiveTranslation(
        event, output,
        [&](const wchar_t*, std::size_t, std::wstring&) {
            ++lookups;
            return false;
        },
        [](const wchar_t*, std::size_t) { return false; },
        8000);
    const ULONGLONG elapsed = GetTickCount64() - started;
    const bool immediate = !result && lookups == 1 && elapsed < 200;

    std::cout << (immediate ? "PASS " : "FAIL ")
              << "completed_rejection_returns_without_waiting\n";
    return immediate ? 0 : 1;
}
