#include "text_object_layout.h"

#include <cstddef>
#include <cstdint>
#include <iostream>

using ia::siglus_live::MsvcWString32;
using ia::siglus_live::TextRenderStringSlot;
using ia::siglus_live::kTextRenderContextStringPointerOffset;

// The original game is x86. Pack the fixture to a 4-byte boundary so the
// offset assertion is deterministic even when this portable test is built
// by a 64-bit host compiler.
#pragma pack(push, 4)
struct RenderContextFixture {
    std::uint8_t reserved[kTextRenderContextStringPointerOffset]{};
    MsvcWString32* text = nullptr;
};
#pragma pack(pop)

static_assert(offsetof(RenderContextFixture, text) == kTextRenderContextStringPointerOffset,
              "render-context fixture must match the verified +0x44 field");

int main() {
    MsvcWString32 source{};
    RenderContextFixture context{};
    context.text = &source;

    const bool reads_context_pointer = TextRenderStringSlot(&context) == &source;
    context.text = nullptr;
    const bool rejects_null_string = TextRenderStringSlot(&context) == nullptr;
    const bool rejects_null_context = TextRenderStringSlot(nullptr) == nullptr;

    std::cout << (reads_context_pointer ? "PASS " : "FAIL ")
              << "renderer_reads_wstring_pointer_from_context_plus_0x44\n";
    std::cout << (rejects_null_string ? "PASS " : "FAIL ")
              << "renderer_rejects_null_wstring_pointer\n";
    std::cout << (rejects_null_context ? "PASS " : "FAIL ")
              << "renderer_rejects_null_context\n";
    return reads_context_pointer && rejects_null_string && rejects_null_context ? 0 : 1;
}
