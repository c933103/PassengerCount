package app.passengercount.stickyprobe;
import android.content.pm.ServiceInfo;
public final class DataStickyService extends StickyService {
    @Override protected int serviceType() {return ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC;}
}
