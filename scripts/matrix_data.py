"""Strict pilot/full-matrix coverage and measurement contract."""
from collections import defaultdict
from itertools import product
import datetime
import json
import pathlib
import re

SCHEMA=json.loads((pathlib.Path(__file__).resolve().parents[1]/'schema'/'sample.schema.json').read_text())

METHODS = ('scalar','rvv-ref','rvv-accum','rvv-auto','ime-online','ime-prepacked','ime-lifecycle')


def shape_grid(name):
    if name == 'pilot':
        return list(product((32,128,768),(1,4,16,64),(32,512,8192)))
    if name == 'full':
        return list(product((32,96,128,384,768,1024,1536),(1,2,4,8,16,32,64,128,256,1024),(8,32,128,512,2048,8192)))
    if name == 'smoke':
        return list(product((32,128),(1,16),(32,)))
    if name == 'budget':
        return [(768,64,8192)]
    raise ValueError('unknown grid')


def validate_shape(rows, shape, warmups, repetitions):
    groups = defaultdict(list)
    slots = defaultdict(list)
    checksums = set()
    for r in rows:
        required = SCHEMA['required']
        if any(k not in r for k in required) or r['schema']!='matrix-v1':
            raise ValueError('missing metadata/schema')
        for field in ('run_id','timestamp','hostname','kernel_commit','compiler'):
            rule=SCHEMA['properties'][field]
            if not isinstance(r[field],str) or not r[field].strip() or ('pattern' in rule and re.fullmatch(rule['pattern'],r[field]) is None):
                raise ValueError('invalid metadata: '+field)
        try:
            stamp=datetime.datetime.fromisoformat(r['timestamp'])
            if stamp.tzinfo is None:raise ValueError('timezone required')
        except ValueError as error:
            raise ValueError('invalid timestamp') from error
        if (r['dim'],r['nq'],r['nb'])!=tuple(shape) or r['backend'] not in METHODS or r['metric']!='IP' or r['dtype']!='int8':
            raise ValueError('shape/semantic mismatch')
        if r['status']!='ok' or r['checksum']!=r['expected_checksum'] or str(r['checksum'])=='0' or r['scores_checked']!=shape[1]*shape[2]:
            raise ValueError('exact result mismatch')
        if r['threads']!=1 or r['cpu_list']!=[8] or r['cpu_start']!=8 or r['cpu_end']!=8:
            raise ValueError('CPU domain')
        if type(r['warmup']) is not bool or r['warmup_count']!=warmups or type(r['repetition']) is not int:
            raise ValueError('repetition metadata')
        fields = ('prepare_ns','calls_ns','release_ns','pack_ns','kernel_ns','launch_sync_ns','total_ns','db_prepare_reference_ns','db_prepared_bytes','db_buffer_peak_bytes','minor_faults','major_faults','voluntary_switches','involuntary_switches')
        if any(type(r[k]) is not int or r[k]<0 for k in fields):
            raise ValueError('invalid numeric measurement')
        if r['total_ns']<=0 or r['calls_ns']<=0 or r['total_ns']<r['prepare_ns']+r['calls_ns']+r['release_ns'] or r['calls_ns']<r['pack_ns']+r['kernel_ns']+r['launch_sync_ns']:
            raise ValueError('cost accounting')
        method=r['backend']
        mode='lifecycle' if method=='ime-lifecycle' else 'online' if method=='ime-online' else 'prepacked' if method=='ime-prepacked' else 'none'
        if r['pack_mode']!=mode or (method!='ime-lifecycle' and (r['prepare_ns']!=0 or r['release_ns']!=0)):
            raise ValueError('cost scope')
        db_bytes=((shape[2]+31)//32)*32*shape[0]
        if r['db_prepared_bytes']!=db_bytes or r['db_buffer_peak_bytes']!=db_bytes*(2 if method in ('ime-online','ime-lifecycle') else 1):
            raise ValueError('DB capacity accounting')
        if r['pmu_status']!='not_collected' or any(r[k] is not None for k in ('cycles','instructions','cache_misses')):
            raise ValueError('uncollected PMU is not zero')
        for side in ('environment_before','environment_after'):
            env=r[side]
            if env['frequency_khz'] is not None and (type(env['frequency_khz']) is not int or env['frequency_khz']<=0):
                raise ValueError('invalid frequency')
            zones=env['thermal_zones']
            if len({z['zone'] for z in zones})!=len(zones):
                raise ValueError('duplicate thermal zone')
            for z in zones:
                if not isinstance(z['zone'],str) or not isinstance(z['type'],str) or (z['temperature_millic'] is not None and (type(z['temperature_millic']) is not int or z['temperature_millic'] < -273150)):
                    raise ValueError('invalid thermal reading')
        temperatures=[z['temperature_millic'] for e in ('environment_before','environment_after') for z in r[e]['thermal_zones'] if z['temperature_millic'] is not None]
        if r['temperature_millic']!=max(temperatures,default=None) or r['cpu_freq_khz']!=r['environment_before']['frequency_khz']:
            raise ValueError('environment convenience-field mismatch')
        groups[method].append(r)
        slots[r['warmup'],r['repetition']].append(r['order_slot'])
        checksums.add(r['checksum'])
    if set(groups)!=set(METHODS) or len(checksums)!=1:
        raise ValueError('method coverage/checksum')
    for group in groups.values():
        for warm,count in ((True,warmups),(False,repetitions)):
            if sorted(r['repetition'] for r in group if r['warmup']==warm)!=list(range(count)):
                raise ValueError('missing/duplicate repetition')
    if any(sorted(values)!=list(range(len(METHODS))) for values in slots.values()):
        raise ValueError('paired order slots')
    return groups


def quality(rows):
    frequency_mismatches=sum(any(r[e]['frequency_khz']!=1800000 for e in ('environment_before','environment_after')) for r in rows)
    temperatures=defaultdict(list)
    missing=0
    for r in rows:
        for e in ('environment_before','environment_after'):
            zones=r[e]['thermal_zones']
            missing+=int(not zones)
            for z in zones:
                if z['temperature_millic'] is None:
                    missing+=1
                else:
                    temperatures[z['zone']].append(z['temperature_millic'])
    peak=max((max(v) for v in temperatures.values()),default=None)
    return dict(frequency_mismatch_records=frequency_mismatches,missing_sensor_readings=missing,
                peak_temperature_millic=peak,thermal_stop=peak is not None and peak>=85000,
                thermal_drift_flag=any(max(v)-min(v)>10000 for v in temperatures.values()),
                sensor_ranges={k:dict(min=min(v),max=max(v)) for k,v in sorted(temperatures.items())})
