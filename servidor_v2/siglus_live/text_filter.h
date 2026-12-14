#pragma once

#include <cstddef>\n#include <cwchar>

namespace ia::siglus_live {

inline bool IsAsciiLetter(wchar_t value) {
    return (value >= L'A' && value <= L'Z') ||
           (value >= L'a' && value <= L'z');
}

inline bool IsTranslatableCodepoint(wchar_t value) {
    return IsAsciiLetter(value) ||
           (value >= 0x3040 && value <= 0x309F) || // Hiragana
           (value >= 0x30A0 && value <= 0x30FF) || // Katakana
           (value >= 0x3400 && value <= 0x4DBF) || // CJK Extension A
           (value >= 0x4E00 && value <= 0x9FFF) || // CJK Unified
           (value >= 0xF900 && value <= 0xFAFF) || // CJK Compatibility
           (value >= 0xFF66 && value <= 0xFF9F);   // Half-width Katakana
}

inline int SelbtnSourceIndex(const wchar_t* text, std::size_t length) {
    if (!text || length == 0 || length > 2048) return -1;
    wchar_t normalized[64]{};
    std::size_t used = 0;
    bool pending_space = false;

    for (std::size_t i = 0; i < length; ++i) {
        wchar_t value = text[i];

        // Remove Siglus control tokens without changing the visible label.
        if (value == L'\\') {
            std::size_t token = i + 1;
            if (token < length && text[token] == L'\\') ++token;
            if (token < length && IsAsciiLetter(text[token])) {
                while (token + 1 < length && IsAsciiLetter(text[token + 1])) ++token;
                if (token + 1 < length && text[token + 1] == L'[') {
                    std::size_t end = token + 2;
                    while (end < length && end - (token + 2) <= 80 &&
                           text[end] != L']' && text[end] != L'\\r' &&
                           text[end] != L'\\n') ++end;
                    if (end < length && text[end] == L']') token = end;
                }
            }
            if (token < length) i = token;
            continue;
        }

        // Remove inline brace/angle markup (including opening and closing tags).
        if (value == L'{' || value == L'<') {
            const wchar_t closing = value == L'{' ? L'}' : L'>';
            std::size_t end = i + 1;
            while (end < length && end - (i + 1) <= 80 &&
                   text[end] != closing && text[end] != L'\\r' &&
                   text[end] != L'\\n') ++end;
            if (end < length && text[end] == closing) {
                i = end;
                continue;
            }
        }

        if (value == L' ' || value == L'\\t' ||
            value == L'\\r' || value == L'\\n') {
            pending_space = used != 0;
            continue;
        }
        if (pending_space) {
            if (used + 1 >= sizeof(normalized) / sizeof(normalized[0])) return -1;
            normalized[used++] = L' ';
            pending_space = false;
        }
        if (used + 1 >= sizeof(normalized) / sizeof(normalized[0])) return -1;
        if (value >= L'A' && value <= L'Z') value += (L'a' - L'A');
        normalized[used++] = value;
    }

    static constexpr wchar_t likes[] = L"use something she likes";
    static constexpr wchar_t dislikes[] = L"use something she dislikes";
    if (used == (sizeof(likes) / sizeof(likes[0])) - 1 &&
        std::wmemcmp(normalized, likes, used) == 0) return 0;
    if (used == (sizeof(dislikes) / sizeof(dislikes[0])) - 1 &&
        std::wmemcmp(normalized, dislikes, used) == 0) return 1;
    return -1;
}

inline bool HasTranslatableText(const wchar_t* text, std::size_t length) {
    if (!text || length == 0) return false;

    for (std::size_t i = 0; i < length; ++i) {
        const wchar_t value = text[i];

        // Siglus control/escape tokens: \n, \V[12], \\command, etc.
        if (value == L'\\') {
            std::size_t token = i + 1;
            if (token < length && text[token] == L'\\') ++token;
            if (token < length && IsAsciiLetter(text[token])) {
                while (token + 1 < length && IsAsciiLetter(text[token + 1])) ++token;
                if (token + 1 < length && text[token + 1] == L'[') {
                    std::size_t end = token + 2;
                    while (end < length && end - (token + 2) <= 80 &&
                           text[end] != L']' && text[end] != L'\r' &&
                           text[end] != L'\n') {
                        ++end;
                    }
                    if (end < length && text[end] == L']') token = end;
                }
            }
            if (token < length) i = token;
            continue;
        }

        // printf-style engine placeholders such as %s, %04d or %1.2f.
        if (value == L'%') {
            std::size_t end = i + 1;
            while (end < length &&
                   (text[end] == L'$' || text[end] == L'+' ||
                    text[end] == L'#' || text[end] == L'0' ||
                    text[end] == L'-' || text[end] == L' ' ||
                    (text[end] >= L'0' && text[end] <= L'9') ||
                    text[end] == L'.' || text[end] == L'h' ||
                    text[end] == L'l' || text[end] == L'L' ||
                    text[end] == L'z' || text[end] == L'j' ||
                    text[end] == L't')) {
                ++end;
            }
            if (end < length &&
                (text[end] == L'd' || text[end] == L'i' ||
                 text[end] == L'u' || text[end] == L'o' ||
                 text[end] == L'x' || text[end] == L'X' ||
                 text[end] == L'f' || text[end] == L'F' ||
                 text[end] == L'e' || text[end] == L'E' ||
                 text[end] == L'g' || text[end] == L'G' ||
                 text[end] == L'a' || text[end] == L'A' ||
                 text[end] == L'c' || text[end] == L's' ||
                 text[end] == L'p' || text[end] == L'n' ||
                 text[end] == L'%')) {
                i = end;
                continue;
            }
        }

        // Siglus markup placeholders in braces/angle brackets are not prose.
        if (value == L'{' || value == L'<') {
            const wchar_t closing = value == L'{' ? L'}' : L'>';
            std::size_t end = i + 1;
            while (end < length && end - (i + 1) <= 80 &&
                   text[end] != closing && text[end] != L'\r' &&
                   text[end] != L'\n') {
                ++end;
            }
            if (end < length && text[end] == closing) {
                i = end;
                continue;
            }
        }

        if (IsTranslatableCodepoint(value)) return true;
    }
    return false;
}

} // namespace ia::siglus_live
