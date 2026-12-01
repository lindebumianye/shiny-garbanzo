# 青茅山 · 权威服务端

> 第九轮主交付。**零 npm 依赖**：`node:http` 自实现 WebSocket 帧 + Node 内置 `node:sqlite`。
> 环境要求 **Node ≥ 22.5**（本机实测 v24.21.0）。不用 `npm install`。

---

## 一、启动

```bash
cd 青茅山
node server/index.js          # 或 npm start
```

```
联机客户端  http://127.0.0.1:8787/client.html
单机原型    http://127.0.0.1:8787/青茅山.html
审核放行    node server/admin.js approve <account_id>
真实冒烟    node server/smoke.js     （或 npm run smoke）
单机冒烟    node server/smoke-offline.js
```

自定义：`PORT=9000 DB=/path/to/qingmao.db node server/index.js`。

### 账号审核（最小方案：邀请码白名单 + 人工放行）

1. 邀请码在 `server/codes.json`（默认 `QINGMAO-2026 / GUYUE-OPEN / TEST-ONLY`）。
2. 客户端发 `hello` → 邀请码无效直接拒绝；有效则建 `pending` 账号，回「待人工审核」。
3. 管理员：`node server/admin.js list` → `node server/admin.js approve <account_id>`。
4. 放行后**刷新客户端重连**即可进入（服务端会即时把在线连接升级并推快照）。
5. `addcode <码>` / `audit [n]` / `codes` / `flush` 均可用；管理端点只监听 **127.0.0.1**，静态目录屏蔽 `codes.json` / `data/` / `.db` / 快照文件。

### 持久化双后端（自动探测）

| 模式 | 条件 | 行为 |
|---|---|---|
| **A · SQLite 文件** | 文件系统支持 SQLite 锁 | `qingmao.db` + WAL，原生持久化 |
| **B · 内存 SQLite + 原子快照** | 某些沙盒/网络盘报 `disk I/O error`（本机即如此） | 运行时仍是真实 SQLite 表与 SQL；每 3 秒 / 退出时把全库导出成 `<db>.snapshot.json`（先写 `.tmp` 再 `rename`），启动时自动恢复 |

两种模式对上层 API 完全一致，不需要改配置。启动日志会打印当前模式。

---

## 一·补 · Windows 最容易踩的坑（路径多一层）

zip 里**顶层目录就是 `青茅山/`**。如果用 Windows 自带「解压到 青茅山_地基包」，
实际结构会是：

```
D:\rpg\青茅山_地基包\          ← 你在这里敲命令会报 Cannot find module
  └─ 青茅山\                    ← 真正的工程目录，server\ 在它里面
       ├─ server\index.js
       ├─ server\admin.js
       ├─ 启动服务端.bat
       └─ 审核放行.bat
```

所以审核命令要么先 `cd 青茅山`，要么直接给绝对路径（admin.js 不依赖当前目录）：

```powershell
cd "D:\rpg\青茅山_地基包\青茅山"
node server/admin.js approve player1
```

或者**完全绕开命令行** —— 服务端在线时，浏览器直接打开：

```
http://127.0.0.1:8787/admin/approve?id=player1
```

看到 `{"ok":true,...}` 就是放行成功，**回登录页刷新重连**即可（pending 时还没创角，必须重连一次）。
管理端点只认 127.0.0.1，只能在本机开，这是故意的。

