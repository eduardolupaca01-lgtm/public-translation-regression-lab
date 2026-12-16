#pragma once

// SIGLUS LIVE RA01: independent, fail-closed structural locator for msg::add_msg.
// The byte shapes describe the engine's bracket handling, glyph-count and pen
// bookkeeping. This file is a new implementation; it does not reuse third-party
// hook code.

#include <algorithm>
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

struct GlyphTextRenderScanResult {
    bool ok = false;
    std::uint32_t glyph_text_render_rva = 0;
    const char* reason = "not_scanned";
};

struct SelbtnBuilderScanResult {
    bool ok = false;
    std::uint32_t builder_rva = 0;
    std::uint32_t selbtn_push_call_rva = 0;
    std::uint32_t glyph_vector_push_rva = 0;
    std::uint32_t stack_bytes = 0;
    const char* reason = "not_scanned";
};

// Verified x86 stack layout for Rewrite's glyph renderer. These are the
// eight stack arguments after ECX/this, beginning at [ebp+0x08]. The context
// object is NOT the text pointer: source is [ebp+0x0c], count is [ebp+0x10],
// and the ANSI/Unicode selector is [ebp+0x20].
#pragma pack(push, 4)
struct GlyphTextRendererStackArgs32 {
    std::uint32_t context;  // [ebp+0x08]
    std::uint32_t text;     // [ebp+0x0c]
    std::int32_t count;     // [ebp+0x10]
    std::uint32_t arg4;     // [ebp+0x14]
    std::uint32_t flags;    // [ebp+0x18]
    std::uint32_t arg6;     // [ebp+0x1c]
    std::uint32_t is_wide;  // [ebp+0x20]
    std::uint32_t arg8;     // [ebp+0x24]
};
#pragma pack(pop)

static_assert(sizeof(GlyphTextRendererStackArgs32) == 0x20,
              "Unexpected Rewrite glyph-renderer x86 stack size");
static_assert(offsetof(GlyphTextRendererStackArgs32, text) == 0x04 &&
              offsetof(GlyphTextRendererStackArgs32, count) == 0x08 &&
              offsetof(GlyphTextRendererStackArgs32, is_wide) == 0x18,
              "Rewrite glyph-renderer x86 argument offsets changed");

// The Rewrite Steam SELBTN item builder is __thiscall with twelve 32-bit
// stack arguments. Its first argument, [ebp+0x08], is an MSVC x86 wstring.
#pragma pack(push, 4)
struct SelbtnBuilderStackArgs32 {
    std::uint32_t text;   // [ebp+0x08]
    std::uint32_t arg2;   // [ebp+0x0c]
    std::uint32_t arg3;   // [ebp+0x10]
    std::uint32_t arg4;   // [ebp+0x14]
    std::uint32_t arg5;   // [ebp+0x18]
    std::uint32_t arg6;   // [ebp+0x1c]
    std::uint32_t arg7;   // [ebp+0x20]
    std::uint32_t arg8;   // [ebp+0x24]
    std::uint32_t arg9;   // [ebp+0x28]
    std::uint32_t arg10;  // [ebp+0x2c]
    std::uint32_t arg11;  // [ebp+0x30]
    std::uint32_t arg12;  // [ebp+0x34]
};
#pragma pack(pop)

static_assert(sizeof(SelbtnBuilderStackArgs32) == 0x30 &&
              offsetof(SelbtnBuilderStackArgs32, arg12) == 0x2c,
              "Rewrite SELBTN builder x86 stack layout changed");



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


