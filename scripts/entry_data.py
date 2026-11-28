from matrix_data import validate_shape

SHAPES=((32,1,32),(32,64,8192),(768,16,8192))

def validate_entry(rows,env,shape,warmups,repetitions,guard,observer):
    groups=validate_shape(rows,shape,warmups,repetitions)
    if guard not in ('scan','word') or observer not in ('sample','shape'):
        raise ValueError('unknown condition')
    if env['schema']!='entry-env-v1' or env['guard_mode']!=guard or env['observer']!=observer:
        raise ValueError('boundary identity')
    for k in ('full_reads','frequency_reads','loop_wall_ns','loop_observation_ns','total_observation_ns'):
        if type(env[k]) is not int or env[k]<0:raise ValueError('observer count/time')
    if env['full_reads']!=(3+2*len(rows) if observer=='sample' else 3) or env['frequency_reads']!=(2*len(rows) if observer=='shape' else 0):
        raise ValueError('observation count')
    if env['loop_wall_ns']<sum(r['total_ns'] for r in rows)+env['loop_observation_ns'] or env['total_observation_ns']<env['loop_observation_ns']:
        raise ValueError('non-nested timing')
    zone_names=None
    for side in ('before','after'):
        snapshot=env[side]
        if snapshot['frequency_khz']!=1800000 or not snapshot['thermal_zones']:raise ValueError('boundary environment absent')
        names={z['zone'] for z in snapshot['thermal_zones']}
        if len(names)!=len(snapshot['thermal_zones']) or (zone_names is not None and zone_names!=names):raise ValueError('boundary zones')
        zone_names=names
        for z in snapshot['thermal_zones']:
            t=z['temperature_millic']
            if t is not None and (type(t) is not int or not -273150<=t<85000):raise ValueError('thermal gate')
    for r in rows:
        if r['guard_mode']!=guard or r['observer']!=observer:raise ValueError('sample identity')
        for side in ('environment_before','environment_after'):
            e=r[side]
            if e['frequency_khz']!=1800000:raise ValueError('frequency gate')
            if observer=='shape' and e['thermal_zones']:raise ValueError('stale per-call temperature')
            if observer=='sample' and {z['zone'] for z in e['thermal_zones']}!=zone_names:raise ValueError('sample thermal coverage')
            if any(z['temperature_millic'] is not None and z['temperature_millic']>=85000 for z in e['thermal_zones']):raise ValueError('thermal gate')
    return groups

def validate_guard(rows,guard):
    groups={m:[] for m in ('scalar-validate','rvv-validate')}
    for r in rows:
        if r['schema']!='guard-v1' or r['guard_mode']!=guard or r['method'] not in groups or r['status_ok']!=4096 or r['loops']!=4096 or r['cpu_start']!=8 or r['cpu_end']!=8:
            raise ValueError('guard identity/status')
        if type(r['warmup']) is not bool or type(r['total_ns']) is not int or r['total_ns']<=0:raise ValueError('guard measurement')
        keys=('enabled_ns','running_ns','cycles','instructions','branches','branch_misses')
        if any(type(r[k]) is not int or r[k]<0 for k in keys):raise ValueError('guard counts')
        if r['warmup']:
            if any(r[k]!=0 for k in keys):raise ValueError('warmup PMU')
        elif not (0<r['running_ns']<=r['enabled_ns'] and r['cycles']>0 and r['instructions']>0):raise ValueError('guard PMU invalid')
        for side in ('environment_before','environment_after'):
            env=r[side]
            if env['frequency_khz']!=1800000 or not env['thermal_zones']:raise ValueError('guard environment')
            if any(z['temperature_millic'] is not None and (type(z['temperature_millic']) is not int or not -273150<=z['temperature_millic']<85000) for z in env['thermal_zones']):raise ValueError('guard thermal gate')
        groups[r['method']].append(r)
    for g in groups.values():
        for warm,count in ((True,5),(False,15)):
            if sorted(r['repetition'] for r in g if r['warmup']==warm)!=list(range(count)):raise ValueError('guard profile coverage')
    return groups
