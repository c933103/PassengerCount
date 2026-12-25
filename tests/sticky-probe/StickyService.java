package app.passengercount.stickyprobe;

import android.app.ActivityManager;
import android.app.ForegroundServiceStartNotAllowedException;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.os.IBinder;
import android.os.Process;
import android.util.Log;

/** No app business logic, GPS request, network, journal, worker or user data. */
public abstract class StickyService extends Service {
    protected abstract int serviceType();
    private static final String CHANNEL="probe";
    @Override public IBinder onBind(Intent ignored) { return null; }
    @Override public int onStartCommand(Intent intent,int flags,int id) {
        boolean restart=intent==null;
        ActivityManager am=getSystemService(ActivityManager.class);
        String metadata=" pid="+Process.myPid()+" nullIntent="+restart+
                " restricted="+am.isBackgroundRestricted()+" type="+serviceType();
        Log.i("StickyProbe","ENTER"+metadata);
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(CHANNEL,"Sticky probe",NotificationManager.IMPORTANCE_LOW));
        Notification notification=new Notification.Builder(this,CHANNEL)
                .setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle("Diagnostic foreground service")
                .setOngoing(true).build();
        try {
            startForeground(17,notification,serviceType());
            Log.i("StickyProbe","PROMOTED"+metadata);
            return START_STICKY;
        } catch (ForegroundServiceStartNotAllowedException e) {
            Log.i("StickyProbe","DENIED"+metadata+" exception="+e.getClass().getSimpleName());
            stopSelf(id);
            return START_NOT_STICKY;
        } catch (RuntimeException e) {
            Log.e("StickyProbe","UNEXPECTED"+metadata+" exception="+e.getClass().getSimpleName(),e);
            stopSelf(id);
            return START_NOT_STICKY;
        }
    }
}
