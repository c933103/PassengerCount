package app.pcdiagnostic.helper;
import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.os.*;
import android.util.Log;
public final class Helper extends Service {
    static final String TAG="PCMinimalHelper";
    @Override public int onStartCommand(Intent i,int flags,int id){
        String mode=i==null?"":i.getAction();
        if(!"preseed".equals(mode)&&!"trigger".equals(mode)){stopSelf(id);return START_NOT_STICKY;}
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("probe","Disposable independent probe",NotificationManager.IMPORTANCE_LOW));
        Log.i(TAG,"ENTRY mode="+mode+" pid="+android.os.Process.myPid());
        startForeground(2,new Notification.Builder(this,"probe").setSmallIcon(android.R.drawable.ic_menu_info_details)
          .setContentTitle("Independent service diagnostic").setContentText("No production data").build(),ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        Log.i(TAG,"FOREGROUND mode="+mode+" pid="+android.os.Process.myPid());
        new Handler(Looper.getMainLooper()).postDelayed(()->{
          if(stopSelfResult(id)) stopForeground(STOP_FOREGROUND_REMOVE);
        },"preseed".equals(mode)?60000:8000);
        return START_NOT_STICKY;
    }
    @Override public IBinder onBind(Intent i){return null;}
}
