#pragma once

// SIGLUS LIVE RA01: independent, fail-closed structural locator for msg::add_msg.
// The byte shapes describe the engine's bracket handling, glyph-count and pen
// bookkeeping. This file is a new implementation; it does not reuse third-party
// hook code.

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <sstream>
#include <string>
#include <vector>

namespace ia::siglus_live {

enum class TextRole : std::uint8_t {
    unknown = 0,
    line = 1,
    name = 2,
    backlog = 3,
    ui = 4
};

struct CodeRange {
    std::uint32_t rva;
    const std::uint8_t* data;
    std::size_t size;
};

struct CallSite {
    std::uint32_t return_rva;
    TextRole role;
};

struct ScanResult {
    bool ok = false;
    std::uint32_t add_msg_rva = 0;
    const char* reason = "not_scanned";
    std::vector<CallSite> callers;
};

struct TextRenderScanResult {
    bool ok = false;
    std::uint32_t text_render_rva = 0;
    const char* reason = "not_scanned";
};

struct PatternByte {
    std::uint8_t low = 0;
    std::uint8_t high = 0;
    bool wildcard = false;
};

struct Pattern {
    std::vector<PatternByte> bytes;
};

inline int HexNibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

inline bool ParseHexByte(const std::string& token, std::uint8_t& value) {
    if (token.size() != 2) return false;
    const int a = HexNibble(token[0]);
    const int b = HexNibble(token[1]);
    if (a < 0 || b < 0) return false;
    value = static_cast<std::uint8_t>((a << 4) | b);
    return true;
}

inline Pattern ParsePattern(const char* source) {
    Pattern result;
    std::istringstream input(source ? source : "");
    std::string token;
    while (input >> token) {
        PatternByte byte;
        if (token == "??" || token == "?") {
            byte.wildcard = true;
        } else {
            const auto dash = token.find('-');
            if (dash == std::string::npos) {
                if (!ParseHexByte(token, byte.low)) return Pattern{};
                byte.high = byte.low;
            } else {
                if (dash != 2 || token.size() != 5 ||
                    !ParseHexByte(token.substr(0, 2), byte.low) ||
                    !ParseHexByte(token.substr(3, 2), byte.high) ||
                    byte.low > byte.high) {
                    return Pattern{};
                }
            }
        }
        result.bytes.push_back(byte);
    }
    return result;
}

inline bool Matches(const std::uint8_t* data, std::size_t available,
                    const Pattern& pattern) {
    if (!data || pattern.bytes.empty() || available < pattern.bytes.size()) return false;
    for (std::size_t i = 0; i < pattern.bytes.size(); ++i) {
        const auto& expected = pattern.bytes[i];
        if (!expected.wildcard &&
            (data[i] < expected.low || data[i] > expected.high)) {
            return false;
        }
    }
    return true;
}

inline std::uint16_t ReadU16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] | (static_cast<std::uint16_t>(p[1]) << 8));
}

inline std::int32_t ReadI32(const std::uint8_t* p) {
    std::int32_t value = 0;
    std::memcpy(&value, p, sizeof(value));
    return value;
}

inline bool FindFirst(const std::uint8_t* data, std::size_t size,
                      std::size_t begin, std::size_t end,
                      const Pattern& pattern, std::size_t& found) {
    if (end > size) end = size;
    if (begin > end || pattern.bytes.empty()) return false;
    for (std::size_t i = begin; i + pattern.bytes.size() <= end; ++i) {
        if (Matches(data + i, size - i, pattern)) {
            found = i;
            return true;
        }
    }
    return false;
}

inline bool FindLast(const std::uint8_t* data, std::size_t size,
                     std::size_t begin, std::size_t end,
                     const Pattern& pattern, std::size_t& found) {
    if (end > size) end = size;
    if (begin > end || pattern.bytes.empty()) return false;
    bool matched = false;
    for (std::size_t i = begin; i + pattern.bytes.size() <= end; ++i) {
        if (Matches(data + i, size - i, pattern)) {
            found = i;
            matched = true;
        }
    }
    return matched;
}

inline bool TailMatches(const CodeRange& range, std::size_t call_offset,
                        const Pattern& pattern) {
    if (call_offset < pattern.bytes.size()) return false;
    const auto start = call_offset - pattern.bytes.size();
    return Matches(range.data + start, range.size - start, pattern);
}

