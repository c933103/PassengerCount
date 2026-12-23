package app.passengercount;

import java.util.concurrent.CountDownLatch;

/** Test-only, one outstanding fixture JS callback. Renderer loss is terminal. */
final class FixtureRendererGate {
    private String failure;
    private CountDownLatch pending;

    synchronized CountDownLatch begin() {
        checkHealthy();
        if (pending != null) throw new AssertionError("Fixture JS request already pending");
        pending = new CountDownLatch(1);
        return pending;
    }

    synchronized void finish(CountDownLatch request) {
        if (pending != request) throw new AssertionError("Unexpected fixture JS request");
        pending = null;
    }

    synchronized String fail(boolean didCrash, int priority) {
        if (failure == null) {
            failure = "TEST_FIXTURE_RENDERER_GONE didCrash=" + didCrash
                    + " rendererPriorityAtExit=" + priority;
        }
        if (pending != null) pending.countDown();
        return failure;
    }

    synchronized boolean failed() { return failure != null; }

    synchronized void checkHealthy() {
        if (failure != null) throw new AssertionError(failure);
    }
}
