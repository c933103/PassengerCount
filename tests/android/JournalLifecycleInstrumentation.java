package app.passengercount;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.Intent;
import android.content.SharedPreferences;
import android.location.Location;
import android.location.LocationListener;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;
import android.util.Log;
import android.webkit.ConsoleMessage;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.*;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import org.json.*;

/** Test APK only. Loads production classes from the installed target APK, not copies. */
public class JournalLifecycleInstrumentation extends Instrumentation {
    private static final String KEY = "passenger-count:workspace:v2";
    private static final String PREFIX = "pcit-";
    private static final String TAG = "PassengerJournalTest";
    private Bundle args;
    private Context target;
    private MainActivity bridgeHost;
    private MainActivity.DeviceStorage bridge;
    private WebView web;
    private int assertions;
    private int interceptedRequests;

    interface Work { void run() throws Exception; }
    interface Condition { boolean get() throws Exception; }

    @Override public void onCreate(Bundle arguments) { super.onCreate(arguments); args = arguments; start(); }
    @Override public void onStart() {
        String phase = args.getString("phase", "bootstrap");
        Bundle result = new Bundle();
        try {
            target = getTargetContext();
            check(target.getPackageName().equals("app.passengercount"), "exact target package");
            check(android.os.Build.VERSION.SDK_INT == 35, "bounded API35 runtime");
            boolean uiPhase = phase.startsWith("ipc-");
            boolean ownerProcess = android.app.Application.getProcessName().endsWith(":tracking");
            if (uiPhase && ownerProcess) { relayToUi(phase); return; }
            if (uiPhase) {
                check(android.app.Application.getProcessName().equals("app.passengercount"), "actual UI process executes remote IPC fixtures");
                signalWrite("relay-ui-" + phase);
                await("owner relay fully detached before UI test", () -> signal("relay-detached-" + phase).exists(), 10000);
                Log.i(TAG, "IPC_UI_ENTER phase=" + phase + " pid=" + Process.myPid());
            }
            check(uiPhase || phase.equals("bootstrap") || ownerProcess, "owner fixtures run in actual tracking process");
            if (android.app.Application.getProcessName().endsWith(":tracking")
                    && System.getProperty("passenger.test.web-suffix") == null) {
                main(() -> WebView.setDataDirectorySuffix("lifecycle-tracking"));
                System.setProperty("passenger.test.web-suffix", "set");
            }
            createBridgeAndPage();
            if (uiPhase) await("real visible UI Home finished native startup", this::realUiReady, 20000);
            event("runtime", new JSONObject().put("phase", phase).put("pid", Process.myPid())
                .put("fingerprint", android.os.Build.FINGERPRINT)
                .put("separateTargetLoader", TargetAccess.class.getClassLoader()!=TrackService.class.getClassLoader())
                .put("apkSha256", hash(new File(target.getApplicationInfo().sourceDir)))
                .put("recordDeletionSha256", hash(asset("record-deletion.js")))
                .put("storageSha256", hash(asset("storage.js"))));
            if (phase.equals("bootstrap")) bootstrap();
            else if (phase.equals("ipc-basics")) ipcBasics();
            else if (phase.equals("prepare-ipc-barrier")) prepareIpcBarrier(false);
            else if (phase.equals("prepare-ipc-death")) prepareIpcBarrier(true);
            else if (phase.equals("ipc-drain")) ipcBarrier(false);
            else if (phase.equals("ipc-death")) ipcBarrier(true);
            else if (phase.equals("prepare-ipc-pipe")) preparePipeObserver();
            else if (phase.equals("ipc-prepare-ui-death")) prepareUiDeath();
            else if (phase.equals("verify-ui-death")) verifyUiDeath();
            else if (phase.equals("prepare-split")) prepareCrash(false, "crash-split");
            else if (phase.equals("verify-split")) verifyValidRestart();
            else if (phase.equals("basics")) basics();
            else if (phase.equals("recover")) recover();
            else if (phase.equals("receipts-prepare")) receiptsPrepare();
            else if (phase.equals("receipts-recover")) receiptsRecover();
            else if (phase.equals("receipts-final")) receiptsFinal();
            else if (phase.equals("prepare-denied")) prepareDeniedRestart();
            else if (phase.equals("verify-denied")) verifyDeniedRestart();
            else if (phase.equals("recover-denied")) recoverDeniedRestart();
            else if (phase.equals("prepare-race")) prepareCrash(false, "crash-race");
            else if (phase.equals("verify-race")) verifyValidRestart();
            else if (phase.equals("verify-ui-resume-journal")) verifyUiResumeJournal();
            else if (phase.equals("prepare-valid")) prepareCrash(false);
            else if (phase.equals("verify-valid")) verifyValidRestart();
            else if (phase.equals("prepare-deleted")) prepareCrash(true);
            else if (phase.equals("verify-deleted")) verifyDeletedRestart();
            else throw new AssertionError("Unknown phase " + phase);
            check(interceptedRequests == 0, "test document made no network request");
            main(() -> { web.destroy(); web=null; });
            if (phase.equals("prepare-valid") || phase.equals("prepare-deleted") || phase.equals("prepare-race") || phase.equals("prepare-split")) {
                // --no-restart completion detaches without force-stop. The shell
                // verifies that detached state before this test-only SIGKILL.
                new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                    if (phase.equals("prepare-race")) {
                        // Explicit all-package-processes-absent negative control.
                        // Same-UID normal process kill; no force-stop or policy exemption.
                        ActivityManager am = (ActivityManager) target.getSystemService(Context.ACTIVITY_SERVICE);
                        for (ActivityManager.RunningAppProcessInfo process : am.getRunningAppProcesses()) {
                            if (process.uid == Process.myUid() && process.pid != Process.myPid()) {
                                Log.i(TAG, "ALL_PACKAGE_KILL pid=" + process.pid + " name=" + process.processName);
                                Process.killProcess(process.pid);
                            }
                        }
                    }
                    Log.i(TAG, "SIGKILL_AFTER_DETACH " + phase + " pid=" + Process.myPid());
                    Process.killProcess(Process.myPid());
                }, 8000);
            }
            result.putString("stream", "PHASE_PASS " + phase + " assertions=" + assertions + " pid=" + Process.myPid() + "\n");
            result.putInt("assertions", assertions);
            if (uiPhase) Log.i(TAG, result.getString("stream"));
            finish(Activity.RESULT_OK, result);
            if (uiPhase) Log.i(TAG, "PHASE_DETACHED " + phase + " pid=" + Process.myPid());
        } catch (Throwable failure) {
            Log.e(TAG, "PHASE_FAIL " + phase, failure);
            result.putString("stream", "PHASE_FAIL " + phase + ": " + Log.getStackTraceString(failure));
            finish(Activity.RESULT_CANCELED, result);
        }
    }

    private void relayToUi(String phase) throws Exception {
        // API35 --no-restart attaches only ApplicationInfo.processName. Use the
        // documented multi-process instrumentation list to instrument a freshly
        // launched real UI, then detach this owner before any UI test operation.
        for (String suffix : new String[]{"relay-ui-", "relay-detached-"})
            if (signal(suffix + phase).exists()) check(signal(suffix + phase).delete(), "clear synthetic relay receipt");
        ActivityManager manager = (ActivityManager) target.getSystemService(Context.ACTIVITY_SERVICE);
        Set<Integer> oldUiPids = new HashSet<>();
        for (ActivityManager.RunningAppProcessInfo process : manager.getRunningAppProcesses())
            if (process.uid == Process.myUid() && process.processName.equals("app.passengercount")) {
                oldUiPids.add(process.pid); Process.killProcess(process.pid);
            }
        await("old UI PID absent before instrumentation relay", () -> {
            for (ActivityManager.RunningAppProcessInfo process : manager.getRunningAppProcesses())
                if (oldUiPids.contains(process.pid)) return false;
            return true;
        }, 5000);
        target.startActivity(new Intent(target, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        await("declared UI instrumentation started", () -> signal("relay-ui-" + phase).exists(), 20000);
        Bundle result = new Bundle();
        result.putString("stream", "PHASE_RELAY " + phase + " ownerPid=" + Process.myPid() + "\n");
        finish(Activity.RESULT_OK, result);
        signalWrite("relay-detached-" + phase);
    }
    private boolean realUiReady() throws Exception {
        CountDownLatch done = new CountDownLatch(1); AtomicReference<Boolean> ready = new AtomicReference<>(false);
        main(() -> {
            Collection<?> resumed = (Collection<?>) TargetAccess.staticField(MainActivity.class, "resumedActivities");
            if (resumed.isEmpty()) { done.countDown(); return; }
            Object activity = resumed.iterator().next();
            WebView actual = (WebView) TargetAccess.field(activity, "web");
            actual.evaluateJavascript("document.readyState==='complete' && document.body.dataset.screen==='home'", value -> {
                ready.set("true".equals(value)); done.countDown();
            });
        });
        return done.await(3, TimeUnit.SECONDS) && ready.get();
    }
    private void createBridgeAndPage() throws Exception {
        // Do not run MainActivity.onCreate: it starts catalogue refresh. The unchanged
        // bridge is attached to the real target context; no production methods are replaced.
        main(() -> {
            bridgeHost = new MainActivity();
            Method attach = ContextWrapper.class.getDeclaredMethod("attachBaseContext", Context.class);
            attach.setAccessible(true); attach.invoke(bridgeHost, target);
            bridge = bridgeHost.new DeviceStorage();
            web = new WebView(target);
            web.getSettings().setJavaScriptEnabled(true);
            web.getSettings().setDomStorageEnabled(true);
            web.getSettings().setBlockNetworkLoads(true);
            web.addJavascriptInterface(bridge, "PassengerCountAndroid");
            // The test-only WebView must expose real module/IndexedDB errors.
            web.setWebChromeClient(new WebChromeClient() {
                @Override public boolean onConsoleMessage(ConsoleMessage message) {
                    Log.e(TAG, "TEST_WEB_CONSOLE " + message.messageLevel() + " "
                        + message.sourceId() + ":" + message.lineNumber() + " " + message.message());
                    return true;
                }
            });
            String module = "window.fixtureStage='start';"
                + "const blob=s=>URL.createObjectURL(new Blob([s],{type:'text/javascript'}));"
                + "const {deleteRecords}=await import(blob(" + JSONObject.quote(asset("record-deletion.js")) + "));"
                + "const store=await import(blob(" + JSONObject.quote(asset("storage.js")) + "));"
                + "window.fixtureDelete=ids=>{const s=store.load();try{deleteRecords(s,ids,PassengerCountAndroid,store.save);return {ok:true,state:store.load()};}catch(e){return {ok:false,error:e.message,state:store.load()};}};"
                + "window.fixtureLoad=()=>store.load();window.fixtureSave=s=>{store.save(s);return store.load();};"
                + "window.fixtureStage='imports-done';"
                + "await store.cachePut({data:{source:{id:'hk-td-gtfs-v1',retrievedAt:new Date().toISOString(),publishedAt:new Date().toISOString()},routeList:{},stopList:{}},at:Date.now()});"
                + "window.fixtureStage='catalogue-saved';window.fixtureReady=true;";
            // The former loadDataWithBaseURL + blanket interception rejected the
            // synthetic main document, navigating Chrome to chrome-error://.
            // Serve only this exact fixture URL from immutable in-memory bytes,
            // on the app's real HTTPS-like asset origin, with network loads blocked.
            final String fixtureUrl = "https://appassets.androidplatform.net/fixture.html";
            final byte[] fixtureBytes = ("<!doctype html><meta charset=utf-8>"
                + "<link rel='icon' type='image/png' href='/favicon.ico'>"
                + "<script type=module>" + module + "</script>").getBytes(StandardCharsets.UTF_8);
            final byte[] faviconBytes = android.util.Base64.decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==",
                android.util.Base64.DEFAULT);
            web.setWebViewClient(new WebViewClient() {
                @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                    if (request.isForMainFrame() && "GET".equals(request.getMethod())
                        && fixtureUrl.equals(request.getUrl().toString())) {
                        Log.i(TAG, "TEST_LOCAL_FIXTURE_SERVED " + fixtureUrl);
                        return new WebResourceResponse("text/html", "UTF-8", 200, "OK",
                            Collections.singletonMap("Cache-Control", "no-store"),
                            new ByteArrayInputStream(fixtureBytes));
                    }
                    // Android WebView requests the page icon automatically.
                    // Serve only this known, tiny icon in-memory. This is not
                    // an external network request or a general request bypass.
                    if (!request.isForMainFrame() && "GET".equals(request.getMethod())
                        && "https://appassets.androidplatform.net/favicon.ico".equals(request.getUrl().toString())) {
                        Log.i(TAG, "TEST_LOCAL_FAVICON_SERVED");
                        return new WebResourceResponse("image/png", null, 200, "OK",
                            Collections.singletonMap("Cache-Control", "no-store"),
                            new ByteArrayInputStream(faviconBytes));
                    }
                    interceptedRequests++;
                    Log.e(TAG, "TEST_BLOCKED_RESOURCE " + request.getUrl());
                    return new WebResourceResponse("text/plain", "UTF-8", 403, "Test network blocked",
                        new HashMap<String,String>(), new ByteArrayInputStream(new byte[0]));
                }
                @Override public void onReceivedError(WebView view, WebResourceRequest request,
                    android.webkit.WebResourceError error) {
                    Log.e(TAG, "TEST_WEB_RESOURCE_ERROR " + request.getUrl()
                        + " code=" + error.getErrorCode() + " description=" + error.getDescription());
                }
                @Override public void onPageFinished(WebView view, String url) {
                    Log.i(TAG, "TEST_PAGE_FINISHED " + url);
                }
            });
            web.loadUrl(fixtureUrl);
        });
        try {
            await("exact packaged modules and fresh local catalogue loaded",
                () -> "true".equals(js("window.fixtureReady===true")), 45000);
        } catch (Throwable problem) {
            // Report why the fixture is not ready; preserve the assertion.
            Log.e(TAG, "TEST_WEB_BOOTSTRAP_STATE " + js(
                "JSON.stringify({href:location.href,stage:window.fixtureStage||'not-started',"
                + "ready:window.fixtureReady===true,hasIndexedDb:!!window.indexedDB})"));
            throw problem;
        }
    }
    private void bootstrap() throws Exception {
        for (File f : target.getFilesDir().listFiles())
            check(!f.getName().startsWith("track-"), "fresh emulator contains no pre-existing journal");
        saveState(state());
        check(bridge.get(KEY) != null, "real preferences commit");
    }
    private static boolean blockedInRemoteProvider(Thread.State state, StackTraceElement[] frames) {
        // Thread names are implementation details (API35 commonly uses lowercase
        // binder:). Require actual remote dispatch and the production barrier.
        if (state != Thread.State.BLOCKED) return false;
        boolean provider=false, transport=false, binder=false;
        for (StackTraceElement frame : frames) {
            String type=frame.getClassName(), method=frame.getMethodName();
            if (type.equals("app.passengercount.TrackProvider") && method.equals("call")) provider=true;
            if (type.equals("android.content.ContentProvider$Transport") && method.equals("call")) transport=true;
            if (type.equals("android.os.Binder") && (method.equals("execTransact") || method.equals("execTransactInternal"))) binder=true;
        }
        return provider && transport && binder;
    }
    private boolean observeRemoteProvider(Map.Entry<Thread,StackTraceElement[]> entry, Set<String> observed) {
        Thread thread=entry.getKey(); Thread.State state=thread.getState();
        for (StackTraceElement frame : entry.getValue()) {
            if (frame.getClassName().equals("app.passengercount.TrackProvider") && frame.getMethodName().equals("call")) {
                if (observed.add(thread.getId()+":"+state)) Log.i(TAG, "IPC_PROVIDER_STACK thread="+thread.getName()
                    +" state="+state+" frames="+Arrays.toString(entry.getValue()));
                break;
            }
        }
        return blockedInRemoteProvider(state, entry.getValue());
    }
    private void preparePipeObserver() {
        if (signal("pipe-entered").exists()) check(signal("pipe-entered").delete(), "clear synthetic pipe signal");
        new Thread(() -> {
            Set<String> observed = new HashSet<>();
            long deadline = SystemClock.elapsedRealtime() + 45000;
            while (SystemClock.elapsedRealtime() < deadline) {
                for (Map.Entry<Thread,StackTraceElement[]> entry : Thread.getAllStackTraces().entrySet()) {
                    if (!observeRemoteProvider(entry, observed)) continue;
                    try { signalWrite("pipe-entered"); } catch (IOException e) { Log.e(TAG,"PHASE_FAIL pipe-signal",e); }
                    return;
                }
                SystemClock.sleep(20);
            }
            Log.e(TAG,"PHASE_FAIL pipe-binder-not-observed");
        }, "fixture-pipe-observer").start();
    }
    private void prepareUiDeath() throws Exception {
        String id = PREFIX + "ui-death";
        bridge.startTracking(id);
        await("UI starts separate tracker before UI death", () -> remoteServicePid() > 0 && lines(journal(id)) > 0, 20000);
        try (FileOutputStream out = new FileOutputStream(signal("ui-death"))) {
            String evidence = remoteServicePid() + " " + lines(journal(id));
            out.write(evidence.getBytes(StandardCharsets.UTF_8)); out.getFD().sync();
        }
        String pipeId = PREFIX + "ui-pipe";
        String row = "{\"label\":\"" + new String(new char[60000]).replace('\0', 'x') + "\"}\n";
        try (FileOutputStream out = new FileOutputStream(journal(pipeId))) {
            for (int i=0;i<10;i++) out.write(row.getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        }
        final android.content.ContentProviderClient heldOwner = target.getContentResolver()
            .acquireUnstableContentProviderClient("app.passengercount.tracking");
        check(heldOwner != null, "acquire ordinary unstable snapshot owner");
        final android.os.ParcelFileDescriptor heldSnapshot = heldOwner.openFile(new android.net.Uri.Builder()
            .scheme("content").authority("app.passengercount.tracking").appendPath(pipeId).build(), "r");
        check(heldSnapshot != null, "open actual reliable snapshot pipe");
        // Deliberately do not read: the large snapshot blocks its writer while
        // holding the production journal barrier. A real second Binder read
        // must block there; only UI process death should release the pipe.
        new Thread(() -> {
            long deadline = SystemClock.elapsedRealtime() + 15000;
            while (!signal("pipe-entered").exists() && SystemClock.elapsedRealtime() < deadline) {
                bridge.getTrackPage(id, "");
                SystemClock.sleep(20);
            }
        }, "fixture-blocked-page").start();
        await("actual Binder read blocked behind streaming snapshot", () -> signal("pipe-entered").exists(), 10000);
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
            check(heldSnapshot.getFd() >= 0 && heldOwner != null, "snapshot references retained until process death");
            Log.i(TAG, "UI_SIGKILL_AFTER_DETACH pid=" + Process.myPid());
            Process.killProcess(Process.myPid());
        }, 8000);
    }
    private void verifyUiDeath() throws Exception {
        String[] evidence = new String(java.nio.file.Files.readAllBytes(signal("ui-death").toPath()), StandardCharsets.UTF_8).split(" ");
        String id = PREFIX + "ui-death";
        check(Process.myPid() == Integer.parseInt(evidence[0]) && foreground(), "tracker process survives UI death without restart");
        check(lines(journal(id)) > Integer.parseInt(evidence[1]), "UI death releases snapshot barrier and real GPS appends before verification");
        check(bridge.stopTrackingAndDrain(id), "stop surviving tracker through owner IPC");
        await("surviving tracker stopped", () -> service() == null, 5000);
    }
    private File signal(String name) { return new File(target.getFilesDir(), "pcit-ipc-" + name); }
    private void signalWrite(String name) throws IOException {
        try (FileOutputStream out = new FileOutputStream(signal(name))) { out.write(1); out.getFD().sync(); }
    }
    private void prepareIpcBarrier(boolean death) throws Exception {
        String id = PREFIX + (death ? "ipc-death" : "ipc-drain");
        for (String name : new String[]{"ready", "entered", "release", "dead", "ui-ready"})
            if (signal(name).exists()) check(signal(name).delete(), "clear only synthetic IPC signal");
        seed(id);
        Object control = session();
        // Finish/detach first. The held production append monitor must be reached
        // by a real Binder thread from the UI, not a copied in-process controller.
        Thread writer = new Thread(() -> {
            try {
                long readyDeadline = SystemClock.elapsedRealtime() + 45000;
                while (!signal("ui-ready").exists() && SystemClock.elapsedRealtime() < readyDeadline) SystemClock.sleep(20);
                if (!signal("ui-ready").exists()) throw new AssertionError("UI IPC start timeout");
                Object request = TargetAccess.call(control, "request");
                TargetAccess.call(control, "append", request, (Runnable) () -> {
                    try {
                        signalWrite("ready");
                        long deadline = SystemClock.elapsedRealtime() + 45000;
                        while (!signal("release").exists() && SystemClock.elapsedRealtime() < deadline) SystemClock.sleep(20);
                        if (!signal("release").exists()) throw new AssertionError("IPC release timeout");
                        seed(id);
                    } catch (Exception e) { throw new RuntimeException(e); }
                });
            } catch (Throwable e) { Log.e(TAG, "PHASE_FAIL ipc-writer", e); }
        }, "fixture-accepted-writer");
        Thread observer = new Thread(() -> {
            Set<String> observed = new HashSet<>();
            long deadline = SystemClock.elapsedRealtime() + 45000;
            while (SystemClock.elapsedRealtime() < deadline) {
                for (Map.Entry<Thread,StackTraceElement[]> entry : Thread.getAllStackTraces().entrySet()) {
                    if (!observeRemoteProvider(entry, observed)) continue;
                    try {
                        signalWrite("entered");
                        if (death) {
                            signalWrite("dead");
                            Log.i(TAG, "IPC_OWNER_DIES_BEFORE_ACK pid=" + Process.myPid());
                            Process.killProcess(Process.myPid());
                        }
                    } catch (IOException e) { Log.e(TAG, "PHASE_FAIL ipc-signal", e); }
                    return;
                }
                SystemClock.sleep(20);
            }
            Log.e(TAG, "PHASE_FAIL ipc-binder-not-observed");
        }, "fixture-binder-observer");
        writer.start(); observer.start();
    }
    private void ipcBarrier(boolean death) throws Exception {
        check(android.app.Application.getProcessName().equals("app.passengercount"), "IPC caller is actual UI process");
        String id = PREFIX + (death ? "ipc-death" : "ipc-drain");
        bridge.startTracking(id);
        await("real UI starts owner before held append", () -> remoteServicePid() > 0 && lines(journal(id)) > 1, 20000);
        signalWrite("ui-ready");
        await("remote accepted append holds monitor", () -> signal("ready").exists(), 10000);
        AtomicReference<Boolean> acknowledged = new AtomicReference<>();
        AtomicReference<Throwable> failure = new AtomicReference<>();
        Thread deleting = new Thread(() -> {
            try { acknowledged.set(bridge.deleteTrack(id)); } catch (Throwable e) { failure.set(e); }
        }, "fixture-ui-delete");
        deleting.start();
        await("actual owner Binder thread reached session monitor", () -> signal("entered").exists(), 10000);
        if (!death) {
            check(acknowledged.get() == null && failure.get() == null, "remote deletion cannot acknowledge before append fsync");
            signalWrite("release");
        }
        deleting.join(10000);
        check(!deleting.isAlive() && failure.get() == null, "IPC call terminates without crashing UI");
        if (death) {
            check(signal("dead").exists() && Boolean.FALSE.equals(acknowledged.get()), "provider death is unacknowledged, never replayed as success");
            check(journal(id).exists(), "failed in-flight delete preserves pending journal");
        } else {
            check(Boolean.TRUE.equals(acknowledged.get()) && !journal(id).exists(), "ack follows remote append drain and durable deletion");
            SystemClock.sleep(3500);
            check(!journal(id).exists(), "late remote GPS cannot recreate deleted journal");
        }
        event("ipc-barrier", new JSONObject().put("uiPid", Process.myPid()).put("ownerDeath", death));
    }
    private void ipcBasics() throws Exception {
        check(android.app.Application.getProcessName().equals("app.passengercount"), "bridge runs in actual UI process");
        String id = PREFIX + "ipc-owner";
        bridge.startTracking(id);
        await("UI bridge starts remote foreground owner", () -> remoteServicePid() > 0, 10000);
        int owner = remoteServicePid();
        check(owner != Process.myPid(), "tracking owner has a different process ID");
        Object wanted = TargetAccess.callStatic(clientClass(), "request", target);
        String token = (String) TargetAccess.field(wanted, "token");
        await("remote owner receives real GPS", () -> lines(journal(id)) > 0, 25000);
        check(new JSONObject(bridge.getTrackPage(id, "")).getJSONArray("points").length() > 0,
            "bounded IPC page returns owner journal");
        check(new JSONArray(bridge.getTrack(id)).length() > 0, "reliable legacy stream returns owner snapshot");
        bridge.startTracking(id); waitForIdleSync();
        check(TargetAccess.field(TargetAccess.callStatic(clientClass(), "request", target), "token").equals(token),
            "repeated cross-process start preserves durable generation");
        check(bridge.stopTrackingAndDrain(id), "cross-process stop acknowledged after owner barrier");
        String stopped = hash(journal(id));
        SystemClock.sleep(4000);
        check(hash(journal(id)).equals(stopped), "no GPS append after cross-process stop acknowledgement");
        check(bridge.deleteTrack(id), "cross-process directory-sync deletion acknowledged");
        check(!journal(id).exists() && bridge.getTrack(id).equals("[]"), "owner tombstone blocks UI replay");
        bridge.startTracking(id); waitForIdleSync(); SystemClock.sleep(300);
        check(remoteServicePid() == 0 && !journal(id).exists(), "UI cannot revive deleted generation");
        String large = PREFIX + "ipc-large";
        String row = "{\"label\":\"" + new String(new char[60000]).replace('\0','x') + "\"}\n";
        try (FileOutputStream out = new FileOutputStream(journal(large))) {
            for (int i=0;i<3;i++) out.write(row.getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        }
        String payload = bridge.getTrackPage(large, "");
        JSONObject firstPage = new JSONObject(payload);
        check(payload.length()*2 < 300000 && firstPage.getJSONArray("points").length()==2 && firstPage.getBoolean("more"),
            "serialized Binder page includes JSON and native identity overhead within bound");
        JSONObject nextPage = new JSONObject(bridge.getTrackPage(large, firstPage.getString("cursor")));
        check(nextPage.getJSONArray("points").length()==1 && !nextPage.getBoolean("more"), "byte-bounded IPC page has no lost record");
        check(bridge.deleteTrack(large), "large synthetic journal cleanup acknowledged");
        event("ipc", new JSONObject().put("uiPid", Process.myPid()).put("ownerPid", owner));
    }
    private int remoteServicePid() {
        ActivityManager manager = (ActivityManager) target.getSystemService(Context.ACTIVITY_SERVICE);
        for (ActivityManager.RunningServiceInfo info : manager.getRunningServices(100))
            if (info.service.getClassName().equals(TrackService.class.getName()) && info.foreground) return info.pid;
        return 0;
    }
    private void basics() throws Exception {
        String a = PREFIX + "stopped-A", b = PREFIX + "stopped-B";
        seed(a); seed(b); saveState(state(a,b)); String before = hash(journal(b));
        check(delete(a).getBoolean("ok"), "stopped deletion acknowledged by exact JS/native flow");
        check(!journal(a).exists(), "stopped A bytes absent after real directory sync");
        check(hash(journal(b)).equals(before), "unrelated stopped B bytes unchanged");
        check(bridge.deleteTrack(a), "repeat native deletion succeeds");
        check(new JSONObject(bridge.get(KEY)).getJSONArray("surveys").length() == 1, "workspace filtered durably");
        evidence("stopped", a, b);

        a = PREFIX + "active-A"; seed(a); saveState(state(a,b)); start(a);
        final String activeId = a;
        await("real LocationManager callback appends emulator GPS", () -> lines(journal(activeId)) > 1, 25000);
        TrackService service = service();
        LocationListener late = (LocationListener) TargetAccess.field(service, "listener");
        Object control = session(); Object request = TargetAccess.call(control, "request");
        CountDownLatch entered = new CountDownLatch(1), release = new CountDownLatch(1);
        AtomicReference<Throwable> writerFailure = new AtomicReference<>();
        Thread writer = new Thread(() -> { try { TargetAccess.call(control, "append", request, (Runnable) () -> {
            entered.countDown();
            try { if (!release.await(10, TimeUnit.SECONDS)) throw new AssertionError("drain release timeout"); seed(activeId); }
            catch (Throwable e) { writerFailure.set(e); }
        }); } catch (Throwable e) { writerFailure.set(e); } });
        writer.start(); check(entered.await(2, TimeUnit.SECONDS), "accepted writer holds actual production barrier");
        AtomicReference<Boolean> nativeDeletion = new AtomicReference<>(); AtomicReference<Throwable> error = new AtomicReference<>();
        CountDownLatch deletionInvoked = new CountDownLatch(1);
        Thread deleting = new Thread(() -> {
            deletionInvoked.countDown();
            try { nativeDeletion.set(bridge.deleteTrack(activeId)); } catch (Throwable e) { error.set(e); }
        });
        deleting.start();
        try {
            check(deletionInvoked.await(2, TimeUnit.SECONDS), "native bridge deletion invoked");
            // A real GPS callback may itself block the main Looper on this lock.
            // Do not depend on evaluateJavascript or mere worker liveness here.
            await("native deletion reached the actual session monitor", () -> blockedInDeletion(deleting), 3000);
            check(nativeDeletion.get()==null && error.get()==null, "native cleanup cannot acknowledge before append drain");
        } finally { release.countDown(); }
        writer.join(3000); deleting.join(5000);
        check(!writer.isAlive() && writerFailure.get()==null, "accepted writer completed without hidden fixture failure");
        check(!deleting.isAlive() && error.get()==null && Boolean.TRUE.equals(nativeDeletion.get()), "drained native bridge deletion completes");
        // Independently execute the exact JS coordinator over that real bridge.
        // Native cleanup is now idempotent; this checks its durable final workspace phase.
        check(delete(activeId).getBoolean("ok"), "exact JS coordinator completes the already-drained native deletion");
        await("deleted active service stops", () -> service() == null, 5000);
        main(() -> late.onLocationChanged(location()));
        SystemClock.sleep(4000);
        check(!journal(a).exists(), "late callback and further emulator fixes cannot recreate journal");
        check(!accepts(control, request), "deleted generation invalidated");
        evidence("active-drain", a, b);

        a = PREFIX + "other-A"; String live = PREFIX + "live-B"; seed(a); seed(live); saveState(state(a,live)); start(live);
        Object liveRequest = TargetAccess.call(session(), "request"); final int initial = lines(journal(live));
        check(delete(a).getBoolean("ok"), "delete unrelated A while B active");
        check(accepts(session(), liveRequest), "B accepted session survives");
        await("B keeps receiving actual location callbacks", () -> lines(journal(live)) > initial, 20000);
        check(foreground(), "unrelated B stays foreground");
        before = hash(journal(live));
        for (String id : new String[]{null,"","../"+live,live+"/",live+".","bad id",new String(new char[129]).replace('\0','x')})
            check(!bridge.deleteTrack(id), "invalid ID refused: " + id);
        check(accepts(session(), liveRequest), "invalid IDs preserve active session");
        check(bridge.stopTrackingAndDrain(live), "stop B after unrelated-session test");
        await("B stopped", () -> service()==null, 5000);
        // Hash only after stopping, so legitimate GPS callbacks cannot race the control.
        before = hash(journal(live));
        android.system.Os.symlink(journal(live).getPath(), journal(PREFIX+"link").getPath());
        check(!bridge.deleteTrack(PREFIX+"link"), "symlink journal refused");
        check(hash(journal(live)).equals(before), "path validation preserves B bytes");
        check(journal(PREFIX+"link").delete(), "remove only synthetic symlink fixture");

        String blocked = PREFIX+"blocked-A", keep = PREFIX+"blocked-B";
        check(journal(blocked).mkdir(), "synthetic journal-path obstruction created"); seed(keep); saveState(state(blocked,keep));
        JSONObject failed = delete(blocked);
        check(!failed.getBoolean("ok") && failed.getString("error").contains("incomplete"), "real cleanup rejection is explicit incomplete");
        check(failed.getJSONObject("state").getJSONArray("deletingIds").getString(0).equals(blocked), "pending selection durably retained");
        fixtures().edit().putInt("beforeRecoveryPid",Process.myPid()).putString("keepHash",hash(journal(keep))).commit();
        evidence("pending-before-restart", blocked, keep);
    }
    private void recover() throws Exception {
        check(fixtures().getInt("beforeRecoveryPid",0)!=Process.myPid(), "recovery uses a new Android process");
        String a=PREFIX+"blocked-A", b=PREFIX+"blocked-B";
        check(!delete().getBoolean("ok"), "restart still reports real obstruction");
        check(hash(journal(b)).equals(fixtures().getString("keepHash","")), "restart preserves unrelated journal");
        check(journal(a).delete(), "remove only empty synthetic obstruction");
        check(delete().getBoolean("ok"), "cold-start pending cleanup retry completes");
        check(new JSONObject(bridge.get(KEY)).getJSONArray("deletingIds").length()==0, "final workspace clears pending selection");
        check(!journal(a).exists() && bridge.getTrack(a).equals("[]"), "real native read cannot replay deleted ID");
        // Construct post-unlink/pre-final-workspace-save boundary, then reload exact coordinator state.
        String unlinked=PREFIX+"unlinked-A"; seed(unlinked); saveState(state(unlinked,b).put("deletingIds",new JSONArray().put(unlinked)));
        check(bridge.deleteTrack(unlinked), "native phase finishes before simulated final-save interruption");
        check(delete().getBoolean("ok"), "already-unlinked native cleanup is retryable from persisted pending state");
        evidence("recovered",a,b); saveState(state());
    }

    // Installed APK storage and coordinator, not a host-memory mock. Simulated receipt
    // values are local fixtures: these phases NEVER contact or modify a backend.
    private void receiptsPrepare() throws Exception {
        String keep=PREFIX+"receipt-keep", remove=PREFIX+"receipt-remove";
        seed(keep); seed(remove);
        JSONObject s=state(keep,remove);
        s.getJSONArray("surveys").getJSONObject(0).put("upload",
            new JSONObject().put("id",901).put("done",true)
                .put("uncertain",false).put("payloadKey","fixture-payload-original"));
        s.getJSONArray("surveys").getJSONObject(1).put("upload",
            new JSONObject().put("id",902).put("done",false)
                .put("uncertain",true).put("payloadKey","fixture-payload-unconfirmed"));
        saveState(s);
        // Production storage.js save/load, through real @JavascriptInterface disk commits.
        String edit="(()=>{const s=window.fixtureLoad();const x=s.surveys.find(v=>v.id==="
            +JSONObject.quote(keep)
            +");x.notes='user-edit-after-receipt';window.fixtureSave(s);return true;})()";
        check("true".equals(js(edit)), "packaged storage.js edit durably acknowledged");
        JSONObject persisted=new JSONObject(bridge.get(KEY));
        check("user-edit-after-receipt".equals(persisted.getJSONArray("surveys").getJSONObject(0).getString("notes")),
            "editable survey field committed to device storage");
        check(persisted.getJSONArray("surveys").getJSONObject(0).getJSONObject("upload").getBoolean("done"),
            "completed immutable receipt retained during edit");
        check(persisted.getJSONArray("surveys").getJSONObject(1).getJSONObject("upload").getBoolean("uncertain"),
            "uncertain receipt retained during edit");
        check(fixtures().edit().putInt("receiptsPreparePid",Process.myPid())
            .putString("receiptsKeepHash",hash(journal(keep))).commit(), "receipt process/hash fixture committed");
        evidence("receipts-prepared",keep,remove);
    }
    private void receiptsRecover() throws Exception {
        String keep=PREFIX+"receipt-keep", remove=PREFIX+"receipt-remove";
        check(fixtures().getInt("receiptsPreparePid",0)!=Process.myPid(),
            "receipts recovered in an independent Android process");
        JSONObject persisted=new JSONObject(bridge.get(KEY));
        JSONObject fromJs = new JSONObject(new JSONArray("["+js("JSON.stringify(window.fixtureLoad())")+"]").getString(0));
        check(fromJs.getJSONArray("surveys").length()==2
            && fromJs.getJSONArray("surveys").getJSONObject(0).getJSONObject("upload").getInt("id")==901
            && "user-edit-after-receipt".equals(fromJs.getJSONArray("surveys").getJSONObject(0).getString("notes"))
            && fromJs.getJSONArray("surveys").getJSONObject(1).getJSONObject("upload").getBoolean("uncertain"),
            "packaged storage.js reads persisted surveys and receipt state after cold restart");
        JSONObject retained=persisted.getJSONArray("surveys").getJSONObject(0);
        JSONObject receipt=retained.getJSONObject("upload");
        check("user-edit-after-receipt".equals(retained.getString("notes")),
            "edited field survives process restart");
        check(receipt.getInt("id")==901 && receipt.getBoolean("done")
            && !receipt.getBoolean("uncertain")
            && "fixture-payload-original".equals(receipt.getString("payloadKey")),
            "completed receipt identity and original payload binding survive cold restart");
        JSONObject unknown=persisted.getJSONArray("surveys").getJSONObject(1).getJSONObject("upload");
        check(unknown.getInt("id")==902 && !unknown.getBoolean("done")
            && unknown.getBoolean("uncertain"),
            "unconfirmed upload remains uncertain after cold restart");
        check(delete(remove).getBoolean("ok"), "production JS/native coordinator deletes selected receipted record");
        check(!journal(remove).exists(), "selected journal durably unlinked");
        persisted=new JSONObject(bridge.get(KEY));
        check(persisted.getJSONArray("surveys").length()==1, "deleted survey removed from saved workspace");
        check(persisted.getJSONArray("surveys").getJSONObject(0).getJSONObject("upload").getInt("id")==901,
            "unrelated completed upload receipt retained after deletion");
        check(hash(journal(keep)).equals(fixtures().getString("receiptsKeepHash","")),
            "unrelated journal bytes preserved through receipt-aware deletion");
        check(fixtures().edit().putInt("receiptsRecoverPid",Process.myPid()).commit(),
            "post-deletion process fixture committed");
        evidence("receipts-deleted",remove,keep);
    }
    private void receiptsFinal() throws Exception {
        String keep=PREFIX+"receipt-keep", remove=PREFIX+"receipt-remove";
        check(fixtures().getInt("receiptsRecoverPid",0)!=Process.myPid(),
            "post-deletion state checked in another independent Android process");
        JSONObject s=new JSONObject(bridge.get(KEY));
        check(s.getJSONArray("surveys").length()==1
            && keep.equals(s.getJSONArray("surveys").getJSONObject(0).getString("id")),
            "deleted survey absent after cold process restart");
        JSONObject receipt=s.getJSONArray("surveys").getJSONObject(0).getJSONObject("upload");
        check(receipt.getInt("id")==901 && receipt.getBoolean("done")
            && "fixture-payload-original".equals(receipt.getString("payloadKey")),
            "immutable upload receipt persists after edit, deletion, and two process restarts");
        check(!journal(remove).exists() && bridge.getTrack(remove).equals("[]"),
            "native journal deletion durable and no replay after second restart");
        check(hash(journal(keep)).equals(fixtures().getString("receiptsKeepHash","")),
            "untouched retained journal survives deletion and two process restarts");
        check(s.getJSONArray("deletingIds").length()==0, "no pending deletion after restart");
        evidence("receipts-durable",remove,keep);
        saveState(state());
    }
    // Separate controlled policy-denial test. This does not stand in for the
    // unchanged detached process-death/sticky-restart acceptance below.
    private void prepareDeniedRestart() throws Exception {
        String id = PREFIX + "denied-restart";
        seed(id); start(id);
        await("denial control has actual GPS", () -> lines(journal(id)) > 1, 25000);
        Object wanted = TargetAccess.call(session(), "request");
        check(fixtures().edit().putString("denialId", id)
            .putString("denialToken", (String) TargetAccess.field(wanted, "token"))
            .putInt("denialPid", Process.myPid()).commit(), "save denial control identity");
        final TrackService foregroundService = service();
        // After --no-restart detaches and shell backgrounds the real Activity,
        // use ordinary stopForeground to remove eligibility. No permissions,
        // platform flags, service hooks or policy exemptions are changed.
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
            try {
                foregroundService.stopForeground(android.app.Service.STOP_FOREGROUND_REMOVE);
                new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                    try {
                        String prefix = new String(java.nio.file.Files.readAllBytes(journal(id).toPath()), StandardCharsets.UTF_8);
                        if (!fixtures().edit().putString("denialPrefix", prefix).commit())
                            throw new AssertionError("Cannot save pre-denial bytes");
                        Log.i(TAG, "DENIAL_AFTER_DETACH pid=" + Process.myPid());
                        // Exercise the actual null-intent entry path under real
                        // policy denial. -1 means stop this fixture's service;
                        // this is a controlled callback, not a system restart.
                        int result = foregroundService.onStartCommand(null, 0, -1);
                        if (result != android.app.Service.START_NOT_STICKY)
                            throw new AssertionError("Controlled denial did not stop");
                        Log.i(TAG, "DENIAL_HANDLED pid=" + Process.myPid());
                    } catch (Throwable failure) { Log.e(TAG, "PHASE_FAIL controlled-denial", failure); }
                }, 1000);
            } catch (Throwable failure) { Log.e(TAG, "PHASE_FAIL controlled-demotion", failure); }
        }, 15000);
    }
    private void verifyDeniedRestart() throws Exception {
        String id = fixtures().getString("denialId", "");
        check(Process.myPid() == fixtures().getInt("denialPid", 0), "denial did not crash the process");
        check(service() == null && !foreground(), "denied service stopped without background retry");
        Object wanted = TargetAccess.call(session(), "request");
        check(TargetAccess.field(wanted, "id").equals(id)
            && TargetAccess.field(wanted, "token").equals(fixtures().getString("denialToken", "")), "denial retained durable survey and generation");
        String content = new String(java.nio.file.Files.readAllBytes(journal(id).toPath()), StandardCharsets.UTF_8);
        check(content.startsWith(fixtures().getString("denialPrefix", "")), "all pre-denial bytes retained");
        int denials = 0;
        for (String line:content.split("\n")) {
            JSONObject record = new JSONObject(line);
            if (record.optString("event").equals("foreground_start_denied")) {
                denials++;
                check(record.getLong("timestamp") > 0 && !record.has("lat") && !record.has("lng"), "receipt is an observation, not a fabricated location");
            }
        }
        check(denials == 1, "exactly one durable denied-restart receipt");
        String before = hash(journal(id));
        bridge.startTracking(id); waitForIdleSync(); SystemClock.sleep(300);
        check(service() == null && hash(journal(id)).equals(before), "background bridge cannot relaunch service or append");
    }
    private void recoverDeniedRestart() throws Exception {
        String id = fixtures().getString("denialId", "");
        String before = new String(java.nio.file.Files.readAllBytes(journal(id).toPath()), StandardCharsets.UTF_8);
        int count = lines(journal(id));
        start(id);
        check(TargetAccess.field(TargetAccess.call(session(), "request"), "token").equals(fixtures().getString("denialToken", "")), "visible recovery keeps intended generation");
        await("foreground recovery receives a new actual GPS callback", () -> lines(journal(id)) > count, 25000);
        check(bridge.stopTrackingAndDrain(id), "stop recovered fixture");
        await("recovered service stops", () -> service() == null, 5000);
        check(new String(java.nio.file.Files.readAllBytes(journal(id).toPath()), StandardCharsets.UTF_8).startsWith(before), "recovery retains interruption and all earlier observations");
        saveState(state());
    }

    private void prepareCrash(boolean deleted) throws Exception {
        prepareCrash(deleted, deleted ? "crash-deleted-A" : "crash-valid-B");
    }
    private void prepareCrash(boolean deleted, String suffix) throws Exception {
        String id=PREFIX+suffix; seed(id); start(id);
        await("crash control receives real GPS",()->lines(journal(id))>1,25000);
        Object current=TargetAccess.call(session(), "request");
        if(deleted) {
            saveState(state(id).put("deletingIds",new JSONArray().put(id)));
            check(target.getSharedPreferences("tracking",0).edit().putBoolean("deleted:"+id,true).commit(), "construct durable tombstone-before-stop state");
            check(!accepts(session(), current), "tombstone rejects live generation before process death");
        } else if ("1".equals(args.getString("resumeFixture", "0"))) {
            check(id.equals(PREFIX+"crash-race"), "recovery-only synthetic survey");
            JSONObject workspace = state(id);
            JSONObject survey = workspace.getJSONArray("surveys").getJSONObject(0);
            survey.put("status", "in_progress").put("startIndex", 0).put("activeIndex", 0)
                .put("date", "2026-12-13").put("vehicle", "FIXTURE").put("screen", "count");
            survey.getJSONObject("route").put("route", "ZZ-RECOVERY")
                .put("dest", new JSONObject().put("en", "Fixture destination").put("zh", "測試終點"));
            survey.getJSONArray("stops").put(new JSONObject().put("id", "fixture-stop")
                .put("name", new JSONObject().put("en", "Fixture stop").put("zh", "測試站"))
                .put("lat", 0.123).put("lng", 0.456));
            survey.put("rows", new JSONArray().put(new JSONObject().put("time", "08:00")
                .put("boarding","3").put("alighting","0").put("onboard","3")
                .put("notes","Synthetic pre-denial observation").put("recorded",true)
                .put("skipped",new JSONObject())));
            // Home is the persisted entry: the test must actually click Resume.
            saveState(workspace);
        } else saveState(state());
        check(fixtures().edit().putInt("crashPid",Process.myPid()).putString("crashId",id)
            .putString("crashToken",(String) TargetAccess.field(current, "token")).putString("crashHash",hash(journal(id))).commit(), "durable crash evidence");
        check(service()!=null && foreground(), "real service remains foreground before instrumentation detaches");
        evidence(deleted?"crash-deleted-prepared":"crash-valid-prepared",id,null);
        // Shell verifies --no-restart finish/detach before the scheduled SIGKILL.
    }
    private void verifyUiResumeJournal() throws Exception {
        String id = fixtures().getString("crashId", "");
        check(id.equals(PREFIX+"crash-race"), "only the saved synthetic race survey");
        check(service() != null && foreground(), "foreground owner after visible Resume");
        Object request = TargetAccess.call(session(), "request");
        check(request != null && TargetAccess.field(request, "id").equals(id), "same survey owns foreground session");
        // This readback attaches only AFTER independent shell evidence of the
        // visible count screen, native fix and foreground owner was retained.
        JSONObject workspace = new JSONObject(bridge.get(KEY));
        check(id.equals(workspace.optString("currentId")) && "count".equals(workspace.optString("screen")),
            "normal Resume persisted the counting view for the original ID");
        JSONArray trips = workspace.getJSONArray("surveys");
        check(trips.length() == 1 && id.equals(trips.getJSONObject(0).getString("id")), "no duplicate or replacement survey");
        JSONObject original = trips.getJSONObject(0).getJSONArray("rows").getJSONObject(0);
        check(original.getBoolean("recorded") && "3".equals(original.getString("boarding"))
            && "Synthetic pre-denial observation".equals(original.getString("notes")), "recorded count and note survived");
        long deniedAt = -1; int denied = 0, beforeFix = 0, afterFix = 0; boolean first = true;
        String body = new String(java.nio.file.Files.readAllBytes(journal(id).toPath()), StandardCharsets.UTF_8);
        // Service is still writing; ignore only a final unterminated line.
        int full = body.lastIndexOf('\n');
        check(full > 0, "journal has complete rows");
        for (String line:body.substring(0,full).split("\n")) {
            JSONObject row = new JSONObject(line);
            if (first) {
                check("synthetic".equals(row.optString("nativeId")), "initial journal row retained");
                first = false;
            }
            if ("foreground_start_denied".equals(row.optString("event"))) {
                denied++; deniedAt = row.getLong("timestamp");
                check(deniedAt > 0 && !row.has("lat"), "interruption remains an event, never a location");
            } else if ("gps".equals(row.optString("source")) && row.has("lat") && row.has("lng")) {
                if (deniedAt < 0) beforeFix++;
                else if (row.optLong("timestamp") > deniedAt) afterFix++;
            }
        }
        check(denied == 1 && beforeFix > 0 && afterFix > 0, "prior fixes, one denial and a fresh fix persisted together");
        event("explicit-resume-journal", new JSONObject().put("survey",id).put("priorFixes",beforeFix)
            .put("newFixes",afterFix).put("interruptions",denied).put("ownerPid",Process.myPid()));
    }

    private void verifyValidRestart() throws Exception {
        String id=fixtures().getString("crashId","");
        check(Process.myPid()!=fixtures().getInt("crashPid",0), "system restarted a different process");
        Object request=TargetAccess.call(session(), "request");
        check(TargetAccess.field(request, "id").equals(id) && TargetAccess.field(request, "token").equals(fixtures().getString("crashToken","")), "durable valid session/token survives actual death");
        check(accepts(session(), request) && service()!=null && foreground(), "positive control resumes real foreground service");
        String stale=PREFIX+"stale-A";
        check(target.getSharedPreferences("tracking",0).edit().putBoolean("deleted:"+stale,true).commit(), "stale-A fixture marker");
        main(()->target.startForegroundService(new Intent(target,TrackService.class).setAction(serviceString("ACTION_START"))
            .putExtra(serviceString("EXTRA_ID"),stale).putExtra(serviceString("EXTRA_TOKEN"),"old")));
        waitForIdleSync(); SystemClock.sleep(250);
        check(accepts(session(), request) && foreground(), "stale tombstoned A start preserves accepted B");
        int count=lines(journal(id)); await("restarted B receives GPS",()->lines(journal(id))>count,20000);
        check(bridge.stopTrackingAndDrain(id), "stop positive control"); await("positive control stops",()->service()==null,5000);
        saveState(state()); evidence("valid-system-restart",id,null);
    }
    private void verifyDeletedRestart() throws Exception {
        String id=fixtures().getString("crashId","");
        check(Process.myPid()!=fixtures().getInt("crashPid",0), "tombstone check is a cold process");
        check((Boolean) TargetAccess.callStatic(TrackService.class, "isDeleted", target, id), "tombstone survived abrupt process death");
        check(hash(journal(id)).equals(fixtures().getString("crashHash","")), "tombstoned journal gained no restart samples");
        check(bridge.getTrack(id).equals("[]"), "tombstoned bridge read blocked before cleanup retry");
        check(new JSONObject(bridge.getTrackPage(id,"")).getJSONArray("points").length()==0, "paged read blocked");
        main(()->target.startForegroundService(new Intent(target,TrackService.class).setAction(serviceString("ACTION_START"))
            .putExtra(serviceString("EXTRA_ID"),id).putExtra(serviceString("EXTRA_TOKEN"),fixtures().getString("crashToken",""))));
        waitForIdleSync(); SystemClock.sleep(500);
        await("explicit stale delivery stops rather than staying sticky",()->service()==null,5000);
        check(delete().getBoolean("ok") && !journal(id).exists(), "pending native/workspace cleanup completes after restart");
        bridge.startTracking(id); waitForIdleSync(); SystemClock.sleep(300);
        check(service()==null && !journal(id).exists(), "deleted ID cannot restart or recreate journal");
        evidence("deleted-system-restart",id,null); saveState(state());
    }

    private void start(String id) throws Exception {
        bridge.startTracking(id);
        if (android.app.Application.getProcessName().endsWith(":tracking")) {
            // Owner-side lifecycle fixtures cannot borrow the UI process's static
            // resumed-Activity set. Their explicit start still occurs only after
            // shell has proved the real UI is TOP. Cross-process bridge start is
            // separately exercised by ipc-basics in the actual UI process.
            Object wanted = TargetAccess.callStatic(clientClass(), "request", target);
            check(wanted != null, "owner IPC start acknowledged");
            main(() -> target.startForegroundService(new Intent(target, TrackService.class)
                .setAction(serviceString("ACTION_START"))
                .putExtra(serviceString("EXTRA_ID"), (String) TargetAccess.field(wanted, "id"))
                .putExtra(serviceString("EXTRA_TOKEN"), (String) TargetAccess.field(wanted, "token"))));
        }
        await("real foreground service starts "+id,()->service()!=null && foreground(),10000);
        check(TargetAccess.field(TargetAccess.call(session(), "request"), "id").equals(id), "requested ID owns native session");
    }
    private TrackService service() throws Exception {
        AtomicReference<TrackService> s=new AtomicReference<>(); main(()->s.set((TrackService)TargetAccess.staticField(TrackService.class,"running"))); return s.get();
    }
    private boolean foreground() {
        ActivityManager manager=(ActivityManager)target.getSystemService(Context.ACTIVITY_SERVICE);
        for(ActivityManager.RunningServiceInfo info:manager.getRunningServices(100))
            if(info.service.getClassName().equals(TrackService.class.getName())) return info.foreground && info.pid==Process.myPid();
        return false;
    }
    private JSONObject state(String... ids) throws JSONException {
        JSONArray trips=new JSONArray(); for(String id:ids) trips.put(new JSONObject().put("id",id).put("status","paused")
            .put("route",new JSONObject().put("route","TEST").put("operator","kmb")).put("stops",new JSONArray()).put("track",new JSONArray()));
        return new JSONObject().put("version",2).put("currentId",JSONObject.NULL).put("screen","home").put("language","en")
            .put("surveys",trips).put("deletingIds",new JSONArray()).put("search",new JSONObject());
    }
    private void saveState(JSONObject s) { check(bridge.set(KEY,s.toString()), "actual workspace commit"); }
    private JSONObject delete(String... ids) throws Exception {
        String raw=js("JSON.stringify(window.fixtureDelete("+new JSONArray(Arrays.asList(ids)).toString()+"))");
        return new JSONObject(new JSONArray("["+raw+"]").getString(0));
    }
    private File journal(String id) { if(!id.startsWith(PREFIX)) throw new AssertionError("Non-fixture ID"); return new File(target.getFilesDir(),"track-"+id+".jsonl"); }
    private void seed(String id) throws IOException {
        try(FileOutputStream out=new FileOutputStream(journal(id),true)) { out.write("{\"nativeId\":\"synthetic\",\"lat\":0.123,\"lng\":0.456}\n".getBytes(StandardCharsets.UTF_8));out.getFD().sync(); }
    }
    private SharedPreferences fixtures() { return target.getSharedPreferences("journal-test-fixtures",0); }
    private int lines(File f) throws IOException { if(!f.exists()) return 0;int n=0;try(BufferedReader r=new BufferedReader(new FileReader(f))){while(r.readLine()!=null)n++;}return n; }
    private Location location() { Location l=new Location("gps");l.setLatitude(0.123);l.setLongitude(0.456);l.setTime(System.currentTimeMillis());return l; }
    private String asset(String path) throws IOException { try(InputStream in=target.getAssets().open("www/"+path)){ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);return new String(out.toByteArray(),StandardCharsets.UTF_8);} }
    private String hash(File file) throws Exception { try(InputStream in=new FileInputStream(file)){MessageDigest d=MessageDigest.getInstance("SHA-256");byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)d.update(b,0,n);return hex(d.digest());} }
    private String hash(String value) throws Exception { return hex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8))); }
    private String hex(byte[] b) { StringBuilder s=new StringBuilder();for(byte x:b)s.append(String.format(Locale.ROOT,"%02x",x&255));return s.toString(); }
    private boolean blockedInDeletion(Thread thread) {
        if (thread.getState()!=Thread.State.BLOCKED) return false;
        for (StackTraceElement frame:thread.getStackTrace())
            if ((frame.getClassName().equals("app.passengercount.TrackDeletion") && frame.getMethodName().equals("delete"))
                    || (frame.getClassName().equals("app.passengercount.TrackProvider") && frame.getMethodName().equals("call"))) return true;
        return false;
    }
    private Class<?> clientClass() throws Exception { return Class.forName("app.passengercount.TrackClient", true, TrackService.class.getClassLoader()); }
    private Object session() throws Exception { return TargetAccess.callStatic(TrackService.class, "session", target); }
    private boolean accepts(Object control,Object request) throws Exception { return (Boolean) TargetAccess.call(control, "accepts", request); }
    private String serviceString(String name) throws Exception { return (String) TargetAccess.staticField(TrackService.class, name); }
    private void main(Work work) throws Exception { AtomicReference<Throwable> error=new AtomicReference<>();runOnMainSync(()->{try{work.run();}catch(Throwable e){error.set(e);}});if(error.get()!=null)throw new Exception(error.get()); }
    private String js(String script) throws Exception { CountDownLatch done=new CountDownLatch(1);AtomicReference<String> value=new AtomicReference<>();main(()->web.evaluateJavascript(script,v->{value.set(v);done.countDown();}));if(!done.await(10,TimeUnit.SECONDS))throw new AssertionError("WebView callback timed out");return value.get(); }
    private void await(String label,Condition condition,long ms) throws Exception { long end=SystemClock.elapsedRealtime()+ms;while(SystemClock.elapsedRealtime()<end){if(condition.get()){check(true,label);return;}SystemClock.sleep(100);}throw new AssertionError("Timed out: "+label); }
    private void check(boolean pass,String label) { if(!pass)throw new AssertionError(label);assertions++;Log.i(TAG,"PASS "+label); }
    private void event(String type,JSONObject data) { Log.i(TAG,type+" "+data);Bundle b=new Bundle();b.putString("stream",type+" "+data+"\n");sendStatus(1,b); }
    private void evidence(String scenario,String a,String b) throws Exception { event("evidence",new JSONObject().put("scenario",scenario).put("pid",Process.myPid()).put("aExists",journal(a).exists()).put("aHash",journal(a).isFile()?hash(journal(a)):JSONObject.NULL).put("bHash",b==null?JSONObject.NULL:hash(journal(b))).put("workspace",new JSONObject(bridge.get(KEY))).put("tracking",new JSONObject(target.getSharedPreferences("tracking",0).getAll()))); }
}
