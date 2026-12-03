package in.campusops.mobile;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class StopNotificationsReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        context.getSharedPreferences(NotificationService.PREFS, Context.MODE_PRIVATE).edit()
            .putBoolean("enabled", false).putString("status", "Notifications paused").apply();
        context.stopService(new Intent(context, NotificationService.class));
    }
}
