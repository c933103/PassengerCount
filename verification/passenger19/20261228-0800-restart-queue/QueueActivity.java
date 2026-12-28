package app.passengercount.queuefixture;
import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.TextView;
public final class QueueActivity extends Activity {
    boolean launched;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        TextView view = new TextView(this);
        view.setText("Restart queue diagnostic");
        setContentView(view);
    }
    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus && !launched) {
            launched = true;
            startService(new Intent(this,QueueService.class));
        }
    }
}
