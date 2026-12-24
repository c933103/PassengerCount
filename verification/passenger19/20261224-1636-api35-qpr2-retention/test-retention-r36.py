"""Execute exact extracted AOSP old and patched demotion methods in a host harness.
Test scope is the policy/record transition, not Android stock or installed acceptance."""
import pathlib,hashlib,subprocess,tempfile,sys
old=pathlib.Path(sys.argv[1]).read_text();new=pathlib.Path(sys.argv[2]).read_text()
assert hashlib.sha256(old.encode()).hexdigest()=='57ffe6d837f0fc68b8c42e8067478de46fea0be03cb792af28df860d3eb38d0f'
def method(s,sig):
    i=s.index(sig);start=s.index('{',i);n=1;j=start+1
    while n:n+=(s[j]=='{')-(s[j]=='}');j+=1
    return s[i:j]
for sig in ('private boolean isForegroundServiceAllowedInBackgroundRestricted(ProcessRecord app)','private boolean isForegroundServiceAllowedInBackgroundRestricted(int uid, String packageName)','void forceStopPackageLocked(String packageName, int userId)','final void performServiceRestartLocked(ServiceRecord r)'):
    assert method(old,sig)==method(new,sig),sig
assert 'stopAllForegroundServicesLocked(uid, packageName, !restricted);' in new
assert 'stopAllForegroundServicesLocked(aa.mUid, aa.mPackageName, true);' in new
base='''import java.util.*;
class UserHandle { static int getUserId(int uid){return 0;} }
class Slog {static void i(String tag,String text){}}
class ApplicationInfo {static final int FLAG_STOPPED=1; int uid,flags; public boolean isStopped(){return (flags & ApplicationInfo.FLAG_STOPPED)!=0;}}
class ServiceInfo { ApplicationInfo applicationInfo; String packageName; }
class ProcessRecord {String pkg; ProcessRecord(String p){pkg=p;} }
class UidRecord { ProcessRecord app; ProcessRecord getProcessInPackage(String p){return app!=null&&app.pkg.equals(p)?app:null;} }
class ProcessList { UidRecord rec; UidRecord getUidRecordLOSP(int uid){return rec;} }
class Am { final ProcessList mProcessList=new ProcessList(); }
class AppStateTracker { boolean restricted; boolean isAppBackgroundRestricted(int uid,String pkg){return restricted;} }
class ServiceRecord {
 ApplicationInfo appInfo=new ApplicationInfo();
 ServiceInfo serviceInfo=new ServiceInfo();
 ProcessRecord app; boolean isForeground,startRequested,demoted; int mAllowStartForegroundAtEntering,allow;
 String packageName; int getFgsAllowStart(){return allow;}
}
class ActiveForegroundApp {int mUid,mNumActive;long mEndTime;}
class Ordered<T> extends ArrayList<T> {static final long serialVersionUID=1;T valueAt(int i){return get(i);}}
class ServiceMap { Ordered<ServiceRecord> mServicesByInstanceName=new Ordered<>(); Map<String,ActiveForegroundApp> mActiveForegroundApps=new HashMap<>();}
class Stub {
 static final int REASON_ALARM_MANAGER_ALARM_CLOCK=42,REASON_DENIED=-1;
 static final boolean DEBUG_FOREGROUND_SERVICE=false; static final String TAG="Test";
 ServiceMap smap=new ServiceMap(); Am mAm=new Am(); AppStateTracker mAppStateTracker;
 ArrayList<ServiceRecord> mRestartingServices=new ArrayList<>();
 boolean provision; ServiceMap getServiceMapLocked(int user){return smap;}
 boolean isDeviceProvisioningPackage(String pkg){return provision;}
 void setServiceForegroundInnerLocked(ServiceRecord r,int a,Object b,int c,int d,int e){
   if(a!=0||b!=null)throw new AssertionError("unexpected new foreground start");
   r.demoted=true;r.isForeground=false;
 }
}
'''
oldm=method(old,'    void stopAllForegroundServicesLocked(final int uid, final String packageName)')
newm=method(new,'    void stopAllForegroundServicesLocked(final int uid, final String packageName)')
helper=method(new,'    private boolean shouldRetainUnrestrictedRestartLocked(')
newinner=method(new,'    private void stopAllForegroundServicesLocked(final int uid, final String packageName,')
stopped=''
test='''class Old extends Stub {'''+oldm+'''
  void run(boolean retain){stopAllForegroundServicesLocked(123,"test");}
}
class New extends Stub {'''+newm+'\n'+helper+'\n'+newinner+'\n'+stopped+'''
  void run(boolean retain){stopAllForegroundServicesLocked(123,"test",retain);}
  void ordinary(){stopAllForegroundServicesLocked(123,"test");}
}
public class RetentionTest {
 static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
 static boolean b(int mask,int i){return (mask&(1<<i))!=0;}
 static ServiceRecord record(Stub x,int mode,int bits,int active,int tracker) {
   ServiceRecord r=new ServiceRecord();
   r.packageName=(mode==0||mode==2)?"test":"other";
   r.appInfo.uid=(mode==0||mode==1)?123:456;
   r.serviceInfo.applicationInfo=r.appInfo;r.serviceInfo.packageName=r.packageName;
   r.isForeground=b(bits,0);r.startRequested=b(bits,1);
   if(b(bits,2))x.mRestartingServices.add(r);
   if(b(bits,3))r.app=new ProcessRecord(r.packageName);
   if(b(bits,4)){x.mAm.mProcessList.rec=new UidRecord();x.mAm.mProcessList.rec.app=new ProcessRecord("test");}
   if(b(bits,5))r.appInfo.flags=1;
   r.allow=b(bits,6)?0:-1;
   r.mAllowStartForegroundAtEntering=b(bits,7)?42:0;
   x.provision=b(bits,8);
   if(active!=0){ActiveForegroundApp a=new ActiveForegroundApp();a.mUid=active==2?456:123;a.mNumActive=active==3?0:1;a.mEndTime=active==4?100:0;x.smap.mActiveForegroundApps.put("test",a);}
   if(tracker!=0){x.mAppStateTracker=new AppStateTracker();x.mAppStateTracker.restricted=tracker==2;}
   x.smap.mServicesByInstanceName.add(r);return r;
 }
 public static void main(String[] args) {
   int total=0,preserved=0;
   for(int mode=0;mode<4;mode++)for(int bits=0;bits<512;bits++)for(int active=0;active<5;active++)for(int tracker=0;tracker<3;tracker++)for(boolean retain:new boolean[]{false,true}){
     Old o=new Old();New n=new New();ServiceRecord a=record(o,mode,bits,active,tracker),b=record(n,mode,bits,active,tracker);
     o.run(retain);n.run(retain);boolean expected=retain&&mode==0&&b(bits,0)&&b(bits,1)&&b(bits,2)&&!b(bits,3)&&!b(bits,4)&&!b(bits,5)&&b(bits,6)&&!b(bits,7)&&!b(bits,8)&&active==1&&tracker==1;
     check(b.demoted==(a.demoted&&!expected),"unexpected old/new decision");
     if(expected){check(a.demoted&&!b.demoted&&b.isForeground,"valid restart not retained");preserved++;}
     // For default callers and restricted notification, behavior stays exact.
     total++;
   }
   New x=new New();ServiceRecord pending=record(x,0,1|2|4|64,1,1);
   ServiceRecord other=new ServiceRecord();other.packageName="other";other.appInfo.uid=123;other.serviceInfo.applicationInfo=other.appInfo;other.serviceInfo.packageName=other.packageName;other.isForeground=true;x.smap.mServicesByInstanceName.add(other);
   x.run(true);check(pending.isForeground&&!pending.demoted&&other.demoted,"per-record ownership isolation failure");
   New def=new New();ServiceRecord y=record(def,0,1|2|4|64,1,1);def.ordinary();check(y.demoted,"default caller retention changed");
   New stopped=new New();ServiceRecord z=record(stopped,0,1|2|4|64,1,1);stopped.smap.mActiveForegroundApps.clear();stopped.mRestartingServices.clear();stopped.run(true);check(z.demoted,"force-stop bookkeeping not respected");
   System.out.println("Old/new exact extracted stop method cases="+total+"; deliberately retained valid state="+preserved+"; unrelated record/default/force-stop controls=3");
 }
}
'''
with tempfile.TemporaryDirectory() as d:
    p=pathlib.Path(d)/'RetentionTest.java';p.write_text(base+test)
    subprocess.run(['java','-jar',str(pathlib.Path(sys.argv[3]).resolve()),'-17','-proc:none','-d',d,str(p)],check=True)
    subprocess.run(['java','-cp',d,'RetentionTest'],check=True)
print('New foreground eligibility predicates, actual restart dispatch, and force-stop code are byte-identical. Host model only.')
