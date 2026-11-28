#!/usr/bin/env python3
import argparse,datetime,json,pathlib,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('test_binary',type=pathlib.Path);a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=False)
results=[]
for event in ('cycles','instructions','cache-references','cache-misses','branches','branch-misses','task-clock','minor-faults'):
 command=['perf','stat','-x,','-e',event,'--',str(a.test_binary),'--backend','rvv']
 try:
  result=subprocess.run(command,text=True,capture_output=True,timeout=30)
  record=dict(event=event,command=command,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr)
 except subprocess.TimeoutExpired as error:
  record=dict(event=event,command=command,returncode=None,error=str(error))
 (a.output/(event+'.json')).write_text(json.dumps(record,indent=2)+'\n')
 results.append(record)
(a.output/'manifest.json').write_text(json.dumps(dict(captured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),purpose='availability probe only; not a performance profile',results=results),indent=2)+'\n')
for r in results:print(json.dumps(r))
