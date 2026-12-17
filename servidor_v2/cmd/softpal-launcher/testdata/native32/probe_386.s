#include "textflag.h"

// Two distinctive, harmless CPU instructions bracket the synthetic renderer.
TEXT ·probe(SB),NOSPLIT,$0-4
    MOVL p+0(FP), AX
    MOVL $0x67142319, CX
    MOVB (AX), CL
    MOVB CL, ·observed(SB)
    MOVL $0x6714231a, CX
    RET