**最省事**：进到 `青茅山\` 那一层，双击 `启动服务端.bat` → 双击 `审核放行.bat` 输入 account_id。
两个 bat 都用 `%~dp0` 自定位，从哪层打开都不会找错目录。

> 判断服务端到底起没起：登录页能弹出「账号待人工审核，请联系管理员放行」，
> 就说明**服务端在线、邀请码正确、账号已建**，只差审核这一步，不用重启服务。

## 二、目录

```
青茅山/
  engine.js                  # 无 DOM 权威判定引擎（前端 + 服务端共用，单一口径来源）
  青茅山.html                 # 单机原型（双击可玩；本轮确定更新点同步落地）
  地图.json / 蛊虫图鉴.json / 图鉴数据.js
  package.json
  server/
    index.js                 # 主入口：静态服务 / WS / 审核 / 单锁命令队列 / 权威时钟 / 意图裁决 / 快照广播
    ws.js                    # 零依赖 RFC6455 服务端（握手·变长帧·掩码·续帧·ping-pong）
    store.js                 # SQLite 双后端：accounts/players/world/once/audit/trades
    admin.js                 # 审核运维 CLI（走服务端管理端点）
    codes.json               # 邀请码白名单
    client.html              # 联机客户端：只发意图、渲染服务端快照
    smoke.js                 # 真实联机冒烟（自写 WS 客户端帧，拉起临时服务端）
    smoke-offline.js         # 单机原型冒烟（vm 里跑主入口，26 项断言）
  启动服务端.bat / 审核放行.bat   # Windows 一键启动与审核（放在 青茅山/ 里）
    data/                    # 运行期生成：数据库与原子快照
