import pathlib
A, B = [pathlib.Path(p).read_text() for p in ('ActiveServices.java','PatchedActiveServices.java')]
def extract(t, start):
    i=t.index(start)
    j=t.index("\n        } else {\n            // Persistent processes",i)
    return t[i:j].replace('android.os.SystemProperties','SystemProperties')
original=extract(A,'            if (isServiceRestartBackoffEnabledLocked(r.packageName)) {\n                r.nextRestartTime =')
candidate=extract(B,'            // Optional diagnostic for a disposable guest')
header="""
import java.util.*;
class Fixture {
  static final String TAG = "ActivityManager";
  static class Slog { static void i(String tag, String msg) {System.out.println(tag + ": " + msg);} }
  static class SystemProperties { static boolean active=true; static boolean getBoolean(String name, boolean def){if(!name.equals("debug.pc19.firstplan"))throw new AssertionError();return active;} }
  static class Component { String getClassName(){return "app.passengercount.TrackService";} }
  static class ServiceRecord { String packageName="app.passengercount"; Component name=new Component(); long restartDelay, nextRestartTime, mEarliestRestartTime; }
  static class Constants { boolean mEnableExtraServiceRestartDelayOnMemPressure; long[] mExtraServiceRestartDelayOnMemPressure={0,10000,20000,30000}; long SERVICE_MIN_RESTART_TIME_BETWEEN=10000, SERVICE_RESTART_DURATION=1000; }
  static class Profiler { int factor; int getLastMemoryLevelLocked(){return factor;} }
  static class Am { Constants mConstants=new Constants(); Profiler mAppProfiler=new Profiler(); }
  Am mAm=new Am();
  ArrayList<ServiceRecord> mRestartingServices=new ArrayList<>();
  boolean backoff=true;
  boolean isServiceRestartBackoffEnabledLocked(String pkg){return backoff;}
  long getExtraRestartTimeInBetweenLocked(){return mAm.mConstants.mEnableExtraServiceRestartDelayOnMemPressure ? mAm.mConstants.mExtraServiceRestartDelayOnMemPressure[mAm.mAppProfiler.getLastMemoryLevelLocked()] : 0;}
  long runOld(ServiceRecord r,long now,int oldPosInRestarting,boolean inRestarting){
"""
mid="""
    return r.nextRestartTime;
  }
  long runNew(ServiceRecord r,long now,int oldPosInRestarting,boolean inRestarting){
"""
footer="""
    return r.nextRestartTime;
  }
  public static void main(String[] args) {
    Fixture f=new Fixture(); ServiceRecord r=new ServiceRecord(); long now=100000;
    int kind=Integer.parseInt(args[0]); r.restartDelay=1000;
    f.mAm.mAppProfiler.factor=kind==1 || kind==3 ? 2:0;
    f.mAm.mConstants.mEnableExtraServiceRestartDelayOnMemPressure=kind!=3;
    if(kind==2 || kind==5 || kind==6) for(int i=0;i<(kind==5?65:kind==6?2:1);i++){
      ServiceRecord q=new ServiceRecord(); q.nextRestartTime=now+10000+15000*i; f.mRestartingServices.add(q);
    }
    if(kind==4) f.backoff=false;
    if(kind==7) SystemProperties.active=false;
    if(kind==8) f.mAm.mAppProfiler.factor=3;
    System.out.println("PassengerJournalTest: SIGKILL_AFTER_DETACH prepare-race pid=120");
    System.out.println("ActivityManager: Process app.passengercount:tracking (pid 120) has died:");
    long expected=f.runOld(r,now,-1,false); r.restartDelay=1000;
    long actual=f.runNew(r,now,-1,false);
    if(expected!=actual) throw new AssertionError(expected+" != "+actual);
    System.out.println("ActivityManager: Scheduling restart of crashed service app.passengercount/.TrackService in "+(actual-now)+"ms for start-requested");
  }
}
"""
print(header+original+mid+candidate+footer)
