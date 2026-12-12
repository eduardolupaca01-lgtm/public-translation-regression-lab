#pragma once

#include <cstddef>
#include <cstdint>

namespace ia::siglus_live {

// MSVC x86 std::wstring: 16-byte SSO/heap union followed by size and capacity.
struct MsvcWString32 {
    union Storage {
        wchar_t local[8];
        const wchar_t* heap;
    } storage;
    std::uint32_t size;
    std::uint32_t capacity;
};

// In the Rewrite+ Steam text renderer, arg1 points to a render-context object.
// Its +0x44 field is a pointer to the std::wstring being rendered. The
// renderer's this+0x28 field is a glyph stride and must never be overwritten.
constexpr std::size_t kTextRenderContextStringPointerOffset = 0x44;

inline MsvcWString32* TextRenderStringSlot(const void* context) noexcept {
    if (!context) return nullptr;
    const auto* bytes = static_cast<const std::uint8_t*>(context);
    return *reinterpret_cast<MsvcWString32* const*>(
        bytes + kTextRenderContextStringPointerOffset);
}

#if defined(_WIN32) && defined(_M_IX86)
static_assert(sizeof(MsvcWString32) == 24,
              "Unexpected x86 MSVC std::wstring layout");
static_assert(offsetof(MsvcWString32, size) == 0x10,
              "Unexpected x86 MSVC std::wstring size offset");
static_assert(offsetof(MsvcWString32, capacity) == 0x14,
              "Unexpected x86 MSVC std::wstring capacity offset");
#endif

} // namespace ia::siglus_live
