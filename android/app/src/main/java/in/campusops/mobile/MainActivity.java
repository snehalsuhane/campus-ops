package in.campusops.mobile;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;
import java.net.URI;

public class MainActivity extends Activity {
    private static final int PICK_PHOTO = 40;
    private static final int GREEN = Color.rgb(17, 58, 50);
    private WebView web;
    private LinearLayout root;
    private FrameLayout content;
    private View message;
    private ProgressBar progress;
    private String server = "";
    private boolean failed;
    private ValueCallback<Uri[]> photoCallback;
    private final Handler listenerHandler = new Handler(Looper.getMainLooper());
    private String lastBinding;
    private String notificationRef = "";
    private final Runnable listenerSync = new Runnable() {
        @Override public void run() {
            syncListener();
            listenerHandler.postDelayed(this, 2000);
        }
    };

    private int dp(int size) { return Math.round(size * getResources().getDisplayMetrics().density); }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        server = getPreferences(MODE_PRIVATE).getString("server", "");
        notificationRef = getIntent().getStringExtra("complaint_ref");
        if (notificationRef == null) notificationRef = "";
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(GREEN);
        if (Build.VERSION.SDK_INT >= 30) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return insets;
            });
        }
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(16), dp(4), dp(8), dp(4));
        TextView title = new TextView(this);
        title.setText("CampusOps"); title.setTextSize(19); title.setTextColor(Color.WHITE);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        bar.addView(title, new LinearLayout.LayoutParams(0, dp(48), 1));
        title.setGravity(Gravity.CENTER_VERTICAL);
        Button refresh = new Button(this); refresh.setText("Alerts"); refresh.setTextSize(13);
        refresh.setOnClickListener(v -> showAlerts());
        bar.addView(refresh);
        Button settings = new Button(this); settings.setText("Server"); settings.setTextSize(13);
        settings.setContentDescription("Change server address");
        settings.setOnClickListener(v -> showServer()); bar.addView(settings);
        root.addView(bar);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        root.addView(progress, new LinearLayout.LayoutParams(-1, dp(3)));
        content = new FrameLayout(this);
        content.setBackgroundColor(Color.rgb(245, 246, 242));
        root.addView(content, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(true);
        CookieManager.getInstance().setAcceptCookie(true);
        WebView.setWebContentsDebuggingEnabled((getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                if (sameServer(url)) return false;
                if ("http".equals(url.getScheme()) || "https".equals(url.getScheme())) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, url)); }
                    catch (ActivityNotFoundException e) { Toast.makeText(MainActivity.this, "No browser is installed.", Toast.LENGTH_SHORT).show(); }
                }
                return true;
            }
            @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap icon) {
                failed = false; clearMessage(); progress.setVisibility(View.VISIBLE);
            }
            @Override public void onPageFinished(WebView view, String url) {
                progress.setVisibility(View.GONE); CookieManager.getInstance().flush();
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) connectionError();
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
                if (request.isForMainFrame() && response.getStatusCode() >= 400) connectionError();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView view, int value) { progress.setProgress(value); }
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (photoCallback != null) photoCallback.onReceiveValue(null);
                photoCallback = callback;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE); pick.setType("image/*");
                try { startActivityForResult(Intent.createChooser(pick, "Choose complaint photo"), PICK_PHOTO); }
                catch (ActivityNotFoundException e) { photoCallback.onReceiveValue(null); photoCallback = null; }
                return true;
            }
        });
        content.addView(web, new FrameLayout.LayoutParams(-1, -1));
        if (server.isEmpty()) {
            showMessage("Connect to your campus", "Keep your laptop running CampusOps and connect both devices to the same Wi-Fi. Enter the laptop address to get started.", "Set server address", this::showServer);
            showServer();
        } else if (state == null || web.restoreState(state) == null) load();
    }

    private boolean sameServer(Uri url) {
        Uri base = Uri.parse(server);
        return base.getScheme() != null && base.getScheme().equals(url.getScheme())
            && base.getHost() != null && base.getHost().equalsIgnoreCase(url.getHost()) && base.getPort() == url.getPort();
    }

    private void load() {
        failed = false; clearMessage();
        String suffix = notificationRef.isEmpty() ? "/" : "/?complaint=" + Uri.encode(notificationRef);
        notificationRef = "";
        web.loadUrl(server + suffix);
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent); setIntent(intent);
        notificationRef = intent.getStringExtra("complaint_ref");
        if (notificationRef == null) notificationRef = "";
        if (!server.isEmpty()) load();
    }

    private SharedPreferences alerts() { return getSharedPreferences(NotificationService.PREFS, MODE_PRIVATE); }

    private void clearListener() {
        stopService(new Intent(this, NotificationService.class));
        getSystemService(NotificationManager.class).cancelAll();
        lastBinding = null;
    }

    private void syncListener() {
        if (server.isEmpty() || web == null) return;
        String cookies = CookieManager.getInstance().getCookie(server);
        String sessionCookie = "";
        if (cookies != null) for (String cookie : cookies.split(";")) {
            if (cookie.trim().startsWith("sessionid=")) sessionCookie = cookie.trim();
        }
        if (sessionCookie.isEmpty()) {
            if (lastBinding != null && !lastBinding.isEmpty()) clearListener();
            lastBinding = "";
            alerts().edit().putString("status", "Sign in to receive updates").apply();
            return;
        }
        if (!alerts().getBoolean("enabled", true)) return;
        if (!NotificationService.allowed(this)) {
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
                    && !alerts().getBoolean("permission_asked", false)) {
                alerts().edit().putBoolean("permission_asked", true).apply();
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 51);
            }
            return;
        }
        String binding = server + "|" + sessionCookie;
        if (!binding.equals(lastBinding)) {
            clearListener();
            alerts().edit().putString("server", server).apply();
            startForegroundService(new Intent(this, NotificationService.class));
            lastBinding = binding;
        }
    }

    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(code, permissions, results);
        if (code == 51) { lastBinding = null; syncListener(); }
    }

    private void showAlerts() {
        String status = NotificationService.allowed(this) ? alerts().getString("status", "Sign in to receive updates") : "Allow CampusOps notifications in Android settings.";
        String[] choices = {"Enable background notifications", "Send test alert in 8 seconds", "Notification settings", "Battery / app settings", "Stop listening", "Reload workspace"};
        new AlertDialog.Builder(this).setTitle("CampusOps notifications")
            .setItems(choices, (dialog, item) -> {
                if (item == 0) {
                    alerts().edit().putBoolean("enabled", true).putBoolean("permission_asked", false).apply();
                    lastBinding = null; syncListener();
                    if (Build.VERSION.SDK_INT < 33 && !NotificationService.allowed(this))
                        startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
                } else if (item == 1) {
                    if (!NotificationService.allowed(this) || lastBinding == null || lastBinding.isEmpty()
                            || !alerts().getBoolean("enabled", true)) {
                        Toast.makeText(this, "Sign in and enable notifications first.", Toast.LENGTH_LONG).show(); return;
                    }
                    startForegroundService(new Intent(this, NotificationService.class).setAction(NotificationService.TEST));
                    Toast.makeText(this, "Press Home now. A test alert arrives in 8 seconds.", Toast.LENGTH_LONG).show();
                } else if (item == 2) {
                    startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
                } else if (item == 3) {
                    startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
                } else if (item == 4) {
                    alerts().edit().putBoolean("enabled", false).putString("status", "Notifications paused").apply();
                    clearListener();
                } else if (!server.isEmpty()) load();
            }).setNeutralButton("Status", (dialog, which) -> new AlertDialog.Builder(this)
                .setTitle("Notification status").setMessage(status + "\n\nKeep the laptop running on the same Wi-Fi. For screen-off delivery, allow unrestricted battery use in Android app settings.")
                .setPositiveButton("OK", null).show())
            .setNegativeButton("Close", null).show();
    }

    private void showServer() {
        EditText input = new EditText(this);
        input.setSingleLine(true); input.setTextSize(16);
        input.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("http://192.168.1.25:8002"); input.setText(server);
        LinearLayout box = new LinearLayout(this); box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(8), dp(24), dp(8));
        TextView help = new TextView(this); help.setTextSize(15);
        help.setText("Use the address printed by scripts/start-mobile.sh on your laptop. Both devices must be on the same Wi-Fi.\n");
        box.addView(help); box.addView(input);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Laptop server address").setView(box)
            .setNegativeButton("Cancel", null).setPositiveButton("Connect", null).create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String candidate = input.getText().toString().trim();
            if (!candidate.contains("://")) candidate = "http://" + candidate;
            try {
                URI parsed = new URI(candidate);
                if (!("http".equals(parsed.getScheme()) || "https".equals(parsed.getScheme())) || parsed.getHost() == null
                    || parsed.getUserInfo() != null || parsed.getQuery() != null || parsed.getFragment() != null
                    || (parsed.getPath() != null && !parsed.getPath().isEmpty() && !"/".equals(parsed.getPath()))
                    || parsed.getPort() > 65535 || parsed.getPort() == 0) throw new IllegalArgumentException();
                String normalized = candidate.replaceAll("/+$", "");
                if (!server.equals(normalized)) {
                    clearListener();
                    CookieManager.getInstance().removeAllCookies(null);
                    android.webkit.WebStorage.getInstance().deleteAllData();
                    web.clearHistory();
                }
                server = normalized;
                getPreferences(MODE_PRIVATE).edit().putString("server", server).apply();
                dialog.dismiss(); load();
            } catch (Exception e) { input.setError("Enter a server address, for example http://192.168.1.25:8002"); }
        }));
        dialog.show();
    }

    private void clearMessage() { if (message != null) { content.removeView(message); message = null; } }
    private void connectionError() {
        failed = true; progress.setVisibility(View.GONE);
        showMessage("Cannot reach your laptop", "Check that CampusOps is running, both devices share the same Wi-Fi, and the server address is correct.\n\n" + server, "Try again", this::load);
    }
    private void showMessage(String title, String description, String action, Runnable run) {
        clearMessage();
        LinearLayout panel = new LinearLayout(this); panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER); panel.setPadding(dp(28), dp(28), dp(28), dp(28));
        panel.setBackgroundColor(Color.rgb(245, 246, 242));
        TextView heading = new TextView(this); heading.setText(title); heading.setTextSize(25); heading.setTextColor(GREEN); heading.setGravity(Gravity.CENTER);
        panel.addView(heading);
        TextView text = new TextView(this); text.setText(description); text.setTextSize(16); text.setGravity(Gravity.CENTER); text.setPadding(0, dp(18), 0, dp(22)); panel.addView(text);
        Button button = new Button(this); button.setText(action); button.setOnClickListener(v -> run.run()); panel.addView(button);
        message = panel; content.addView(panel, new FrameLayout.LayoutParams(-1, -1));
    }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_PHOTO && photoCallback != null) {
            photoCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data)); photoCallback = null;
        }
    }
    @Override public void onBackPressed() {
        if (failed || server.isEmpty()) { super.onBackPressed(); return; }
        web.evaluateJavascript("(()=>{const d=document.querySelector('dialog[open]');if(d){d.dispatchEvent(new Event('cancel',{cancelable:true}));return true;}return false;})()", handled -> {
            if ("true".equals(handled)) return;
            if (web.canGoBack()) web.goBack(); else super.onBackPressed();
        });
    }
    @Override protected void onSaveInstanceState(Bundle state) { web.saveState(state); super.onSaveInstanceState(state); }
    @Override protected void onResume() {
        super.onResume(); lastBinding = null;
        listenerHandler.removeCallbacks(listenerSync); listenerHandler.post(listenerSync);
    }
    @Override protected void onPause() {
        listenerHandler.removeCallbacks(listenerSync);
        super.onPause(); CookieManager.getInstance().flush();
    }
    @Override protected void onDestroy() {
        listenerHandler.removeCallbacks(listenerSync);
        if (photoCallback != null) photoCallback.onReceiveValue(null);
        web.destroy(); super.onDestroy();
    }
}