inline TextRole ClassifyCallSite(const CodeRange& range, std::size_t call_offset) {
    static const Pattern line = ParsePattern("ff 75 0c ff 75 08");
    static const Pattern line_legacy = ParsePattern("8d 45 ?? 8b ce 50 8d 45 ?? 50");
    static const Pattern name = ParsePattern("6a 00 ff 75 08 89 86 ?? ?? 00 00");
    static const Pattern backlog = ParsePattern("6a 00 51 8d 4e ??");
    if (TailMatches(range, call_offset, line) ||
        TailMatches(range, call_offset, line_legacy)) return TextRole::line;
    if (TailMatches(range, call_offset, name)) return TextRole::name;
    if (TailMatches(range, call_offset, backlog)) return TextRole::backlog;
    return TextRole::unknown;
}

inline TextRenderScanResult FindTextRender(
    const std::vector<CodeRange>& executable_ranges) {
    // Rewrite+ Steam x86 text-object renderer. Its first argument is a
    // render-context object whose +0x44 field points to an MSVC std::wstring.
    // ECX/this +0x28 is the glyph stride, not a string. The security-cookie
    // address is build-specific, so only those four bytes are wildcarded.
    // Ambiguous or missing matches fail closed.
    static const Pattern text_render = ParsePattern(
        "55 8b ec 81 ec ac 00 00 00 a1 ?? ?? ?? ?? 33 c5 89 45 fc "
        "80 7d 0c 00 53 56 57 8b f9 89 7d a0 8b 87 48 01 00 00 "
        "8b 5f 28 89 45 90 8b 87 4c 01 00 00");

    TextRenderScanResult result;
    std::size_t matches = 0;
    for (const auto& range : executable_ranges) {
        if (!range.data || range.size == 0) continue;
        for (std::size_t i = 0; i + text_render.bytes.size() <= range.size; ++i) {
            if (!Matches(range.data + i, range.size - i, text_render)) continue;
            if (++matches > 1) {
                result.reason = "ambiguous_text_render";
                return result;
            }
            result.text_render_rva =
                range.rva + static_cast<std::uint32_t>(i);
        }
    }
    if (matches == 0) {
        result.reason = "text_render_missing";
        return result;
    }
    result.ok = true;
    result.reason = "ok";
    return result;
}

