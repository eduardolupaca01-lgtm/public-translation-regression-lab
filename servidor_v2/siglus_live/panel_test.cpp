#include "siglus_countdown.h"

#include <iostream>
#include <string>

using ia::siglus_live::FormatStatusOverlayText;
using ia::siglus_live::SiglusOverlaySnapshot;

int main() {
    SiglusOverlaySnapshot snapshot{};
    snapshot.panel_open = true;
    snapshot.hook = L"Activo + UI/RENDER/GCP/USP10";
    snapshot.opus = L"Conectado";
    snapshot.captured = 12;
    snapshot.shown = 9;
    snapshot.pending = 2;
    snapshot.errors = 1;
    snapshot.cache_entries = 140;
    snapshot.translated = 7;
    snapshot.cache_hits = 5;
    snapshot.unclassified = 3;
    snapshot.ui_captured = 4;
    snapshot.ui_shown = 2;
    snapshot.gcp_calls = 42;
    snapshot.glyph_render_calls = 123;
    snapshot.d3dx_factories = 4;
    snapshot.d3dx_fonts = 1;
    snapshot.d3dx_preloads = 6;
    snapshot.d3dx_draws = 9;
    snapshot.choice_seen = 2;
    snapshot.choice_displayed = 2;
    snapshot.selbtn_builder_active = true;
    snapshot.selbtn_builder_calls = 5;
    snapshot.pck_patched_scenes = 1;
    snapshot.pck_patched_strings = 2;

    const std::wstring panel = FormatStatusOverlayText(snapshot);
    const bool panel_ok =
        panel.find(L"Hook: Activo + UI/RENDER/GCP/USP10") != std::wstring::npos &&
        panel.find(L"OPUS: Conectado") != std::wstring::npos &&
        panel.find(L"Capturados: 12") != std::wstring::npos &&
        panel.find(L"Mostrados: 9") != std::wstring::npos &&
        panel.find(L"Pendientes: 2") != std::wstring::npos &&
        panel.find(L"Errores: 1") != std::wstring::npos &&
        panel.find(L"Memoria: 140") != std::wstring::npos &&
        panel.find(L"Nuevas: 7") != std::wstring::npos &&
        panel.find(L"Desde caché: 5") != std::wstring::npos &&
        panel.find(L"Otros: 3") != std::wstring::npos &&
        panel.find(L"UI: 4 capturados / 2 mostrados") != std::wstring::npos &&
        panel.find(L"GCP: llamadas 42") != std::wstring::npos &&
        panel.find(L"RENDER: llamadas 123") != std::wstring::npos &&
        panel.find(L"D3DX: fábricas 4 / fuentes 1 / precargas 6 / dibujos 9") != std::wstring::npos &&
        panel.find(L"SELBTN LIVE: hook activo / llamadas 5 / detectados 2 / mostrados 2") != std::wstring::npos &&
        panel.find(L"SELBTN PCK:") == std::wstring::npos;

    snapshot.panel_open = false;
    snapshot.label = L"IA Traductora | F10";
    const std::wstring compact = FormatStatusOverlayText(snapshot);
    const bool compact_ok = compact == snapshot.label;

    struct WaitEvent {
        const wchar_t* text;
        std::size_t length;
    };
    const WaitEvent wait_event{L"\"quoted\"", 8};
    std::wstring ignored;
    int rejected_lookups = 0;
    const ULONGLONG reject_started = GetTickCount64();
    const bool rejected_wait_result = ia::siglus_live::WaitForLiveTranslation(
        wait_event, ignored,
        [&](const wchar_t*, std::size_t, std::wstring&) {
            ++rejected_lookups;
            return false;
        },
        [](const wchar_t*, std::size_t) { return false; },
        8000);
    const ULONGLONG reject_elapsed = GetTickCount64() - reject_started;
    const bool rejection_is_immediate =
        !rejected_wait_result && rejected_lookups == 1 && reject_elapsed < 200;

    int ready_lookups = 0;
    std::wstring ready_text;
    const bool pending_wait_result = ia::siglus_live::WaitForLiveTranslation(
        wait_event, ready_text,
        [&](const wchar_t*, std::size_t, std::wstring& output) {
            if (++ready_lookups == 2) {
                output = L"citado";
                return true;
            }
            return false;
        },
        [](const wchar_t*, std::size_t) { return true; },
        8000);
    const bool pending_translation_is_preserved =
        pending_wait_result && ready_text == L"citado";

    std::cout << (panel_ok ? "PASS " : "FAIL ") << "diagnostic_panel_contains_live_metrics\n";
    std::cout << (compact_ok ? "PASS " : "FAIL ") << "compact_indicator_remains_visible\n";
    std::cout << (rejection_is_immediate ? "PASS " : "FAIL ") << "worker_rejection_does_not_hold_game_thread\n";
    std::cout << (pending_translation_is_preserved ? "PASS " : "FAIL ") << "pending_translation_is_still_used\n";
    return panel_ok && compact_ok && rejection_is_immediate &&
        pending_translation_is_preserved ? 0 : 1;
}
