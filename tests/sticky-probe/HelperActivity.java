package app.passengercount.stickyhelper;
import android.app.Activity;
import android.os.Bundle;
import android.os.Process;
import android.util.Log;
/** Only initializes an unrelated fixture process using a normal visible activity. */
public final class HelperActivity extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        Log.i("StickyHelper", "HELPER PREWARM pid="+Process.myPid());
    }
}
