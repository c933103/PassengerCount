package app.passengercount.stickyprobe;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.Process;
import android.util.Log;
import android.widget.TextView;

public final class ProbeActivity extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        TextView v = new TextView(this);
        v.setText("Disposable sticky foreground-service diagnostic");
        setContentView(v);
    }
    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus && getIntent().getBooleanExtra("start", false)) {
            getIntent().removeExtra("start");
            String kind=getIntent().getStringExtra("kind");
            Class<?> cls;
            if ("location".equals(kind)) cls=LocationStickyService.class;
            else if ("dataSync".equals(kind)) cls=DataStickyService.class;
            else throw new IllegalArgumentException("unknown fixture service type");
            Log.i("StickyProbe","UI_START pid="+Process.myPid()+" kind="+kind);
            startForegroundService(new Intent(this,cls));
        }
    }
}
