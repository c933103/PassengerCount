import importlib.util, tempfile,pathlib,shutil,json
base=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('stage',base/'verify-fresh-trigger-artifact.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
args=('39922e66e4cbe85c6ef664b2e9c90aae5f4cbad4','628a3267ce253115b8705cd728edeb1f0bc9802a','61870b7166c0235c48a3926ef71762d05e574d619ba58d717a43028ce829f624','ea33f63c530d2de4f929343a4ad6b6e247d5df3a98119bd6803edb5d9852ccfa')
def field(p,n,k,v):
 d=json.loads((p/n).read_text());d[k]=v;(p/n).write_text(json.dumps(d))
def run(case, mutate, expected):
 with tempfile.TemporaryDirectory() as d:
  a=pathlib.Path(d)/'source';b=pathlib.Path(d)/'dest';shutil.copytree(base/'trigger-original',a);mutate(a)
  try: 
   r=mod.stage(a,b,*args)
   assert expected
   assert len(r['files'])==5 and len(list(b.iterdir()))==5
   for n in r['files']:assert (b/n).read_bytes()==(a/n).read_bytes()
   try:mod.stage(a,b,*args)
   except ValueError:pass
   else:raise AssertionError('overwrite allowed')
  except (ValueError,FileNotFoundError):
   assert not expected
   assert not b.exists() or not list(b.iterdir())
  print(case,'PASS')
run('real artifact and overwrite rejection',lambda p:None,True)
run('wrong source',lambda p:(p/'source.txt').write_text('bad'),False)
run('bad APK',lambda p:(p/'apk-sha256.txt').write_text('bad'),False)
run('incomplete absence',lambda p:(p/'race-absent-pids.txt').write_text('123'),False)
run('unobserved trigger',lambda p:field(p,'race-result.json','interleaved',False),False)
run('wrong trigger timing',lambda p:field(p,'race-trigger-slot.json','elapsedNs',-1),False)
run('unbound first observation',lambda p:field(p,'race-first-services-timing.json','slotEvidence',{}),False) 
run('log digest mismatch',lambda p:next(p.glob('race-observation.*/logcat.txt')).write_text('bad'),False)
run('incomplete log',lambda p:next(p.glob('race-observation.*/logcat.txt.exit-code.txt')).write_text('1'),False)
