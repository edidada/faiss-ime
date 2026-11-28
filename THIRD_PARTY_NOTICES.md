# Third-party references used in the IME port and RVV baselines

The source patch and its SHA-256 are identified in CANDIDATE_PROVENANCE.md.
Its signed-INT8 M1/M4 assembly attributes its register-layout sequence to
llama.cpp, `ggml/src/ggml-cpu/spacemit/ime2_kernels.cpp` (MIT).
The applicable upstream MIT notice is bundled in licenses/llama-MIT.txt.
The patch does not identify an immutable llama.cpp source commit; that exact
upstream lineage remains unresolved and must be pinned before public release.

The query-packing layout is adapted from the candidate Knowhere provider,
Copyright (C) 2019-2026 Zilliz. All rights reserved., Apache License 2.0.
The notice is retained in src/ime_int8_ip.cpp; the license is bundled in
licenses/Apache-2.0.txt. The assembly has renamed symbols/local labels and
is linked to a standalone testable API; its permutation/instruction sequence
is unchanged from the candidate. Probe code uses only the M1 sequence.

No public release is performed by this experiment. These notices preserve
the candidate's stated attribution; they do not establish novelty or resolve
the missing exact upstream source revision.

## Stock RVV INT8 inner product

`src/rvv_stock.cpp` adapts the INT32-returning `ivec_inner_product_rvv` from
Knowhere, `src/simd/distances_rvv.cc`, lines 537-562 at commit
`dd3dce0f46304628e6541e4a072d977744395d3a`:
https://github.com/zilliztech/knowhere/blob/dd3dce0f46304628e6541e4a072d977744395d3a/src/simd/distances_rvv.cc#L537

Copyright (C) 2019-2023 Zilliz. All rights reserved. Licensed under Apache
License 2.0; the license is bundled in `licenses/Apache-2.0.txt`. The source
file retains the upstream notice. Changes introduce a private helper, explicit
row strides, standalone INT32 output and timing integration. The upstream
INT8 multiplication, INT32 sign extension and per-chunk horizontal reduction
sequence is retained. This is the integer-returning primitive, not a floating
point distance wrapper. The commit above pins this RVV source independently
of the unresolved older IME assembly lineage described above.