inline ScanResult FindAddMsg(const std::vector<CodeRange>& executable_ranges) {
    static const Pattern bracket_check = ParsePattern(
        "81 f8-ff 0c 30 00 00 74 ?? "
        "81 f8-ff 0e 30 00 00 74 ?? "
        "81 f8-ff 08 ff 00 00");
    static const Pattern function_prologue = ParsePattern(
        "cc 55 8b ec 6a ff 68 ?? ?? ?? ?? 64 a1 00 00 00 00");
    // ModRM register bits differ between supported SiglusEngine builds
    // (for example 8B 8E / 2B 8E and 8B 96 / 03 96). Match the opcode
    // shape first, then validate the paired disp32 operands below.
    static const Pattern glyph_count = ParsePattern(
        "8b ?? ?? ?? 00 00 b8 ?? ?? ?? ?? 2b ?? ?? ?? 00 00");
    static const Pattern pen_advance = ParsePattern(
        "8b ?? ?? ?? 00 00 03 ?? ?? ?? 00 00");

    ScanResult result;
    const CodeRange* owner = nullptr;
    std::size_t bracket_offset = 0;
    std::size_t bracket_count = 0;

    for (const auto& range : executable_ranges) {
        if (!range.data || range.size == 0) continue;
        for (std::size_t i = 0; i + bracket_check.bytes.size() <= range.size; ++i) {
            if (!Matches(range.data + i, range.size - i, bracket_check)) continue;
            owner = &range;
            bracket_offset = i;
            if (++bracket_count > 1) {
                result.reason = "ambiguous_bracket_check";
                return result;
            }
        }
    }
    if (bracket_count == 0 || owner == nullptr) {
        result.reason = "bracket_check_missing";
        return result;
    }

    const std::size_t prologue_begin =
        bracket_offset > 0x800 ? bracket_offset - 0x800 : 0;
    std::size_t prologue_offset = 0;
    if (!FindLast(owner->data, owner->size, prologue_begin, bracket_offset,
                  function_prologue, prologue_offset)) {
        result.reason = "add_msg_prologue_missing";
        return result;
    }

    const std::size_t function_begin = prologue_offset + 1; // skip INT3 padding
    std::size_t count_offset = 0;
    if (!FindFirst(owner->data, owner->size, function_begin, bracket_offset,
                   glyph_count, count_offset)) {
        result.reason = "glyph_count_missing";
        return result;
    }
    const auto count_modrm = owner->data[count_offset + 1];
    const auto count_sub_modrm = owner->data[count_offset + 12];
    if (count_modrm != count_sub_modrm || (count_modrm & 0xc0) != 0x80) {
        result.reason = "glyph_count_encoding_mismatch";
        return result;
    }
    if (ReadU16(owner->data + count_offset + 2) !=
        static_cast<std::uint16_t>(ReadU16(owner->data + count_offset + 13) + 4)) {
        result.reason = "glyph_vector_relation_mismatch";
        return result;
    }

    std::size_t pen_offset = 0;
    if (!FindFirst(owner->data, owner->size, function_begin, bracket_offset,
                   pen_advance, pen_offset)) {
        result.reason = "pen_advance_missing";
        return result;
    }
    const auto pen_modrm = owner->data[pen_offset + 1];
    const auto pen_add_modrm = owner->data[pen_offset + 7];
    if (pen_modrm != pen_add_modrm || (pen_modrm & 0xc0) != 0x80) {
        result.reason = "pen_advance_encoding_mismatch";
        return result;
    }

    result.add_msg_rva = owner->rva +
        static_cast<std::uint32_t>(function_begin);

    std::size_t line_callers = 0;
    for (const auto& range : executable_ranges) {
        if (!range.data || range.size < 5) continue;
        for (std::size_t i = 0; i + 5 <= range.size; ++i) {
            if (range.data[i] != 0xe8) continue;
            const std::uint32_t return_rva =
                range.rva + static_cast<std::uint32_t>(i + 5);
            const std::uint32_t target_rva = return_rva +
                static_cast<std::uint32_t>(ReadI32(range.data + i + 1));
            if (target_rva != result.add_msg_rva) continue;
            if (result.callers.size() >= 16) {
                result.reason = "too_many_add_msg_callers";
                result.callers.clear();
                return result;
            }
            const auto role = ClassifyCallSite(range, i);
            if (role == TextRole::line) ++line_callers;
            result.callers.push_back({return_rva, role});
        }
    }
    if (result.callers.empty() || line_callers == 0) {
        result.reason = "mwnd_print_call_missing";
        result.callers.clear();
        return result;
    }

    result.ok = true;
    result.reason = "ok";
    return result;
}

inline TextRole RoleForReturn(const ScanResult& scan, std::uint32_t return_rva) {
    for (const auto& caller : scan.callers) {
        if (caller.return_rva == return_rva) return caller.role;
    }
    return TextRole::unknown;
}

inline const char* RoleName(TextRole role) {
    switch (role) {
        case TextRole::line: return "line";
        case TextRole::name: return "name";
        case TextRole::backlog: return "backlog";
        case TextRole::ui: return "ui";
        default: return "other";
    }
}


struct UniquePatternResult {
    std::uintptr_t address{};
    std::size_t matches{};
};

inline UniquePatternResult FindUniquePattern(
    const std::vector<CodeRange>& executable_ranges,
    const std::uint8_t* pattern, const char* mask,
    std::size_t pattern_size) noexcept {
    UniquePatternResult result{};
    if (!pattern || !mask || pattern_size == 0 ||
        std::strlen(mask) != pattern_size) {
        return result;
    }
    for (std::size_t i = 0; i < pattern_size; ++i) {
        if (mask[i] != 'x' && mask[i] != '?') return result;
    }

    for (const auto& range : executable_ranges) {
        if (!range.data || range.size < pattern_size) continue;
        for (std::size_t offset = 0;
             offset <= range.size - pattern_size; ++offset) {
            bool matches = true;
            for (std::size_t byte = 0; byte < pattern_size; ++byte) {
                if (mask[byte] == 'x' &&
                    range.data[offset + byte] != pattern[byte]) {
                    matches = false;
                    break;
                }
            }
            if (!matches) continue;
            ++result.matches;
            if (result.matches == 1) {
                result.address = reinterpret_cast<std::uintptr_t>(
                    range.data + offset);
            } else {
                result.address = 0;
            }
        }
    }
    return result;
}

