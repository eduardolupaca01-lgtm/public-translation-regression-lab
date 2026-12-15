#include "signature.h"
#include "text_filter.h"

#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using ia::siglus_live::CodeRange;
using ia::siglus_live::FindAddMsg;
using ia::siglus_live::FindSelbtnBuilder;
using ia::siglus_live::FindTextRender;
using ia::siglus_live::GlyphTextRendererStackArgs32;
using ia::siglus_live::SelbtnSourceIndex;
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


std::vector<std::uint8_t> SelbtnBuilderFixture() {
    std::vector<std::uint8_t> bytes(0x3000, 0x90);
    const std::uint8_t prologue[] = {
        0xcc, 0x55, 0x8b, 0xec, 0x6a, 0xff, 0x68, 0x11, 0x22,
        0x33, 0x44, 0x64, 0xa1, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t string_argument[] = {0x8b, 0x75, 0x08};
    const std::uint8_t string_capacity[] = {0x83, 0x7e, 0x14, 0x08};
    const std::uint8_t selbtn_tail[] = {
        0x50, 0x89, 0xbd, 0x38, 0xfc, 0xff, 0xff,
        0x89, 0x9d, 0x40, 0xfc, 0xff, 0xff,
        0x89, 0x95, 0x54, 0xfc, 0xff, 0xff
    };
    const std::uint8_t ruby_tail[] = {
        0xc6, 0x85, 0x11, 0x22, 0xff, 0xff, 0x01
    };
    const std::uint8_t name_tail[] = {
        0x8d, 0x8f, 0x11, 0x22, 0x00, 0x00,
        0x8d, 0x85, 0x33, 0x44, 0xff, 0xff, 0x50
    };
    const std::uint8_t msgsel_tail[] = {
        0x50, 0x8d, 0x89, 0x11, 0x22, 0x00, 0x00,
        0xc7, 0x85, 0x33, 0x44, 0xff, 0xff,
        0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t print_tail[] = {
        0x8d, 0x85, 0x38, 0xfc, 0xff, 0xff, 0x50,
        0x8d, 0x8b, 0xac, 0x01, 0x00, 0x00
    };
    const std::uint8_t cleanup[] = {0xc2, 0x30, 0x00};
    Put(bytes, 0x500, prologue);
    Put(bytes, 0x540, string_argument);
    Put(bytes, 0x548, string_capacity);
    Put(bytes, 0x700, cleanup);

    auto put_call = [&](std::size_t offset, const std::uint8_t* tail,
                        std::size_t tail_size, std::uint32_t target) {
        Put(bytes, offset, tail, tail_size);
        const std::size_t call_offset = offset + tail_size;
        bytes[call_offset] = 0xe8;
        const std::int32_t relative = static_cast<std::int32_t>(
            target - static_cast<std::uint32_t>(call_offset + 5));
        std::memcpy(bytes.data() + call_offset + 1, &relative, sizeof(relative));
    };
    put_call(0x300, print_tail, sizeof(print_tail), 0x1200);
    put_call(0x600, selbtn_tail, sizeof(selbtn_tail), 0x1200);
    put_call(0x800, ruby_tail, sizeof(ruby_tail), 0x1200);
    put_call(0x900, ruby_tail, sizeof(ruby_tail), 0x1200);
    put_call(0xa00, name_tail, sizeof(name_tail), 0x1200);
    put_call(0xb00, msgsel_tail, sizeof(msgsel_tail), 0x1200);
    return bytes;
}

std::vector<std::uint8_t> GlyphTextRendererFixture() {
    std::vector<std::uint8_t> bytes(0x1000, 0x90);
    const std::uint8_t renderer[] = {
        0x55, 0x8b, 0xec, 0x81, 0xec, 0xa8, 0x00, 0x00, 0x00,
        0x8b, 0x45, 0x0c, 0x53, 0x8b, 0xd9, 0x33, 0xc9, 0x3b,
        0xc1, 0x56, 0x8b, 0x75, 0x10, 0x89, 0x4d, 0x8c, 0x75,
        0x04, 0x3b, 0xf1, 0x75, 0x09, 0xf7, 0x45, 0x18, 0x80,
        0xfa, 0xfd, 0xff, 0x74, 0x0a, 0xb8, 0x6c, 0x08, 0x76,
        0x88, 0xe9, 0x11, 0x22, 0x33, 0x44
    };
    std::memcpy(bytes.data() + 0x280, renderer, sizeof(renderer));
    return bytes;
}

int main() {
    int failures = 0;
    failures += Check(
        sizeof(GlyphTextRendererStackArgs32) == 0x20 &&
        offsetof(GlyphTextRendererStackArgs32, context) == 0x00 &&
        offsetof(GlyphTextRendererStackArgs32, text) == 0x04 &&
        offsetof(GlyphTextRendererStackArgs32, count) == 0x08 &&
        offsetof(GlyphTextRendererStackArgs32, is_wide) == 0x18,
        "rewrite_glyph_renderer_context_text_count_and_charset_stack_offsets");
    const wchar_t selbtn_likes[] = L"Use something she likes";
    const wchar_t selbtn_dislikes[] = L"Use something she dislikes";
    const wchar_t selbtn_likes_upper[] = L"USE SOMETHING SHE LIKES";
    const wchar_t selbtn_unknown[] = L"Continue";
    failures += Check(
        SelbtnSourceIndex(selbtn_likes, (sizeof(selbtn_likes) / sizeof(selbtn_likes[0])) - 1) == 0,
        "selbtn_likes_source_detected");
    failures += Check(
        SelbtnSourceIndex(selbtn_dislikes, (sizeof(selbtn_dislikes) / sizeof(selbtn_dislikes[0])) - 1) == 1,
        "selbtn_dislikes_source_detected");
    failures += Check(
        SelbtnSourceIndex(selbtn_likes_upper, (sizeof(selbtn_likes_upper) / sizeof(selbtn_likes_upper[0])) - 1) == 0,
        "selbtn_likes_ascii_case_normalized");
    failures += Check(
        SelbtnSourceIndex(selbtn_unknown, (sizeof(selbtn_unknown) / sizeof(selbtn_unknown[0])) - 1) == -1,
        "non_selbtn_ui_not_misclassified");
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

    auto selbtn_builder = SelbtnBuilderFixture();
    std::vector<CodeRange> selbtn_builder_ranges{
        {0, selbtn_builder.data(), selbtn_builder.size()}
    };
    ia::siglus_live::ScanResult add_msg_for_selbtn{};
    add_msg_for_selbtn.ok = true;
    add_msg_for_selbtn.add_msg_rva = 0x200;
    const auto selbtn_builder_scan =
        FindSelbtnBuilder(selbtn_builder_ranges, add_msg_for_selbtn);
    failures += Check(selbtn_builder_scan.ok &&
                      selbtn_builder_scan.builder_rva == 0x501 &&
                      selbtn_builder_scan.selbtn_push_call_rva == 0x613 &&
                      selbtn_builder_scan.glyph_vector_push_rva == 0x1200 &&
                      selbtn_builder_scan.stack_bytes == 0x30,
                      "rewrite_selbtn_builder_signature_and_x86_abi");

    // The supplied Rewrite SteamEN PE keeps the add_msg print receiver in ESI,
    // while the earlier fixture covered the EBX variant. Both are valid forms
    // of the same print-call role and must reach the same verified SELBTN hook.
    auto selbtn_builder_esi_print = SelbtnBuilderFixture();
    selbtn_builder_esi_print[0x300 + 8] = 0x8e;
    std::vector<CodeRange> selbtn_builder_esi_ranges{
        {0, selbtn_builder_esi_print.data(), selbtn_builder_esi_print.size()}
    };
    const auto selbtn_builder_esi_scan =
        FindSelbtnBuilder(selbtn_builder_esi_ranges, add_msg_for_selbtn);
    failures += Check(selbtn_builder_esi_scan.ok &&
                      selbtn_builder_esi_scan.builder_rva == 0x501 &&
                      selbtn_builder_esi_scan.selbtn_push_call_rva == 0x613 &&
                      selbtn_builder_esi_scan.stack_bytes == 0x30,
                      "rewrite_selbtn_builder_accepts_esi_print_caller");

    auto ambiguous_selbtn_builder = selbtn_builder;
    std::memcpy(ambiguous_selbtn_builder.data() + 0x1600,
                ambiguous_selbtn_builder.data() + 0x600, 24);
    std::vector<CodeRange> ambiguous_selbtn_ranges{
        {0, ambiguous_selbtn_builder.data(), ambiguous_selbtn_builder.size()}
    };
    const auto ambiguous_selbtn_scan =
        FindSelbtnBuilder(ambiguous_selbtn_ranges, add_msg_for_selbtn);
    failures += Check(!ambiguous_selbtn_scan.ok &&
                      std::string(ambiguous_selbtn_scan.reason) ==
                          "ambiguous_selbtn_push_call",
                      "ambiguous_selbtn_builder_fails_closed");

    auto missing_selbtn_arg = selbtn_builder;
    std::memset(missing_selbtn_arg.data() + 0x540, 0x90, 3);
    std::vector<CodeRange> missing_selbtn_arg_ranges{
        {0, missing_selbtn_arg.data(), missing_selbtn_arg.size()}
    };
    const auto missing_selbtn_arg_scan =
        FindSelbtnBuilder(missing_selbtn_arg_ranges, add_msg_for_selbtn);
    failures += Check(!missing_selbtn_arg_scan.ok &&
                      std::string(missing_selbtn_arg_scan.reason) ==
                          "selbtn_builder_string_argument_missing",
                      "missing_selbtn_string_argument_fails_closed");

    auto missing_selbtn_cleanup = selbtn_builder;
    std::memset(missing_selbtn_cleanup.data() + 0x700, 0x90, 3);
    std::vector<CodeRange> missing_selbtn_cleanup_ranges{
        {0, missing_selbtn_cleanup.data(), missing_selbtn_cleanup.size()}
    };
    const auto missing_selbtn_cleanup_scan =
        FindSelbtnBuilder(missing_selbtn_cleanup_ranges, add_msg_for_selbtn);
    failures += Check(!missing_selbtn_cleanup_scan.ok &&
                      std::string(missing_selbtn_cleanup_scan.reason) ==
                          "selbtn_builder_stack_cleanup_missing",
                      "missing_selbtn_stack_cleanup_fails_closed");

    auto missing_selbtn_print = selbtn_builder;
    std::memset(missing_selbtn_print.data() + 0x300, 0x90, 13);
    std::vector<CodeRange> missing_selbtn_print_ranges{
        {0, missing_selbtn_print.data(), missing_selbtn_print.size()}
    };
    const auto missing_selbtn_print_scan =
        FindSelbtnBuilder(missing_selbtn_print_ranges, add_msg_for_selbtn);
    failures += Check(!missing_selbtn_print_scan.ok &&
                      std::string(missing_selbtn_print_scan.reason) ==
                          "glyph_vector_push_role_map_mismatch",
                      "missing_addmsg_print_push_fails_closed");

    auto wrong_selbtn_role_map = selbtn_builder;
    std::memset(wrong_selbtn_role_map.data() + 0x800, 0x90, 7);
    std::vector<CodeRange> wrong_selbtn_role_map_ranges{
        {0, wrong_selbtn_role_map.data(), wrong_selbtn_role_map.size()}
    };
    const auto wrong_selbtn_role_map_scan =
        FindSelbtnBuilder(wrong_selbtn_role_map_ranges, add_msg_for_selbtn);
    failures += Check(!wrong_selbtn_role_map_scan.ok &&
                      std::string(wrong_selbtn_role_map_scan.reason) ==
                          "glyph_vector_push_role_map_mismatch",
                      "unknown_selbtn_push_role_map_fails_closed");

    auto glyph_renderer = GlyphTextRendererFixture();
    std::vector<CodeRange> glyph_renderer_ranges{
        {0, glyph_renderer.data(), glyph_renderer.size()}
    };
    const auto glyph_renderer_scan =
        ia::siglus_live::FindGlyphTextRenderer(glyph_renderer_ranges);
    failures += Check(glyph_renderer_scan.ok &&
                      glyph_renderer_scan.glyph_text_render_rva == 0x280,
                      "rewrite_steam_glyph_renderer_signature");

    auto duplicate_glyph_renderer = glyph_renderer;
    std::memcpy(duplicate_glyph_renderer.data() + 0x580,
                duplicate_glyph_renderer.data() + 0x280, 51);
    std::vector<CodeRange> duplicate_glyph_renderer_ranges{
        {0, duplicate_glyph_renderer.data(), duplicate_glyph_renderer.size()}
    };
    const auto ambiguous_glyph_renderer =
        ia::siglus_live::FindGlyphTextRenderer(duplicate_glyph_renderer_ranges);
    failures += Check(!ambiguous_glyph_renderer.ok &&
                      std::string(ambiguous_glyph_renderer.reason) ==
                          "ambiguous_glyph_text_renderer",
                      "ambiguous_glyph_renderer_fails_closed");

    auto missing_glyph_renderer = glyph_renderer;
    std::memset(missing_glyph_renderer.data() + 0x280, 0x90, 51);
    std::vector<CodeRange> missing_glyph_renderer_ranges{
        {0, missing_glyph_renderer.data(), missing_glyph_renderer.size()}
    };
    const auto missing_glyph_renderer_scan =
        ia::siglus_live::FindGlyphTextRenderer(missing_glyph_renderer_ranges);
    failures += Check(!missing_glyph_renderer_scan.ok &&
                      std::string(missing_glyph_renderer_scan.reason) ==
                          "glyph_text_renderer_missing",
                      "missing_glyph_renderer_fails_closed");

    failures += Check(std::string(ia::siglus_live::RoleName(TextRole::ui)) == "ui",
                      "ui_text_role_has_distinct_protocol_name");

    return failures == 0 ? 0 : 1;
}
