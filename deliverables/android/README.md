# CampusOps for Android

`CampusOps-Android.apk` is a locally installable Android app for Android 8.0 or later. It uses the laptop-hosted CampusOps application through Android WebView. There is no hosted service and no database inside the APK; the laptop must remain running and reachable.

## On the laptop

From the project directory:

```bash
bash scripts/start-mobile.sh
```

The command activates the project's `.venv` if needed, applies migrations, loads the existing evaluation configuration without resetting existing records, starts the server on port 8002, and prints candidate laptop network addresses. If port 8002 is already serving CampusOps on `0.0.0.0`, keep that server running instead. Stop any old localhost-only CampusOps server before starting the mobile script.

Connect the phone and laptop to the same Wi-Fi. Alternatively, connect the laptop to the phone's hotspot. Keep the laptop awake and allow incoming connections on TCP port 8002 if prompted by its firewall. Some college/public Wi-Fi networks block communication between devices; use a private Wi-Fi network or your phone hotspot in that case.

## On the Android phone

1. Transfer `CampusOps-Android.apk` to the phone using USB, Quick Share, or your preferred file-transfer method.
2. Open the APK in the phone's Files app. If prompted, allow that app to install unknown apps, then install CampusOps.
3. Open CampusOps. Enter the laptop address printed by the startup script, for example `http://192.168.1.25:8002`, and tap **Connect**. Do not enter `localhost` or `127.0.0.1`; those addresses refer to the phone itself.
4. Sign in with an existing CampusOps evaluation account. Account instructions are in the root README.
5. Use **Server** in the app toolbar whenever the laptop address changes. **Reload** reconnects to the saved address. Android Back closes an open complaint dialog, navigates WebView history, or exits the app.

For the current laptop connection, see `connection.txt`. Network addresses can change, so the startup script remains the source of truth.

Try the address in the phone's Chrome browser first if connection fails. If Chrome cannot reach it, check the running laptop server, firewall, Wi-Fi isolation, and address before retrying the app.

This APK is signed with a local Android debug certificate for direct installation and assessment. It is not a Play Store release. It requests network access, notification permission, and a foreground local-device connection service; existing photos are selected through Android's system file picker. The local connection uses HTTP, so use it on your trusted demonstration network. Server credentials are entered on the existing sign-in screen and are not embedded in the APK.

## Rebuild

Install JDK 17+, Android SDK platform 35, and build-tools 36.0.0. Set `ANDROID_HOME` to your SDK or create the ignored `android/local.properties` containing `sdk.dir=/absolute/path/to/sdk`.

```bash
npm ci --prefix frontend
npm run build --prefix frontend
cd android
./gradlew assembleDebug lintDebug
```

The APK is generated at `android/app/build/outputs/apk/debug/app-debug.apk`. Copy it to this directory after successful checks. The website build stays on the laptop; its updated interface is loaded by the app without rebuilding the APK.

## Verification — 3 December 2026

- Android APK compilation and `lintDebug`: passed.
- APK signature verification: passed (APK Signature Scheme v2).
- Frontend TypeScript check and Vite build: passed; Django system check passed.
- Installed and launched on the Android 16 / API 36 arm64 emulator.
- Connected to the actual local Django app over HTTP using `10.0.2.2:8002`; confirmed the WebView ran in a non-secure browser context and complaint submission still worked with the UUID fallback.
- Signed in using an evaluation account; opened/closed a complaint form using Android Back; opened the native photo picker; submitted a clearly labelled test complaint with an attached test image and displayed the saved complaint.
- Priority filter returned HTTP 200; the authenticated session survived the native Reload action.
- Changed the saved server to an unreachable port, verified the connection-error screen, and restored the valid address. Switching server clears the old login.
- Screenshots are generated under the ignored `test-results/android/` directory.

A physical phone and its Wi-Fi/firewall configuration have not been tested. The supplied package is the local debug build for direct installation, not a store publication.

## Background notifications — version 1.1

Install `CampusOps-Android.apk` (or install it over an earlier version without uninstalling). The package name and signing certificate are unchanged, so the saved laptop address and account session remain available. Accept Android's notification permission when asked after signing in. If a previous permission was denied, open **Alerts → Notification settings** and allow notifications.

After sign-in, **CampusOps is listening** appears as an ongoing system notification. The local listener checks the laptop approximately every 10 seconds, independently of the WebView, and continues when the app is in the background or swiped out of Recents. The laptop's notification worker delivers workflow events to the feed every 2 seconds. Assignment/reassignment, public progress updates, repair verification requests, reopening, critical events, and queued escalations use the existing account-specific notification rules. Private staff notes are not sent to reporters. No new @mention/tagging editor is introduced.

1. Keep the laptop server and notification worker running using `bash scripts/start-mobile.sh`.
2. Install/update the APK, open it, sign in, and allow notifications.
3. Use **Alerts → Enable background notifications** if listening was previously paused.
4. Use **Alerts → Send test alert in 8 seconds**, then press Home. This checks Android notification permission and background display locally; it does not require a new complaint.
5. To test real delivery, sign into the phone as `engineer`. On the laptop sign in as `student` and submit a new Lighting complaint in **Engineering Department 1 (ED1)** (for example, `CSE office, second floor`). Leave the phone app or swipe it away. The phone should show the assignment alert on a reachable, unrestricted local connection. Tap the alert to open that complaint.
6. For screen-off reliability, open **Alerts → Battery / app settings** and allow unrestricted battery/background use for CampusOps. Device makers use different labels; some also provide an Auto-start/background activity switch. Android power saving can otherwise delay local polling.

The listener establishes a baseline when first enabled; it does not replay all historical notifications. Subsequent reconnects resume from a saved per-account cursor and catch up on new unread events. Signing out or changing the server stops the old listener and clears its posted alerts. **Alerts → Stop listening** or **Stop listening** on the ongoing notification pauses it.

This is local-network polling with Android system notifications, not a cloud push service. The phone must still reach the laptop. Force stop, Android's explicit Stop action, and device reboot require reopening the app to resume listening. The app does not bypass Android's power or permission controls.