```

---

## 三、架构

**客户端只发意图，服务端裁决并广播快照。** 前端不再自行算概率、经验、货币、战斗与时钟。

- **单线程命令队列**：`enqueue → setImmediate drain`，串行处理，无并发写。
- **三层 scope**：`player`（背包/元石/功绩/寿元/天赋/经验/buff/冷却/战斗）、`world`（时钟/商店/月相/日期）、`tile`（同格玩家与 NPC）。新增 **玩家内存缓存**，命令队列与世界时钟共享同一对象，SQLite 只作持久化。
- **幂等**：`once` 表 + `event_id`；重复意图直接丢弃并回 error。
- **随机数**：野猪 25%/40%、8 次保底、20% 掉落、商店刷新抽样全部走服务端 `crypto` RNG，客户端不可信。
- **权威时钟**：1 秒 tick 推进 `worldDays`；挂机只减寿元与已接任务时限；50ms tick 推进战斗；200ms tick 推进寻路逐格移动。
- **审计**：`audit` 表记录每条意图与结果，可按 event_id 复盘。

### 客户端意图表

| 意图 | 参数 | 服务端裁决 |
|---|---|---|
| `hello` | `account_id, code, nick, gender, birth` | 邀请码 / 审核态 / 创角 / 顶号 |
| `kaiqiao_hold` | `on:bool` | 按住由服务端按 0.2 秒 / 步推进；松手只暂停 |
| `kaiqiao_pick` | `index` | 三次走完**只选一个**，不提供重刷 |
| `move_path` | `r,c` | BFS 四邻合法性、逐格推进、野猪冷却/保底、障碍 1 秒提示 |
| `shop_trade` | `mode,item,qty` | 元石账本；**蛊可以出售** |
| `drink` | — | 青竹酒：伤害 +5%、战斗速度 −5，1 游戏天 |
| `inn_rest` / `inn_news` | — | 客栈：回满血 / 消息钩子（内容留空） |
| `use_stone` | — | 2% / 2 天 / 上限 99 / 97~99 禁用 |
| `battle_start` | `kind` | 建战斗、青竹酒速度修正 |
| `battle_action` | `seq,attack,rest` | 蛊顺序 / 真元 / 潮湿 / 冷却 / 普攻 / 调息 |
| `accept_task` / `redeem_merit` | `index` | 悬赏倒计时 / world 级功绩商店 4·12·32 |
| `codex_query` | `zhuan[],schools[]` | 多选筛选 + 从一转开始排序 + 5 列 |
| `trade_offer` / `trade_confirm` | `to,give,want` / `trade_id,accept` | 同格校验、二次拥有量校验、原子换手 |
| `leave_village` | — | 二转门槛、载入对应寨地图 |
| `rebirth` | `confirm:true` | **必须带确认**，否则拒绝 |

### 服务端下行消息

`hello_ack` / `snapshot`（player+world+tile+cfg）/ `codex` / `trade_offer` / `toast` / `notice` / `error` / `pong`。

---

## 四、本轮确定更新点的落点

| 更新点 | 服务端 | 单机原型 | 联机客户端 |
|---|---|---|---|
| 蛊可以出售 | `shop_trade` 出售分支支持蛊虫袋 | 已支持，口径锁定 | 出售列表含蛊虫袋 |
| 速度系数作废 | `engine.js` 不含任何资质速度系数 | 口径/字典改写 | — |
| 三次开窍只能选一个、不重刷 | `KAI_REBRUSH=false`，无重刷意图 | 删「重来三次」按钮 | 无重刷按钮 |
| 转世需要确认 | 不带 `confirm` 回 error | 二次确认弹窗 | 二次确认弹窗 |
| 昏迷改 0.5 游戏天 | `koUntil = worldDays + 0.5`，世界时钟驱醒 | 同口径 | 快照 `koLeftDays` |
| Q11 到期按建议 | 冻结实体 / 强制结束战斗 / 清寻路 / 踢入转世 | 同口径 | 「寿元已尽」弹窗 |
| 酒肆卖青竹酒 | `shop_trade` + `drink` + `damageMul` | 酒肆地块按钮 | 酒肆弹窗 |
| 客栈打听消息/回血 | `inn_news` / `inn_rest` | 客栈地块按钮 | 客栈两个按钮 |
| 瀑布 / 花酒传承先不确定 | 保持挂起 | 保持挂起 | 保持挂起 |
| 玩家面板图鉴按钮 | `codex_query` | 新增按钮 → 弹窗 | 新增按钮 → 弹窗 |
| 图鉴：一转起 / 每排 5 / 转+流派多选 | `codexSorted` / `codexFilter` / `CODEX_COLUMNS=5` | 同口径 | 同口径 |

---

## 五、验收

```bash
node server/smoke.js
```

会自行拉起临时端口 8799 + 临时库，用自写 WS 客户端跑 **29 项断言**：
权威日期与月相 / 持久化载入 / 同格玩家互见 / 第九轮口径下发 / 未审核拦截与 `/admin/approve` 放行 /
图鉴 5 列 + 多选转数与流派 + 一转优先排序 / `event_id` 幂等 / 青竹酒 buff / 蛊出售 /
同格交易原子换手 / 转世二次确认 / 障碍 1 秒提示 / BFS 寻路 / 服务端推进到行动面板 / 真元消耗 /
昏迷 0.5 游戏天 / 审计表。跑完自动清理临时库与快照。

本机实测：`ALL_OK — 服务端联机闭环全部通过`。

另外 `node server/smoke-offline.js` 跑单机原型 26 项断言；`python3 ../validate.py` 把口径档 / 字典 /
内容包 / 地图 / 图鉴 / 主入口 / 引擎 / 服务端一起校验（14 组，硬错误 0）。

---

## 六、已知限制与下一步

- **单进程**：不做分布式、不做多房间分片；`online` 表全服一份。适合小范围联机验证。
- **同格面对面交易**已做，摆摊 / 邮件 / 税收留接口未实装。功绩、任务物品不可交易；蛊与元石可交易。
- **审核**是最小方案（邀请码 + 人工放行），还没有注册 / 找回 / 封禁 / 限流。
- **快照每秒全推**，人多了要改成「变更推送 + 位压缩」。
- 图鉴仍有 175 条流派留空标「待校订」；除三寨本命蛊外，其余蛊虫技能数据未补，战斗里不可选。
- 下一步建议：① 把单机原型的判定也切到 `engine.js`（消除最后一份重复口径）；② 三寨流派落进关卡怪 / 悬赏 / 蛊方；③ 挂起的五个地块里先做「家主阁 = 寨务」；④ 补 20~30 条常用蛊的技能数据。

## 第十轮

- `codex_query` 支持 `kind`：蛊虫 / 材料 / 机制；材料筛选由引擎 `materialFilter` 裁决，机制词条只读登记。
- 新增 `clan_stipend` 意图：家主阁族俸，每游戏月一次，判定走 `engine.clanStipend`，客户端只发意图。
- 客户端图鉴三标签与单机原型同口径。`node server/smoke.js` 覆盖材料/机制/族俸，`node server/smoke-offline.js` 覆盖单机原型收归。

## 第十一轮

- `worldTick` 遍历在线 + 全库账号：`idle = !online.has(id)`（离线才挂机），离线仍按挂机减半推进。
- `move_path` 用 `E.findPathSafe` 带权绕开危险格；空白格拒绝寻路；战斗期间禁止移动。
- 逐格推进用 `E.encounter(from, to, ...)`，仅危险→危险按目的格概率判定。
- 胜利经验 `E.winExpOf`、空窍槽位 `E.qiaoSlots`、每日 `E.dailyRecover`、超时 `E.taskPenalty` 全走引擎。
- 客户端战斗界面全屏覆盖，开窍纵向推进，机制页不收录蛊虫。

## 第十二轮

- 交易新增 `trade_update`（背包放入，未锁定可改）、`trade_lock`（各自锁定）、`trade_cancel`（整单作废）；
  会话状态存 `trades.payload`（a/b 各自 give + locked），**双方都锁定**才由 `tradeSettle` 原子换手。
  成交前二次校验双方拥有量；`trade_confirm` 保留为旧客户端兼容。
- 服务端下推 `trade_state`（含对方 locked，客户端据此让右侧按钮亮起）与 `trade_done`。
- 客户端改为左右双面板 + 背包选择器 + 双侧锁定按钮；商铺购买列表排除 `wineOnly` 物品。
- `shop_trade` 对 `仅酒肆` 物品校验地块，青竹酒只有酒肆可买。

## 第十三轮

- 新增 `level_up`（手动一阶）、`equip_set`（空窍装备校验/保存）、`spar_offer` / `spar_accept` / `spar_decline`（切磋会话与裁定）。
- `trade_lock` 改为 toggle：再次点击取消锁定；`trade_update` 在取消锁定后重新可改。
- 快照下发 `equipped` / `canLevel` / `levelManual` / `qiaoSlots` / `cfg.guSkills`；`battle_action` 只认 `equipped`。
- 移除 `worldTick` 与 `finishBattle` 里的自动升级循环；经验只累计。
- 客户端新增空窍面板、背包选装备、手动进阶按钮、切磋请求/结果、月相标签精简。

## 第十四轮

- `Q99`：引擎新增 `addExp`（经验封顶）；`finishBattle` / `worldTick` / 单机双端全部封顶。
- `Q100`：切磋改为共享战斗会话 `sparFights` + `spar_action` 意图，50ms 推进 ATB，
  `endSpar` 恢复双方气血/真元、不给奖励；`sparScore` 一次性裁定已删除。
- `Q103`：`tradeProblem` 与出售分支拒绝已装备蛊虫；快照下发 `spar` 视图与 `equipped`。
- 新增 `player_info` 意图（点其他玩家先取人物面板）；客户端 `showPlayerPanel` / `renderSpar`。
- `CFG.TALENT_DAILY` 更正为 0.8/1.2/1.6/2%，元石不变；新增开窍光点暂定数值并下发。

## 第十五轮

- 新增 `spar_surrender` 意图：切磋中任一方随时认输，对方获胜、会话清理；`endSpar` 支持认输文案。
- `player_info` 精简为只回传转数与阶数（Q109）。
- 下发 `kaiDotAdvancePerStep / kaiDotAdvanceMax`，客户端光点与视线同步前移。
- 开窍场景恢复暗河 / 月兰花海，暗层用 mask 在视线扇形处挖空；图鉴筛选横排、机制页隐藏筛选。

## 阶段 0（口径定稿，服务端零改动）

- 详见 `区域契约.md` §3 判定矩阵：阶段 1 需删除 `tilePlayers()` / `trade_offer` /
  `spar_offer` / `player_info` 的 `village ===` 过滤；`redeem_merit` 取表与扣款改按
  `currentFaction`；`accept_task` 写 `task.faction`；胜利结算与超时罚金加归属校验；
  `clan_stipend` 加 `p.village === currentFaction` 与家主阁位置校验；
  `leave_village` 语义改为 `pass_gate`（二转 + 寨门 + 走出到外侧相邻格）。
- 快照 `villageGrid` 全图下发改为**视口切片**；AOI / chunk 广播留阶段 2。
- 本轮**未改任何服务端代码**，冒烟回归零变化。

## 阶段 1b（服务端）

- `advancePaths` 撤销「野外不刷怪」：全图统一 `E.encounter(from, tile, ...)`，
  Q37 目的格判定 / 3 次冷却 / 8 次保底不变；障碍提示补「山岩」。
- 地图尺寸由 `engine.js` 的 `WORLD` 段驱动（78×103），`viewportOf` 仍只下发 15×15，
  **服务端无需为扩图改广播逻辑**；`passableWorld` 已排除 `山岩`。
- 旧存档迁移本轮按用户要求**不处理**（已知：旧 `global` 档坐标会错位）。

## 阶段 1c（服务端 / 客户端）

- 账号与角色档 `server/data` 已清空；保留 `codes.json`。清档脚本 `清空存档.bat/.sh`
  与 `/data/`、`.db`、`.snapshot.json` 一起被静态服务 403 挡住。
- 静态响应继续 `Cache-Control: no-store`；`client.html` 引 `/engine.js?v=1e`（阶段 1c 为 `?v=1c`、1d 为 `?v=1d`）。
- 客户端开窍大典与本地同构并新增 rAF 动画循环；服务端判定逻辑**一行未改**（仍只发快照）。

## 阶段 1d（客户端渲染层）

- `client.html` 的 `onMsg` snapshot 分支消费顶层 `viewport` 并挂到 `me.viewport`；
  `renderMap()` 增加 `E.viewportOf(tile.r,tile.c)` 兜底。版本戳 `?v=1d`。
- **服务端无改动**。新增 `node server/smoke-render.js`（vm 加载 client.html、模拟 WebSocket 收快照、
  验证 225 格渲染）；与 `smoke.js`（协议层）、`smoke-offline.js`（单机原型）三者互补。

## 阶段 1e（账号 / 昵称）

- `store.js` 新增 `nicks` 表与 `nickOwner / nickClaim / nickRelease / nickList /
  deleteAccount / purgeAccounts`，纳入 `TABLES`（快照后端自动带上）。
- `index.js` 的 `hello` 在审核通过后做昵称唯一校验（新档用本次 nick、老档用存档 nick），
  冲突发 `error` 并写审计 `nick_taken`；管理端新增 `/admin/del`、`/admin/purge`、`/admin/rename`，
  `/admin/list` 返回昵称注册表。
- CLI：`node server/admin.js list | del <id> | purge --yes | rename <id> <nick>`。
  根目录另有 `删除账号.bat` / `.sh` 交互脚本，静态服务 403 不对外。
- 客户端 `?v=1e`；数值判定与地图一行未改。

## 阶段 1f（运维脚本）

- 根目录 5 个 bat 统一改 GBK + CRLF、去掉 `chcp 65001`，修「双击闪一下就退出」。
- `admin.js` 的 catch 识别 ECONNREFUSED / 超时，追加「先启动服务端」指引。
- 清理 2 个分模块 HTML 与 3 个 `.sh`；`validate.py` 第 11/23/25 组相应改为可选校验。
- 服务端运行逻辑一行未改。

## 阶段 2a（地图 / 地点）

- `engine.js` 的 `WORLD` 由 `建大地图.py` 幂等生成为 **96×128**，新增 `WORLD.PLACES`（30 个地点）
  与 `placeInfo(t)`；`CFG.HP_BIG` 1.8 → 1.6，新增 `BOAR_KING` / `ENCOUNTER_DEEP_PENDING` 仅登记。
- `snapshot.cfg` 新增 `places: E.WORLD.PLACES`；`client.html` 版本戳 `?v=2a`，
  渲染取 `PI[t]` 给地点色阶与说明。单机原型同口径。
- **遇怪判定未改**：`isDanger` 仍只认竹林 / 竹林深处，地点本轮不触发。

## 阶段 2b（战斗数据）

- 启动时读 `历练点怪物表.json` / `蛊虫加强表.json`（`建战斗数据.py` 幂等生成）。
- `E.encounter(from, to, st, rng, MOB_TILES)` 第 5 参注入怪表地点映射；返回
  `tier: 'normal'|'boss'` 与 `mobPoint`，Q136 同一次 roll 分段（40% / 15%）。
- `E.makeEnemy('boarKing'|'profile', hpMax, profile)` 支持野猪王与怪表档案敌人；
  `resolvePlayerAction` 应用敌方减伤（旧单位无该字段，数值不变）。
- `finishBattle` 按怪表发材料、首领必掉元石、蛊虫挂靠概率、跨转蛊卵（`p.guEggs`）。
- `snapshot.cfg` 新增 `encounterRates` / `mobPlaces` / `guTiers`。

## 阶段 2c（地点区域 / 探索 / 小地图）

- `E.WORLD` 新增 `PLACE_AREAS` / `PLACE_TILE_MAP` / `DEEP_TILES`；
  新增纯函数 `placeAreaOf(t)` / `isDeepTile(t)`，`placeInfo` 认 `·深处` 后缀。
- `MOB_TILES` 键改为地形值，`名` 与 `名·深处` 都登记同一怪表点位；
  `MOB_DEEP_TILES` 作为 `E.encounter(..., mobTiles, deepTiles)` 第 6 参，
  **只有深处高危 `rateBoss=0.15`，边缘低危 `rateBoss=0`**。
- `p.explored` 位图（`EXPL_WORDS=384`）/ `p.marks`（上限 60）；
  `exploreAround(p,r,c)` 每走一格揭开 15×15 视口；`case 'map_mark'` 增删标记。
- `snapshot.player` 下发 `explored` / `marks`；`snapshot.cfg` 下发
  `placeAreas` / `placeTileMap` / `deepTiles` / `deepRatio` / `exploreWords`。
- 右上角小地图由客户端读 `E.WORLD.grid` + `me.explored` 自绘，不向服务端要全图数据。

## 阶段 2d（整图 / 点位 / 山寨 / 建筑）

- `E.WORLD` 现为 **118×157 = 18526 格**；`PLACE_AREAS` **23** 片（每片 ≥185 格）、
  `PLACE_TILE_MAP` **46**、`DEEP_TILES` **24**。
- `PLACES` 仍 **30** 键，其中 7 条 `类别:'寨内建筑'`（带 `归属山寨` / 寨内格位 /
  `遇怪.状态:'寨内不刷怪'`），**不进 PLACE_AREAS、不铺野外格**。
- `REGIONS` 外框 **14×13**（`内城高 10 / 内城宽 9` 保留），新增 `建筑` 列表；
  三寨 (2,2) / (52,70) / (96,128)。
- `MOB_TILES` 构建时 `if (P && P.类别 === '寨内建筑') continue;`，
  怪表文件本身不动；`MOB_PLACES_SNAP` 相应少两个点位。
- `EXPL_WORDS` 由 `ceil(rows*cols/32)` 自动算 = **579**；`snapshot.cfg` 下发
  `placeAreas / placeTileMap / deepTiles / exploreWords`，客户端小地图自绘全图。

## 阶段 2e（四至五转 / 蛊虫与野怪战斗表现）

- `四至五转蛊虫表.json`（318 条）/`蛊虫战斗表.json`（557 条）/`怪物战斗表现.json`（60 只 / 94 traits）
  三份新表同源；`engine.js` 内嵌 `GU_BATTLE` 段，`GU_SKILLS` 泛化到 557 条。
- `battle_action` 加 `E.canCastGu(n, p.zhuan)` 转数门槛（1~3 转全放行 / 4~5 转按转数解锁）。
- `advanceFights` 的敌方回合改调 `E.enemyTurn`，逐条结算 traits；
  `makeEnemy(profile)` 注入 `traits` / 先手加速 / 额外减伤。
- `snapshot.world` 新增 `moonCycle` / `moonCycleBonus`（冒险层 8 相，战斗锁定当日）。
- `codex_query` 的 `zhuan` 放开到 `[1,2,3,4,5]`；只有查 4/5 转时才把 `GU_EXT` 并入筛选池，
  1~3 转查询口径不变。
