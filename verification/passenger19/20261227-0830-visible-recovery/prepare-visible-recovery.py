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
    b=a.replace("verifyValidRestart();","{ verifyValidRestart(); logBackgroundRestriction(\"after-restored\"); }")+'''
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
        byte[] exactPrefix=prefix.getBytes(StandardCharsets.UTF_8);
        String encodedPrefix=android.util.Base64.encodeToString(exactPrefix,android.util.Base64.NO_WRAP);
        check(fixtures().edit().putString("visibleRecoveryPrefixB64",encodedPrefix)
            .putString("visibleRecoveryPrefixSha",hash(prefix)).putInt("visibleRecoveryPrefixLength",exactPrefix.length).commit(),"lossless preference baseline retained");
        // Backup only the synthetic pre-death observation in an independent,
        // fsynced fixture file; never modify the production journal.
        byte[] prefixBytes=prefix.getBytes(StandardCharsets.UTF_8);
        check(prefixBytes.length>0 && prefixBytes.length<=32768,"bounded synthetic prefix");
        try(FileOutputStream out=new FileOutputStream(signal("visible-recovery-prefix"))) {
            out.write(prefixBytes); out.getFD().sync();
        }
        check(hash(signal("visible-recovery-prefix")).equals(hash(prefix)),"fsynced test-prefix copy matches original");
        logRecoveryBytes("PRE_DEATH",prefix);
        check(bridge.set(KEY,workspace.toString()),"fixture workspace committed with live request");
        logBackgroundRestriction("before-death");
        Log.i(TAG,"RACE_PERSISTED_ACTIVE id="+id+" prefixSha256="+hash(prefix));
    }
    // Public API only. Record the OS policy for this installed target UID,
    // independently of ServiceRecord FGS eligibility. No settings changed.
    // An unavailable observation is not an unrestricted result and never
    // changes the original lifecycle gate.
    private void logBackgroundRestriction(String stage) {
        try {
            ActivityManager manager=(ActivityManager)target.getSystemService(Context.ACTIVITY_SERVICE);
            if(manager==null || !"app.passengercount".equals(target.getPackageName())
                || Process.myUid()!=target.getApplicationInfo().uid) {
                Log.i(TAG,"PCIT_BG_POLICY_UNQUALIFIED stage="+stage);
                return;
            }
            boolean restricted=manager.isBackgroundRestricted();
            Log.i(TAG,"PCIT_BG_POLICY stage="+stage+" pid="+Process.myPid()+" uid="+Process.myUid()
                +" package="+target.getPackageName()+" sdk="+android.os.Build.VERSION.SDK_INT+" restricted="+restricted);
        } catch(RuntimeException e) {
            Log.i(TAG,"PCIT_BG_POLICY_UNQUALIFIED stage="+stage);
        }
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
    // Only reads the explicitly synthetic fixture, with bounded chunking to
    // avoid logcat truncation. Count separately from assertions so a failure
    // preserves its actual input and does not short-circuit diagnosis.
    private void logRecoveryBytes(String stage,String raw) throws Exception {
        byte[] bytes=raw.getBytes(StandardCharsets.UTF_8);
        check(bytes.length<=32768,"bounded synthetic journal evidence");
        String encoded=android.util.Base64.encodeToString(bytes,android.util.Base64.NO_WRAP);
        for(int i=0;i<encoded.length();i+=2400)
            Log.i(TAG,"VISIBLE_JOURNAL_BYTES stage="+stage+" offset="+i+" total="+encoded.length()+" sha256="+hash(raw)+" data="+encoded.substring(i,Math.min(i+2400,encoded.length())));
        if(encoded.length()==0) Log.i(TAG,"VISIBLE_JOURNAL_BYTES stage="+stage+" offset=0 total=0 sha256="+hash(raw)+" data=");
    }
    private int countDenialRows(String raw) throws Exception {
        int n=0;
        for(String line:raw.split("\\n")) if(!line.isEmpty() && "foreground_start_denied".equals(new JSONObject(line).optString("event"))) n++;
        return n;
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
    private String exactFixtureBytes(String key,String hashKey,String lengthKey) throws Exception {
        String encoded=fixtures().getString(key,"");
        check(!encoded.isEmpty(),"encoded fixture baseline retained");
        byte[] bytes=android.util.Base64.decode(encoded,android.util.Base64.NO_WRAP);
        check(encoded.equals(android.util.Base64.encodeToString(bytes,android.util.Base64.NO_WRAP)),"canonical lossless Base64");
        String decoded=new String(bytes,StandardCharsets.UTF_8);
        check(bytes.length==fixtures().getInt(lengthKey,-1)
            && hash(decoded).equals(fixtures().getString(hashKey,""))
            && java.util.Arrays.equals(bytes,decoded.getBytes(StandardCharsets.UTF_8)),"fixture bytes, length and SHA-256 agree");
        return decoded;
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
        String prefix=exactFixtureBytes("visibleRecoveryPrefixB64","visibleRecoveryPrefixSha","visibleRecoveryPrefixLength");
        File savedFile=signal("visible-recovery-prefix");
        String saved=savedFile.isFile()?new String(java.nio.file.Files.readAllBytes(savedFile.toPath()),StandardCharsets.UTF_8):"";
        logRecoveryBytes("PREFERENCE",prefix);
        logRecoveryBytes("FSYNCED_PREFIX",saved);
        logRecoveryBytes("AFTER_DENIAL",raw);
        int common=0;
        while(common<saved.length() && common<raw.length() && saved.charAt(common)==raw.charAt(common)) common++;
        event("visible-journal-compare",new JSONObject()
          .put("preferenceLength",prefix.getBytes(StandardCharsets.UTF_8).length)
          .put("fsyncedLength",saved.getBytes(StandardCharsets.UTF_8).length)
          .put("afterLength",raw.getBytes(StandardCharsets.UTF_8).length)
          .put("preferenceHash",hash(prefix)).put("fsyncedHash",hash(saved)).put("afterHash",hash(raw))
          .put("prefEqualsFile",prefix.equals(saved)).put("rawStartsWithSaved",raw.startsWith(saved))
          .put("commonChars",common).put("preDenialRows",countDenialRows(saved)).put("afterDenialRows",countDenialRows(raw)));
        // Preserve the old exact-prefix and one-interruption gates, now
        // independent and with evidence retained even if either one fails.
        check(!prefix.isEmpty(),"pre-death preference baseline exists");
        check(!saved.isEmpty() && prefix.equals(saved),"independent fsynced prefix and preference agree");
        check(raw.startsWith(prefix),"pre-death journal bytes retained");
        check(countDenialRows(prefix)==0,"fixture had no pre-existing denial row");
        check(observedDenials(raw)==1,"exactly one actual denial retained");
        byte[] exactDenial=raw.getBytes(StandardCharsets.UTF_8);
        check(fixtures().edit().putString("observedDenialB64",android.util.Base64.encodeToString(exactDenial,android.util.Base64.NO_WRAP))
            .putString("observedDenialSha",hash(raw)).putInt("observedDenialLength",exactDenial.length).commit(),"capture lossless denial data before UI reopen");
        try(FileOutputStream out=new FileOutputStream(signal("visible-denial-capture"))) {
            out.write(exactDenial); out.getFD().sync();
        }
        check(hash(signal("visible-denial-capture")).equals(hash(raw)),"fsynced pre-reopen denial copy");
        logBackgroundRestriction("after-denial");
        Log.i(TAG,"OBSERVED_DENIAL_CAPTURED journalSha256="+hash(raw));
    }
    private void verifyVisibleRecovery() throws Exception {
        String id=fixtures().getString("crashId","");
        String prior=exactFixtureBytes("observedDenialB64","observedDenialSha","observedDenialLength");
        check(!prior.isEmpty() && hash(signal("visible-denial-capture")).equals(hash(prior)),"independent pre-reopen denial snapshot agrees");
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
        logBackgroundRestriction("after-visible");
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
    (ROOT/'scripts/live-schedule.diagnostic.py').write_text('#!/usr/bin/env python3\n"""Diagnostic-only scheduling/absence witness; no target interaction except pidof."""\nimport json, subprocess, sys, time\nfrom pathlib import Path\n\npid, process, kind, ui_pid, live, offset, out, adb, serial = sys.argv[1:]\nroot=Path(out)\ndeadline=time.monotonic()+30\nmarker=f\'PassengerJournalTest: SIGKILL_AFTER_DETACH prepare-{kind} pid={pid}\'\ndeath=f\'ActivityManager: Process {process} (pid {pid}) has died:\'\nuid=f\'ActivityManager: Process app.passengercount (pid {ui_pid}) has died:\'\nschedule=\'ActivityManager: Scheduling restart of crashed service app.passengercount/.TrackService \'\nseen_marker=seen_death=seen_ui=seen_schedule=False\nlines=[]\nwith open(live,\'rb\') as f:\n    f.seek(int(offset))\n    (root/\'race-live-watcher-ready.txt\').write_text(str(time.monotonic_ns())+\'\\n\')\n    while time.monotonic()<deadline:\n        pos=f.tell(); line=f.readline()\n        if not line.endswith(b\'\\n\'):\n            f.seek(pos); time.sleep(.012); continue\n        line=line.decode(\'utf-8\',\'replace\')\n        # The live offset is set after the old UI PID has been established,\n        # immediately before the detach operation. The UI may die before the\n        # tracking process emits its marker (observed on both real arms).\n        if uid in line:\n            seen_ui=True\n            lines.append(line)\n        if marker in line: seen_marker=True\n        # Reject an intervening replacement of either old process even\n        # before the tracking marker or restart schedule has arrived.\n        if \'ActivityManager: Start proc \' in line and (\n             (seen_ui and \':app.passengercount/\' in line) or\n             (seen_death and \':app.passengercount:tracking/\' in line)):\n            (root/\'race-scheduling-logcat.txt\').write_text(\'\'.join(lines)+line)\n            sys.exit(\'RACE_REPLACEMENT_ALREADY_STARTED\')\n        if not seen_marker: continue\n        if death in line: seen_death=True\n        if seen_death and schedule in line: seen_schedule=True\n        if any(k in line for k in (marker,death,schedule)): lines.append(line)\n        # Still require the exact tracking marker, both exact old-PID deaths,\n        # actual schedule and native pidof exit 1 with completely empty output.\n        if not (seen_ui and seen_death and seen_schedule): continue\n        # Ask for the *current* PIDs immediately, not after formatting or\n        # streaming a large log from the guest. Preserve native output/status.\n        observed=time.monotonic_ns()\n        try:\n            run=subprocess.run([adb,\'-s\',serial,\'shell\',\'pidof\',\'app.passengercount\',process],\n                               stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=3)\n            rc,stdout,stderr=run.returncode,run.stdout,run.stderr\n        except subprocess.TimeoutExpired as e:\n            rc,stdout,stderr=124,e.stdout or b\'\',(e.stderr or b\'\')+b\'pidof timeout\'\n        finished=time.monotonic_ns()\n        (root/\'race-scheduling-logcat.txt\').write_text(\'\'.join(lines))\n        (root/\'race-absent-pids.txt\').write_bytes(stdout)\n        (root/\'race-absent-pids.stderr\').write_bytes(stderr)\n        (root/\'race-absent-pids.exit-code.txt\').write_text(str(rc)+\'\\n\')\n        (root/\'race-live-absence-timing.json\').write_text(json.dumps({\n           \'clock\':\'time.monotonic_ns\',\'observedSchedulingNs\':observed,\n           \'pidofCompleteNs\':finished,\'exitCode\':rc,\'stdoutBytes\':len(stdout),\n           \'stderrBytes\':len(stderr)},indent=2)+\'\\n\')\n        if rc==1 and not stdout and not stderr:\n            (root/\'race-live-verified-absence-ns.txt\').write_text(str(finished)+\'\\n\')\n            sys.exit(0)\n        sys.exit(\'RACE_ALL_PROCESS_ABSENCE_UNVERIFIED\')\nsys.exit(\'RACE_RESTART_SCHEDULING_UNVERIFIED\')\n')
    change(target,[('  detached race "$oldpid" "$process"\n  printf \'%s\\n\' "$oldpid" > "$OUT/race-old-pid.txt"\n  local deadline=$((SECONDS+20)) scheduled=false\n  # Trigger on actual restart scheduling after this death, not a timer guessed\n  # from instrumentation duration. No stopForeground/policy toggle on the target.\n  while ((SECONDS<deadline)); do\n    race_capture "$OUT/race-scheduling-logcat.txt" logcat -d -v threadtime PassengerJournalTest:V ActivityManager:V \'*:S\'\n    if awk -v pid="$oldpid" -v process="$process" -v kind="$kind" \'\n      index($0,"PassengerJournalTest: SIGKILL_AFTER_DETACH prepare-" kind " pid=" pid) { marker=1 }\n      marker && index($0,"ActivityManager: Process " process " (pid " pid ") has died:") { death=1 }\n      death && /ActivityManager: Scheduling restart of crashed service app.passengercount\\/\\.TrackService / { found=1 }\n      END { exit !found }\n    \' "$OUT/race-scheduling-logcat.txt"; then scheduled=true; break; fi\n    sleep 0.05\n  done\n  $scheduled || { echo \'RACE_RESTART_SCHEDULING_UNVERIFIED\'; return 2; }\n','  # Start the actual process-absence watcher before the original detach\n  # proof (which itself can take longer than the 1s restart interval).\n  # The watcher uses only the existing log and the original exact pidof call.\n  local live_offset watch_pid watch_rc=0\n  [[ -s "$OUT/logcat-live.txt" ]] || return 2\n  live_offset=$(wc -c < "$OUT/logcat-live.txt")\n  printf \'%s\\n\' "$live_offset" > "$OUT/race-live-offset.txt"\n  python3 "$ROOT/scripts/live-schedule.diagnostic.py" "$oldpid" "$process" "$kind" "$ui_pid" "$OUT/logcat-live.txt" "$live_offset" "$OUT" "$ADB" "$SERIAL" > "$OUT/race-live-watcher.stdout" 2> "$OUT/race-live-watcher.stderr" &\n  watch_pid=$!\n  local ready_until=$((SECONDS+3))\n  until [[ -s "$OUT/race-live-watcher-ready.txt" ]]; do\n    if ! kill -0 "$watch_pid" 2>/dev/null || ((SECONDS>=ready_until)); then wait "$watch_pid" || true; return 2; fi\n    sleep .015\n  done\n  detached race "$oldpid" "$process"\n  printf \'%s\\n\' "$oldpid" > "$OUT/race-old-pid.txt"\n  wait "$watch_pid" || watch_rc=$?\n  [[ "$watch_rc" == 0 ]] || return 2\n'),('      local absence_code\n      if adb shell pidof "$PACKAGE" "$process" > "$OUT/race-absent-pids.txt" 2> "$OUT/race-absent-pids.stderr"; then\n        absence_code=0\n      else absence_code=$?; fi\n      # Retain the actual native status even when this observation is rejected.\n      # Diagnostic metadata only: the original gate\'s command/timing path stays unchanged.\n      if [[ "$independent" == 1 ]]; then\n        printf \'%s\\n\' "$absence_code" > "$OUT/race-absent-pids.exit-code.txt" || true\n      fi\n      if [[ "$absence_code" != 1 || -s "$OUT/race-absent-pids.txt" || -s "$OUT/race-absent-pids.stderr" ]] \\\n        || ! grep -Fq "ActivityManager: Process $PACKAGE (pid $ui_pid) has died:" "$OUT/race-scheduling-logcat.txt"; then\n        echo \'RACE_ALL_PROCESS_ABSENCE_UNVERIFIED\'; return 2;\n      fi\n      if [[ "$independent" == 1 ]]; then\n        absence_ns="$(race_host_timing now)" || true\n      fi\n','      # Use only the contemporaneous watcher receipt. Its strict rejection\n      # gate is identical to the original native command result/old UI proof.\n      local absence_code\n      absence_code=$(cat "$OUT/race-absent-pids.exit-code.txt")\n      if [[ "$absence_code" != 1 || -s "$OUT/race-absent-pids.txt" || -s "$OUT/race-absent-pids.stderr" ]] \\\n        || ! grep -Fq "ActivityManager: Process $PACKAGE (pid $ui_pid) has died:" "$OUT/race-scheduling-logcat.txt"; then\n        echo \'RACE_ALL_PROCESS_ABSENCE_UNVERIFIED\'; return 2\n      fi\n      if [[ "$independent" == 1 ]]; then\n        absence_ns=$(cat "$OUT/race-live-verified-absence-ns.txt")\n        [[ "$absence_ns" =~ ^[0-9]+$ ]] || return 2\n      fi\n')])
else: raise ValueError(sys.argv[2])
