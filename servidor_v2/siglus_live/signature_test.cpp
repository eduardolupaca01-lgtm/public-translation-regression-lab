#include "signature.h"

#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using ia::siglus_live::CodeRange;
using ia::siglus_live::FindAddMsg;
using ia::siglus_live::FindTextRender;
using ia::siglus_live::FindSelectionHookTargets;
using ia::siglus_live::TextRole;

namespace {

void Put(std::vector<std::uint8_t>& bytes, std::size_t offset,
         const std::uint8_t* data, std::size_t size) {
    if (offset + size > bytes.size()) throw std::runtime_error("fixture bounds");
    std::memcpy(bytes.data() + offset, data, size);
}

template <std::size_t N>
void Put(std::vector<std::uint8_t>& bytes, std::size_t offset,
         const std::uint8_t (&data)[N]) {
    Put(bytes, offset, data, N);
}

std::vector<std::uint8_t> Fixture() {
    std::vector<std::uint8_t> bytes(0x2000, 0x90);
    const std::uint8_t prologue[] = {
        0xcc, 0x55, 0x8b, 0xec, 0x6a, 0xff, 0x68, 0x11, 0x22,
        0x33, 0x44, 0x64, 0xa1, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t count[] = {
        0x8b, 0x8b, 0x00, 0x01, 0x00, 0x00, 0xb8, 0x11, 0x22,
        0x33, 0x44, 0x2b, 0x8b, 0xfc, 0x00, 0x00, 0x00
    };
    const std::uint8_t pen[] = {
        0x8b, 0x8b, 0x20, 0x01, 0x00, 0x00, 0x03, 0x8b,
        0x24, 0x01, 0x00, 0x00
    };
    const std::uint8_t bracket[] = {
        0x81, 0xf8, 0x0c, 0x30, 0x00, 0x00, 0x74, 0x0a,
        0x81, 0xf8, 0x0e, 0x30, 0x00, 0x00, 0x74, 0x0a,
        0x81, 0xf8, 0x08, 0xff, 0x00, 0x00
    };
    const std::uint8_t line_tail[] = {
        0xff, 0x75, 0x0c, 0xff, 0x75, 0x08
    };

    Put(bytes, 0x100, prologue);
    Put(bytes, 0x180, count);
    Put(bytes, 0x1b0, pen);
    Put(bytes, 0x300, bracket);
    Put(bytes, 0x900, line_tail);

    const std::size_t call_offset = 0x900 + sizeof(line_tail);
    bytes[call_offset] = 0xe8;
    const std::int32_t relative =
        static_cast<std::int32_t>(0x101) -
        static_cast<std::int32_t>(call_offset + 5);
    std::memcpy(bytes.data() + call_offset + 1, &relative, sizeof(relative));
    return bytes;
}

int Check(bool condition, const char* name) {
    std::cout << (condition ? "PASS " : "FAIL ") << name << '\n';
    return condition ? 0 : 1;
}

} // namespace


std::vector<std::uint8_t> TextRenderFixture() {
    std::vector<std::uint8_t> bytes(0x1000, 0x90);
    const std::uint8_t renderer[] = {
        0x55, 0x8b, 0xec, 0x81, 0xec, 0xac, 0x00, 0x00, 0x00,
        0xa1, 0x11, 0x22, 0x33, 0x44, 0x33, 0xc5, 0x89, 0x45,
        0xfc, 0x80, 0x7d, 0x0c, 0x00, 0x53, 0x56, 0x57, 0x8b,
        0xf9, 0x89, 0x7d, 0xa0, 0x8b, 0x87, 0x48, 0x01, 0x00,
        0x00, 0x8b, 0x5f, 0x28, 0x89, 0x45, 0x90, 0x8b, 0x87,
        0x4c, 0x01, 0x00, 0x00
    };
    std::memcpy(bytes.data() + 0x200, renderer, sizeof(renderer));
    return bytes;
}

std::vector<std::uint8_t> RewriteSteamFixture() {
    std::vector<std::uint8_t> bytes(0x2000, 0x90);
    const std::uint8_t prologue[] = {
        0xcc, 0x55, 0x8b, 0xec, 0x6a, 0xff, 0x68, 0x8f, 0xde,
        0x9b, 0x00, 0x64, 0xa1, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t glyph_count[] = {
        0x8b, 0x8e, 0xb0, 0x01, 0x00, 0x00, 0xb8, 0x71, 0xf8,
        0x42, 0x8a, 0x2b, 0x8e, 0xac, 0x01, 0x00, 0x00
    };
    const std::uint8_t pen_advance[] = {
        0x8b, 0x96, 0xec, 0x00, 0x00, 0x00,
        0x03, 0x96, 0xe4, 0x00, 0x00, 0x00
    };
    const std::uint8_t bracket_check[] = {
        0x81, 0xf9, 0x0c, 0x30, 0x00, 0x00, 0x74, 0x10,
        0x81, 0xf9, 0x0e, 0x30, 0x00, 0x00, 0x74, 0x08,
        0x81, 0xf9, 0x08, 0xff, 0x00, 0x00
    };
    const std::uint8_t line[] = {
        0xff, 0x75, 0x0c, 0xff, 0x75, 0x08
    };
    const std::uint8_t name[] = {
        0x6a, 0x00, 0xff, 0x75, 0x08, 0x89, 0x86,
        0xf0, 0x00, 0x00, 0x00
    };
    const std::uint8_t backlog[] = {
        0x6a, 0x00, 0x51, 0x8d, 0x4e, 0x4c
    };

    Put(bytes, 0x100, prologue);
    Put(bytes, 0x180, glyph_count);
    Put(bytes, 0x1b0, pen_advance);
    Put(bytes, 0x300, bracket_check);

    auto put_call = [&](std::size_t offset, const std::uint8_t* prefix,
                        std::size_t prefix_size) {
        Put(bytes, offset, prefix, prefix_size);
        const std::size_t call_offset = offset + prefix_size;
        bytes[call_offset] = 0xe8;
        const std::int32_t relative =
            static_cast<std::int32_t>(0x101) -
            static_cast<std::int32_t>(call_offset + 5);
        std::memcpy(bytes.data() + call_offset + 1, &relative, sizeof(relative));
    };

    put_call(0x900, line, sizeof(line));
    put_call(0xa00, name, sizeof(name));
    put_call(0xb00, backlog, sizeof(backlog));
    put_call(0xc00, backlog, sizeof(backlog));
    return bytes;
}

std::vector<std::uint8_t> SelectionHookFixture() {
    std::vector<std::uint8_t> bytes(0x1000, 0x90);
    const std::uint8_t item_ctor[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x1C,0x53,0x56,0x57,0x33,
        0xFF,0x33,0xC0,0x39,0x7D,0x0C,0x8B,0xF1,0x0F,0x84,
        0x00,0x00,0x00,0x00,0x8B,0x45,0x08,0x8B,0x0C,0x38
    };
    const std::uint8_t item_copy[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x20,0x53,0x56,0x57,0x8B,
        0xF9,0x33,0xF6,0x8B,0x45,0x08,0x8B,0x48,0x14,0x83,
        0xF9,0x08,0x72,0x04
    };
    const std::uint8_t item_dtor[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x18,0x53,0x56,0x57,0x8B,
        0xF9,0x33,0xC0,0x89,0x45,0xE8,0x8B,0x4F,0x14,0x83,
        0xF9,0x08
    };
    const std::uint8_t wstring_assign[] = {
        0x55,0x8B,0xEC,0x83,0xEC,0x0C,0x53,0x56,0x57,0x8B,
        0xF9,0x8B,0x45,0x08,0x8B,0x70,0x10,0x8B,0x45,0x0C,
        0x8B,0x4D,0x10
    };
    Put(bytes, 0x100, item_ctor);
    Put(bytes, 0x200, item_copy);
    Put(bytes, 0x300, item_dtor);
    Put(bytes, 0x400, wstring_assign);
    return bytes;
}

int main() {
    int failures = 0;
    auto bytes = Fixture();
    std::vector<CodeRange> ranges{{0, bytes.data(), bytes.size()}};

    auto scan = FindAddMsg(ranges);
    failures += Check(scan.ok, "unique_structural_match");
    failures += Check(scan.add_msg_rva == 0x101, "function_entry_after_int3");
    failures += Check(scan.callers.size() == 1, "caller_inventory");
    failures += Check(scan.callers.size() == 1 &&
                      scan.callers[0].role == TextRole::line,
                      "mwnd_print_role");

    auto register_variants = bytes;
    register_variants[0x181] = 0x8e;
    register_variants[0x18c] = 0x8e;
    register_variants[0x1b1] = 0x96;
    register_variants[0x1b7] = 0x96;
    std::vector<CodeRange> register_variant_ranges{
        {0, register_variants.data(), register_variants.size()}
    };
    const auto register_variant_scan = FindAddMsg(register_variant_ranges);
    failures += Check(register_variant_scan.ok &&
                      register_variant_scan.add_msg_rva == 0x101,
                      "register_variants_keep_real_siglus_layout");

    auto mismatched_registers = register_variants;
    mismatched_registers[0x18c] = 0x8f;
    std::vector<CodeRange> mismatched_register_ranges{
        {0, mismatched_registers.data(), mismatched_registers.size()}
    };
    const auto mismatched_register_scan = FindAddMsg(mismatched_register_ranges);
    failures += Check(!mismatched_register_scan.ok &&
                      std::string(mismatched_register_scan.reason) ==
                          "glyph_count_encoding_mismatch",
                      "mismatched_register_pair_fails_closed");

    auto duplicate = bytes;
    std::memcpy(duplicate.data() + 0x500, duplicate.data() + 0x300, 22);
    std::vector<CodeRange> duplicate_ranges{{0, duplicate.data(), duplicate.size()}};
    const auto duplicate_scan = FindAddMsg(duplicate_ranges);
    failures += Check(!duplicate_scan.ok &&
                      std::string(duplicate_scan.reason) == "ambiguous_bracket_check",
                      "duplicate_signature_fails_closed");

    auto no_pen = bytes;
    std::memset(no_pen.data() + 0x1b0, 0x90, 12);
    std::vector<CodeRange> no_pen_ranges{{0, no_pen.data(), no_pen.size()}};
    const auto no_pen_scan = FindAddMsg(no_pen_ranges);
    failures += Check(!no_pen_scan.ok &&
                      std::string(no_pen_scan.reason) == "pen_advance_missing",
                      "missing_layout_invariant_fails_closed");

    auto bad_relation = bytes;
    bad_relation[0x180 + 13] = 0xf8;
    std::vector<CodeRange> bad_relation_ranges{{0, bad_relation.data(), bad_relation.size()}};
    const auto bad_relation_scan = FindAddMsg(bad_relation_ranges);
    failures += Check(!bad_relation_scan.ok &&
                      std::string(bad_relation_scan.reason) == "glyph_vector_relation_mismatch",
                      "inconsistent_vector_layout_fails_closed");

    auto no_line = bytes;
    std::memset(no_line.data() + 0x900, 0x90, 6);
    std::vector<CodeRange> no_line_ranges{{0, no_line.data(), no_line.size()}};
    const auto no_line_scan = FindAddMsg(no_line_ranges);
    failures += Check(!no_line_scan.ok &&
                      std::string(no_line_scan.reason) == "mwnd_print_call_missing",
                      "unknown_callers_do_not_enable_hook");


    auto rewrite_steam = RewriteSteamFixture();
    std::vector<CodeRange> rewrite_steam_ranges{{0, rewrite_steam.data(), rewrite_steam.size()}};
    const auto rewrite_steam_scan = FindAddMsg(rewrite_steam_ranges);
    failures += Check(rewrite_steam_scan.ok &&
                      rewrite_steam_scan.add_msg_rva == 0x101,
                      "rewrite_steam_engine_signature");
    failures += Check(rewrite_steam_scan.callers.size() == 4,
                      "rewrite_steam_four_callers");
    failures += Check(rewrite_steam_scan.callers.size() == 4 &&
                      ia::siglus_live::RoleForReturn(rewrite_steam_scan, 0x90b) == TextRole::line &&
                      ia::siglus_live::RoleForReturn(rewrite_steam_scan, 0xa10) == TextRole::name &&
                      ia::siglus_live::RoleForReturn(rewrite_steam_scan, 0xb0b) == TextRole::backlog &&
                      ia::siglus_live::RoleForReturn(rewrite_steam_scan, 0xc0b) == TextRole::backlog,
                      "rewrite_steam_dialogue_name_backlog_callers");

    auto text_render = TextRenderFixture();
    std::vector<CodeRange> text_render_ranges{
        {0, text_render.data(), text_render.size()}
    };
    const auto text_render_scan = FindTextRender(text_render_ranges);
    failures += Check(text_render_scan.ok &&
                      text_render_scan.text_render_rva == 0x200,
                      "unique_high_level_text_renderer_signature");

    auto duplicate_text_render = text_render;
    std::memcpy(duplicate_text_render.data() + 0x500,
                duplicate_text_render.data() + 0x200, 50);
    std::vector<CodeRange> duplicate_text_render_ranges{
        {0, duplicate_text_render.data(), duplicate_text_render.size()}
    };
    const auto ambiguous_text_render =
        FindTextRender(duplicate_text_render_ranges);
    failures += Check(!ambiguous_text_render.ok &&
                      std::string(ambiguous_text_render.reason) ==
                          "ambiguous_text_render",
                      "ambiguous_text_renderer_fails_closed");

    auto missing_text_render = text_render;
    std::memset(missing_text_render.data() + 0x200, 0x90, 50);
    std::vector<CodeRange> missing_text_render_ranges{
        {0, missing_text_render.data(), missing_text_render.size()}
    };
    const auto missing_text_render_scan =
        FindTextRender(missing_text_render_ranges);
    failures += Check(!missing_text_render_scan.ok &&
                      std::string(missing_text_render_scan.reason) ==
                          "text_render_missing",
                      "missing_text_renderer_fails_closed");
    failures += Check(std::string(ia::siglus_live::RoleName(TextRole::ui)) == "ui",
                      "ui_text_role_has_distinct_protocol_name");

    auto selection_fixture = SelectionHookFixture();
    std::vector<CodeRange> selection_ranges{
        {0x1000, selection_fixture.data(), selection_fixture.size()}
    };
    const auto selection_scan = FindSelectionHookTargets(selection_ranges);
    failures += Check(selection_scan.complete(),
                      "selbtn_signatures_unique_in_executable_ranges");
    failures += Check(
        selection_scan.item_ctor ==
            reinterpret_cast<std::uintptr_t>(selection_fixture.data() + 0x100) &&
        selection_scan.item_copy_ctor ==
            reinterpret_cast<std::uintptr_t>(selection_fixture.data() + 0x200) &&
        selection_scan.item_dtor ==
            reinterpret_cast<std::uintptr_t>(selection_fixture.data() + 0x300) &&
        selection_scan.wstring_assign_substr ==
            reinterpret_cast<std::uintptr_t>(selection_fixture.data() + 0x400),
        "selbtn_scanner_returns_exact_hook_targets");

    auto duplicate_selection = selection_fixture;
    std::memcpy(duplicate_selection.data() + 0x700,
                duplicate_selection.data() + 0x100, 30);
    std::vector<CodeRange> duplicate_selection_ranges{
        {0x1000, duplicate_selection.data(), duplicate_selection.size()}
    };
    const auto duplicate_selection_scan =
        FindSelectionHookTargets(duplicate_selection_ranges);
    failures += Check(!duplicate_selection_scan.complete() &&
                      duplicate_selection_scan.item_ctor_matches == 2 &&
                      duplicate_selection_scan.item_ctor == 0,
                      "ambiguous_selbtn_constructor_fails_closed");

    auto missing_assign = selection_fixture;
    std::memset(missing_assign.data() + 0x400, 0x90, 23);
    std::vector<CodeRange> missing_assign_ranges{
        {0x1000, missing_assign.data(), missing_assign.size()}
    };
    const auto missing_assign_scan = FindSelectionHookTargets(missing_assign_ranges);
    failures += Check(!missing_assign_scan.complete() &&
                      missing_assign_scan.wstring_assign_matches == 0,
                      "missing_selbtn_wstring_signature_fails_closed");

    return failures == 0 ? 0 : 1;
}
