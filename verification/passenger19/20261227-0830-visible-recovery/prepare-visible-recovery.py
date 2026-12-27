#!/usr/bin/env python3
"""Isolated diagnostic copy only; do not modify original product/test sources."""
import sys, hashlib
from pathlib import Path
ROOT=Path(sys.argv[1])
def blob(b): return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def change(p, changes):
    raw=p.read_text(); s=raw
    for a,b in changes:
        assert s.count(a)==1 and b not in s, (p,a)
        s=s.replace(a,b,1)
    rev=s
    for a,b in reversed(changes):
        assert rev.count(b)==1
        rev=rev.replace(b,a,1)
    assert rev==raw
    p.write_text(s)
JAVA=ROOT/'tests/android-api37-contrast/JournalLifecycleInstrumentation.java'
ORIG=ROOT/'tests/android/JournalLifecycleInstrumentation.java'
if sys.argv[2]=='java':
    assert blob(ORIG.read_bytes())=='12577b5349c3ac3bae348e3858c1ff189010ade8'
    s=JAVA.read_text()
    a='            else if (phase.equals("verify-race")) verifyValidRestart();'
    b=a+'''
            else if (phase.equals("capture-observed-denial")) captureObservedDenial();
            else if (phase.equals("verify-visible-recovery")) verifyVisibleRecovery();'''
    c='                    Log.i(TAG, "SIGKILL_AFTER_DETACH " + phase + " pid=" + Process.myPid());'
    d='''                    if (phase.equals("prepare-race")) {
                        // A genuinely active survey for the recovery arm, committed while
                        // the old UI has been killed, before the tracking process dies.
                        try { persistActiveRaceFixture(); }
                        catch (Exception e) { Log.e(TAG, "PHASE_FAIL persist active fixture", e); return; }
                    }
'''+c
    e='    private void verifyDeletedRestart() throws Exception {'
    f='''    private void persistActiveRaceFixture() throws Exception {
        String id=fixtures().getString("crashId","");
        check(id.equals(PREFIX+"crash-race"), "only the diagnostic synthetic survey");
        String prefix=new String(java.nio.file.Files.readAllBytes(journal(id).toPath()), StandardCharsets.UTF_8);
        JSONObject workspace=state(id).put("currentId",id).put("screen","count");
        JSONObject survey=workspace.getJSONArray("surveys").getJSONObject(0);
        survey.put("status","in_progress").put("startIndex",0).put("activeIndex",0)
            .put("screen","count").put("date","2026-12-27").put("vehicle","")
            .put("notes","pcit-visible-recovery").put("weatherEmoji","");
        survey.getJSONObject("route").put("orig",new JSONObject().put("en","Fixture A"))
            .put("dest",new JSONObject().put("en","Fixture B"));
        JSONArray stops=new JSONArray(), rows=new JSONArray();
        for(int i=0;i<2;i++) {
            stops.put(new JSONObject().put("id","pcit-stop-"+i).put("name",new JSONObject().put("en","Fixture "+i))
                .put("lat",0.123).put("lng",0.456+i*0.01));
            rows.put(new JSONObject().put("time","").put("boarding",i==0?"3":"")
                .put("alighting",i==0?"0":"").put("onboard","").put("notes","")
                .put("recorded",i==0).put("skipped",new JSONObject()));
        }
        survey.put("stops",stops).put("rows",rows);
        check(fixtures().edit().putString("visibleRecoveryPrefix",prefix).commit(),"fixture journal prefix retained");
        check(bridge.set(KEY,workspace.toString()),"fixture workspace committed with live request");
        Log.i(TAG,"RACE_PERSISTED_ACTIVE id="+id+" prefixSha256="+hash(prefix));
    }
    private JSONObject activeObservedSurvey(String id) throws Exception {
        JSONObject w=new JSONObject(bridge.get(KEY));
        check(id.equals(w.getString("currentId")) && "count".equals(w.getString("screen")),"same active survey/count workspace");
        JSONArray surveys=w.getJSONArray("surveys"); check(surveys.length()==1,"only the synthetic active survey");
        JSONObject s=surveys.getJSONObject(0);
        check(id.equals(s.getString("id")) && "in_progress".equals(s.getString("status"))
            && "3".equals(s.getJSONArray("rows").getJSONObject(0).getString("boarding"))
            && "pcit-visible-recovery".equals(s.getString("notes")),"same survey, passenger observation and notes");
        return s;
    }
    private int observedDenials(String raw) throws Exception {
        int n=0;
        for(String line:raw.split("\\n")) {
            if(line.isEmpty()) continue;
            JSONObject r=new JSONObject(line);
            if("foreground_start_denied".equals(r.optString("event"))) {
                n++;
                check(r.getLong("timestamp")>0 && !r.has("lat") && !r.has("lng"),"actual interruption receipt is not a GPS fix");
            }
        }
        return n;
    }
    private void captureObservedDenial() throws Exception {
        String id=fixtures().getString("crashId","");
        check(id.equals(PREFIX+"crash-race"),"synthetic observed system denial only");
        check(Process.myPid()!=fixtures().getInt("crashPid",0) && service()==null && !foreground(),"system-restarted target stopped after denial");
        activeObservedSurvey(id);
        Object request=TargetAccess.call(session(),"request");
        check(accepts(session(),request) && id.equals(TargetAccess.field(request,"id"))
            && fixtures().getString("crashToken","").equals(TargetAccess.field(request,"token")),"same durable request before user reopen");
        String raw=new String(java.nio.file.Files.readAllBytes(journal(id).toPath()),StandardCharsets.UTF_8);
        String prefix=fixtures().getString("visibleRecoveryPrefix","");
        check(!prefix.isEmpty() && raw.startsWith(prefix) && observedDenials(raw)==1,"pre-death bytes plus exactly one actual denial preserved");
        check(fixtures().edit().putString("observedDenialBytes",raw).commit(),"capture denial data before UI reopen");
        Log.i(TAG,"OBSERVED_DENIAL_CAPTURED journalSha256="+hash(raw));
    }
    private void verifyVisibleRecovery() throws Exception {
        String id=fixtures().getString("crashId","");
        String prior=fixtures().getString("observedDenialBytes","");
        check(!prior.isEmpty(),"pre-reopen denial snapshot exists");
        activeObservedSurvey(id);
        Object request=TargetAccess.call(session(),"request");
        check(accepts(session(),request) && id.equals(TargetAccess.field(request,"id"))
            && fixtures().getString("crashToken","").equals(TargetAccess.field(request,"token")),"real visible reopen retains generation");
        check(service()!=null && foreground(),"already-running foreground confirmed; instrumentation never starts tracking");
        String raw=new String(java.nio.file.Files.readAllBytes(journal(id).toPath()),StandardCharsets.UTF_8);
        check(raw.startsWith(prior) && observedDenials(raw)==1,"retained exact pre-reopen journal and interruption");
        boolean gps=false;
        for(String line:raw.substring(prior.length()).split("\\n")) {
            if(line.isEmpty()) continue;
            JSONObject r=new JSONObject(line);
            if(r.has("lat") && r.has("lng") && r.has("nativeId")) gps=true;
        }
        check(gps,"GPS appended in same journal before this verification; no fabricated fixes");
        Log.i(TAG,"VISIBLE_RECOVERY_VERIFIED journalSha256="+hash(raw)+" tokenProof="+hash(fixtures().getString("crashToken","")));
    }

'''+e
    change(JAVA,[(a,b),(c,d),(e,f)])
    assert blob(ORIG.read_bytes())=='12577b5349c3ac3bae348e3858c1ff189010ade8'
