package app.passengercount.queuefixture;
import android.app.Service;
import android.content.Intent;
import android.os.IBinder;
import android.os.Process;
import android.util.Log;
/** Passive ordinary started service. No foreground registration or trigger. */
public final class QueueService extends Service {
    @Override public IBinder onBind(Intent intent) { return null; }
    @Override public int onStartCommand(Intent intent,int flags,int startId) {
        Log.i("QueueFixture","START pid="+Process.myPid()+" uid="+Process.myUid()+" nullIntent="+(intent==null));
        return START_STICKY;
    }
}
