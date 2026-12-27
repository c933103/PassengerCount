package app.pcdiagnostic.target;
import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.os.*;
import android.util.Log;
public final class Target extends Service {
    private static final String TAG="PCMinimalTarget";
    @Override public int onStartCommand(Intent i,int flags,int id) {
        boolean recovering=getSharedPreferences("probe",0).getBoolean("started",false);
        Log.i(TAG,"ENTRY pid="+android.os.Process.myPid()+" recovering="+recovering+" nullIntent="+(i==null)+" flags="+flags);
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("probe","Disposable FGS diagnostic",NotificationManager.IMPORTANCE_LOW));
        try {
            startForeground(1,new Notification.Builder(this,"probe").setSmallIcon(android.R.drawable.ic_menu_info_details)
                .setContentTitle("Disposable location-service diagnostic").setContentText("No location is collected").build(),ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
            Log.i(TAG,"FOREGROUND pid="+android.os.Process.myPid()+" recovering="+recovering);
        } catch (RuntimeException e) {
            Log.e(TAG,"DENIED pid="+android.os.Process.myPid()+" recovering="+recovering,e);
            stopSelf(); return START_NOT_STICKY;
        }
        if(!recovering) {
            if(!getSharedPreferences("probe",0).edit().putBoolean("started",true).commit()) throw new IllegalStateException("marker write failed");
            new Handler(Looper.getMainLooper()).postDelayed(()->{
                Log.i(TAG,"SELF_DEATH pid="+android.os.Process.myPid());
                android.os.Process.killProcess(android.os.Process.myPid());
            },25000);
        }
        return START_STICKY;
    }
    @Override public IBinder onBind(Intent i){return null;}
}
