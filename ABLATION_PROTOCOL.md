# Allocation and working-set ablations (2026-09-05)

Freeze before new performance results. Student-only A100 INT8/IP experiments.

Question A: how much of online-vs-prepacked improvement is associated with
repeated database allocation, and how much with repeated database repacking?
Compare the same compute path under online allocation+pack, a once-allocated
workspace repacked on every call, and a once-packed local buffer. Include
initial allocation/preparation and final release. Query packing remains common.
Collect minor/major page faults and context switches around each episode using
getrusage(RUSAGE_THREAD); these are OS counters, not hardware PMU cache events.
Use an additional `ime-online-reserved` control: allocate the same external
workspace capacity, leave it unused, execute unchanged online calls, then
release it. This controls reservation/allocator-history effects, not resident
pages or total peak memory (online still has its transient internal allocation).
Interpret online-to-workspace as the effect of allocation/address/first-touch
policy together, not pure allocator instruction cost.

Question B: does changing the active query/output working set alter steady
call cost as R grows? Run a 2x2 factorial: same vs distinct query buffers,
rolling vs retained output buffers. Allocate the same maximum-capacity buffers
in every variant; vary only which regions are active. For rolling output,
validate every call outside its timing interval, identically for retained output.
Poison output outside timing before each call with impossible INT32_MIN so
skipped writes cannot pass without reading the reference before timing.
Both query variants use one fixed-capacity gold-reference buffer, traversed
by step r; the same-query variant contains repeated copies of query0's answer.
Fill this reference outside timing, record its active/capacity bytes and keep
its address progression equal across variants. Initial cache state may still
depend on this setup, so retain the observer caveat below.
Thus this factorial records summed timed work, not wall latency of an R-call
episode. Verification/poisoning can perturb caches; do not directly attribute
differences from the old uninstrumented episode protocol to hardware alone.

Use d768/M1/N512, d128/M64/N512 and d128/M4/N33; CPU8, 5 warmups and 30
measured repetitions. Allocation ablation R={1,4,16}; workset R={1,4,16,32}.
Retain the three RVV references for each case. Deterministically alternate
method/variant order, record prepared bytes and active input/output bytes.
`extra_db_bytes` means externally retained capacity, not total RSS. Also record
transient DB peak and total extra DB-buffer peak; online-reserved intentionally
has twice the extra DB-buffer peak of workspace/prepacked. These fields do not
include the original database or query packing and are not total process memory.
Check exact results, observed frequency, CV>10% and source/binary identities.
Keep all losses and unstable records. No PMU/cache-causality or Faiss claims.

Deliver: matched phase costs and OS counters, factorial effect sizes, explicit
unresolved alternatives, next discriminating experiment, raw+processed hashes.
