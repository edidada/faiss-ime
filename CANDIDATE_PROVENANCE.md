# Candidate IME Primitive Provenance and Porting Boundary

## Audited source

The local candidate is:

`IME 向量数据库优化/IME_A100_patch_20260903.tar/IME_A100_patch_20260903/knowhere/0001-add-spacemit-ime-int8-dense-compute.patch`

SHA-256:
`587a09cbfb737c2fb10f5eae6e9a02bfa6cb9c15ec6f4530ff528e7fa6332555`

The patch is evidence and a reference source. It is not copied wholesale into
this repository.

## Allowed reference material

- `knowhere_ime_read_vlenb` for a CPU-8 runtime VLEN check;
- the raw M1 `1x32xK32` and M4 `4x32xK32` signed-INT8 kernel ABIs;
- `PackQueryGroups4`'s K32-major query-fragment order;
- the N32xK32 database layout and zero-filled tail rows;
- the dimension overflow bound for signed INT8 accumulated into INT32.

Any port must retain attribution and the applicable upstream license notices.

## Explicitly excluded

- Knowhere/Faiss result handlers and TopK code;
- temporary A100 worker creation or affinity management;
- global enable switches and environment-policy logic;
- packed-index ownership or caching policy;
- claims that C++ exceptions catch SIGILL;
- the candidate's M4 threshold or reported performance numbers.

Those mechanisms either belong to Paper 1 or have not been independently
verified.

## Open hardware questions

Update 2026-09-05: the compile/execute/VLEN/exact-score gates below have now
passed; see TASK6_RESULTS_20260905.md. The original pre-execution audit is
retained here for provenance. BF16/FP16 and Faiss floating semantics remain
unverified. The candidate's exact upstream llama.cpp revision is unresolved;
see THIRD_PARTY_NOTICES.md before any public release.

The Bianbu GCC target lists `xsmtvdot` and `xsmtvdotii`, but the candidate
assembler spelling `vmadot ..., i8` has not yet been independently assembled
and executed. Compile success is not hardware support. The first executable
probe must run as a child process inside an `AllowedCPUs=8` transient unit,
record `vlenb=128` bytes, and report signal termination without crashing the
parent test.

BF16, FP16, and L2 remain unverified. The initial student route is signed INT8
inner product only if the isolated compile, execution, and exact-score tests
all pass.
