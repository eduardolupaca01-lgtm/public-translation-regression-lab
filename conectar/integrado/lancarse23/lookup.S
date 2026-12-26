.intel_syntax noprefix
.text
.global lookup_clamp
.global lookup_strict
.global slots_ptr
.global blob_end
# Only the verified LCAC/MTBL game profile uses this ABI. No remote thread,
# library loader, file edit, or arbitrary code callback. Leaf Win64 routine.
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
 # Original pointer is retained as fail-open fallback. Scan only within
 # declared MTBL payload and limit the string to 4096 UTF-16 units.
 mov eax,dword ptr [rcx+8]
 lea r9,[rcx+16]
 add r9,rax
 cmp r11,r9
 jae original
 lea rcx,[r11+8192]
 cmp rcx,r9
 cmova rcx,r9
 mov r8,r11
 mov eax,2166136261
hash_loop:
 cmp r8,rcx
 jae original
 movzx edx,word ptr [r8]
 test edx,edx
 jz hash_done
 xor rax,rdx
 imul rax,rax,16777619
 add r8,2
 jmp hash_loop
hash_done:
 sub r8,r11
 jz original
 or rax,1
 mov r9,qword ptr [rip+.Lslots]
 test r9,r9
 jz original
 lock inc qword ptr [r9-8]
 mov ecx,eax
 and ecx,16383
 shl ecx,5
 add rcx,r9
probe:
 mov r10,qword ptr [rcx]
 test r10,r10
 jz original
 cmp r10,rax
 jne advance
 cmp dword ptr [rcx+24],r8d
 jne advance
 # Collision defense: compare every UTF-16 unit, preserving the hash
 # in the Win64 caller-provided shadow space.
 mov qword ptr [rsp+8],rax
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
 mov rax,qword ptr [rsp+8]
advance:
 sub rcx,r9
 add ecx,32
 and ecx,524256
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
 ret
original:
 mov rax,r11
 ret
none:
 xor eax,eax
 ret
.p2align 3
slots_ptr:
.Lslots:
 .quad 0
blob_end:
