.intel_syntax noprefix
.text
.global lookup_clamp, lookup_strict, setter, parser, slots_ptr, capture_ptr, setter_trampoline, parser_trampoline, blob_end
# Verified MTBL and two native display paths. All work is bounded; only
# original UTF16 pointers or immutable owned translations reach the engine.
lookup_clamp:
 xor r8d,r8d
 jmp lookup
.p2align 4
lookup_strict:
 mov r8d,1
lookup:
 test rcx,rcx
 jz none
 cmp dword ptr [rcx],0x4c42544d
 jne none
 mov eax,edx
 sub eax,dword ptr [rcx+16]
 jae id_ok
 test r8d,r8d
 jnz none
 xor eax,eax
id_ok:
 cmp eax,dword ptr [rcx+12]
 jae none
 mov edx,dword ptr [rcx+rax*4+20]
 test edx,edx
 jz none
 lea r11,[rcx+16]
 add r11,rdx
 pxor xmm3,xmm3
 mov eax,dword ptr [rcx+8]
 lea r9,[rcx+16]
 add r9,rax
 cmp r11,r9
 jae original
 lea rcx,[r11+8192]
 cmp rcx,r9
 cmova rcx,r9
 jmp hash_start
.p2align 4
setter:
 # Function arguments preserved in volatile SIMD registers (no FP args).
 movq xmm0,rcx
 movq xmm1,r8
 movq xmm2,r9
 mov r11,rdx
 mov eax,1
 movd xmm3,eax
 jmp raw
.p2align 4
parser:
 movq xmm0,rcx
 movq xmm1,rdx
 movq xmm2,r8
 mov r11,r9
 mov eax,2
 movd xmm3,eax
raw:
 # Count render-path invocations even when source isn't in the catalog.
 mov r10,qword ptr [rip+.Lslots]
 test r10,r10
 jz original
 lock inc qword ptr [r10-16]
 test r11,r11
 jz original
 lea rcx,[r11+8192]
hash_start:
 mov r8,r11
 mov eax,2166136261
 xor r10d,r10d
hash_loop:
 cmp r8,rcx
 jae original
 movzx edx,word ptr [r8]
 test edx,edx
 jz hash_done
 xor rax,rdx
 imul rax,rax,16777619
 mov r9d,edx
 or r9d,32
 sub r9d,97
 cmp r9d,25
 ja no_letter
 inc r10d
no_letter:
 add r8,2
 jmp hash_loop
hash_done:
 sub r8,r11
 jz original
 movd xmm4,r10d
 or rax,1
 mov r9,qword ptr [rip+.Lslots]
 test r9,r9
 jz original
 lock inc qword ptr [r9-8]
 mov ecx,eax
 and ecx,32767
 shl ecx,5
 add rcx,r9
probe:
 mov r10,qword ptr [rcx]
 test r10,r10
 jz miss
 cmp r10,rax
 jne advance
 cmp dword ptr [rcx+24],r8d
 jne advance
 movq xmm5,rax
 mov r10,qword ptr [rcx+8]
 xor edx,edx
compare_loop:
 cmp rdx,r8
 jae matched
 movzx eax,word ptr [r10+rdx]
 cmp ax,word ptr [r11+rdx]
 jne mismatch
 add rdx,2
 jmp compare_loop
mismatch:
 movq rax,xmm5
advance:
 sub rcx,r9
 add ecx,32
 and ecx,1048544
 add rcx,r9
 jmp probe
matched:
 mov byte ptr [rcx+29],1
 cmp byte ptr [rcx+28],1
 jne original
 mov rax,qword ptr [rcx+16]
 test rax,rax
 jz original
 mov byte ptr [rcx+30],1
 # Separate display-use counter: 0 is resource-only; 1/2 rendering.
 movd edx,xmm3
 test edx,edx
 jz finish
 mov byte ptr [rcx+31],1
 jmp finish
miss:
 # Only actual display paths submit unknown readable strings. Single
 # slot claim, no waiting, no engine allocations. Reader clears after copy.
 movd edx,xmm3
 test edx,edx
 jz original
 movd edx,xmm4
 cmp edx,3
 jb original
 cmp r8d,1024
 ja original
 mov r9,qword ptr [rip+.Lcapture]
 test r9,r9
 jz original
 and eax,255
 shl eax,11
 add r9,rax
 xor eax,eax
 mov edx,1
 lock cmpxchg dword ptr [r9],edx
 jne original
 mov dword ptr [r9+4],r8d
 xor edx,edx
copy:
 cmp rdx,r8
 jae publish
 movzx eax,word ptr [r11+rdx]
 mov word ptr [r9+rdx+8],ax
 add rdx,2
 jmp copy
publish:
 mov dword ptr [r9],2
original:
 mov rax,r11
finish:
 movd edx,xmm3
 test edx,edx
 jz done
 cmp edx,1
 jne parse_return
 movq rcx,xmm0
 movq r8,xmm1
 movq r9,xmm2
 mov rdx,rax
 jmp qword ptr [rip+.Lsetter]
parse_return:
 movq rcx,xmm0
 movq rdx,xmm1
 movq r8,xmm2
 mov r9,rax
 jmp qword ptr [rip+.Lparser]
done:
 ret
none:
 xor eax,eax
 ret
.p2align 3
slots_ptr:
.Lslots:
 .quad 0
capture_ptr:
.Lcapture:
 .quad 0
setter_trampoline:
.Lsetter:
 .quad 0
parser_trampoline:
.Lparser:
 .quad 0
blob_end:
