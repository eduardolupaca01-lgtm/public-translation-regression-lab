#include "textflag.h"

// A neutral x86 fixture with the same stack geometry and ten cdecl renderer
// arguments as the two verified call sites. This is independently written
// test code, not code or content extracted from the game.

// Before a draw, simulate an expanding routine that updates the caller's
// destination and source argument slots, rather than preserving the start.
TEXT ·advance(SB),NOSPLIT|NOFRAME,$0-0
    ADDL $5, 4(SP)
    ADDL $5, 8(SP)
    RET

// Neutral "renderer" reads the SECOND argument, like the actual renderer.
TEXT ·renderProbe(SB),NOSPLIT|NOFRAME,$0-0
    MOVL 8(SP), AX
    MOVB (AX), CL
    MOVB CL, ·observed(SB)
    RET

TEXT ·probe(SB),NOSPLIT|NOFRAME,$0-8
    PUSHL BP
    MOVL SP, BP
    SUBL $0x108, SP
    MOVL 8(BP), AX
    LEAL 0x208(AX), BX
    LEAL -0x104(BP), CX
    SUBL $8, SP
    MOVL BX, 0(SP)
    MOVL CX, 4(SP)
    CALL ·advance(SB)
    MOVL 0(SP), CX
    SUBL BX, CX
    MOVB CL, ·advanced(SB)
    ADDL $8, SP

    // Construct fresh draw arguments, not the modified expansion slots.
    MOVL 12(BP), DX
    SUBL $0x28, SP
    MOVL $1, 0(SP)
    MOVL BX, 4(SP)
    LEAL 0x3c(DX), CX
    MOVL CX, 8(SP)
    LEAL 0x40(DX), CX
    MOVL CX, 12(SP)
    MOVL $640, 16(SP)
    MOVL $120, 20(SP)
    MOVL $16, 24(SP)
    MOVL $8, 28(SP)
    LEAL 0x1e8(DX), CX
    MOVL CX, 32(SP)
    LEAL 0x1cc(DX), CX
    MOVL CX, 36(SP)
    MOVL $0x67142319, CX
    CALL ·renderProbe(SB)
    MOVL $0x6714231a, CX
    ADDL $0x28, SP
    ADDL $0x108, SP
    POPL BP
    RET

TEXT ·appendProbe(SB),NOSPLIT|NOFRAME,$0-8
    PUSHL BP
    MOVL SP, BP
    SUBL $0x224, SP
    PUSHL SI
    PUSHL DI
    LEAL -0x208(BP), BX
    // "World\0", followed by unrelated stack bytes. The validation reads
    // no more than the 256-byte local buffer.
    MOVL $0x6c726f57, 0(BX)
    MOVW $0x0064, 4(BX)
    LEAL -0x104(BP), CX
    SUBL $8, SP
    MOVL BX, 0(SP)
    MOVL CX, 4(SP)
    CALL ·advance(SB)
    MOVL 0(SP), CX
    SUBL BX, CX
    MOVB CL, ·advanced(SB)
    ADDL $8, SP

    MOVL 12(BP), DX
    SUBL $0x28, SP
    MOVL $1, 0(SP)
    MOVL BX, 4(SP)
    LEAL 0x3c(DX), CX
    MOVL CX, 8(SP)
    LEAL 0x40(DX), CX
    MOVL CX, 12(SP)
    MOVL $640, 16(SP)
    MOVL $120, 20(SP)
    MOVL $16, 24(SP)
    MOVL $8, 28(SP)
    LEAL 0x1e8(DX), CX
    MOVL CX, 32(SP)
    LEAL 0x1cc(DX), CX
    MOVL CX, 36(SP)
    MOVL $0x6714231b, CX
    CALL ·renderProbe(SB)
    MOVL $0x6714231c, CX
    ADDL $0x28, SP
    MOVB -0x208(BP), CL
    MOVB CL, ·restored(SB)
    POPL DI
    POPL SI
    ADDL $0x224, SP
    POPL BP
    RET
