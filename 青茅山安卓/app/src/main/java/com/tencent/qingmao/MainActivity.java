package com.tencent.qingmao;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * 青茅山 · 联机版安卓壳。
 *
 * 页面资源来自 assets（client.html + engine.js），用一个只在本地拦截的虚拟域
 * http://qm.local/ 加载；WebSocket 直连 App 内填写的地址（首次默认来自 BuildConfig）。
 * 这样页面与脚本完全离线可用，只有游戏数据走网络。
 */
public class MainActivity extends Activity {

    private static final String HOST = "qm.local";
    private static final String BASE = "http://" + HOST + "/";
    private static final Set<String> ALLOW = new HashSet<>(Arrays.asList("client.html", "engine.js"));

    private WebView web;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0e1114"));
        setContentView(web);
        hideSystemUI();
        // 阶段3a：从顶部下滑呼出系统栏后，回到游戏自动再次收起
        web.setOnSystemUiVisibilityChangeListener(v -> { if (v == 0) hideSystemUI(); });

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);          // 游戏全靠 JS
        s.setDomStorageEnabled(true);          // client.html 用 localStorage 记小地图折叠态
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        // 页面是 http 虚拟域：连 ws:// 内网服不算混合内容；连 wss:// 是安全升级。
        // 两者都放行，避免不同服务器地址下出现「连接错误」却查不出原因。
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setUserAgentString(s.getUserAgentString() + " QingMao/" + BuildConfig.QM_APP_VERSION);

        // 内置默认地址通过 JsInterface 注入页面；App 内可改，改动存 localStorage
        web.addJavascriptInterface(new QmBridge(), "QMApp");
        web.setWebViewClient(new LocalClient());
        web.setWebChromeClient(new WebChromeClient());

        web.loadUrl(BASE + "client.html");
    }

    /** 阶段3a：沉浸式全屏，状态栏与导航栏自动收缩，上滑才临时呼出 */
    private void hideSystemUI() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystemUI();
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override protected void onPause() { if (web != null) web.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); if (web != null) web.onResume(); }
    @Override protected void onDestroy() { if (web != null) web.destroy(); super.onDestroy(); }

    /** 页面同步调用，返回内置默认服务器地址与应用版本（App 内可覆盖） */
    private static final class QmBridge {
        @JavascriptInterface
        public String getServerUrl() { return BuildConfig.QM_SERVER_URL; }
        @JavascriptInterface
        public String getAppVersion() { return BuildConfig.QM_APP_VERSION; }
    }

    private final class LocalClient extends WebViewClient {

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (u == null || !HOST.equals(u.getHost())) return empty(404);
            String p = u.getPath();
            if (p == null || p.isEmpty() || "/".equals(p)) p = "/client.html";
            String name = p.startsWith("/") ? p.substring(1) : p;
            if (name.contains("..") || !ALLOW.contains(name)) return empty(404);
            try {
                InputStream in = getAssets().open(name);
                String mime = name.endsWith(".html") ? "text/html"
                        : name.endsWith(".js") ? "application/javascript"
                        : "application/octet-stream";
                Map<String, String> h = new HashMap<>();
                h.put("Cache-Control", "no-store");
                return new WebResourceResponse(mime, "utf-8", 200, "OK", h, in);
            } catch (IOException e) {
                return empty(404);
            }
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (u == null) return true;
            // 只放行本地虚拟域，禁止页面发起任何其它真实 HTTP 请求
            return !HOST.equals(u.getHost());
        }
    }

    /** 空 404 响应：避免未命中 assets 的请求落到真实网络 */
    private static WebResourceResponse empty(int code) {
        return new WebResourceResponse("text/plain", "utf-8", code,
                code == 200 ? "OK" : "Not Found",
                Collections.<String, String>emptyMap(),
                new ByteArrayInputStream(new byte[0]));
    }
}
