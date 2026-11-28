/*
 * SpaceMiT signed-INT8 M1/M4 IME kernels.
 *
 * Adapted from the Apache-2.0 candidate patch recorded in
 * CANDIDATE_PROVENANCE.md. That patch attributes the register-layout sequence
 * to llama.cpp's MIT-licensed SpaceMiT IME2 implementation.
 * Copyright (c) 2023-2026 The ggml authors.
 * See licenses/llama-MIT.txt and THIRD_PARTY_NOTICES.md.
 * Modifications: standalone symbol names and local labels.
 */

    .text
    .align  2

    .globl vector_ime_int8_ip_1x32_k
    .type  vector_ime_int8_ip_1x32_k, @function
vector_ime_int8_ip_1x32_k:
    vsetvli     t0, zero, e32, m1
    vxor.vv     v12, v12, v12
    beqz        a2, .Lime_m1_store
.Lime_m1_k_loop:
    vsetvli     t0, zero, e8, m1
    vl4r.v      v4, (a1)
    addi        t1, a1, 512
    vl4r.v      v8, (t1)
    vsetvli     t0, zero, e8, mf4
    vle8.v      v3, (a0)
    vsetvli     t0, zero, e32, m1
    vupack.vv   v24, v4, v5, 1
    vupack.vv   v26, v6, v7, 1
    vupack.vv   v28, v8, v9, 1
    vupack.vv   v30, v10, v11, 1
    vslidedown.vi v4, v3, 4
    vxor.vv     v16, v16, v16
    vxor.vv     v18, v16, v16
    vxor.vv     v20, v16, v16
    vxor.vv     v22, v16, v16
    vmadot      v16, v3, v24, i8
    vmadot      v18, v3, v26, i8
    vmadot      v20, v3, v28, i8
    vmadot      v22, v3, v30, i8
    vmadot      v16, v4, v25, i8
    vmadot      v18, v4, v27, i8
    vmadot      v20, v4, v29, i8
    vmadot      v22, v4, v31, i8
    vpack.vv    v24, v16, v18, 2
    vpack.vv    v26, v20, v22, 2
    vpack.vv    v16, v24, v26, 3
    vadd.vv     v12, v12, v16
    addi        a0, a0, 32
    addi        a1, a1, 1024
    addi        a2, a2, -1
    bnez        a2, .Lime_m1_k_loop
.Lime_m1_store:
    li          t1, 32
    vsetvli     t0, t1, e32, m1
    vse32.v     v12, (a3)
    ret
    .size vector_ime_int8_ip_1x32_k, .-vector_ime_int8_ip_1x32_k

    .globl vector_ime_int8_ip_4x32_k
    .type  vector_ime_int8_ip_4x32_k, @function
vector_ime_int8_ip_4x32_k:
    vsetvli     t0, zero, e32, m1
    vxor.vv     v28, v28, v28
    vxor.vv     v29, v29, v29
    vxor.vv     v30, v30, v30
    vxor.vv     v31, v31, v31
    beqz        a2, .Lime_m4_store
    .align 4
.Lime_m4_k_loop:
    vsetvli     t0, zero, e8, m1
    vl1r.v      v0, (a0)
    addi        a0, a0, 128
    vl4r.v      v4, (a1)
    addi        t1, a1, 512
    vl4r.v      v8, (t1)
    addi        a1, a1, 1024
    vsetvli     t0, zero, e32, m1
    vupack.vv   v2, v0, v0, 1
    vupack.vv   v24, v4, v5, 1
    vupack.vv   v26, v6, v7, 1
    vupack.vv   v4, v8, v9, 1
    vupack.vv   v6, v10, v11, 1
    vxor.vv     v16, v16, v16
    vxor.vv     v18, v16, v16
    vxor.vv     v20, v16, v16
    vxor.vv     v22, v16, v16
    vmadot      v16, v2, v24, i8
    vmadot      v18, v2, v26, i8
    vmadot      v20, v2, v4, i8
    vmadot      v22, v2, v6, i8
    vmadot      v16, v3, v25, i8
    vmadot      v18, v3, v27, i8
    vmadot      v20, v3, v5, i8
    vmadot      v22, v3, v7, i8
    vpack.vv    v0, v16, v18, 2
    vpack.vv    v2, v20, v22, 2
    vpack.vv    v16, v0, v2, 3
    vpack.vv    v18, v1, v3, 3
    vadd.vv     v28, v28, v16
    vadd.vv     v29, v29, v17
    vadd.vv     v30, v30, v18
    vadd.vv     v31, v31, v19
    addi        a2, a2, -1
    bnez        a2, .Lime_m4_k_loop
.Lime_m4_store:
    li          t1, 32
    vsetvli     t0, t1, e32, m1
    vse32.v     v28, (a3)
    addi        t1, a3, 128
    vse32.v     v29, (t1)
    addi        t1, t1, 128
    vse32.v     v30, (t1)
    addi        t1, t1, 128
    vse32.v     v31, (t1)
    ret
    .size vector_ime_int8_ip_4x32_k, .-vector_ime_int8_ip_4x32_k
