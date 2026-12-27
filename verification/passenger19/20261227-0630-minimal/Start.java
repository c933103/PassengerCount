package app.pcdiagnostic.target;
import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
public final class Start extends Activity {
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        startForegroundService(new Intent(this,Target.class));
    }
}
