# 蛊仙传 · 安卓联机版（3m 云地址定版）

> 2026-12-03 定版：本包**只更新安卓端地址**，服务端 `/opt/qms` 一行未动。
> 版本契约仍是 `BUILD_ID = 3m`，与线上服务端一致，客户端版本戳不要改。

## 一、唯一封进包的地址

| 用途 | 地址 |
|---|---|
| WebSocket | `ws://8.138.91.66:8787` |
| 页面入口（手机浏览器） | `http://8.138.91.66:8787/client.html` |
| 服务端本机自检 | `curl http://127.0.0.1:8787/health` → `[world] 分线刷新 1-2` |

只换 host：`8787` 端口、根路径、`ws://` 明文协议一律不动。
包内所有 `ws://` 与 `WebSocket(` 相关常量已整段替换，旧域名、内网网卡示例、回环地址、TLS 地址与 443 端口示例全部清除。

**绝对不要封错的**：内网网卡示例地址（启动横幅里的 eth0）、指向手机自己的回环地址、TLS/443/域名（无备案无证书）、旧 DDNS 域名。
文件名是 `自创蛊_算法.js` / `自创蛊_运行时.json`——是「蛊」不是「圈」，写错一个字就全盘搜不到。

## 二、明文开关（必须重新编译 + 重新签名）

`app/src/main/AndroidManifest.xml` 的 `<application>` 已写死：

```xml
android:usesCleartextTraffic="true"
```

`ws://` 是明文，Android 9+ 默认拦截；**只覆盖 assets 不生效**，必须重新 `assembleRelease`（同一套签名密钥）再装新 APK。
GitHub Actions 里已加断言：Manifest 少了这行、client.html 里还残留禁用地址，CI 直接失败。

## 三、地址不是只写死在一处（换机不用求人）

| 层 | 位置 | 作用 |
|---|---|---|
| 运行期（玩家） | 登录页「解 锁 地 址」→ 改 → 自动存 localStorage；「恢复内置地址」回默认 | 换机/换 IP 时自己在 App 里改，不用重新出包 |
| 编译期（打包者） | `gradle.properties` 的 `QM_SERVER_URL` | 新安装 / 点过「恢复内置地址」时的默认值 |
| CI（发布者） | 仓库变量 `vars.QM_SERVER_URL` 或手动触发填 `server_url` | 覆盖 gradle.properties，重编译即生效 |

另外前端会校验编译期注入的地址：只要命中旧域名 / 内网示例 / 回环 / TLS / 443，就自动回退内置 `ws://8.138.91.66:8787`；
玩家本地若存着旧地址，装上新包后也会自动迁移并提示「检测到旧地址，已自动切换到当前公网地址」。

## 四、服务端已定版，本包零改动

- 根目录 `/opt/qms`，入口 `/opt/qms/server/index.js`，pm2 进程名 `qms`；两级目录（`engine.js` 与数据 json 在根，`index.js / ws.js / store.js / client.html` 在 `server/`）。
- 不改 `ROOT = path.resolve(__dirname, '..')`、不平铺、不注释任何 require、零 npm 依赖、`npm install` 不需要。
- 环境变量 `QM_AUTO_WS=1 HOST=0.0.0.0`、防火墙 TCP 8787、systemd + `pm2 save` 都已配好，SSH 窗口可直接关。
- 损坏的 `qingmao.db` 三件套已删，别从本地拷回；`/opt/gxc` 只是旧备份，所有命令只在 `/opt/qms`。
- 本包**不含** `server/` 与完整包，不交付 `青茅山_v3m.zip`；版本戳仍 `3m`，避免前后端版本校验告警。

## 五、发布前顺手做

```bash
node /opt/qms/server/admin.js addcode 你自己的邀请码
```

3m 注册即进，无需审核；管理命令在 `server/admin.js`。客户端登录页邀请码框仍预填公开码，发布后请让玩家填你新加的码，并在服务端停用公开码。

## 六、提前知道的坑

- 1 个月试用机 + 20GB/月流量，公网 IP 到期/释放就没了；把 IP 焊死进包 = 包和这台机绑死，换机用上面三层口子改地址或重新打包重发。
- 约 50ms 全量推快照很吃流量，公测完改「有变化才推」最划算。
- 若操作仍慢半拍，不是网络（固定公网 IPv4 华南3·广州，绕路/长连接被掐都没了），剩下只可能是应用层：20~25s 心跳、收到 intent 立刻单独回执、全量快照改差量推。这三处没改，服务器一行都不用再动。

## 七、验收（只用手机流量）

1. 关 WiFi，浏览器开 `http://8.138.91.66:8787/client.html` 能出页、能注册进游戏；装新 APK（重新编译签名）同样能进。
2. SSH 里 `pm2 logs qms` 看到连接记录 → 收工。
3. 服务端本机 `curl http://127.0.0.1:8787/health` → `[world] 分线刷新 1-2`。

## 八、构建

覆盖本地安卓仓库根 → `git add . && git commit && git push` → Actions 重新编译 + 用同一套签名密钥签名 → 分发新 APK。
`gradle.properties` 里 `QM_APP_VERSION=3m`、`QM_APP_VERSION_CODE=15`（较上一版 +1，便于覆盖安装）。