inline GlyphTextRenderScanResult FindGlyphTextRenderer(
    const std::vector<CodeRange>& executable_ranges) {
    // Rewrite+ Steam x86 C_elm text/glyph renderer. Disassembly of the
    // supplied PE shows stack arg 1 [ebp+0x08] is a context/interface object,
    // arg 2 [ebp+0x0c] is the source string, arg 3 [ebp+0x10] is its count,
    // and arg 7 [ebp+0x20] selects ANSI/Unicode. The context is used again
    // through its vtable at function exit, so the detour must preserve it.
    // The renderer builds glyphs after GCP; replace here, not inside GCP.
    // The relative branch target is build-specific and wildcarded.
    static const Pattern glyph_renderer = ParsePattern(
        "55 8b ec 81 ec a8 00 00 00 8b 45 0c 53 8b d9 33 c9 3b c1 "
        "56 8b 75 10 89 4d 8c 75 04 3b f1 75 09 f7 45 18 80 fa fd ff "
        "74 0a b8 6c 08 76 88 e9 ?? ?? ?? ??");

    GlyphTextRenderScanResult result;
    std::size_t matches = 0;
    for (const auto& range : executable_ranges) {
        if (!range.data || range.size == 0) continue;
        for (std::size_t i = 0; i + glyph_renderer.bytes.size() <= range.size; ++i) {
            if (!Matches(range.data + i, range.size - i, glyph_renderer)) continue;
            if (++matches > 1) {
                result.reason = "ambiguous_glyph_text_renderer";
                return result;
            }
            result.glyph_text_render_rva =
                range.rva + static_cast<std::uint32_t>(i);
        }
    }
    if (matches == 0) {
        result.reason = "glyph_text_renderer_missing";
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


inline SelbtnBuilderScanResult FindSelbtnBuilder(
    const std::vector<CodeRange>& executable_ranges,
    const ScanResult& add_msg_scan) {
    // The Rewrite Steam selection builder receives each option as an MSVC
    // std::wstring and expands it into the glyph vector. Locate its unique
    // vector<moji>::push_back call site, then validate the enclosing function,
    // the string argument, the 0x30-byte callee cleanup, and the other known
    // text-role call sites that share the same push_back target. No RVA is
    // hard-coded; ambiguous or unknown layouts fail closed.
    static const Pattern selbtn_push_call = ParsePattern(
        "50 89 bd ?? ?? ff ff 89 9d ?? ?? ff ff 89 95 ?? ?? ff ff "
        "e8 ?? ?? ?? ??");
    static const Pattern selbtn_push_tail = ParsePattern(
        "50 89 bd ?? ?? ff ff 89 9d ?? ?? ff ff 89 95 ?? ?? ff ff");
    static const Pattern function_prologue = ParsePattern(
        "cc 55 8b ec 6a ff 68 ?? ?? ?? ?? 64 a1 00 00 00 00");
    static const Pattern string_argument = ParsePattern("8b 75 08");
    static const Pattern string_capacity = ParsePattern("83 7e 14 08");
    static const Pattern stack_cleanup = ParsePattern("c2 30 00");
    static const Pattern ruby_push = ParsePattern(
        "c6 85 ?? ?? ff ff 01");
    // The add_msg print caller uses EBX in one build and ESI in the
    // supplied SteamEN executable. Keep both exact forms; do not broaden
    // the match to arbitrary callers.
    static const Pattern print_push_ebx = ParsePattern(
        "8d 85 ?? ?? ff ff 50 8d 8b ?? ?? 00 00");
    static const Pattern print_push_esi = ParsePattern(
        "8d 85 ?? ?? ff ff 50 8d 8e ?? ?? 00 00");
    static const Pattern name_push = ParsePattern(
        "8d 8f ?? ?? 00 00 8d 85 ?? ?? ff ff 50");
    static const Pattern msgsel_push = ParsePattern(
        "50 8d 89 ?? ?? 00 00 c7 85 ?? ?? ff ff 00 00 00 00");

    SelbtnBuilderScanResult result;
    if (!add_msg_scan.ok || add_msg_scan.add_msg_rva == 0) {
        result.reason = "add_msg_scan_unavailable";
        return result;
    }

    const CodeRange* owner = nullptr;
    std::size_t call_offset = 0;
    std::uint32_t push_target = 0;
    std::size_t selbtn_matches = 0;
    for (const auto& range : executable_ranges) {
        if (!range.data || range.size == 0) continue;
        for (std::size_t i = 0;
             i + selbtn_push_call.bytes.size() <= range.size; ++i) {
            if (!Matches(range.data + i, range.size - i, selbtn_push_call)) {
                continue;
            }
            if (++selbtn_matches > 1) {
                result.reason = "ambiguous_selbtn_push_call";
                return result;
            }
            owner = &range;
            call_offset = i + 19; // E8 follows the 19-byte SELBTN call-site tail.
            const std::uint32_t return_rva = range.rva +
                static_cast<std::uint32_t>(call_offset + 5);
            push_target = return_rva +
                static_cast<std::uint32_t>(ReadI32(range.data + call_offset + 1));
        }
    }
    if (selbtn_matches == 0 || owner == nullptr) {
        result.reason = "selbtn_push_call_missing";
        return result;
    }

    bool push_target_in_code = false;
    for (const auto& range : executable_ranges) {
        const std::uint64_t begin = range.rva;
        const std::uint64_t end = begin + range.size;
        if (push_target >= begin && push_target < end) {
            push_target_in_code = true;
            break;
        }
    }
    if (!push_target_in_code) {
        result.reason = "glyph_vector_push_target_outside_code";
        return result;
    }

    const std::size_t prologue_begin =
        call_offset > 0x800 ? call_offset - 0x800 : 0;
    std::size_t prologue_offset = 0;
    if (!FindLast(owner->data, owner->size, prologue_begin, call_offset,
                  function_prologue, prologue_offset)) {
        result.reason = "selbtn_builder_prologue_missing";
        return result;
    }
    const std::size_t builder_begin = prologue_offset + 1; // Skip INT3 padding.
    const std::size_t argument_end =
        (std::min)(call_offset, builder_begin + 0x100);
    std::size_t string_argument_offset = 0;
    if (!FindFirst(owner->data, owner->size, builder_begin, argument_end,
                   string_argument, string_argument_offset)) {
        result.reason = "selbtn_builder_string_argument_missing";
        return result;
    }
    std::size_t string_capacity_offset = 0;
    if (!FindFirst(owner->data, owner->size,
                   string_argument_offset + string_argument.bytes.size(),
                   argument_end, string_capacity, string_capacity_offset) ||
        string_capacity_offset <= string_argument_offset) {
        result.reason = "selbtn_builder_msvc_string_layout_missing";
        return result;
    }

    const std::size_t cleanup_begin = call_offset + 5;
    const std::size_t cleanup_end =
        (std::min)(owner->size, cleanup_begin + 0x800);
    std::size_t cleanup_offset = 0;
    if (!FindFirst(owner->data, owner->size, cleanup_begin, cleanup_end,
                   stack_cleanup, cleanup_offset) ||
        cleanup_offset <= call_offset) {
        result.reason = "selbtn_builder_stack_cleanup_missing";
        return result;
    }
    const std::uint32_t stack_bytes =
        static_cast<std::uint32_t>(owner->data[cleanup_offset + 1]) |
        (static_cast<std::uint32_t>(owner->data[cleanup_offset + 2]) << 8);
    if (stack_bytes != sizeof(SelbtnBuilderStackArgs32)) {
        result.reason = "selbtn_builder_stack_cleanup_mismatch";
        return result;
    }

    std::size_t ruby_calls = 0;
    std::size_t name_calls = 0;
    std::size_t msgsel_calls = 0;
    std::size_t selbtn_calls = 0;
    std::size_t print_calls = 0;
    std::size_t other_calls = 0;
    for (const auto& range : executable_ranges) {
        if (!range.data || range.size < 5) continue;
        for (std::size_t i = 0; i + 5 <= range.size; ++i) {
            if (range.data[i] != 0xe8) continue;
            const std::uint32_t return_rva = range.rva +
                static_cast<std::uint32_t>(i + 5);
            const std::uint32_t target_rva = return_rva +
                static_cast<std::uint32_t>(ReadI32(range.data + i + 1));
            if (target_rva != push_target) continue;

            if (TailMatches(range, i, selbtn_push_tail)) {
                ++selbtn_calls;
            } else if (TailMatches(range, i, ruby_push)) {
                ++ruby_calls;
            } else if (TailMatches(range, i, name_push)) {
                ++name_calls;
            } else if (TailMatches(range, i, msgsel_push)) {
                ++msgsel_calls;
            } else if (TailMatches(range, i, print_push_ebx) ||
                       TailMatches(range, i, print_push_esi)) {
                const std::uint32_t call_rva =
                    range.rva + static_cast<std::uint32_t>(i);
                if (call_rva >= add_msg_scan.add_msg_rva &&
                    call_rva - add_msg_scan.add_msg_rva < 0x1000) {
                    ++print_calls;
                } else {
                    ++other_calls;
                }
            } else {
                ++other_calls;
            }
        }
    }
    if (ruby_calls != 2 || name_calls != 1 || msgsel_calls != 1 ||
        selbtn_calls != 1 || print_calls != 1 || other_calls != 0) {
        result.reason = "glyph_vector_push_role_map_mismatch";
        return result;
    }

    result.builder_rva = owner->rva +
        static_cast<std::uint32_t>(builder_begin);
    result.selbtn_push_call_rva = owner->rva +
        static_cast<std::uint32_t>(call_offset);
    result.glyph_vector_push_rva = push_target;
    result.stack_bytes = stack_bytes;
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

} // namespace ia::siglus_live
