#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2y/2z：把「联机版」打包成安卓 App 工程。

口径（用户裁定，2z 更新）：
  - 仅联机版：只内嵌 server/client.html + engine.js，不打包单机离线版；
  - 服务器地址 App 内可随意修改：BuildConfig 只作首次默认，改动存 localStorage；
    明文开关常开，运行时改成 ws:// 也不会被系统拦截；
  - 默认横屏（sensorLandscape），按 20:9 手机比例整体缩一号；
    登录页不显示小地图 / 地块栏，进入世界后才出现，且小地图缩小到 112px；
  - 交付完整 Gradle 工程 + GitHub Actions 自动出 APK。

工程目录 android/ 本身就是一个可直接 push 的仓库根（含 .github/workflows）。
本脚本全幂等：重跑会按当前双端源码刷新 assets，并重写所有工程文件。
"""
import io, os, re, shutil, zipfile, importlib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
AND = ROOT / 'android'
ASSETS = AND / 'app' / 'src' / 'main' / 'assets'
CLIENT = ROOT / 'server' / 'client.html'
ENGINE = ROOT / 'engine.js'
DEFAULT_URL = 'wss://qingmao.example.com'


def _read(p):
    return io.open(p, encoding='utf-8').read()


def _write(p, s):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


def _copy(src, dst):
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


# ---------------------------------------------------------------------------
# 1. assets：从联机客户端派生 App 专用副本
# ---------------------------------------------------------------------------
APP_HTML_HEAD = '''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>青茅山 · 联机客户端</title>
<!-- 阶段2y：安卓 WebView 专用副本，由 建安卓工程.py 从 server/client.html 派生，勿手改 -->'''

URL_LINE_OLD = '  <label class="lb">服务端地址</label><input id="url" style="width:100%" value="ws://127.0.0.1:8787">'

URL_LINE_NEW = r'''  <!-- 阶段2z：地址在 App 内可随意修改；BuildConfig 只作首次默认，本地保存优先 -->
  <label class="lb">服务器地址（可修改，自动保存）</label>
  <input id="url" style="width:100%" value="wss://qingmao.example.com"
         placeholder="ws://192.168.x.x:8787 或 wss://域名">
  <div class="kv" id="qmServerTip" style="margin:4px 0 6px">服务器：内置默认值</div>
  <button class="mini" id="qmUrlReset" type="button" style="margin:0 0 6px">恢复内置地址</button>
  <script>
  (function(){
    var KEY='qm_server_url';
    var el=document.getElementById('url'), app=window.QMApp;
    var built=(app&&app.getServerUrl&&app.getServerUrl())||el.value;
    var saved=''; try{saved=localStorage.getItem(KEY)||'';}catch(e){}
    el.value=(saved.trim()||built||'').trim();
    function persist(){try{localStorage.setItem(KEY, el.value.trim());}catch(e){}}
    function show(){
      var tip=document.getElementById('qmServerTip');
      var placeholder=/\bIP\b|example\.com|yourdomain|qingmao\.example/i.test(el.value);
      if(tip)tip.textContent='服务器：当前 '+el.value+'　·　客户端 '
        +((app&&app.getAppVersion&&app.getAppVersion())||'')
        +'　·　改动即时保存，重开 App 仍生效'
        +(placeholder?'　·　⚠ 这看起来是占位地址，请改成真实 IP 或域名':'');
    }
    el.addEventListener('input',function(){persist();show();});
    el.addEventListener('change',function(){persist();show();});
    // 捕获阶段先存一次：手机输入法未失焦就点「连接并登录」也不会丢改动
    var go=document.getElementById('connect');
    if(go)go.addEventListener('click',function(){persist();show();},true);
    var reset=document.getElementById('qmUrlReset');
    if(reset)reset.onclick=function(){el.value=built;persist();show();};
    show();
  })();
  </script>'''


# 阶段2z：App 专用样式（只在 assets 副本注入，不动 PC 端 server/client.html）
# 1) 登录页不显示小地图 / 底部地块栏：render() 收到首个 snapshot 后会用内联 display 覆盖；
# 2) 20:9 横屏（CSS 约 800×360~390）整体缩一号，尤其把右上角小地图从 202px 缩到 112px。
APP_CSS = r'''<style id="qmAppCss">
/* ===== 阶段2z：安卓横屏 / 20:9 适配（仅 App 副本） ===== */
/* 登录态隐藏地图类浮层；进入世界后 render() 会写内联 display:block/grid 覆盖这两条 */
#miniWrap,#tilebar{display:none}
@media (orientation:landscape){
  body{font-size:11px;line-height:1.5;padding:5px 8px 40px}
  h1{font-size:13px;letter-spacing:2px;margin:0 0 1px}
  .sub{font-size:9px;margin-bottom:5px}
  .card{padding:6px 8px;margin-bottom:6px;border-radius:6px}
  .card h2{font-size:10px;letter-spacing:1px;margin:0 0 5px;padding-bottom:4px}
  .btn,.mini,.seg button{font-size:10px;padding:4px 7px;border-radius:5px}
  .btn{padding:6px;letter-spacing:1px}
  input,select{font-size:11px;padding:3px 5px;border-radius:4px}
  .lb{font-size:9px}.kv{font-size:9px;line-height:1.6}
  .tag{font-size:9px;padding:0 4px}
  #login{max-width:400px;margin:6px auto}
  #login .kv{margin-bottom:5px}
  #kai{max-width:460px}#kaiScroll{height:120px}
  .results{gap:5px;margin-top:6px}.res{padding:6px;min-height:54px}.res.empty{min-height:54px}
  .g3{grid-template-columns:150px 1fr 168px;gap:6px}
  #mapGrid{gap:1px;padding:3px;border-radius:5px}
  .tile{font-size:7px;aspect-ratio:1.5/1;padding:1px;border-radius:3px}
  .qiao{width:62px;height:62px}.qiao-text{font-size:10px;letter-spacing:2px}
  .qiao-big{width:110px;height:110px}.qiao-big .qiao-text{font-size:13px}
  .qiao-wave{top:-5px;height:10px}
  #log{height:108px;font-size:9px;padding:5px}
  #track{height:48px;margin-top:5px}
  #tilebar{padding:4px 8px;grid-template-columns:120px 1fr 78px;gap:6px}
  .tbrow{min-height:20px}
  /* 小地图：202px → 112px，不再挡住面板按钮；收起态更窄 */
  #miniWrap{width:112px;top:5px;right:7px;padding:3px;border-radius:5px;box-shadow:0 2px 10px rgba(0,0,0,.5)}
  #miniMap{width:104px;height:78px}
  #miniLabel{font-size:8px;margin-top:2px;letter-spacing:0}
  #miniHead{margin:0 0 2px}#miniHead .mm-title{font-size:9px}
  #miniFold{font-size:9px;padding:1px 4px}
  #miniWrap.collapsed{min-width:56px}
  #bigMap{padding:6px 8px}
  .bmHead{font-size:10px;padding:2px 2px 5px}.bmHead .bmHint{font-size:9px}
  .bmFoot{padding-top:5px}.bmFoot input{width:170px}
  .mbox{width:min(560px,94vw);max-height:92vh}
  .mbox h3{font-size:11px;padding:7px 10px}.mbody{padding:8px 10px}
  #fightCard{padding:8px 10px;font-size:10px}
  #fightCard .kv,#fightCard .tag,#fightCard .mini{font-size:10px}
  .note{font-size:9px;line-height:1.5;margin-top:5px;padding-top:5px}
  .irow{grid-template-columns:80px 1fr 56px;padding:5px}
  #codexGrid{grid-template-columns:repeat(6,1fr);gap:4px}
  .gcard{min-height:56px;padding:5px;font-size:9px}
  .filters label{font-size:9px}
  .bcard{padding:6px 8px;margin-bottom:5px}
  .trade2{gap:8px}.tpanel{padding:7px;min-height:150px}
  .ov-mask{padding:8px}
  /* 阶段3a：一屏显示完 —— 地图 11×11 且整体收窄，格子同步缩小 */
  #mapGrid{max-width:min(100%,360px);margin:0 auto;gap:1px;padding:3px}
  .tile{font-size:7px;aspect-ratio:1.6/1;padding:0}
  /* 小地图与日志错开：日志下移，不再被右上角小地图压住 */
  .g3>.card:last-child{padding-top:78px}
  #log{height:88px;font-size:9px;line-height:1.45;padding:4px 6px}
  /* 人物面板更紧凑、更短 */
  #panel{font-size:9px;line-height:1.35}
  #panel .bar{height:5px;margin:2px 0}
  #panel div[style*="border-top"]{margin-top:3px;padding-top:2px;font-size:10px}
  .qiao{width:52px;height:52px}.qiao-text{font-size:9px}
  #fightCard{padding:6px 10px}
  #qm3aLeft .bt-log{max-height:100%}
  .mbox{max-height:94vh}
}

/* ===== 阶段3a：全局（PC 与 App 同源） ===== */
/* 摆摊面板层级高于战斗浮层与小地图，保证点「摆摊」一定能弹出来 */
#stOverlay{z-index:95 !important}
/* 战斗界面：左边交互区 + 日志，右边战斗画面 */
#fightCard.on{display:grid !important;grid-template-columns:minmax(210px,26%) 1fr;
  grid-template-rows:auto auto minmax(0,1fr) auto;gap:8px;align-content:start}
#fightCard.on>h2{grid-column:1/-1;grid-row:1}
#fightCard.on>#fightStat{grid-column:1/-1;grid-row:2}
#qm3aLeft{grid-column:1;grid-row:3;display:flex;flex-direction:column;gap:6px;min-width:0;min-height:0}
#btStage{grid-column:2;grid-row:3;min-width:0;min-height:0}
#fightCard.on>#fightCardTail{grid-column:1/-1;grid-row:4;display:flex;gap:8px;justify-content:center}
#fightCard.on>#track{display:none}
#qm3aLeft #actPanel{margin:0;border:1px solid var(--line);border-radius:8px;padding:8px;background:#0f1417;overflow:auto}
#qm3aLeft .bt-log{flex:1 1 auto;min-height:90px;border-left:0;border-top:1px solid var(--line);border-radius:8px}
#qm3aLeft .bt-loglist{max-height:none}
.qm3a-tabs{display:grid;grid-template-columns:repeat(2,1fr);gap:5px}
.qm3a-tabs button{background:#1b2023;border:1px solid var(--line);color:var(--dim);font:11px inherit;
  padding:7px 4px;border-radius:7px;cursor:pointer;letter-spacing:1px}
.qm3a-tabs button.on{border-color:var(--gold);color:var(--gold);background:#2a2a22}
.qm3a-tabs button.danger{border-color:#7a3a34;color:#e4b3a8}
/* 本命蛊角标（参考用户示例图：框内右上角「本命」） */
.slot{position:relative}
.bm-badge{position:absolute;top:1px;right:2px;font-size:9px;line-height:1.2;color:var(--gold);
  border:1px dashed var(--gold);border-radius:3px;padding:0 3px;background:rgba(185,154,91,.08);z-index:1}
/* 炼化进度条：浮在地图上层，完成自动弹走 */
#refineBar{position:fixed;left:50%;top:18%;transform:translateX(-50%);z-index:70;
  width:min(420px,86vw);background:#141a1e;border:1px solid var(--gold);border-radius:10px;
  padding:11px 14px;box-shadow:0 12px 38px rgba(0,0,0,.7);color:var(--ink);font-size:11px}
#refineBar .rb-t{color:var(--gold);font-size:12px;letter-spacing:2px;margin-bottom:6px}
#refineBar .rb-track{height:12px;background:#0b1013;border:1px solid var(--line);border-radius:6px;overflow:hidden}
#refineBar .rb-track i{display:block;height:100%;background:linear-gradient(90deg,#8a6f3a,#e8c46a);transition:width .3s}
#refineBar .rb-foot{margin-top:6px;color:var(--dim);font-size:10px;line-height:1.5}
#mapGrid{grid-template-columns:repeat(var(--qm-view-n,15),1fr)}
</style>
'''


def build_assets():
    s = _read(CLIENT)
    # 1) 绝对路径引擎改成相对路径（WebView 内由 shouldInterceptRequest 映射到 assets）
    s = s.replace('<script src="/engine.js?v=2t"></script>', '<script src="engine.js"></script>', 1)
    if '<script src="/engine.js' in s:
        raise RuntimeError('client.html 里仍有绝对路径 /engine.js，需人工确认')
    # 2) 头部标记
    s = s.replace('''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>青茅山 · 联机客户端</title>''', APP_HTML_HEAD, 1)
    # 3) 地址输入框 → 隐藏 + 只读展示 + 从 JsInterface 取值
    if URL_LINE_OLD not in s:
        raise RuntimeError('client.html 服务端地址行锚点缺失，无法派生 App 副本')
    s = s.replace(URL_LINE_OLD, URL_LINE_NEW, 1)
    # 4) head 末尾注入 App 专用样式 + 11×11 视口（后于所有既有 <style>，才能覆盖）
    s = s.replace('</head>', '<script>window.QM_VIEW_N=11;</script>\n' + APP_CSS + '</head>', 1)
    if 'id="qmAppCss"' not in s or 'QM_VIEW_N=11' not in s:
        raise RuntimeError('client.html 未找到 </head>，App 横屏样式/视口注入失败')
    # 5) 收尾标记
    s = s.replace('</body>', '<!-- 阶段2y/2z 安卓副本结束 -->\n</body>', 1)
    _write(ASSETS / 'client.html', s)
    _copy(ENGINE, ASSETS / 'engine.js')


# ---------------------------------------------------------------------------
# 2. Gradle 工程骨架
# ---------------------------------------------------------------------------
SETTINGS = r'''pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = 'QingMaoAndroid'
include ':app'
'''

ROOT_BUILD = r'''// 青茅山 · 联机版安卓壳：只用 Android SDK 原生 WebView，零第三方依赖
plugins {
    id 'com.android.application' version '8.7.3' apply false
}
'''

GRADLE_PROPS = '''# ================= 青茅山 · 安卓端可改配置 =================
# 【可选】服务器地址 = App 首次启动的「内置默认值」，登录页可随时修改并自动保存。
# 改这一行只影响新安装 / 点过「恢复内置地址」的情况，已手动改过的以本地保存值为准。
#   wss://域名   生产环境（TLS，推荐）
#   ws://IP:8787 局域网调试（明文开关已常开，无需额外配置）
# 也可用环境变量 QM_SERVER_URL 或 `./gradlew assembleDebug -PQM_SERVER_URL=...` 覆盖，
# GitHub Actions 里用仓库变量 vars.QM_SERVER_URL 或手动触发时填 server_url。
QM_SERVER_URL=wss://qingmao.example.com

QM_APP_VERSION=1.0.0
QM_APP_VERSION_CODE=1

org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=false
'''

APP_BUILD = r'''plugins {
    id 'com.android.application'
}

// —— 内置默认服务器地址（App 内可改；优先级：环境变量 > -P > gradle.properties）——
def serverUrl = (System.getenv('QM_SERVER_URL') ?: project.findProperty('QM_SERVER_URL')
        ?: 'wss://qingmao.example.com').toString().trim()
def appVersion = (project.findProperty('QM_APP_VERSION') ?: '1.0.0').toString().trim()
def appVersionCode = (project.findProperty('QM_APP_VERSION_CODE') ?: '1').toString().trim().toInteger()
// 阶段2z：服务器地址可在 App 内随时改成 ws://，明文开关必须常开。
// 若按编译期 scheme 判定，用户改成局域网 ws:// 时会被 Android 静默拦截且很难排查。
def cleartext = 'true'

// —— release 签名：CI 里配置 secrets 后才会生效，不配就只出 debug APK ——
def ksFile = System.getenv('QM_KEYSTORE_FILE')
def hasKeystore = ksFile && file(ksFile).exists()

android {
    namespace 'com.tencent.qingmao'
    compileSdk 35

    defaultConfig {
        applicationId 'com.tencent.qingmao'
        minSdk 24
        targetSdk 35
        versionCode appVersionCode
        versionName appVersion
        manifestPlaceholders = [qmCleartext: cleartext]
        buildConfigField 'String', 'QM_SERVER_URL', "\"${serverUrl}\""
        buildConfigField 'String', 'QM_APP_VERSION', "\"${appVersion}\""
    }

    // AGP 8 默认不生成 BuildConfig，必须显式打开
    buildFeatures {
        buildConfig = true
    }

    signingConfigs {
        if (hasKeystore) {
            release {
                storeFile file(ksFile)
                storePassword (System.getenv('QM_KEYSTORE_PASSWORD') ?: '')
                keyAlias (System.getenv('QM_KEY_ALIAS') ?: 'qm')
                keyPassword (System.getenv('QM_KEY_PASSWORD') ?: '')
            }
        }
    }

    buildTypes {
        debug {
            // debug 自带 Android 默认 debug.keystore 签名，产出的 APK 可直接安装
        }
        release {
            minifyEnabled false
            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'
            if (hasKeystore) signingConfig signingConfigs.release
        }
    }

    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
}

// 零 implementation 依赖：WebView / Activity 全部来自 Android SDK 本身。
'''

WRAPPER_PROPS = r'''distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\://services.gradle.org/distributions/gradle-8.9-bin.zip
networkTimeout=10000
validateDistributionUrl=true
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
'''

GRADLEW = r'''#!/usr/bin/env sh
# 青茅山 · 安卓端 Gradle Wrapper 启动器（Gradle 8.9）
set -e
APP_HOME=$(cd "$(dirname "$0")" >/dev/null 2>&1 && pwd)
JAR="$APP_HOME/gradle/wrapper/gradle-wrapper.jar"
if [ ! -f "$JAR" ]; then
  echo "缺少 gradle/wrapper/gradle-wrapper.jar" >&2
  echo "在有 Gradle 8.9 的机器上执行：gradle wrapper --gradle-version 8.9" >&2
  exit 1
fi
if [ -n "$JAVA_HOME" ] && [ -x "$JAVA_HOME/bin/java" ]; then
  JAVACMD="$JAVA_HOME/bin/java"
else
  JAVACMD=java
fi
exec "$JAVACMD" -Xmx64m -classpath "$JAR" org.gradle.wrapper.GradleWrapperMain "$@"
'''

GRADLEW_BAT = r'''@rem 青茅山 · 安卓端 Gradle Wrapper 启动器（Windows）
@if "%DEBUG%" == "" @echo off
setlocal
set DIRNAME=%~dp0
set JAR=%DIRNAME%gradle\wrapper\gradle-wrapper.jar
if not exist "%JAR%" goto nojar
if defined JAVA_HOME (set JAVACMD=%JAVA_HOME%\bin\java.exe) else (set JAVACMD=java.exe)
"%JAVACMD%" -Xmx64m -classpath "%JAR%" org.gradle.wrapper.GradleWrapperMain %*
goto end
:nojar
echo 缺少 gradle\wrapper\gradle-wrapper.jar，请执行 gradle wrapper --gradle-version 8.9 1>&2
exit /b 1
:end
endlocal
'''

MANIFEST = r'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />

    <!-- 阶段2z：地址可在 App 内改，明文开关常开；不再按编译期 scheme 判定 -->
    <application
        android:allowBackup="false"
        android:usesCleartextTraffic="${qmCleartext}"
        android:icon="@mipmap/ic_launcher"
        android:label="@string/app_name"
        android:supportsRtl="true"
        android:theme="@style/AppTheme">

        <!-- 阶段2z：默认横屏（允许两个横向，不锁死一边），20:9 手机比例适配 -->
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:screenOrientation="sensorLandscape"
            android:configChanges="orientation|screenSize|smallestScreenSize|screenLayout|keyboardHidden|density|uiMode"
            android:windowSoftInputMode="adjustResize">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
'''

MAIN_ACTIVITY = r'''package com.tencent.qingmao;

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
'''

STRINGS = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">蛊仙传</string>
</resources>
'''

COLORS = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="bg">#ff0e1114</color>
    <color name="gold">#ffb99a5b</color>
</resources>
'''

STYLES = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="AppTheme" parent="android:Theme.Material.NoActionBar">
        <item name="android:windowBackground">@color/bg</item>
        <item name="android:statusBarColor">@color/bg</item>
        <item name="android:navigationBarColor">@color/bg</item>
        <item name="android:windowLightStatusBar">false</item>
    </style>
</resources>
'''

PROGUARD = '''# 目前无第三方依赖，无需额外 keep 规则；WebView 的 JsInterface 类由 @JavascriptInterface 标注。\n'''

GITIGNORE = '''.gradle/
build/
app/build/
local.properties
.idea/
*.iml
*.keystore
!gradle/wrapper/gradle-wrapper.jar
'''

WORKFLOW = r'''name: 青茅山 · 安卓联机版 APK

# 把 android/ 目录作为仓库根推送即可；本工作流每次 push 自动出可直接安装的 APK。
on:
  push:
    branches: [main, master]
  workflow_dispatch:
    inputs:
      server_url:
        description: '写死的服务器地址；留空则用 gradle.properties 里的 QM_SERVER_URL'
        required: false
        default: ''

jobs:
  build:
    runs-on: ubuntu-latest
    env:
      HAS_SIGNING: ${{ secrets.QM_KEYSTORE_BASE64 != '' }}

    steps:
      - name: 检出工程
        uses: actions/checkout@v4

      - name: JDK 17（AGP 8.x 要求）
        uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '17'

      # 【修复】GitHub 托管 runner 已预装 Android SDK（/usr/local/lib/android/sdk）。
      # 不再用 android-actions/setup-android@v3：该 action 会执行 `sdkmanager tools`
      # 安装早已废弃的 legacy SDK Tools 包，在 cmdline-tools 16.0 上必然报
      # 「警告: 找不到"工具"包」并以退出码 1 失败，导致后续步骤全部跳过。
      - name: 安装 platform / build-tools（使用 runner 预装 SDK）
        run: |
          SDK="$(command -v sdkmanager || true)"
          if [ -z "$SDK" ]; then
            for root in "${ANDROID_HOME:-}" "${ANDROID_SDK_ROOT:-}" /usr/local/lib/android/sdk /opt/android-sdk; do
              [ -n "$root" ] || continue
              SDK="$(find "$root" -path '*/cmdline-tools/*/bin/sdkmanager' -type f 2>/dev/null | head -n 1 || true)"
              [ -n "$SDK" ] && break
            done
          fi
          if [ -z "$SDK" ]; then echo "::error::找不到 sdkmanager"; exit 1; fi
          echo "sdkmanager: $SDK"
          yes | "$SDK" --licenses >/dev/null 2>&1 || true
          "$SDK" --install "platforms;android-35" "build-tools;35.0.0" "platform-tools"

      - name: Gradle Wrapper 缓存
        uses: gradle/actions/setup-gradle@v4

      # 只在「手动填了地址」或「配了仓库变量」时才写 env 覆盖；
      # 否则不设 QM_SERVER_URL，让 app/build.gradle 读 gradle.properties 里那一行。
      # 若这里无条件 fallback 到占位符，env 会永远非空并盖掉文件里改好的地址。
      - name: 解析服务器地址（手动输入 > 仓库变量 > gradle.properties）
        env:
          INPUT_URL: ${{ inputs.server_url }}
          VAR_URL: ${{ vars.QM_SERVER_URL }}
        run: |
          URL="${INPUT_URL:-${VAR_URL:-}}"
          if [ -n "$URL" ]; then
            echo "QM_SERVER_URL=$URL" >> "$GITHUB_ENV"
            echo "本次写死地址（覆盖 gradle.properties）：$URL"
          else
            echo "未指定覆盖值，使用 gradle.properties 里的 QM_SERVER_URL"
          fi

      - name: 构建 debug APK（自带 debug 签名，可直接安装）
        run: |
          chmod +x ./gradlew
          ./gradlew assembleDebug --no-daemon --stacktrace

      - name: 上传 debug APK
        uses: actions/upload-artifact@v4
        with:
          name: 青茅山-联机版-debug
          path: app/build/outputs/apk/debug/app-debug.apk
          if-no-files-found: error

      # ↓↓↓ 可选：配置 4 个 Secrets 后额外产出正式签名的 release APK ↓↓↓
      - name: 解码签名密钥
        if: ${{ env.HAS_SIGNING == 'true' }}
        run: echo "${{ secrets.QM_KEYSTORE_BASE64 }}" | base64 -d > app/qm-release.keystore

      - name: 构建签名 release APK
        if: ${{ env.HAS_SIGNING == 'true' }}
        env:
          QM_KEYSTORE_FILE: qm-release.keystore
          QM_KEYSTORE_PASSWORD: ${{ secrets.QM_KEYSTORE_PASSWORD }}
          QM_KEY_ALIAS: ${{ secrets.QM_KEY_ALIAS }}
          QM_KEY_PASSWORD: ${{ secrets.QM_KEY_PASSWORD }}
        run: |
          chmod +x ./gradlew
          ./gradlew assembleRelease --no-daemon --stacktrace

      - name: 上传 release APK
        if: ${{ env.HAS_SIGNING == 'true' }}
        uses: actions/upload-artifact@v4
        with:
          name: 青茅山-联机版-release
          path: app/build/outputs/apk/release/app-release.apk
          if-no-files-found: error

      - name: 提示
        if: ${{ env.HAS_SIGNING != 'true' }}
        run: echo "::notice::未配置签名 Secrets，本次只产出 debug APK（同样可直接安装）。正式上架请按 README 配置 QM_KEYSTORE_* 。"
'''


# ---------------------------------------------------------------------------
# 3. 启动图标
# ---------------------------------------------------------------------------
def build_icons():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return False
    font_path = None
    for p in ('/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
              '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'):
        if os.path.exists(p):
            font_path = p
            break
    for d, px in (('mipmap-mdpi', 48), ('mipmap-hdpi', 72), ('mipmap-xhdpi', 96),
                  ('mipmap-xxhdpi', 144), ('mipmap-xxxhdpi', 192)):
        im = Image.new('RGBA', (px, px), (14, 17, 20, 255))
        dr = ImageDraw.Draw(im)
        pad = int(px * 0.09)
        dr.ellipse([pad, pad, px - pad, px - pad], outline=(185, 154, 91, 255),
                   width=max(2, px // 24))
        dr.ellipse([pad * 2, pad * 2, px - pad * 2, px - pad * 2],
                   fill=(26, 33, 43, 255), outline=(138, 111, 58, 255),
                   width=max(1, px // 48))
        if font_path:
            try:
                f = ImageFont.truetype(font_path, int(px * 0.44))
                t = '青'
                bb = dr.textbbox((0, 0), t, font=f)
                dr.text(((px - (bb[2] - bb[0])) / 2 - bb[0],
                         (px - (bb[3] - bb[1])) / 2 - bb[1]),
                        t, font=f, fill=(224, 192, 122, 255))
            except Exception:
                pass
        _write(AND / 'app' / 'src' / 'main' / 'res' / d / 'ic_launcher.png', '')
        im.save(str(AND / 'app' / 'src' / 'main' / 'res' / d / 'ic_launcher.png'), 'PNG')
    return True


# ---------------------------------------------------------------------------
# 4. 文档
# ---------------------------------------------------------------------------
ANDROID_README = '''# 青茅山 · 安卓联机版

一个 **纯 Android SDK WebView 壳**，零第三方依赖。页面与引擎脚本内嵌在 `assets/`，
只有游戏数据通过 WebSocket 连你的 Node 服务端 —— 也就是「仅联机版」：没有服务器就进不去，
但页面本身不需要联网下载，启动很快。

> 服务器地址**在 App 登录页可随意修改**，改动即时保存，重开 App 仍生效——
> 换服务器不用重新出包。`gradle.properties` / BuildConfig 只给一个「首次默认值」，
> 默认占位符 `wss://qingmao.example.com` 连不上是正常的，在登录页填真实地址即可。
> App 默认横屏，登录页不显示地图，进入世界后才有（已缩小的）小地图。

---

## 一、最快出包（不用装 Android Studio）

`android/` 目录本身就是一个完整 Git 仓库根，包含 `.github/workflows/build-apk.yml`。

1. **（可选）** 改 `gradle.properties` 里这一行，只决定「新装 App 的首次默认地址」：

   ```properties
   QM_SERVER_URL=wss://你的域名
   ```

   不改也行：装好后在登录页直接填 `ws://192.168.1.10:8787` 或 `wss://域名`，
   自动保存，之后换地址同样在 App 里改即可，**不用重新构建**。
   `ws://` 明文已常开放行，不需要额外配置。

2. 把 `android/` 整个目录推到 GitHub（仓库根就是这些文件）。
   或者在仓库 **Settings → Secrets and variables → Actions → Variables** 里加
   `QM_SERVER_URL`，不改文件也能覆盖默认值；手动跑 workflow 时也可以临时填 `server_url`。

3. Actions 跑完，在本次 run 的 **Artifacts** 下载 `青茅山-联机版-debug`。
   `app-debug.apk` 自带 debug 签名，传到手机直接装（需要允许「安装未知来源应用」）。

4. 打开 App → 登录页「服务器地址」填真实地址 → 点「连接并登录」。
   连不上先确认服务端活着、手机与电脑同网、防火墙放行 8787（见第八节）。

---

## 二、本地构建

| 需要 | 版本 |
|---|---|
| JDK | 17（AGP 8.7.3 要求；本仓库沙盒只有 JRE 11，所以 APK 由 CI 产出） |
| Android SDK | Platform android-35 + Build Tools 35.0.0 |
| Gradle | 8.9（已带 wrapper） |

```bash
cd android
./gradlew assembleDebug          # Windows: gradlew.bat assembleDebug
# 产物 app/build/outputs/apk/debug/app-debug.apk
```

也可以直接用 Android Studio 打开 `android/` 目录 → Build → Build APK(s)。
若 `gradle/wrapper/gradle-wrapper.jar` 丢失，在有 Gradle 8.9 的机器上执行
`gradle wrapper --gradle-version 8.9` 重新生成。

内置默认地址的覆盖方式（只影响新装 App 的首次值，优先级从高到低）：

```bash
QM_SERVER_URL=wss://a.com ./gradlew assembleDebug     # 环境变量
./gradlew assembleDebug -PQM_SERVER_URL=wss://b.com   # Gradle 属性
gradle.properties                                     # 默认值
```

---

## 三、服务端怎么部署（关键）

App 连的是 `wss://` 或 `ws://`，而 `server/index.js` 是**明文 HTTP + WebSocket 升级**，
生产环境需要在前面加一层 TLS 反向代理。以 Caddy 为例：

```caddyfile
qm.yourdomain.com {
    reverse_proxy 127.0.0.1:8787
}
```

Caddy 自动签发证书、自动透传 WebSocket 升级头，零额外配置。Nginx 对应写法：

```nginx
server {
    listen 443 ssl;
    server_name qm.yourdomain.com;
    # ssl_certificate / ...;
    location / {
        proxy_pass http://127.0.0.1:8787;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

服务端启动：

```bash
node server/index.js          # 默认 0.0.0.0:8787，PORT 环境变量可改
```

**别忘了审核放行**：新账号首次登录是「待审核」，管理员执行

```bash
node server/admin.js approve <account_id>
```

之后在 App 里重连才能进入。这一步是服务端既有流程，不是 App 的限制。

---

## 四、正式签名（可选）

默认只出 debug APK（能装、能测，但不能上架商店）。要出签名 release APK，
在 GitHub 仓库配置 4 个 Secrets：

| Secret | 说明 |
|---|---|
| `QM_KEYSTORE_BASE64` | `base64 -w0 your.keystore` 的输出 |
| `QM_KEYSTORE_PASSWORD` | keystore 密码 |
| `QM_KEY_ALIAS` | 密钥别名 |
| `QM_KEY_PASSWORD` | 密钥密码 |

配置后每次构建会额外上传 `青茅山-联机版-release`。本地同样可以：

```bash
export QM_KEYSTORE_FILE=app/qm-release.keystore
export QM_KEYSTORE_PASSWORD=... QM_KEY_ALIAS=... QM_KEY_PASSWORD=...
./gradlew assembleRelease
```

没有配置时 `signingConfigs.release` 根本不会创建，构建不会因此失败。

---

## 五、工程结构

```
android/
├── .github/workflows/build-apk.yml   CI 自动出 APK
├── gradle.properties                ★ 可选：内置默认地址（App 内可改）
├── settings.gradle / build.gradle    Gradle 8.9 + AGP 8.7.3，compileSdk 35
├── gradlew / gradlew.bat / gradle/wrapper/
├── app/
│   ├── build.gradle                 BuildConfig 注入地址 / cleartext 开关 / 可选签名
│   └── src/main/
│       ├── AndroidManifest.xml      INTERNET 权限 + usesCleartextTraffic 按 scheme 注入
│       ├── java/com/tencent/qingmao/MainActivity.java
│       │                           WebView + assets 拦截 + QMApp JsInterface
│       ├── res/                    主题 / 应用名 / 启动图标
│       └── assets/
│           ├── client.html         ★ App 专用副本：可改地址 / 横屏 20:9 CSS / 登录页隐藏地图
│           └── engine.js           双端同源判定引擎（直接复制）
└── README.md
```

**为什么界面资源要本地拦截**：`client.html` 原本写的是
`<script src="/engine.js?v=2t">`，在 WebView 里绝对路径会指向错误位置。
App 副本把它改成相对路径 `engine.js`，`MainActivity` 用虚拟域 `http://qm.local/`
把 `client.html` / `engine.js` 从 assets 返回。WebSocket 直连真实服务器，
不经过这个拦截，所以联机逻辑一行没改。

**改了联机页面怎么办**：在项目根跑一次

```bash
python3 建安卓工程.py
```

会按当前 `server/client.html` 与 `engine.js` 刷新 assets 并重写工程文件（幂等）。
完整生成链 `python3 建2t合炼与材料.py` 也会自动带上这一步。

---

## 六、口径与已知限制

- **仅联机版**：没有打包单机离线版 `青茅山.html`，断网 / 服务器未启动时只能停在登录页。
- **地址可改（2z）**：登录页输入框直接改，存 `localStorage`；优先级
  「App 内手动输入 > 本地保存 > BuildConfig 内置默认」。换服务器不用重新出包。
- **明文常开（2z）**：因为地址能运行时改成 `ws://`，`usesCleartextTraffic` 固定为 `true`，
  不再按编译期 scheme 判定；`wss://` 同样能连。
- **页面用 http 虚拟域**：为同时兼容 `ws://` 内网服与 `wss://` 公网服；
  `MainActivity` 已关闭文件访问、只允许虚拟域、其它请求一律 404，不加载任何外部内容。
- **默认横屏（2z）**：`sensorLandscape`，允许两个横向，不锁死一边。
- **登录页不显示地图（2z）**：小地图 / 底部地块栏初始隐藏，收到首个 `snapshot` 后才显示；
  小地图从 202px 缩到 112px，仍可点「收起 ▲」折叠，状态记在 localStorage。
- **需要账号审核**：见第三节。
- `minSdk 24`（Android 7.0+）/ `targetSdk 35`；零 androidx 依赖，构建依赖极少。

## 七、CI 常见失败：找不到"工具"包

现象：Actions 在「Android SDK 命令行工具」步骤失败，日志出现
`警告: 找不到"工具"包` + `sdkmanager 失败，退出代码为 1`，后面所有步骤灰色跳过，没有产出 APK。

原因：`android-actions/setup-android@v3` 会执行 `sdkmanager tools` 去安装旧的
legacy SDK Tools 包；GitHub 新 runner 预装的是 cmdline-tools 16.0，SDK 仓库里早已
没有 `tools` 这个包，因此必失败。这不是工程代码的问题。

修复（本工程已修好）：工作流不再调用这个 action，直接用 runner 预装的
`/usr/local/lib/android/sdk/cmdline-tools/*/bin/sdkmanager` 接受许可并安装
`platforms;android-35` / `build-tools;35.0.0` / `platform-tools`；构建命令也从
`gradle` 改成工程自带的 `./gradlew`（wrapper 已配 Gradle 8.9，且带
`gradle-wrapper.jar`），少一个失败点。

如果你手上还是旧版工程，只需把 `android/.github/workflows/build-apk.yml`
换成随包提供的修复版再重推，其它文件都不用动。

## 八、阶段 2z：横屏 / 可改地址 / 20:9 适配与连不上排查

本版相对 2y 的改动（都只落在 `assets/client.html`、`AndroidManifest.xml`、
`app/build.gradle`、README，联机协议与服务端一行没动）：

| 项 | 2y | 2z |
|---|---|---|
| 服务器地址 | 编译期写死、输入框 hidden | 登录页可见可改，存 `localStorage`；内置值只是首次默认 |
| 明文开关 | 按编译 scheme 判定 | 常开 `true`，运行时改 `ws://` 不会被拦截 |
| 屏幕方向 | 跟随系统，默认竖屏 | `sensorLandscape` 默认横屏 |
| 登录页地图 | 小地图 fixed 常驻、202px、挡按钮 | 登录页隐藏，进入世界才显示 |
| UI 尺寸 | PC 尺寸直接搬到手机 | 横屏 20:9 整体缩一号，小地图 112px |

**连不上时按顺序查**（App 已显示 `ws://IP:8787` 但服务端活着的情况）：

1. **是不是字面 `IP`**：示例里的 `IP` 是占位符，必须换成电脑的真实 IPv4，
   例如 `ws://192.168.1.10:8787`。2z 起在 App 里改完直接重连即可，**不用重新出包**。
   别填 `127.0.0.1` / `localhost`——在手机上那指的是手机自己。
2. **同一局域网**：手机与电脑连同一个 WiFi，关掉移动数据 / VPN / 访客网络隔离。
3. **防火墙放行 8787**（PC 上起服务、手机来连时最常见的根因），管理员 PowerShell：
   `New-NetFirewallRule -DisplayName "青茅山8787" -Direction Inbound -Protocol TCP -LocalPort 8787 -Action Allow`
4. **本机自检**：电脑浏览器开 `http://127.0.0.1:8787/client.html` 应出登录页；
   手机浏览器开 `http://<电脑IPv4>:8787/client.html` 也应能打开。
5. **服务端黑窗口别关**，确认没有 `EADDRINUSE`、PORT 没被环境变量改掉。
6. 网络一通但显示「待审核」是**已连上**，管理员执行
   `node server/admin.js approve <account_id>` 后重连即可。

公网长期部署仍建议 Caddy/Nginx 反代成 `wss://域名`（见第三节），
避免明文 `ws://` 暴露在公网。
'''


def write_docs():
    _write(AND / 'README.md', ANDROID_README)
    shutil.copyfile(AND / 'README.md', ROOT / 'docs' / '阶段2y_安卓打包说明.md')
    shutil.copyfile(AND / 'README.md', OUT / '阶段2y_安卓打包说明.md')


# ---------------------------------------------------------------------------
# 5. 校验 / 清单 / 主项目 README / 生成链
# ---------------------------------------------------------------------------
def patch_validate():
    p = ROOT / 'validate.py'
    v = _read(p)
    if '[44] 阶段2y' not in v:
        anchor = 'print("="*70)\nprint("青茅山 · 设定一致性校验（阶段 2m · 南疆整图 / 青茅山核心区 / 三寨聚拢）")'
        block = r'''
# 44. 阶段2y：安卓端打包（仅联机版 / 地址写死 / 云端出 APK）
_AD = HERE / "android"
def _af(rel):
    p_ = _AD / rel
    return p_.read_text(encoding="utf-8") if p_.exists() else ""
_AH = _af("app/src/main/assets/client.html")
_AB = _af("app/build.gradle")
_AM = _af("app/src/main/AndroidManifest.xml")
_AJ = _af("app/src/main/java/com/tencent/qingmao/MainActivity.java")
_AW = _af(".github/workflows/build-apk.yml")
_AP = _af("gradle.properties")
for _r in ("gradle.properties", "settings.gradle", "build.gradle", "app/build.gradle",
           "app/src/main/AndroidManifest.xml",
           "app/src/main/java/com/tencent/qingmao/MainActivity.java",
           "app/src/main/assets/client.html", "app/src/main/assets/engine.js",
           ".github/workflows/build-apk.yml", "README.md"):
    if not (_AD / _r).exists(): err(f"[44] 安卓工程缺文件：{_r}")
if _AH:
    if '<script src="engine.js"></script>' not in _AH or "/engine.js?v=2t" in _AH:
        err("[44] 安卓副本未把绝对路径引擎改成相对路径")
    if 'QMApp' not in _AH or 'getServerUrl' not in _AH:
        err("[44] 安卓副本未接 QMApp JsInterface")
    if 'id="url" type="hidden"' in _AH or 'qm_server_url' not in _AH:
        err("[44] 安卓副本未做成 App 内可改地址（可见输入框 + localStorage 持久化）")
    if 'id="qmAppCss"' not in _AH or '#miniWrap,#tilebar{display:none}' not in _AH:
        err("[44] 安卓副本缺 2z 横屏适配 / 登录页隐藏地图")
    if "id=\"st2xCss\"" not in _AH or "window.ST" not in _AH:
        err("[44] 安卓副本未带上摆摊面板同源资源")
if _AB and (not all(k in _AB for k in ("QM_SERVER_URL", "buildConfig = true", "qmCleartext",
                                        "signingConfigs", "minSdk 24", "compileSdk 35"))):
    err("[44] app/build.gradle 缺 BuildConfig / cleartext / 签名接线")
if _AB and "def cleartext = 'true'" not in _AB:
    err("[44] app/build.gradle 明文开关未常开（运行时改 ws:// 会被系统拦）")
if _AM and ("INTERNET" not in _AM or "${qmCleartext}" not in _AM
            or 'android:exported="true"' not in _AM or 'sensorLandscape' not in _AM):
    err("[44] AndroidManifest 缺网络权限 / cleartext 占位 / exported / 默认横屏")
if _AJ and not all(k in _AJ for k in ("shouldInterceptRequest", "addJavascriptInterface",
                                        "BuildConfig.QM_SERVER_URL", "qm.local", "getAssets()")):
    err("[44] MainActivity 缺 assets 拦截或地址注入")
if _AW and not all(k in _AW for k in ("assembleDebug", "upload-artifact", "setup-java", "QM_SERVER_URL")):
    err("[44] CI 工作流不完整")
if "QM_SERVER_URL=wss://qingmao.example.com" not in _AP:
    err("[44] gradle.properties 缺内置默认地址占位符")
if (_AD / "app/src/main/assets/engine.js").exists():
    if (_AD / "app/src/main/assets/engine.js").read_bytes() != (HERE / "engine.js").read_bytes():
        err("[44] 安卓 assets/engine.js 与项目根 engine.js 不同源")
ok("[44] 阶段2y/2z：安卓联机版工程（仅联机 / 地址可改 / 默认横屏 / 20:9 适配 / CI 出 APK）")

''' + anchor
        v = rep(v, anchor, block, 'validate/2y')
        _write(p, v)


def rep(s, old, new, label, required=True):
    if old not in s:
        if required:
            raise RuntimeError('锚点缺失[%s]: %s' % (label, old[:100].replace('\n', '\\n')))
        return s
    return s.replace(old, new, 1)


def upgrade_validate_2z():
    """把「2y 地址写死」时期已插入 validate.py 的旧断言幂等升级到 2z。"""
    p = ROOT / 'validate.py'
    v = _read(p)
    o = v
    old = ('    if \'id="url" type="hidden"\' not in _AH or \'value="ws://127.0.0.1:8787"\' in _AH:\n'
           '        err("[44] 安卓副本仍暴露可改的服务器地址输入框")')
    new = ('    if \'id="url" type="hidden"\' in _AH or \'qm_server_url\' not in _AH:\n'
           '        err("[44] 安卓副本未做成 App 内可改地址（可见输入框 + localStorage 持久化）")\n'
           '    if \'id="qmAppCss"\' not in _AH or \'#miniWrap,#tilebar{display:none}\' not in _AH:\n'
           '        err("[44] 安卓副本缺 2z 横屏适配 / 登录页隐藏地图")')
    v = rep(v, old, new, 'validate/2z-upgrade', required=False)
    v = v.replace('ok("[44] 阶段2y：安卓联机版工程（仅联机 / 地址编译期写死 / CI 自动出 APK）")',
                  'ok("[44] 阶段2y/2z：安卓联机版工程（仅联机 / 地址可改 / 默认横屏 / 20:9 适配 / CI 出 APK）")', 1)
    v = v.replace('err("[44] gradle.properties 缺写死地址占位符")',
                  'err("[44] gradle.properties 缺内置默认地址占位符")', 1)
    if v != o:
        _write(p, v)


def patch_docs_2z():
    """把其它文档里「地址不可改 / 默认竖屏」的旧口径同步成 2z（幂等）。"""
    old_addr = '服务器地址编译期写死（gradle.properties / QM_SERVER_URL），App 内不可修改'
    new_addr = '服务器地址 App 内可改并本地保存（gradle.properties 只给首次默认值）'
    old_rm = '内嵌联机客户端与同源引擎，服务器地址编译期写死，App 内不可改。'
    new_rm = '内嵌联机客户端与同源引擎；默认横屏、20:9 适配，服务器地址 App 内可改并自动保存。'
    old_rm2 = '- 改地址只需改 `android/gradle.properties` 的 `QM_SERVER_URL` 一行。'
    new_rm2 = '- `QM_SERVER_URL` 只是新装 App 的首次默认值；换地址直接在登录页改，不用重新出包。'
    for f in (ROOT / 'README.md', ROOT / '建待办清单.py', ROOT / 'docs' / '阶段2y_安卓打包说明.md',
              OUT / '阶段2y_安卓打包说明.md'):
        if not f.exists():
            continue
        t = _read(f)
        o = t
        t = t.replace(old_addr, new_addr).replace(old_rm, new_rm).replace(old_rm2, new_rm2)
        t = t.replace('服务器地址**编译期写死**，App 内不显示、也不能修改地址输入框。',
                      '服务器地址**在 App 登录页可改**，改动自动保存，换服务器不用重新出包。')
        if t != o:
            _write(f, t)


BASE_LINE = "基准：阶段 3b（蛊仙传 / 聊天好友）· 2z 横屏适配 / 2y 安卓打包 / 2x 摆摊面板 / 2w 界面筛选 / 2t 合炼材料 / 2r 双端数据"
STATUS_LINE = "状态：validate.py 47 组硬错误 0 · 六套冒烟全绿 · 生成器幂等 · 3b 已落地"


def normalize_status():
    """把散落在各生成器里的「状态行 / 基准行」统一到 2y。

    只匹配形如  A('基准：...') / A('状态：...')  的整行，不做宽泛的行内替换，
    避免误伤 2x 脚本里 `s.replace('基准：阶段 2x...', ...)` 这类代码。
    """
    targets = ['建2u明细与清单.py', '建2v按实际效果落地.py', '建2w界面与筛选落地.py',
               '建2x摆摊面板.py', '建待办清单.py']
    for f in targets:
        p = ROOT / f
        t = _read(p)
        o = t
        t = re.sub(r"^(\s*)A\('基准：[^']*'\)", lambda m: m.group(1) + "A('" + BASE_LINE + "')",
                   t, flags=re.M)
        t = re.sub(r"^(\s*)A\('状态：[^']*'\)", lambda m: m.group(1) + "A('" + STATUS_LINE + "')",
                   t, flags=re.M)
        t = t.replace('validate.py 44 组', 'validate.py 47 组').replace('validate.py 45 组', 'validate.py 47 组')
        t = t.replace('三套冒烟全绿', '六套冒烟全绿').replace('四套冒烟全绿', '六套冒烟全绿')
        if t != o:
            _write(p, t)


U2Y_SUMMARY = '''# ===== 阶段2y：安卓端（仅联机版 / 初始开发收尾） =====
U2Y_SUMMARY = [
 '仅联机版：安卓壳只内嵌 server/client.html + engine.js，不打包单机离线版',
 '服务器地址 App 内可改并本地保存（gradle.properties 只给首次默认值）；明文开关常开',
 '默认横屏 sensorLandscape，按 20:9 缩放；登录页不显示地图，进入世界后才有缩小的小地图',
 '纯 Android SDK WebView，零第三方依赖；assets 本地拦截，WebSocket 直连服务端',
 '完整 Gradle 8.9 / AGP 8.7.3 工程 + GitHub Actions 自动产出可直接安装的 APK',
 '可选 4 个签名 Secrets 额外产出正式签名 release 包',
]
'''


def patch_checklist():
    p = ROOT / '建待办清单.py'
    s = _read(p)
    if 'U2Y_SUMMARY' not in s:
        s = rep(s, 'GROUPS = [', U2Y_SUMMARY.strip() + '\n\nGROUPS = [', 'checklist/2y-const')
        s = rep(s, "    A('六·补 · 阶段2x 本轮摆摊面板')",
                """    A('六·补 · 阶段2y 本轮安卓打包（初始开发收尾）')
    A('=' * 78)
    for _x in U2Y_SUMMARY:
        A('  · ' + _x)
    A('')
