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
    int cache_lookups = 0;
    int cache_pending_checks = 0;
    const ULONGLONG cache_started = GetTickCount64();
    const bool cache_result = ia::siglus_live::WaitForFirstDialogueTranslation(
        event, output,
        [&](const wchar_t*, std::size_t, std::wstring& translated) {
            ++cache_lookups;
            translated = L"texto traducido";
            return true;
        },
        [&](const wchar_t*, std::size_t) {
            ++cache_pending_checks;
            return false;
        },
        500);
    const ULONGLONG cache_elapsed = GetTickCount64() - cache_started;
    const bool cache_immediate = cache_result &&
        output == L"texto traducido" && cache_lookups == 1 &&
        cache_pending_checks == 0 && cache_elapsed < 200;

    int rejected_lookups = 0;
    int rejected_pending_checks = 0;
    const ULONGLONG rejected_started = GetTickCount64();
    const bool rejected_result = ia::siglus_live::WaitForFirstDialogueTranslation(
        event, output,
        [&](const wchar_t*, std::size_t, std::wstring&) {
            ++rejected_lookups;
            return false;
        },
        [&](const wchar_t*, std::size_t) {
            ++rejected_pending_checks;
            return false;
        },
        500);
    const ULONGLONG rejected_elapsed = GetTickCount64() - rejected_started;
    const bool rejected_immediate = !rejected_result &&
        rejected_lookups == 1 && rejected_pending_checks == 1 &&
        rejected_elapsed < 200;

    std::cout << (cache_immediate ? "PASS " : "FAIL ")
              << "prewarmed_first_dialogue_has_no_artificial_delay\n";
    std::cout << (rejected_immediate ? "PASS " : "FAIL ")
              << "completed_rejection_returns_without_waiting\n";
    return cache_immediate && rejected_immediate ? 0 : 1;
}
