#include "signature.h"

#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using ia::siglus_live::CodeRange;
using ia::siglus_live::FindAddMsg;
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

    return failures == 0 ? 0 : 1;
}