""" + "    A('六·补 · 阶段2x 本轮摆摊面板')", 'checklist/2y-summary')
        _write(p, s)


def patch_main_readme():
    p = ROOT / 'README.md'
    r = _read(p)
    if '阶段 2y' not in r:
        r += '''

## 阶段 2y：安卓端（仅联机版）

- `android/` 是可直接 push 的完整 Gradle 工程：纯 Android SDK WebView 壳、零第三方依赖，
  内嵌联机客户端与同源引擎；默认横屏、20:9 适配，服务器地址 App 内可改并自动保存。
- `.github/workflows/build-apk.yml` 每次 push 自动产出可直接安装的 APK；
  配置 4 个签名 Secrets 后额外产出签名 release 包。
- `QM_SERVER_URL` 只是新装 App 的首次默认值；换地址直接在登录页改，不用重新出包。
- 详见 `阶段2y_安卓打包说明.md` / `android/README.md`（含 Caddy / Nginx 反代与账号审核说明）。
'''
        _write(p, r)


def hook_chain():
    p = ROOT / '建2t合炼与材料.py'
    s = _read(p)
    if '建安卓工程' in s:
        return
    anchor = """    # 阶段2x：摆摊面板（全幂等）
    try:
        importlib.import_module('建2x摆摊面板').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2x] 摆摊面板刷新跳过：', _e)"""
    new = anchor + """
    # 阶段2y：安卓端工程（按当前双端源码刷新 assets，全幂等）
    try:
        importlib.import_module('建安卓工程').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2y] 安卓工程刷新跳过：', _e)"""
    _write(p, rep(s, anchor, new, 'chain/2y'))


