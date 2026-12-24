#!/usr/bin/env python3
import argparse,pathlib,subprocess,re,tempfile
root=pathlib.Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--ecj',type=pathlib.Path,required=True);args=parser.parse_args()
old={n:(root/'original'/n).read_text() for n in ('ActiveServices.java','ServiceRecord.java')}
new={n:(root/'instrumented'/n).read_text() for n in old}
def method(s,sig):
 i=s.index(sig);start=s.index('{',i);level=1;j=start+1
 while level:
  level+=(s[j]=='{')-(s[j]=='}');j+=1
 return s[i:j]
helper=method(new['ServiceRecord.java'],'    void tracePassengerFgsMutation(')
# No source substitutions other than the helper and added trace calls.
for n in old:
 x=new[n]
 if n=='ServiceRecord.java':x=x.replace('    // PCFGS mutation witness: only this synthetic userdebug guest and exact service.\n'+helper+'\n\n','')
 x=''.join(line for line in x.splitlines(True) if 'tracePassengerFgsMutation(' not in line)
 assert x==old[n],n
print('Whole-source reverse parity: 2/2 files byte-identical after removing diagnostic additions')
sig='    private void setFgsRestrictionLocked(String callingPackage,\n            int callingPid, int callingUid, Intent intent, ServiceRecord r, int userId,\n            BackgroundStartPrivileges backgroundStartPrivileges, boolean inBindService,\n            boolean forBoundFgs)'
reset='    void resetFgsRestrictionLocked(ServiceRecord r)'
clears=['    void clearFgsAllowWiu()','    void clearFgsAllowStart()']
classes='''class Build { static boolean IS_DEBUGGABLE=true; }
class SystemProperties { static boolean enabled; static boolean getBoolean(String k,boolean d){if(!k.equals("debug.pc.fgs_mutation"))throw new AssertionError(k);return enabled;} }
class SystemClock { static long elapsedRealtimeNanos(){return 1;} }
class Slog { static java.util.ArrayList<String> logs=new java.util.ArrayList<>(); static void i(String t,String s){if(!t.equals("PCFGS_MUTATION"))throw new AssertionError();logs.add(s);} }
class ComponentName { String cls="app.passengercount.TrackService"; String getClassName(){return cls;} }
class ApplicationInfo {int uid=10086;}
class ProcessRecord {int getPid(){return 123;}}
class Intent {}
class BackgroundStartPrivileges {}
@interface ReasonCode {}
class ServiceRecord {
 static final int REASON_DENIED=-1;
 String packageName="app.passengercount"; ComponentName name=new ComponentName();
 ApplicationInfo appInfo=new ApplicationInfo(); ProcessRecord app;
 int mAllowWiu_noBinding=-1,mAllowWiu_inBindService=-1,mAllowWiu_byBindings=-1;
 int mAllowStart_noBinding=-1,mAllowStart_inBindService=-1,mAllowStart_byBindings=-1;
 int mAllowStartForegroundAtEntering=4,mStartForegroundCount=1;
 boolean isForeground=true,fgRequired=false;
 String mInfoAllowStartForeground="x"; Object mInfoTempFgsAllowListReason=new Object(); boolean mLoggedInfoAllowStartForeground=true;
 void updateAllowUiJobScheduling(boolean x){} boolean isFgsAllowedWiu_forStart(){return mAllowWiu_noBinding!=-1;}
 String state(){return java.util.Arrays.toString(new int[]{mAllowWiu_noBinding,mAllowWiu_inBindService,mAllowWiu_byBindings,mAllowStart_noBinding,mAllowStart_inBindService,mAllowStart_byBindings}) + ":" + mInfoAllowStartForeground + ":"+(mInfoTempFgsAllowListReason!=null)+":"+mLoggedInfoAllowStartForeground;}
'''
stub=''' static final int REASON_DENIED=-1;
 int shouldAllowFgsWhileInUsePermissionLocked(String c,int p,int u,ProcessRecord a,BackgroundStartPrivileges b){return 3;}
 int shouldAllowFgsStartForegroundWithBindingCheckLocked(int w,String c,int p,int u,Intent i,ServiceRecord r,BackgroundStartPrivileges b,boolean bind){return 7;}
 int shouldAllowFgsWhileInUsePermissionByBindingsLocked(int u){return 9;}
 void set(ServiceRecord r,boolean b,boolean f){setFgsRestrictionLocked("test",12,34,new Intent(),r,0,new BackgroundStartPrivileges(),b,f);}
'''
# Fully extracted production methods, with only Android package qualifier replaced by host stub.
instrumented=classes+helper.replace('android.os.SystemProperties','SystemProperties')+'\n'+'\n'.join(method(new['ServiceRecord.java'],c) for c in clears)+'\n}\n'
# Original reset uses virtual clear methods; use a subclass overriding them with exact original bodies.
baseline='class OriginalRecord extends ServiceRecord {\n'+'\n'.join(method(old['ServiceRecord.java'],c) for c in clears)+'\n}\n'
def active(source,cls):return 'class '+cls+' {\n'+stub+'\n'+method(source,sig)+'\n'+method(source,reset)+'\n}\n'
run='''public class ScopeParity {
 static void check(boolean a){if(!a)throw new AssertionError();}
 public static void main(String[]args){
  ServiceRecord x=new ServiceRecord(); SystemProperties.enabled=false;x.tracePassengerFgsMutation("disabled",0,0);check(Slog.logs.isEmpty());
  SystemProperties.enabled=true;Build.IS_DEBUGGABLE=false;x.tracePassengerFgsMutation("release",0,0);check(Slog.logs.isEmpty());
  Build.IS_DEBUGGABLE=true;x.packageName="other";x.tracePassengerFgsMutation("other-package",0,0);check(Slog.logs.isEmpty());
  x.packageName="app.passengercount";x.name.cls="Other";x.tracePassengerFgsMutation("other-class",0,0);check(Slog.logs.isEmpty());
  x.name.cls="app.passengercount.TrackService";x.app=new ProcessRecord();x.tracePassengerFgsMutation("allowed",12,34);
  check(Slog.logs.size()==1&&Slog.logs.get(0).contains("pid=123 pidArg=12 uidArg=34"));
  int n=0;
  for(int w:new int[]{-1,3})for(int s:new int[]{-1,7})for(boolean bind:new boolean[]{false,true})for(boolean bound:new boolean[]{false,true}){
    ServiceRecord a=new OriginalRecord(),b=new ServiceRecord();a.mAllowWiu_noBinding=b.mAllowWiu_noBinding=w;a.mAllowStart_noBinding=b.mAllowStart_noBinding=s;
    OriginalActive o=new OriginalActive();NewActive c=new NewActive();
    Slog.logs.clear();o.set(a,bind,bound);check(Slog.logs.isEmpty());c.set(b,bind,bound);check(a.state().equals(b.state()));
    check(Slog.logs.size()==2&&Slog.logs.get(0).contains("restrict-before")&&Slog.logs.get(1).contains("restrict-after"));
    Slog.logs.clear();o.resetFgsRestrictionLocked(a);check(Slog.logs.isEmpty());c.resetFgsRestrictionLocked(b);check(a.state().equals(b.state()));
    check(Slog.logs.size()==6&&Slog.logs.get(0).contains("reset-before")&&Slog.logs.get(5).contains("reset-after"));n++;
  }
  System.out.println("5 scope cases and "+n+" actual extracted setter/reset parity cases passed");
 }
}
'''
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);(d/'ScopeParity.java').write_text(instrumented+baseline+active(old['ActiveServices.java'],'OriginalActive')+active(new['ActiveServices.java'],'NewActive')+run)
 ecj=args.ecj.resolve()
 subprocess.run(['java','-jar',str(ecj),'-17','-proc:none','-d',tmp,str(d/'ScopeParity.java')],check=True)
 subprocess.run(['java','-cp',tmp,'ScopeParity'],check=True)
