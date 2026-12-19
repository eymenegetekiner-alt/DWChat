package com.dwchat.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.webkit.JavascriptInterface;
import org.json.JSONObject;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.webkit.WebViewAssetLoader;

/** DWChat'in Android sürümü: assets/index.html'i bir WebView içinde açar. */
public class MainActivity extends Activity {

    private WebView web;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // Sayfa https://appassets.androidplatform.net/assets/index.html adresinden yüklenir,
        // böylece internete (ntfy.sh) normal bir web sitesi gibi bağlanabilir.
        final WebViewAssetLoader yukleyici = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        web = new WebView(this);
        WebSettings ayar = web.getSettings();
        ayar.setJavaScriptEnabled(true);
        ayar.setDomStorageEnabled(true);          // ayarlar ve geçmiş için localStorage
        ayar.setMediaPlaybackRequiresUserGesture(false);
        // https engellenirse http://ntfy.sh'ye geçebilsin
        ayar.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return yukleyici.shouldInterceptRequest(request.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if ("appassets.androidplatform.net".equals(u.getHost())) return false;
                try {   // dış linkleri (ör. güncelleme indirme) tarayıcıda aç
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) { }
                return true;
            }
        });
        web.addJavascriptInterface(new Kopru(this, web), "Android");
        web.setBackgroundColor(0xFF1E1F26);
        setContentView(web);

        if (savedInstanceState != null) {
            web.restoreState(savedInstanceState);
        } else {
            web.loadUrl("https://appassets.androidplatform.net/assets/index.html");
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        web.saveState(outState);
    }

    /** Geri tuşu: önce açık menüyü kapatır, menü yoksa uygulamadan çıkar. */
    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.geriTusu ? window.geriTusu() : false", sonuc -> {
            if (!"true".equals(sonuc)) {
                finish();
            }
        });
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }

    /** Sayfanın çağırabildiği Android özellikleri (titreşim). */
    static class Kopru {
        private final Activity baglam;
        private final WebView web;

        Kopru(Activity baglam, WebView web) {
            this.baglam = baglam;
            this.web = web;
        }

        /**
         * Mesajı ntfy.sh'ye Android'in kendisi gönderir (sayfa içinden gönderim
         * tarayıcı güvenliği yüzünden engelleniyor). Sonuç window.gonderSonuc(id, kod) ile döner.
         */
        /** Bir linki telefonun tarayıcısında açar (ör. yeni APK'yı indirmek için). */
        @JavascriptInterface
        public void ac(final String adres) {
            baglam.runOnUiThread(() -> {
                try {
                    baglam.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(adres)));
                } catch (Exception ignored) { }
            });
        }

        @JavascriptInterface
        public void gonder(final String govde, final String id) {
            new Thread(() -> {
                int kod = postEt("https://ntfy.sh/", govde);
                if (kod <= 0) kod = postEt("http://ntfy.sh/", govde);   // https engelliyse
                final String js = "window.gonderSonuc && window.gonderSonuc(" + JSONObject.quote(id) + "," + kod + ")";
                baglam.runOnUiThread(() -> web.evaluateJavascript(js, null));
            }).start();
        }

        private static int postEt(String adres, String govde) {
            HttpURLConnection c = null;
            try {
                c = (HttpURLConnection) new URL(adres).openConnection();
                c.setRequestMethod("POST");
                c.setConnectTimeout(15000);
                c.setReadTimeout(20000);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                c.setRequestProperty("User-Agent", "DWChat-Android/1.0");
                try (OutputStream o = c.getOutputStream()) {
                    o.write(govde.getBytes(StandardCharsets.UTF_8));
                }
                return c.getResponseCode();
            } catch (Exception e) {
                return 0;
            } finally {
                if (c != null) c.disconnect();
            }
        }

        @JavascriptInterface
        public void titret() {
            Vibrator v = (Vibrator) baglam.getSystemService(Context.VIBRATOR_SERVICE);
            if (v == null) return;
            if (Build.VERSION.SDK_INT >= 26) {
                v.vibrate(VibrationEffect.createWaveform(new long[]{0, 200, 100, 200}, -1));
            } else {
                v.vibrate(new long[]{0, 200, 100, 200}, -1);
            }
        }
    }
}
