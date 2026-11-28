"""Strict contracts and process-level statistics for the strong RVV pilot."""
import hashlib
import statistics as stats

SHAPES = ((32, 1, 32), (128, 4, 33), (768, 1, 512),
          (128, 64, 512), (32, 64, 8192), (768, 16, 8192))
METHODS = ('scalar', 'rvv-ref', 'rvv-accum', 'rvv-auto', 'rvv-stock',
           'rvv-batch4', 'rvv-packed-steady', 'rvv-packed-lifecycle',
           'ime-online', 'ime-prepacked', 'ime-lifecycle')
NATIVE_RVV = METHODS[1:6]
LIFECYCLE = ('rvv-packed-lifecycle', 'ime-lifecycle')


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            digest.update(block)
    return digest.hexdigest()


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def validate_environment(env):
    need(env['frequency_khz'] == 1800000, 'frequency gate')
    zones = env['thermal_zones']
    need(len(zones) == 7 and len({z['zone'] for z in zones}) == 7,
         'seven distinct sensors required')
    for zone in zones:
        need(bool(zone['type']) and isinstance(zone['type'], str), 'sensor type')
        need(integer(zone['temperature_millic']) and zone['temperature_millic'] < 85000,
             'missing or hot sensor')


def validate_process(rows, events, shape, replica, warmups=5, repetitions=30):
    d, m, n = shape
    need(len(rows) == (warmups + repetitions) * len(METHODS), 'sample count')
    expected = {(warm, rep, method) for warm, count in ((True, warmups), (False, repetitions))
                for rep in range(count) for method in METHODS}
    seen, slots = set(), {}
    identity = None
    for index, row in enumerate(rows):
        need(row['schema'] == 'strong-rvv-v1' and row['guard_mode'] == 'word', 'schema/guard')
        need((row['dim'], row['nq'], row['nb']) == tuple(shape), 'shape')
        need(row['process_replicate'] == replica and row['order_seed'] == 20260907 + replica*101,
             'replicate/seed')
        need(integer(row['pid'], 1), 'PID')
        need(type(row['warmup']) is bool and integer(row['repetition']), 'sample index')
        key = (row['warmup'], row['repetition'], row['backend'])
        need(key in expected and key not in seen, 'missing/duplicate combination')
        seen.add(key)
        block = key[:2]
        slot = row['order_slot']
        chronological_rep = index//len(METHODS)-warmups
        need(row['warmup'] == (chronological_rep < 0) and row['repetition'] ==
             (chronological_rep+warmups if chronological_rep < 0 else chronological_rep) and
             slot == index % len(METHODS), 'physical sample order')
        need(integer(slot) and slot < len(METHODS) and slot not in slots.setdefault(block, set()),
             'order slot')
        slots[block].add(slot)
        for field in ('total_ns', 'calls_ns', 'kernel_ns'):
            need(integer(row[field], 1), 'invalid time: ' + field)
        for field in ('prepare_ns', 'release_ns', 'pack_ns'):
            need(integer(row[field]), 'invalid time: ' + field)
        need(row['total_ns'] >= row['calls_ns'] + row['prepare_ns'] + row['release_ns'],
             'unaccounted lifecycle')
        need(row['calls_ns'] >= row['pack_ns'] + row['kernel_ns'], 'call phases exceed call')
        if row['backend'] in LIFECYCLE:
            need(row['prepare_ns'] > 0 and row['release_ns'] > 0, 'free lifecycle cost')
        else:
            need(row['prepare_ns'] == row['release_ns'] == 0, 'unexpected lifecycle cost')
        if row['backend'] in METHODS[:8]:
            need(row['pack_ns'] == 0, 'unexpected RVV packing inside call')
        if row['backend'] == 'ime-online':
            need(row['pack_ns'] > 0, 'online packing must be timed')
        prepared_bytes = ((n+31)//32)*32*d
        need(row['db_prepared_bytes'] == prepared_bytes, 'prepared bytes')
        peak = prepared_bytes*(2 if row['backend'] in (*LIFECYCLE, 'ime-online') else 1)
        need(row['db_buffer_peak_bytes'] == peak and row['raw_db_bytes'] == n*d and
             row['query_bytes'] == m*d and row['output_bytes'] == (m*n+64)*4 and
             row['oracle_bytes'] == m*n*4, 'memory accounting')
        need(integer(row['db_prepare_reference_ns'], 1), 'setup preparation time')
        addresses = tuple(row[k+'_address_low16'] for k in ('output', 'query', 'database', 'packed'))
        need(all(integer(a) and a < 65536 for a in addresses), 'address metadata')
        need(row['score_stride'] == n and row['scores_checked'] == m*n, 'output coverage')
        need(row['status'] == 'ok' and row['guard_ok'] is True and row['inputs_unchanged'] is True,
             'correctness failure')
        need(row['checksum'] == row['expected_checksum'], 'checksum mismatch')
        for field in ('query_checksum', 'database_checksum', 'checksum'):
            need(isinstance(row[field], str) and row[field].isdigit(), 'missing checksum')
        current = (row['pid'], row['query_checksum'], row['database_checksum'], row['checksum'],
                   addresses, row['db_prepare_reference_ns'])
        if identity is None:
            identity = current
        need(current == identity, 'process/input identity changed')
        need(row['cpu_start'] == row['cpu_end'] == 8, 'CPU gate')
        need(row['frequency_before'] == row['frequency_after'] == 1800000, 'frequency gate')
    need(seen == expected, 'coverage')
    sequence = [('preflight', -warmups)] + [(kind, rep) for rep in range(-warmups, repetitions)
                                           for kind in ('before', 'after')]
    need([(e['kind'], e['rep']) for e in events] == sequence, 'boundary coverage/order')
    zone_identity = None
    for event in events:
        need(event['schema'] == 'strong-rvv-boundary-v1' and event['pid'] == identity[0],
             'boundary identity')
        validate_environment(event['environment'])
        zones = sorted((z['zone'], z['type']) for z in event['environment']['thermal_zones'])
        if zone_identity is None:
            zone_identity = zones
        need(zones == zone_identity, 'sensor identity changed')
    return dict(raw=len(rows), measured=repetitions*len(METHODS), pid=identity[0])


def summarize_shape(processes):
    need(len(processes) == 5, 'five independent processes required')
    medians, cvs, replicas, pids = [], [], set(), set()
    for rows in processes:
        replica = rows[0]['process_replicate']
        need(replica not in replicas, 'duplicate process replicate')
        need(rows[0]['pid'] not in pids, 'distinct process PIDs required')
        pids.add(rows[0]['pid'])
        replicas.add(replica)
        groups = {m: [r['total_ns'] for r in rows if r['backend'] == m and not r['warmup']]
                  for m in METHODS}
        need(all(groups.values()), 'missing measured method')
        medians.append({m: stats.median(g) for m, g in groups.items()})
        cvs.append({m: stats.pstdev(g)/stats.mean(g) for m, g in groups.items()})
    need(replicas == set(range(5)), 'replicate coverage')
    methods = {}
    for method in METHODS:
        times = [p[method] for p in medians]
        native_ratios = [min(p[m] for m in NATIVE_RVV)/p[method] for p in medians]
        all_ratios = [min(p[m] for m in ('scalar', *NATIVE_RVV))/p[method] for p in medians]
        packed = 'rvv-packed-steady' if method == 'ime-prepacked' else (
            'rvv-packed-lifecycle' if method == 'ime-lifecycle' else None)
        methods[method] = dict(process_medians_ns=times, median_ns=stats.median(times),
            process_max_min_ratio=max(times)/min(times), process_cvs=[p[method] for p in cvs],
            native_rvv_speedup=stats.median(native_ratios),
            best_scalar_or_native_speedup=stats.median(all_ratios),
            native_rvv_process_speedups=native_ratios,
            matched_packed_rvv_speedup=stats.median(p[packed]/p[method] for p in medians) if packed else None)
    return dict(processes=5, pids=sorted(pids), methods=methods,
                interpretation='Descriptive process-level statistics; no optimal-RVV or population CI claim.')