struct SiglusSelectionHookScanResult {
    std::uintptr_t item_ctor{};
    std::uintptr_t item_copy_ctor{};
    std::uintptr_t item_dtor{};
    std::uintptr_t wstring_assign_substr{};
    std::size_t item_ctor_matches{};
    std::size_t item_copy_ctor_matches{};
    std::size_t item_dtor_matches{};
    std::size_t wstring_assign_matches{};

    bool complete() const noexcept {
        return item_ctor != 0 && item_copy_ctor != 0 && item_dtor != 0 &&
               wstring_assign_substr != 0 &&
               item_ctor_matches == 1 && item_copy_ctor_matches == 1 &&
               item_dtor_matches == 1 && wstring_assign_matches == 1;
    }
};

// These signatures identify the selection-item lifecycle and MSVC
// std::wstring substring-assignment routine in the supported x86 engine.
// The scanner receives executable PE sections only and fails closed if any
// target is missing or ambiguous.
inline SiglusSelectionHookScanResult FindSelectionHookTargets(
    const std::vector<CodeRange>& executable_ranges) {
    static constexpr std::uint8_t item_ctor_pattern[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x1C,0x53,0x56,0x57,0x33,
        0xFF,0x33,0xC0,0x39,0x7D,0x0C,0x8B,0xF1,0x0F,0x84,
        0x00,0x00,0x00,0x00,0x8B,0x45,0x08,0x8B,0x0C,0x38
    };
    static constexpr char item_ctor_mask[] =
        "xxxxxxxxxxxxxxxxxxxx????xxxxxx";
    static constexpr std::uint8_t item_copy_pattern[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x20,0x53,0x56,0x57,0x8B,
        0xF9,0x33,0xF6,0x8B,0x45,0x08,0x8B,0x48,0x14,0x83,
        0xF9,0x08,0x72,0x04
    };
    static constexpr char item_copy_mask[] = "xxxxxxxxxxxxxxxxxxxxxxxx";
    static constexpr std::uint8_t item_dtor_pattern[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x18,0x53,0x56,0x57,0x8B,
        0xF9,0x33,0xC0,0x89,0x45,0xE8,0x8B,0x4F,0x14,0x83,0xF9,0x08
    };
    static constexpr char item_dtor_mask[] = "xxxxxxxxxxxxxxxxxxxxxx";
    static constexpr std::uint8_t wstring_assign_pattern[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x0C,0x53,0x56,0x57,0x8B,
        0xF9,0x8B,0x45,0x08,0x8B,0x70,0x10,0x8B,0x45,0x0C,
        0x8B,0x4D,0x10
    };
    static constexpr char wstring_assign_mask[] = "xxxxxxxxxxxxxxxxxxxxxxx";

    static_assert(sizeof(item_ctor_mask) - 1 == sizeof(item_ctor_pattern),
                  "SELBTN item constructor signature mask length mismatch");
    static_assert(sizeof(item_copy_mask) - 1 == sizeof(item_copy_pattern),
                  "SELBTN item copy signature mask length mismatch");
    static_assert(sizeof(item_dtor_mask) - 1 == sizeof(item_dtor_pattern),
                  "SELBTN item destructor signature mask length mismatch");
    static_assert(sizeof(wstring_assign_mask) - 1 == sizeof(wstring_assign_pattern),
                  "SELBTN wstring signature mask length mismatch");

    const auto ctor = FindUniquePattern(executable_ranges, item_ctor_pattern,
                                        item_ctor_mask, sizeof(item_ctor_pattern));
    const auto copy_ctor = FindUniquePattern(executable_ranges, item_copy_pattern,
                                             item_copy_mask, sizeof(item_copy_pattern));
    const auto dtor = FindUniquePattern(executable_ranges, item_dtor_pattern,
                                        item_dtor_mask, sizeof(item_dtor_pattern));
    const auto assign = FindUniquePattern(executable_ranges, wstring_assign_pattern,
                                          wstring_assign_mask, sizeof(wstring_assign_pattern));

    SiglusSelectionHookScanResult result{};
    result.item_ctor = ctor.address;
    result.item_ctor_matches = ctor.matches;
    result.item_copy_ctor = copy_ctor.address;
    result.item_copy_ctor_matches = copy_ctor.matches;
    result.item_dtor = dtor.address;
    result.item_dtor_matches = dtor.matches;
    result.wstring_assign_substr = assign.address;
    result.wstring_assign_matches = assign.matches;
    return result;
}
} // namespace ia::siglus_live
