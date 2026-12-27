package app.pcdiagnostic.helper;
import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
public final class Warm extends Activity {
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        Log.i("PCMinimalHelper","WARM pid="+android.os.Process.myPid());
        finish();
    }
}
