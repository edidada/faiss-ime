/*
 * Isolated SpaceMiT signed-INT8 IME execution probe.
 *
 * The register-layout sequence is adapted from the Apache-2.0 candidate patch
 * recorded in CANDIDATE_PROVENANCE.md, whose kernel in turn attributes the
 * layout to llama.cpp's MIT-licensed SpaceMiT IME2 implementation.
 * Copyright (c) 2023-2026 The ggml authors.
 * See licenses/llama-MIT.txt and THIRD_PARTY_NOTICES.md.
 * Modifications: M1-only isolated probe and renamed symbols/labels.
 */

    .text
    .align  2

    .globl vector_ime_probe_read_vlenb
    .type  vector_ime_probe_read_vlenb, @function
vector_ime_probe_read_vlenb:
    csrr        a0, vlenb
    ret
    .size vector_ime_probe_read_vlenb, .-vector_ime_probe_read_vlenb

    .globl vector_ime_probe_int8_ip_1x32_k
    .type  vector_ime_probe_int8_ip_1x32_k, @function
vector_ime_probe_int8_ip_1x32_k:
    vsetvli     t0, zero, e32, m1
    vxor.vv     v12, v12, v12
    beqz        a2, .Lprobe_store

.Lprobe_k_loop:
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
    bnez        a2, .Lprobe_k_loop

.Lprobe_store:
    li          t1, 32
    vsetvli     t0, t1, e32, m1
    vse32.v     v12, (a3)
    ret
    .size vector_ime_probe_int8_ip_1x32_k, .-vector_ime_probe_int8_ip_1x32_k
