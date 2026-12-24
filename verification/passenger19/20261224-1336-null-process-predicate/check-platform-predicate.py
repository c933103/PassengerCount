#!/usr/bin/env python3
"""Evaluate a proposed AOSP retention predicate only; no app/guest modification."""
import argparse, hashlib, pathlib, subprocess, tempfile, re, json
p=argparse.ArgumentParser()
p.add_argument('active_services',type=pathlib.Path)
p.add_argument('--ecj',type=pathlib.Path,required=True)
args=p.parse_args()
src=args.active_services.read_text()
assert hashlib.sha256(args.active_services.read_bytes()).hexdigest()=='53c46c8b932221d3d1223c26b9d873b1b718b3d2f80ee2a0114092360a87664d'
def method(s,sig):
 i=s.index(sig); start=s.index('{',i); n=1;j=start+1
 while n:
  n+=(s[j]=='{')-(s[j]=='}');j+=1
 return s[i:j]
signature='    private boolean isForegroundServiceAllowedInBackgroundRestricted(int uid, String packageName)'
process_sig='    private boolean isForegroundServiceAllowedInBackgroundRestricted(ProcessRecord app)'
original=method(src,signature)
process=method(src,process_sig)
assert src.count('isForegroundServiceAllowedInBackgroundRestricted(')==6
assert 'appStateTracker.isAppBackgroundRestricted(uid, packageName)' in src
# Hypothesis only. Restriction status must be independently known when no process exists.
# Only retention/demotion predicate, never a start permission. Unknown = decline.
candidate=original.replace('return uidRec != null && ((app = uidRec.getProcessInPackage(packageName)) != null)\n                && isForegroundServiceAllowedInBackgroundRestricted(app);','''if (uidRec != null && ((app = uidRec.getProcessInPackage(packageName)) != null)) {
            return isForegroundServiceAllowedInBackgroundRestricted(app);
        }
        final AppStateTracker tracker = getAppStateTracker();
        return tracker != null && !tracker.isAppBackgroundRestricted(uid, packageName);''')
assert original!=candidate
stub="""class ActivityManager { static final int PROCESS_STATE_BOUND_TOP=3, PROCESS_STATE_FOREGROUND_SERVICE=4; }
class ProcessStateRecord {
 boolean restricted,bound; int state;
 boolean isBackgroundRestricted(){return restricted;}
 int getSetProcState(){return state;}
 boolean isSetBoundByNonBgRestrictedApp(){return bound;}
}
class Info { String packageName="test"; }
class ProcessRecord { final ProcessStateRecord mState=new ProcessStateRecord(); final Info info=new Info(); }
class UidRecord { ProcessRecord app; ProcessRecord getProcessInPackage(String p){return app!=null&&app.info.packageName.equals(p)?app:null;} }
class ProcessList { UidRecord rec; UidRecord getUidRecordLOSP(int uid){return rec;} }
class Am { final ProcessList mProcessList=new ProcessList(); }
class AppStateTracker { boolean restricted; boolean isAppBackgroundRestricted(int u,String p){return restricted;} }
"""
def active(name,body):
 return 'class '+name+' { Am mAm = new Am(); AppStateTracker tracker; boolean provisioning; AppStateTracker getAppStateTracker(){return tracker;} boolean isDeviceProvisioningPackage(String p){return provisioning;} boolean check(){return isForegroundServiceAllowedInBackgroundRestricted(123,"test");}\n'+process+'\n'+body+'\n}\n'
test="""public class PredicateTest {
 static void check(boolean ok,String where){if(!ok)throw new AssertionError(where);}
 public static void main(String[] x){
  int live=0,absent=0;
  Old o=new Old(); New n=new New();
  UidRecord u=new UidRecord(); u.app=new ProcessRecord();
  o.mAm.mProcessList.rec=n.mAm.mProcessList.rec=u;
  for(boolean provision:new boolean[]{false,true})for(boolean restricted:new boolean[]{false,true})
   for(int state:new int[]{2,3,4,5,20})for(boolean bound:new boolean[]{false,true})
    for(int trackerState=0;trackerState<3;trackerState++){
      o.provisioning=n.provisioning=provision;
      u.app.mState.restricted=restricted;u.app.mState.bound=bound;u.app.mState.state=state;
      n.tracker=trackerState==0?null:new AppStateTracker();if(n.tracker!=null)n.tracker.restricted=trackerState==2;
      check(o.check()==n.check(),"changed live decision");live++;
    }
  for(int mode=0;mode<3;mode++)for(int trackerState=0;trackerState<3;trackerState++){
    UidRecord v=mode==0?null:new UidRecord();
    if(mode==2){v.app=new ProcessRecord();v.app.info.packageName="other";}
    o.mAm.mProcessList.rec=n.mAm.mProcessList.rec=v;
    n.tracker=trackerState==0?null:new AppStateTracker();if(n.tracker!=null)n.tracker.restricted=trackerState==2;
    check(!o.check(),"stock absence not false");
    check(n.check()==(trackerState==1),"unknown/restricted must not preserve");absent++;
  }
  System.out.println("Live-process decision parity: "+live+"; missing-process controls: "+absent);
 }
}
"""
with tempfile.TemporaryDirectory() as d:
 f=pathlib.Path(d)/'PredicateTest.java'
 f.write_text(stub+active('Old',original)+active('New',candidate)+test)
 subprocess.run(['java','-jar',str(args.ecj.resolve()),'-17','-proc:none','-d',d,str(f)],check=True)
 subprocess.run(['java','-cp',d,'PredicateTest'],check=True)
print('Scope: host model of exact extracted methods; synthetic tracker states, not platform build or runtime qualification.')
