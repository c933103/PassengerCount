package app.passengercount;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
final class FixtureRendererGateTest {
    static int count;
    static void ok(boolean value) { if(!value) throw new AssertionError("control "+count); count++; }
    static void rejected(Runnable r, String text) {
        try { r.run(); } catch (AssertionError e) { ok(e.getMessage().contains(text)); return; }
        throw new AssertionError("expected rejection "+text);
    }
    public static void main(String[] args) throws Exception {
        FixtureRendererGate normal = new FixtureRendererGate();
        CountDownLatch completed=normal.begin();
        ok(completed.getCount()==1);
        completed.countDown(); ok(completed.await(20, TimeUnit.MILLISECONDS));
        normal.checkHealthy(); normal.finish(completed); ok(!normal.failed());
        CountDownLatch next=normal.begin(); rejected(normal::begin,"already pending");
        normal.finish(next);
        FixtureRendererGate before = new FixtureRendererGate();
        String first=before.fail(true,1);
        ok(before.failed()); rejected(before::begin,"didCrash=true");
        rejected(before::checkHealthy,"rendererPriorityAtExit=1");
        ok(first.equals(before.fail(false,0)));
        FixtureRendererGate pending = new FixtureRendererGate();
        CountDownLatch waiter = pending.begin();
        AtomicReference<Throwable> outcome = new AtomicReference<>();
        Thread t=new Thread(()->{
            try {
                ok(waiter.await(1,TimeUnit.SECONDS));
                pending.checkHealthy();
                outcome.set(new IllegalStateException("false successful callback"));
            } catch(Throwable e) { outcome.set(e); }
        });
        t.start(); pending.fail(false,2); t.join(1500);
        ok(!t.isAlive()); ok(outcome.get() instanceof AssertionError);
        ok(outcome.get().getMessage().contains("didCrash=false"));
        pending.finish(waiter); rejected(pending::begin,"TEST_FIXTURE_RENDERER_GONE");
        FixtureRendererGate callbackThenDeath = new FixtureRendererGate();
        CountDownLatch alreadyCompleted=callbackThenDeath.begin();
        alreadyCompleted.countDown();
        callbackThenDeath.fail(true,2);
        rejected(callbackThenDeath::checkHealthy,"didCrash=true"); callbackThenDeath.finish(alreadyCompleted);
        FixtureRendererGate late = new FixtureRendererGate();
        CountDownLatch finished=late.begin();finished.countDown();late.finish(finished);
        late.fail(true,1); rejected(late::checkHealthy,"TEST_FIXTURE_RENDERER_GONE");
        System.out.println("PASS "+count+" checks");
    }
}
