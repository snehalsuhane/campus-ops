package in.campusops.mobile;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.webkit.CookieManager;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONObject;

/** A visible local-network listener. No cloud service or password storage. */
public class NotificationService extends Service {
    public static final String PREFS = "mobile_notifications";
    public static final String TEST = "in.campusops.mobile.TEST_NOTIFICATION";
    private static final String CONNECTION = "campusops_connection";
    private static final String UPDATES = "campusops_updates";
    private static final int CONNECTION_ID = 1;
    private ScheduledExecutorService executor;
    private NotificationManager manager;
    private SharedPreferences prefs;
    private volatile String server = "";
    private volatile boolean stopping;
    private String lastStatus = "";

    public static boolean allowed(Context context) {
        return (Build.VERSION.SDK_INT < 33 || context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)
            && context.getSystemService(NotificationManager.class).areNotificationsEnabled();
    }

    @Override public void onCreate() {
        super.onCreate();
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        manager = getSystemService(NotificationManager.class);
        NotificationChannel listener = new NotificationChannel(CONNECTION, "Local network listener", NotificationManager.IMPORTANCE_LOW);
        listener.setDescription("Keeps CampusOps connected to your laptop while the app is closed.");
        listener.setShowBadge(false);
        manager.createNotificationChannel(listener);
        NotificationChannel updates = new NotificationChannel(UPDATES, "Complaints and assignments", NotificationManager.IMPORTANCE_HIGH);
        updates.setDescription("New assignments, repair updates, verification requests, and escalations.");
        updates.enableVibration(true);
        manager.createNotificationChannel(updates);
        Notification initial = connectionNotification("Connecting to your laptop…");
        if (Build.VERSION.SDK_INT >= 29) startForeground(CONNECTION_ID, initial, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
        else startForeground(CONNECTION_ID, initial);
        executor = Executors.newSingleThreadScheduledExecutor();
        executor.scheduleWithFixedDelay(this::pollSafely, 1, 10, TimeUnit.SECONDS);
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        server = prefs.getString("server", "");
        if (!prefs.getBoolean("enabled", true) || server.isEmpty() || !allowed(this)) {
            stopSelf(); return START_NOT_STICKY;
        }
        if (intent != null && TEST.equals(intent.getAction())) {
            executor.schedule(() -> {
                if (!stopping && allowed(this)) postAlert("test", 2, "CampusOps test notification",
                    "Background notifications are working. Your laptop listener is enabled.", "");
            }, 8, TimeUnit.SECONDS);
        }
        return START_STICKY;
    }

    private PendingIntent open(String ref, int requestId) {
        Intent intent = new Intent(this, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (!ref.isEmpty()) intent.putExtra("complaint_ref", ref);
        return PendingIntent.getActivity(this, requestId, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification connectionNotification(String text) {
        Intent stop = new Intent(this, StopNotificationsReceiver.class);
        PendingIntent stopIntent = PendingIntent.getBroadcast(this, 0, stop, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CONNECTION)
            .setSmallIcon(R.drawable.ic_notification).setContentTitle("CampusOps is listening")
            .setContentText(text).setContentIntent(open("", 0)).setOngoing(true)
            .setOnlyAlertOnce(true).setCategory(Notification.CATEGORY_SERVICE)
            .addAction(new Notification.Action.Builder(null, "Stop listening", stopIntent).build()).build();
    }

    private void status(String text) {
        if (stopping) return;
        prefs.edit().putString("status", text).apply();
        if (!lastStatus.equals(text)) {
            lastStatus = text;
            manager.notify(CONNECTION_ID, connectionNotification(text));
        }
    }

    private void postAlert(String tag, int id, String title, String message, String ref) {
        if (stopping || !allowed(this)) return;
        manager.notify(tag, id, new Notification.Builder(this, UPDATES)
            .setSmallIcon(R.drawable.ic_notification).setContentTitle(title).setContentText(message)
            .setStyle(new Notification.BigTextStyle().bigText(message)).setContentIntent(open(ref, id))
            .setAutoCancel(true).setOnlyAlertOnce(true).setCategory(Notification.CATEGORY_EVENT)
            .setVisibility(Notification.VISIBILITY_PRIVATE).build());
    }

    private void pollSafely() {
        if (stopping) return;
        try { poll(); }
        catch (Exception ignored) { status("Laptop unreachable · reconnecting automatically"); }
    }

    private void poll() throws Exception {
        if (!allowed(this) || !prefs.getBoolean("enabled", true)) { stopSelf(); return; }
        String current = server;
        if (current.isEmpty()) return;
        String cookies = CookieManager.getInstance().getCookie(current);
        if (cookies == null || !cookies.contains("sessionid=")) {
            status("Sign in to receive updates"); stopSelf(); return;
        }
        String userKey = "account:" + current;
        long account = prefs.getLong(userKey, 0);
        String cursorKey = "cursor:" + current + ":" + account;
        long cursor = prefs.getLong(cursorKey, -1);
        String query = account > 0 && cursor >= 0 ? "?account_id=" + account + "&after=" + cursor : "";
        HttpURLConnection connection = (HttpURLConnection) new URL(current + "/api/mobile/notifications" + query).openConnection();
        connection.setConnectTimeout(5000); connection.setReadTimeout(5000);
        connection.setInstanceFollowRedirects(false);
        connection.setRequestProperty("Cookie", cookies);
        connection.setRequestProperty("Accept", "application/json");
        try {
            int code = connection.getResponseCode();
            if (code == 401 || code == 403) {
                manager.cancelAll(); status("Session ended · open CampusOps and sign in"); stopSelf(); return;
            }
            if (code != 200) throw new java.io.IOException("Notification connection unavailable");
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            try (InputStream input = connection.getInputStream()) {
                byte[] block = new byte[4096]; int count;
                while ((count = input.read(block)) != -1) {
                    if (data.size() + count > 512 * 1024) throw new java.io.IOException("Notification response too large");
                    data.write(block, 0, count);
                }
            }
            JSONObject response = new JSONObject(data.toString(StandardCharsets.UTF_8.name()));
            long user = response.getLong("user_id");
            if (stopping || !current.equals(server)) return;
            if (account > 0 && account != user) manager.cancelAll();
            JSONArray rows = response.getJSONArray("results");
            for (int i = 0; i < rows.length(); i++) {
                JSONObject row = rows.getJSONObject(i);
                if (!row.getBoolean("read")) {
                    long notificationId = row.getLong("id");
                    String ref = row.optString("complaint_ref", "");
                    String title = ref.isEmpty() ? "CampusOps update" : "CampusOps · " + ref;
                    postAlert(current + ":" + user + ":" + notificationId,
                        (int) (notificationId % (Integer.MAX_VALUE - 10)) + 10,
                        title, row.getString("message"), ref);
                }
            }
            prefs.edit().putLong(userKey, user)
                .putLong("cursor:" + current + ":" + user, response.getLong("cursor")).commit();
            status("Connected · new updates appear here even when the app is closed");
        } finally { connection.disconnect(); }
    }

    @Override public void onDestroy() {
        stopping = true;
        if (executor != null) executor.shutdownNow();
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent intent) { return null; }
}
