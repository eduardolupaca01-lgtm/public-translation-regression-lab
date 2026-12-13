#include "siglus_countdown.h"

#include <iostream>
#include <string>

struct WaitEvent {
    const wchar_t* text;
    std::size_t length;
};

int main() {
    const WaitEvent event{L"\"quoted\"", 8};
    std::wstring output;

    int rejected_lookups = 0;
    const ULONGLONG rejected_started = GetTickCount64();
    const bool rejected_result = ia::siglus_live::WaitForLiveTranslation(
        event, output,
        [&](const wchar_t*, std::size_t, std::wstring&) {
            ++rejected_lookups;
            return false;
        },
        [](const wchar_t*, std::size_t) { return false; },
        8000);
    const ULONGLONG rejected_elapsed = GetTickCount64() - rejected_started;
    const bool rejected_immediate = !rejected_result &&
        rejected_lookups == 1 && rejected_elapsed < 200;

    int pending_lookups = 0;
    const bool pending_result = ia::siglus_live::WaitForLiveTranslation(
        event, output,
        [&](const wchar_t*, std::size_t, std::wstring& translated) {
            if (++pending_lookups == 2) {
                translated = L"texto traducido";
                return true;
            }
            return false;
        },
        [](const wchar_t*, std::size_t) { return true; },
        500);
    const bool pending_translation_preserved =
        pending_result && output == L"texto traducido";

    std::cout << (rejected_immediate ? "PASS " : "FAIL ")
              << "completed_rejection_returns_without_waiting\n";
    std::cout << (pending_translation_preserved ? "PASS " : "FAIL ")
              << "pending_translation_remains_available\n";
    return rejected_immediate && pending_translation_preserved ? 0 : 1;
}
