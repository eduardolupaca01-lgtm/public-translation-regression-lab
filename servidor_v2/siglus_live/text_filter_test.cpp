#include "text_filter.h"

#include <cwchar>
#include <iostream>

using ia::siglus_live::HasTranslatableText;

int main() {
    const bool punctuation_skipped =
        !HasTranslatableText(L" · · · · · · ", 13) &&
        !HasTranslatableText(L"……", 2) &&
        !HasTranslatableText(L"\"...\"", 5);
    const wchar_t control_only[] = L"\\V[12] %04d {name} <ruby>";
    const wchar_t double_slash_control[] = L"\\\\command";
    const bool controls_skipped =
        !HasTranslatableText(control_only, sizeof(control_only) / sizeof(wchar_t) - 1) &&
        !HasTranslatableText(double_slash_control,
            sizeof(double_slash_control) / sizeof(wchar_t) - 1);
    const wchar_t option_likes[] = L"Use something she likes";
    const wchar_t option_dislikes[] = L"Use something she dislikes";
    const wchar_t option_likes_formatted[] = L"\\\\C[2]  Use something she likes  \\C[0]";
    const wchar_t option_dislikes_tagged[] =
        L"<color=white>Use something she dislikes</color>";
    const bool selbtn_normalization = 
        ia::siglus_live::SelbtnSourceIndex(option_likes, std::wcslen(option_likes)) == 0 &&
        ia::siglus_live::SelbtnSourceIndex(option_dislikes, std::wcslen(option_dislikes)) == 1 &&
        ia::siglus_live::SelbtnSourceIndex(option_likes_formatted,
            std::wcslen(option_likes_formatted)) == 0 &&
        ia::siglus_live::SelbtnSourceIndex(option_dislikes_tagged,
            std::wcslen(option_dislikes_tagged)) == 1 &&
        ia::siglus_live::SelbtnSourceIndex(L"Use something she dislikes more",\n            std::wcslen(L"Use something she dislikes more")) == -1;

    const bool quoted_prose_kept =
        HasTranslatableText(L"\"texto\"", 7) &&
        HasTranslatableText(L"「こんにちは。」", 8) &&
        HasTranslatableText(L"Forest", 6) &&
        HasTranslatableText(option_likes, std::wcslen(option_likes)) &&
        HasTranslatableText(option_dislikes, std::wcslen(option_dislikes));

    std::cout << (punctuation_skipped ? "PASS " : "FAIL ")
              << "punctuation_only_messages_do_not_enter_opus\n";
    std::cout << (controls_skipped ? "PASS " : "FAIL ")
              << "engine_control_tokens_do_not_enter_opus\n";
    std::cout << (quoted_prose_kept ? "PASS " : "FAIL ")
              << "quoted_prose_remains_translatable\n";
    std::cout << (selbtn_normalization ? "PASS " : "FAIL ")
              << "selbtn_labels_match_through_engine_markup_and_spacing\n";
    return punctuation_skipped && controls_skipped && quoted_prose_kept &&
           selbtn_normalization ? 0 : 1;
}