elif sys.argv[2]=='shell':
    target=ROOT/'scripts/android-restart-race.api37-log-contrast.generated.sh'
    old='''      cat "$observation/classifier.stderr" >&2
      return 1
    fi'''
    new='''      cat "$observation/classifier.stderr" >&2
      # Original automatic gate remains failed. Only a positively classified
      # denial in the new-entry diagnostic is eligible for separate recovery.
      if [[ "$independent" == 1 && "$kind" == race && "$preseed" == 0 ]]; then
        phase capture-observed-denial attached
        local ui_rc=0 ui_after new_ui recovered=false
        adb shell pidof "$PACKAGE" > "$OUT/visible-before-ui.txt" 2> "$OUT/visible-before-ui.stderr" || ui_rc=$?
        [[ "$ui_rc" == 1 && ! -s "$OUT/visible-before-ui.txt" && ! -s "$OUT/visible-before-ui.stderr" ]] || return 1
        ui_after=$(wc -l < "$OUT/logcat-live.txt")
        printf '%s\\n' "$ui_after" > "$OUT/visible-reopen-log-offset.txt"
        # Real application launcher, not a service start or permission change.
        adb shell am start -W -n "$PACKAGE/.MainActivity" > "$OUT/visible-reopen-launch.txt" || return 1
        local until_recovered=$((SECONDS+35))
        while ((SECONDS<until_recovered)); do
          if tail -n "+$((ui_after+1))" "$OUT/logcat-live.txt" | grep -F 'PCITGpsWitness: survey=pcit-crash-race nativeId=' > "$OUT/visible-gps-before-attach.txt"; then
            recovered=true; break
          fi
          sleep .15
        done
        $recovered || { echo 'VISIBLE_RECOVERY_NO_GPS_BEFORE_ATTACH'; return 1; }
        new_ui="$(adb shell pidof "$PACKAGE" | tr -d '\\r')"
        [[ "$new_ui" =~ ^[0-9]+$ && "$new_ui" != "$ui_pid" ]] || return 1
        activity_state visible-recovery 2 "$new_ui" "$PACKAGE"
        race_capture_services "$OUT/visible-recovered-services.txt" || return 1
        # No start inside verification: require existing foreground service,
        # same request, real saved prefix, one denial and new synced GPS.
        phase verify-visible-recovery attached
        grep -q 'PHASE_PASS verify-visible-recovery ' "$OUT/verify-visible-recovery.txt" || return 1
        printf '%s\\n' 'VISIBLE_RECOVERY_VERIFIED; AUTOMATIC_RESTART_FAILED' > "$OUT/visible-recovery-status.txt"
      fi
      return 1
    fi'''
    change(target,[(old,new)])
else: raise ValueError(sys.argv[2])
