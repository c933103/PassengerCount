package app.passengercount.stickyhelper;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;
import android.os.Process;
import android.util.Log;
public final class HelperService extends Service {
    @Override public IBinder onBind(Intent ignored) {return null;}
    @Override public int onStartCommand(Intent intent,int flags,int id) {
        // Prepare only a cached helper process. No foreground state or binding
        // is created by this diagnostic preparation.
        if (intent!=null && "PREWARM".equals(intent.getAction())) {
            Log.i("StickyHelper","HELPER PREWARM pid="+Process.myPid());
            stopSelf(id);
            return START_NOT_STICKY;
        }
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("probe","Independent helper",NotificationManager.IMPORTANCE_LOW));
        startForeground(18,new Notification.Builder(this,"probe").setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("Independent diagnostic helper").build(),ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        Log.i("StickyHelper","HELPER "+(intent==null?"null":intent.getAction())+" pid="+Process.myPid());
        return START_NOT_STICKY;
    }
}