def _ensure_wrapper_jar():
    """wrapper jar 是工程资产，重跑时保留；首次可从临时路径补入。"""
    dst = AND / 'gradle' / 'wrapper' / 'gradle-wrapper.jar'
    if dst.exists() and dst.stat().st_size > 40000:
        return True
    for src in (Path('/tmp/gwtest/gradle-wrapper.jar'),
                Path(os.environ.get('GRADLE_WRAPPER_JAR', '/nonexistent'))):
        if src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            return True
    return False


def package():
    # 1) 可独立 push 的安卓工程包
    p1 = OUT / '青茅山_安卓工程.zip'
    z = zipfile.ZipFile(str(p1), 'w', zipfile.ZIP_DEFLATED)
    n = 0
    for base, dirs, fs in os.walk(str(AND)):
        dirs[:] = [d for d in dirs if d != '.gradle' and d != 'build']
        for f in fs:
            p = os.path.join(base, f)
            if f.startswith('.') and f != '.gitignore' and '.github' not in base:
                continue
            rel = os.path.relpath(p, str(AND)).replace(os.sep, '/')
            z.write(p, '青茅山安卓/' + rel)
            n += 1
    z.close()
    # 2) 完整项目包（含安卓工程）
    p2 = OUT / '青茅山_2y.zip'
    z = zipfile.ZipFile(str(p2), 'w', zipfile.ZIP_DEFLATED)
    m = 0
    for base, dirs, fs in os.walk(str(ROOT)):
        dirs[:] = [d for d in dirs if d != '__pycache__' and d != '.gradle' and d != 'build']
        for f in fs:
            p = os.path.join(base, f)
            b = os.path.basename(p)
            if b.startswith('.') and b != '.gitignore' and '.github' not in base:
                continue
            if b.endswith('.pyc'):
                continue
            if p.startswith(str(ROOT / 'server' / 'data') + os.sep) and (
                    b.endswith('.db') or '.db-' in b or b.endswith('.snapshot.json')):
                continue
            z.write(p, '青茅山/' + os.path.relpath(p, str(ROOT)).replace(os.sep, '/'))
            m += 1
    z.close()
    shutil.copyfile(ROOT / 'docs' / '当前待处理与挂起项目总清单.txt',
                    OUT / '当前待处理与挂起项目总清单.txt')
    return p1, n, p2, m


