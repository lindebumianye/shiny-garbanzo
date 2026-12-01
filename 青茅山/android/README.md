# 青茅山 · 安卓联机版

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
