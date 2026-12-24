"""Compare pinned public AOSP sources; no runtime or policy-bypass implication."""
import pathlib,re,hashlib,json
sources={
 'android-15.0.0_r36':('..'+'/passenger19-1630/qpr2/android-15.0.0_r36.java','57ffe6d837f0fc68b8c42e8067478de46fea0be03cb792af28df860d3eb38d0f'),
 'android-16.0.0_r1':('android-16.0.0_r1.java','64df5e8de4b4d99572f139ab27fe49ef6b542d0daf6b75304b4a3ae41204eedc'),
 'android-16.0.0_r4':('android-16.0.0_r4.java','47f1d84a31b4d873e1d7145678774d8d270ba637056cdb35aa993348c69fed5f'),
 'android-17.0.0_r1':('android-17.0.0_r1.java','bd27258e4fd4bacec2924fdd6366166104f5961c6600945ae2aedb0163aca7db')}
names=['updateBackgroundRestrictedForUidPackage','updateForegroundApps','stopAllForegroundServicesLocked','isForegroundServiceAllowedInBackgroundRestricted','performServiceRestartLocked','resetFgsRestrictionLocked','scheduleServiceRestartLocked','setFgsRestrictionLocked','forceStopPackageLocked','notifyActiveMediaForegroundServiceLocked']
def parts(s,n):
 p=r'^    +(?:public |private |protected |static |final |synchronized )*(?:void|boolean)\s+'+n+r'\s*\('
 out=[]
 for m in re.finditer(p,s,re.M):
  a=s.index('{',m.start());j=a+1;bal=1
  while bal:
   bal+=(s[j]=='{')-(s[j]=='}');j+=1
  out.append(s[m.start():j])
 return out
out={}
for tag,(p,h) in sources.items():
 raw=pathlib.Path(p).read_bytes();assert hashlib.sha256(raw).hexdigest()==h
 s=raw.decode();m={n:parts(s,n) for n in names}
 assert all(len(m[n])==1 for n in names if n not in ('isForegroundServiceAllowedInBackgroundRestricted','setFgsRestrictionLocked','notifyActiveMediaForegroundServiceLocked'))
 for filt in ['isForegroundServiceAllowedInBackgroundRestricted','setFgsRestrictionLocked']: assert len(m[filt])==2
 uid=next(x for x in m['isForegroundServiceAllowedInBackgroundRestricted'] if '(int uid, String packageName)' in x)
 assert 'uidRec != null' in uid and 'getProcessInPackage(packageName)) != null' in uid
 assert 'stopAllForegroundServicesLocked(uid, packageName)' in m['updateBackgroundRestrictedForUidPackage'][0]
 assert 'stopAllForegroundServicesLocked(aa.mUid, aa.mPackageName)' in m['updateForegroundApps'][0]
 assert 'resetFgsRestrictionLocked' in s
 media=m['notifyActiveMediaForegroundServiceLocked']
 if tag!='android-15.0.0_r36':
  assert len(media)==1 and 'FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK' in media[0] and 'systemRequestedFgToBg' in media[0]
 out[tag]={'source_sha256':h,'source_url':f'https://android.googlesource.com/platform/frameworks/base/+/refs/tags/{tag}/services/core/java/com/android/server/am/ActiveServices.java','method_sha256':{n:[hashlib.sha256(x.encode()).hexdigest() for x in a] for n,a in m.items()},'uid_without_process_denied':True,'both_restriction_call_sites_still_demote':True,'media_specific_system_repromotion':bool(media),'oom_batch_on_restart':'startServiceBatchSession' in m['performServiceRestartLocked'][0],'defer_frozen_connections_on_restart':'deferServiceRestartWhenFrozen' in m['performServiceRestartLocked'][0]}
assert len({a['method_sha256']['resetFgsRestrictionLocked'][0] for a in out.values()})==1
assert len({a['method_sha256']['forceStopPackageLocked'][0] for a in out.values()})==1
print(json.dumps(out,indent=2))
