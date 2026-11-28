# M1/M4 and tile-boundary study (2026-09-05)

Student-only A100 INT8/IP study. Freeze this before new performance results.

Question: how much query batching benefit comes from the M4 compute path,
how much is offset by query packing, and what happens around M/N tile tails?

Compare three schedules using the same prepared database and row-major query:
M1-only, M1 with a retained-but-unused M4-style query-pack control, and M4+M1
tails. Keep query packing cost and complete call time. The unused-pack control
matches query allocation/packing but not which query addresses compute reads;
it is a preparation/cache-state control, not proof of pure instruction benefit.
Retain three RVV references. Do not modify assembly instruction sequences.

Core matrix: d={128,768}, M={1,3,4,5,7,8,9,15,16,17,64}, N={31,32,33};
plus d={128,768}, M={1,4,16,64}, N=512. Add equal-M*N controls (M,N)=
(1,128),(4,32),(16,8),(32,4), deduplicating existing shapes. These distinguish
nominal arithmetic count from tile occupancy and query preparation cost.

Prepare the database once outside call timings and record its bytes/time.
Use a fixed output buffer, poison outside timing, verify full scores outside
timing, 5 warmups and 30 measured calls, randomized paired method order.
This matrix measures steady query-call cost, not first-use database lifecycle.
Report full-call and internal compute/copy phase ratios separately.

Correctness: all schedules, invalid schedule rejection, M<4 no-M4 control,
M1/M4 tails and extreme accumulation. Keep negative/error paths safe.

Probe PMU event availability on CPU8. For representative profiles, preserve
exact events, enabled/running time and raw values; report unsupported counters.
Do not label generic cache-misses as a particular cache level without evidence.
PMU comparisons must use the same shape, loop count and scoped region.

Two independent timing rounds use the same binary. Retain all losses and
CV>10% groups. A M4 compute win may coexist with no full-call win; that is a
result to explain, not a reason to remove the point.
