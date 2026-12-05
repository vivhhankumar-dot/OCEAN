package ai.ocean.remote;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.speech.RecognizerIntent;
import android.view.View;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.util.ArrayList;
import java.util.Locale;
import android.speech.tts.TextToSpeech;

/** OCEAN phone app: a WebView shell around assets/index.html + a small native bridge (speech, vibrate, Wi-Fi IP). */
public class MainActivity extends Activity {
    private WebView web;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private android.webkit.ValueCallback<android.net.Uri[]> fileCb;
    private static final int REQ_SPEECH = 41, REQ_MIC = 42, REQ_LOCK = 43, REQ_FILE = 44;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Window w = getWindow();
        w.setStatusBarColor(Color.parseColor("#07020F"));
        w.setNavigationBarColor(Color.parseColor("#07020F"));
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#07020F"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient() {
            /** <input type=file> in the Controls tab: send photos / files to the laptop. */
            @Override
            public boolean onShowFileChooser(WebView v, android.webkit.ValueCallback<android.net.Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                try { startActivityForResult(Intent.createChooser(i, "Send to laptop"), REQ_FILE); }
                catch (Exception e) { fileCb = null; return false; }
                return true;
            }
        });
        tts = new TextToSpeech(this, st -> ttsReady = st == TextToSpeech.SUCCESS);
        /* Gallery "Save to phone": hand the file to Android's download manager (lands in Downloads). */
        web.setDownloadListener((url, ua, cd, mime, len) -> {
            try {
                android.app.DownloadManager.Request r = new android.app.DownloadManager.Request(android.net.Uri.parse(url));
                String name = android.webkit.URLUtil.guessFileName(url, cd, mime);
                r.setTitle(name);
                r.setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                r.setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS, "OCEAN/" + name);
                ((android.app.DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE)).enqueue(r);
                web.evaluateJavascript("toast('⬇ Saving to Downloads/OCEAN')", null);
            } catch (Exception e) {
                web.evaluateJavascript("toast('Download failed')", null);
            }
        });
        web.addJavascriptInterface(new Bridge(), "Android");
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
    }

    @Override
    protected void onDestroy() {
        if (tts != null) tts.shutdown();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.onBack && window.onBack()", v -> {
            if (!"true".equals(v)) MainActivity.super.onBackPressed();
        });
    }

    private void startSpeech() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            return;
        }
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "hi-IN");
        i.putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to OCEAN…");
        try { startActivityForResult(i, REQ_SPEECH); }
        catch (Exception e) { js("window.onSpeech && window.onSpeech('', 'no-recognizer')"); }
    }

    /** Fingerprint / face / phone screen-lock before the app opens. */
    @SuppressWarnings("deprecation")
    private void startUnlock() {
        android.app.KeyguardManager km = (android.app.KeyguardManager) getSystemService(Context.KEYGUARD_SERVICE);
        if (km == null || !km.isDeviceSecure()) { unlocked(true, ""); return; }      // phone has no lock at all
        if (Build.VERSION.SDK_INT >= 28) {
            android.hardware.biometrics.BiometricPrompt.Builder bb = new android.hardware.biometrics.BiometricPrompt.Builder(this)
                    .setTitle("Unlock OCEAN").setSubtitle("Use your fingerprint");
            if (Build.VERSION.SDK_INT >= 30) {
                bb.setAllowedAuthenticators(android.hardware.biometrics.BiometricManager.Authenticators.BIOMETRIC_WEAK
                        | android.hardware.biometrics.BiometricManager.Authenticators.DEVICE_CREDENTIAL);
            } else if (Build.VERSION.SDK_INT >= 29) {
                bb.setDeviceCredentialAllowed(true);
            } else {
                bb.setNegativeButton("Use PIN", getMainExecutor(), (d, w) -> credentialFallback(km));
            }
            try {
                bb.build().authenticate(new android.os.CancellationSignal(), getMainExecutor(),
                        new android.hardware.biometrics.BiometricPrompt.AuthenticationCallback() {
                            @Override public void onAuthenticationSucceeded(android.hardware.biometrics.BiometricPrompt.AuthenticationResult r) { unlocked(true, ""); }
                            @Override public void onAuthenticationError(int code, CharSequence msg) { unlocked(false, String.valueOf(msg)); }
                        });
                return;
            } catch (Exception e) { /* fall through */ }
        }
        credentialFallback(km);
    }

    @SuppressWarnings("deprecation")
    private void credentialFallback(android.app.KeyguardManager km) {
        Intent i = km.createConfirmDeviceCredentialIntent("Unlock OCEAN", "Confirm it's you");
        if (i == null) { unlocked(true, ""); return; }
        startActivityForResult(i, REQ_LOCK);
    }

    private void unlocked(boolean ok, String msg) { js("window.onUnlock && window.onUnlock(" + ok + "," + q(msg) + ")"); }

    @Override
    public void onRequestPermissionsResult(int code, String[] p, int[] r) {
        if (code == REQ_MIC && r.length > 0 && r[0] == PackageManager.PERMISSION_GRANTED) startSpeech();
    }

    @Override
    protected void onActivityResult(int code, int res, Intent data) {
        super.onActivityResult(code, res, data);
        if (code == REQ_LOCK) { unlocked(res == RESULT_OK, res == RESULT_OK ? "" : "Cancelled"); return; }
        if (code == REQ_FILE) {
            android.net.Uri[] out = null;
            if (res == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int n = data.getClipData().getItemCount();
                    out = new android.net.Uri[n];
                    for (int k = 0; k < n; k++) out[k] = data.getClipData().getItemAt(k).getUri();
                } else if (data.getData() != null) {
                    out = new android.net.Uri[]{data.getData()};
                }
            }
            if (fileCb != null) fileCb.onReceiveValue(out);
            fileCb = null;
            return;
        }
        if (code != REQ_SPEECH) return;
        String text = "";
        if (res == RESULT_OK && data != null) {
            ArrayList<String> r = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (r != null && !r.isEmpty()) text = r.get(0);
        }
        js("window.onSpeech && window.onSpeech(" + q(text) + ", '')");
    }

    private void js(String code) { runOnUiThread(() -> web.evaluateJavascript(code, null)); }

    private static String q(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", " ") + "\"";
    }

    class Bridge {
        @JavascriptInterface public void unlock() { runOnUiThread(MainActivity.this::startUnlock); }

        @JavascriptInterface public void speech() { runOnUiThread(MainActivity.this::startSpeech); }

        @JavascriptInterface public void vibrate(int ms) {
            Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            if (v == null) return;
            if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(Math.max(5, ms), VibrationEffect.DEFAULT_AMPLITUDE));
            else v.vibrate(ms);
        }

        /** Every local IPv4 of this phone, Wi-Fi first, then hotspot (so pairing also works when the laptop is on
            the phone's own hotspot, where the Wi-Fi client IP is empty). Comma separated. */
        @JavascriptInterface public String wifiIp() {
            ArrayList<String> out = new ArrayList<>();
            try {
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                int ip = wm.getConnectionInfo().getIpAddress();
                if (ip != 0) out.add((ip & 0xff) + "." + ((ip >> 8) & 0xff) + "." + ((ip >> 16) & 0xff) + "." + ((ip >> 24) & 0xff));
            } catch (Exception e) { }
            try {
                for (java.net.NetworkInterface ni : java.util.Collections.list(java.net.NetworkInterface.getNetworkInterfaces())) {
                    if (!ni.isUp() || ni.isLoopback()) continue;
                    String n = ni.getName();
                    if (n.startsWith("rmnet") || n.startsWith("ccmni") || n.startsWith("dummy") || n.startsWith("tun")) continue;
                    for (java.net.InetAddress a : java.util.Collections.list(ni.getInetAddresses())) {
                        if (a instanceof java.net.Inet4Address && a.isSiteLocalAddress()) {
                            String h = a.getHostAddress(); if (!out.contains(h)) out.add(h);
                        }
                    }
                }
            } catch (Exception e) { }
            return String.join(",", out);
        }

        @JavascriptInterface public String device() { return Build.MANUFACTURER + " " + Build.MODEL; }

        /** Copy the laptop's clipboard text onto this phone. */
        @JavascriptInterface public void copy(String text) {
            runOnUiThread(() -> {
                android.content.ClipboardManager cm = (android.content.ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) cm.setPrimaryClip(android.content.ClipData.newPlainText("OCEAN", text == null ? "" : text));
            });
        }

        /** Full-screen laptop view turns the phone sideways. */
        @JavascriptInterface public void landscape(boolean on) {
            runOnUiThread(() -> setRequestedOrientation(on ? android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                    : android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED));
        }

        /** OCEAN speaks her replies on the phone (Android text-to-speech; Hindi or English voice). */
        @JavascriptInterface public boolean say(String text, String lang) {
            if (tts == null || !ttsReady || text == null) return false;
            runOnUiThread(() -> {
                Locale loc = Locale.forLanguageTag(lang == null || lang.isEmpty() ? "en-IN" : lang);
                if (tts.isLanguageAvailable(loc) < 0) loc = new Locale("en", "IN");
                tts.setLanguage(loc);
                tts.setSpeechRate(1.02f);
                tts.setPitch(1.08f);
                tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "ocean");
            });
            return true;
        }

        @JavascriptInterface public void hush() { if (tts != null) tts.stop(); }

        @JavascriptInterface public boolean speaking() { return tts != null && tts.isSpeaking(); }

        /** Keep the phone screen awake while watching the laptop screen. */
        @JavascriptInterface public void keepOn(boolean on) {
            runOnUiThread(() -> {
                if (on) getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                else getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            });
        }
    }
}