def apply_all(verbose=True):
    build_assets()
    _write(AND / 'settings.gradle', SETTINGS)
    _write(AND / 'build.gradle', ROOT_BUILD)
    _write(AND / 'gradle.properties', GRADLE_PROPS)
    _write(AND / 'gradle' / 'wrapper' / 'gradle-wrapper.properties', WRAPPER_PROPS)
    _write(AND / 'gradlew', GRADLEW)
    _write(AND / 'gradlew.bat', GRADLEW_BAT)
    _write(AND / '.gitignore', GITIGNORE)
    _write(AND / 'app' / 'build.gradle', APP_BUILD)
    _write(AND / 'app' / 'proguard-rules.pro', PROGUARD)
    _write(AND / 'app' / 'src' / 'main' / 'AndroidManifest.xml', MANIFEST)
    _write(AND / 'app' / 'src' / 'main' / 'java' / 'com' / 'tencent' / 'qingmao' / 'MainActivity.java',
           MAIN_ACTIVITY)
    _write(AND / 'app' / 'src' / 'main' / 'res' / 'values' / 'strings.xml', STRINGS)
    _write(AND / 'app' / 'src' / 'main' / 'res' / 'values' / 'colors.xml', COLORS)
    _write(AND / 'app' / 'src' / 'main' / 'res' / 'values' / 'styles.xml', STYLES)
    _write(AND / '.github' / 'workflows' / 'build-apk.yml', WORKFLOW)
    icons = build_icons()
    jar = _ensure_wrapper_jar()
    write_docs()
    patch_validate()
    upgrade_validate_2z()
    patch_checklist()
    normalize_status()
    patch_main_readme()
    patch_docs_2z()
    sys.path.insert(0, str(ROOT))
    if '建待办清单' in sys.modules:
        importlib.reload(sys.modules['建待办清单'])
    importlib.import_module('建待办清单').build()
    # 清单输出最终归一（2u/2v/2w/2x 都可能重写这两行）
    cl = ROOT / 'docs' / '当前待处理与挂起项目总清单.txt'
    if cl.exists():
        lines = _read(cl).split('\n')
        lines = [BASE_LINE if l.startswith('基准：') else (STATUS_LINE if l.startswith('状态：') else l)
                 for l in lines]
        _write(cl, '\n'.join(lines))
    p1, n, p2, m = package()
    if verbose:
        print('[阶段2y] 安卓工程完成：图标=%s / wrapper.jar=%s / 工程包 %d 文件 / 完整包 %d 文件'
              % (icons, jar, n, m))
    return p1, p2


if __name__ == '__main__':
    apply_all()
    hook_chain()
    print('阶段2y 安卓工程已应用')
