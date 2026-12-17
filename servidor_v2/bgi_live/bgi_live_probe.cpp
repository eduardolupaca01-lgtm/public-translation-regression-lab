#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdio>
#include <cwchar>
#include <cstring>

using GetHookedFn = BOOL (WINAPI*)();
using GetLastFn = const wchar_t* (WINAPI*)();
using TranslateScenarioFn = int (WINAPI*)(const char*,char*,int);

int wmain(int argc, wchar_t** argv) {
    if (argc != 3) return 2;
    SetEnvironmentVariableW(L"IA_BGI_BRIDGE_PATH", argv[2]);
    SetEnvironmentVariableW(L"IA_BGI_DISABLE_OVERLAY", L"1");
    HMODULE module = LoadLibraryW(argv[1]);
    if (!module) return 3;
    auto hooked = (GetHookedFn)GetProcAddress(module, "IA_BGI_GetHooked");
    auto last = (GetLastFn)GetProcAddress(module, "IA_BGI_GetLastTranslation");
    auto scenario = (TranslateScenarioFn)GetProcAddress(module, "IA_BGI_TranslateScenarioTest");
    if (!hooked || !last || !scenario || !hooked()) return 4;

    HDC dc = CreateCompatibleDC(nullptr);
    if (!dc) return 5;
    HFONT font = CreateFontW(-18, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
        SHIFTJIS_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
        FIXED_PITCH | FF_DONTCARE, L"MS Gothic");
    HGDIOBJ old = SelectObject(dc, font);
    char source[64] = {};
    int count = WideCharToMultiByte(932, 0, L"こんにちは", -1, source, sizeof(source), nullptr, nullptr);
    if (count <= 1) return 6;
    if (!TextOutA(dc, 0, 0, source, count - 1)) return 7;
    const wchar_t* translated = last();
    if (!translated || wcscmp(translated, L"Hola") != 0) return 8;
    wprintf(L"IA_BGI_JA_TEST_PASS: %ls\n", translated);
    count = WideCharToMultiByte(932, 0, L"Hello there", -1, source, sizeof(source), nullptr, nullptr);
    if (count <= 1 || !TextOutA(dc, 0, 24, source, count - 1)) return 9;
    translated = last();
    if (!translated || wcscmp(translated, L"Hola mundo") != 0) return 10;
    wprintf(L"IA_BGI_EN_TEST_PASS: %ls\n", translated);
    char translatedScenario[1024] = {};
    if (scenario("Itsuki", translatedScenario, sizeof(translatedScenario))) return 11;
    if (!scenario("What do you think about that Lady?", translatedScenario, sizeof(translatedScenario))) return 12;
    if (strcmp(translatedScenario, "Que piensas de esa chica?") != 0) return 13;
    wprintf(L"IA_BGI_SCENARIO_TEST_PASS: %hs\n", translatedScenario);
    SelectObject(dc, old);
    DeleteObject(font);
    DeleteDC(dc);
    FreeLibrary(module);
    return 0;
}
