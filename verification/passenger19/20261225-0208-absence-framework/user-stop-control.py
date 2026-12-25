"""An explicit force-stop control after the unchanged disposable probe suite."""
import importlib.util,sys,pathlib,re,time,json,os
if os.environ.get('CI')!='true' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise SystemExit(2)
root,adb,serial,out,kind=sys.argv[1:];assert serial=='emulator-5556'
spec=importlib.util.spec_from_file_location('probe',pathlib.Path(root,'scripts/run-sticky-probe.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
d=pathlib.Path(out,'explicit-force-stop-control');d.mkdir()
p=m.Probe(adb,serial,d,kind)
ui,service=p.setup(d,explicit_allow=False,warm_helper=False)
p.capture(d,'force-stop',p.shell('am','force-stop','--user','0',m.PKG))
checks=[]
for _ in range(12):
 time.sleep(1)
 vals=[]
 for proc in (m.PKG,m.TRACK):
  v=p.shell('pidof',proc,check=False);vals.append({'proc':proc,'rc':v.returncode,'stdout':v.stdout.strip()})
 checks.append(vals)
s=p.shell('dumpsys','activity','services',m.PKG);p.capture(d,'services-after-stop',s)
q=p.shell('dumpsys','package',m.PKG);p.capture(d,'package-after-stop',q)
log=p.log();(d/'log-after-stop.txt').write_text(log)
passed=all(not x['stdout'] and x['rc']!=0 for row in checks for x in row) and 'isForeground=true' not in s.stdout and bool(re.search(r'User 0:.*\bstopped=true\b',q.stdout)) and not re.search(r'StickyProbe\s*:\s*(?:ENTER|PROMOTED) pid=\d+ nullIntent=true',log)
(d/'result.json').write_text(json.dumps({'qualified':passed,'originalUi':ui,'originalService':service,'samples':checks},indent=2)+'\n')
p.shell('am','force-stop',m.HELPER)
raise SystemExit(0 if passed else 2)
