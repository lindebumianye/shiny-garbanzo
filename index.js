/* =========================================================================
 * server/index.js —— 青茅山 · 权威服务端（零 npm 依赖）
 *
 * 启动：node server/index.js            （默认监听 :: 双栈，IPv6 + IPv4 映射都能连）
 * 联机客户端：http://127.0.0.1:8787/client.html 或 http://[::1]:8787/client.html
 * IPv6 公网：http://[本机全局IPv6]:8787/client.html（启动日志会打印全部可用地址）
 * 可用环境变量：PORT / HOST（默认 ::）/ DB / QM_AUTO_WS=1 开启下发页地址按 host 回填（默认关）
 * 管理：node server/admin.js list | rename <id> <nick> | addcode <code> | del <id>（3m 起无需审核）
 *
 * 架构：权威服务端 / 客户端只发意图 / 单线程命令队列 /
 *       player 与 world 分 scope / once + event_id 幂等 / SQLite 存档 /
 *       新增 tile scope（同格玩家）。随机数全部服务端 RNG。
 * ========================================================================= */
'use strict';
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const os = require('node:os');

const ROOT = path.resolve(__dirname, '..');
const E = require(path.join(ROOT, 'engine.js'));
// 阶段3j：自创蛊 / 合炼双通道（3c-3 同源算法，随机仅服务端给）
const GuCreate = require(path.join(ROOT, '自创蛊_算法.js'));
const CRAFT = require(path.join(__dirname, '自创蛊_运行时.json'));
const CFG = E.CFG;
const ws = require('./ws.js');
const store = require('./store.js').open(process.env.DB || path.join(__dirname, 'data', 'qingmao.db'));
// ===== v0.1.3 / C-1：L1 协议地基 + L0 埋点聚合（零外部依赖）=====
// 老帧不带 net_seq → 完全走原路径；新帧只是附加字段，不切强制更新。
const NET = require('./netlayer.js').init({
  store, dir: path.dirname(path.resolve(process.env.DB || path.join(__dirname, 'data', 'qingmao.db'))),
  dbFile: path.resolve(process.env.DB || path.join(__dirname, 'data', 'qingmao.db')),
  getPlayer: playerOf, savePlayer: savePlayer,
  // 步骤 3：锚点需要世界时钟；宏观校验取同源死口径，不另写阈值
  worldOf: () => WORLD,
  rulesOf: () => ({ pathMaxSteps: E.WORLD.PATH_MAX_STEPS,
    moveBonusOf: p => (p ? adventureOfP(p).moveBonus : 0) })
});
// ===== Tap 登录接入：独立映射表 + OpenAPI 适配层 =====
// 不碰 store / netlog / anchors / qingmao.db 三件套 / ROOT / require / npm install。
const TAPMAP = require('./tap_account_map.js').init();
const TAPAPI = require('./tap_openapi.js');
// 官方 v4：服务端只需公开 Client ID 拼 query string，不需要任何 Server Secret / 环境变量。
// mac_key 由客户端每次登录动态下发，仅在内存里签算，不落库不落日志。
const TAP_CONF = TAPAPI.configure({});
const PORT = Number(process.env.PORT || 8787);
// IPv6 公开测试：默认 '::' —— Node 在双栈系统上会同时接受 IPv6 与 IPv4 映射连接。
// 覆盖示例：HOST=0.0.0.0 强制仅 IPv4 / HOST=::1 只本机 IPv6 / HOST=:: 全局 IPv6。
const HOST = process.env.HOST || '::';

// ===== 阶段3c：版本契约（两端同源校验）=====
// 3c-r2：根 BUILD_ID.json 缺失/损坏时不再让整个服务端崩掉（挑文件覆盖的常见后果）。
// 按内置 3g 契约继续启动，游戏可用，只是日志里明确报警要求整包覆盖。
const BUILD_ID_FILE = path.join(ROOT, 'BUILD_ID.json');
const BUILD_FALLBACK = {
  build_id: '3m',
  app: '蛊仙传',
  required_intents: ["stall_list", "stall_add", "stall_buy", "stall_cancel", "gu_refine", "refine_start", "battle_start", "battle_action", "world_chat", "friend_add", "friend_accept", "friend_reject", "chat", "killmove_set", "killmove_deduce_start", "killmove_name", "killmove_delete", "gu_craft"],
  说明: '内置兜底契约：根目录 BUILD_ID.json 缺失时使用'
};
let BUILD_DOC = null, BUILD_FROM_FILE = true;
try {
  BUILD_DOC = JSON.parse(fs.readFileSync(BUILD_ID_FILE, 'utf8'));
} catch (e) {
  BUILD_FROM_FILE = false;
  BUILD_DOC = BUILD_FALLBACK;
  console.warn('[蛊仙传][警告] 读不到 BUILD_ID.json：' + e.message);
  console.warn('[蛊仙传][警告] 已按内置 3g 契约启动，游戏可用；请整包覆盖 青茅山_v3c.zip 补齐版本戳。');
}
if (!BUILD_DOC.build_id) BUILD_DOC.build_id = BUILD_FALLBACK.build_id;
if (!BUILD_DOC.app) BUILD_DOC.app = BUILD_FALLBACK.app;
if (!Array.isArray(BUILD_DOC.required_intents) || !BUILD_DOC.required_intents.length)
  BUILD_DOC.required_intents = BUILD_FALLBACK.required_intents;
const BUILD_ID = BUILD_DOC.build_id;
// v0.1.0：热更新只动前端 patch 位，服务端始终报 base=v0.1；
// 客户端按 base 比对，避免「前端 v0.1.2 / 服务端 v0.1.0」误报版本不同步。
const BUILD_BASE = BUILD_DOC.base || String(BUILD_ID).replace(/\.\d+$/, '');
const BUILD_PATCH = Number(BUILD_DOC.patch || 0);

// ---------- 权威数据 ----------
const GUDOC = JSON.parse(fs.readFileSync(path.join(ROOT, '蛊虫图鉴.json'), 'utf8'));
const GU_LIST = GUDOC.蛊虫 || [];
const MECH = GUDOC.修订机制 || null;                 // 第十轮：手册修订词条（仅登记）
// 阶段2o：机制图鉴落地台账（同源统计 / 词条状态 / 还差什么），不改战斗数值
const MECH_LAND = JSON.parse(fs.readFileSync(path.join(ROOT, '机制落地台账.json'), 'utf8'));
// 阶段2p：悬赏任务池（用户文案生成，服务端权威接取 / 事件点 / 战斗怪）
const TASK_POOL = JSON.parse(fs.readFileSync(path.join(ROOT, '任务池.json'), 'utf8'));
const TASK_BY_ID = Object.fromEntries(TASK_POOL.接入.map(x => [x.id, x]));
const TASK_BOARD_TEXT = Object.assign({}, TASK_POOL.看板);
// 阶段3l：第二辑《悬赏与任务设计·按转数分辑》30 条，与第一辑并列挂榜，
// 不覆盖、不改第一辑文案；刷新时按「玩家转数摞」分别取。
const TASK_POOL_2 = JSON.parse(fs.readFileSync(path.join(ROOT, '悬赏任务池·第二辑.json'), 'utf8'));
const TASK2_BY_ID = Object.fromEntries(TASK_POOL_2.接入.map(x => [x.id, x]));
Object.assign(TASK_BY_ID, TASK2_BY_ID);
Object.assign(TASK_BOARD_TEXT, TASK_POOL_2.看板);
const TASK_BOARD_SIZE = 6;
// 阶段2r：施工单数据（基础材料商铺 / 掉落映射 / 冒险层效果 / 标记分类）
const D2 = JSON.parse(fs.readFileSync(path.join(ROOT, '2r数据.json'), 'utf8'));
// 阶段2s：三份修订版 CSV 统一收录索引（不可使用蛊只收录，图鉴详情标注状态）
const REV_DOC = JSON.parse(fs.readFileSync(path.join(ROOT, '修订蛊虫收录表.json'), 'utf8'));
const REV_IDX = {};
for (const [k, v] of Object.entries(REV_DOC.蛊虫 || {}))
  REV_IDX[k] = { 状态: v.状态, 类别: v.类别, 落地: v.落地 };
// 阶段2t / q2：图鉴主列表按三份修订 CSV（640 条）；新增材料图鉴并列 21 条
const REV_CODEX = JSON.parse(fs.readFileSync(path.join(ROOT, '修订图鉴数据.json'), 'utf8')).蛊虫 || [];
const NEW_MAT = JSON.parse(fs.readFileSync(path.join(ROOT, '新增材料图鉴.json'), 'utf8')).材料 || [];
const ITEM_ALL = Object.assign({}, E.ITEM_FIXED, D2.基础材料商铺);
// 阶段3j：144 条配方里 103 个「输入材料串」在 187 种库内实物材料里没有登记。
// 按 3c 落地说明「不替你猜材料是什么」：登记为可购买实物，只按名称核对固定配方；
// 向量全 0（权重 w=T×(1+R×.2)=0），不参与 6 维匹配 / 跨转闸 / 元素闸门。
const CRAFT_EXTRA = (() => {
  const out = {}, mat = CRAFT.材料 || {};
  for (const r of Object.values(CRAFT.配方 || {}))
    for (const m of (r.输入材料 || [])) {
      const n = String(m || '');
      if (!n || mat[n] || n.includes('＋') || n.includes('×') || n.includes('／')) continue;
      out[n] = { 买价: 12, 卖价: 6, 分类: '合炼材料',
        介绍: '配方所需材料串 · 仅按名称核对固定配方，不参与 6 维向量推演', 仅配方: true };
    }
  return out;
})();
Object.assign(ITEM_ALL, CRAFT_EXTRA);
// ===== 阶段2x：摊位元数据 + 统一下发（摆摊面板同源） =====
function itemMeta(name) {
  const g = REV_CODEX.find(x => x && x.名称 === name);
  if (g) {
    const parts = (E.splitSchools ? E.splitSchools(g.流派) :
      String(g.流派 || '通用').split(/[\/／、,，|｜]+/));
    return { school: (parts[0] || '通用'), turn: Number(g.转数) || 0,
             desc: g.机制陈述 || '蛊虫 · 已收录' };
  }
  const m = (MATDOC.材料 || []).find(x => x.名称 === name) ||
            (NEW_MAT || []).find(x => x.名称 === name);
  if (m) return { school: '通用', turn: 0, desc: m.作用说明 || '' };
  const it = ITEM_ALL[name];
  if (it) return { school: '通用', turn: 0, desc: it.介绍 || '' };
  return { school: '通用', turn: 0, desc: '可交易物品' };
}
function stallPayload(p, list) {
  const arr = list || [];
  const withMeta = x => Object.assign({}, x, itemMeta(x.name));
  return { type: 'stall', items: arr.map(withMeta),
           mine: arr.filter(x => x.seller === p.accountId).map(withMeta),
           fee: E.U2.STALL_FEE, stones: p.stones, accountId: p.accountId };
}
function sendStall(client, p) { client.send(stallPayload(p, WORLD.stalls || [])); }
function teleportGuOf(p) {
  const adv = D2.冒险层效果 || {};
  return (p.equipped || []).filter(n => /直达|传送/.test(JSON.stringify(adv[n] || '')));
}
function adventureOfP(p) { return E.adventureOf(D2.冒险层效果, p.equipped || []); }
function lifeBonusOf(p) { return adventureOfP(p).lifeBonusDays; }
const MATDOC = JSON.parse(fs.readFileSync(path.join(ROOT, '材料图鉴.json'), 'utf8'));
const MAT_LIST = MATDOC.材料 || [];
// 阶段2e：四至五转蛊虫收录（独立表，不进商店池 / 掉落池；只在图鉴查 4/5 转时并入）
const GU45DOC = JSON.parse(fs.readFileSync(path.join(ROOT, '四至五转蛊虫表.json'), 'utf8'));
const GU_EXT = (GU45DOC.蛊虫 || []).map(x => ({
  名称: x.名称, 转数: x.转数, 流派: x.流派 || null,
  机制陈述: x.战斗 || x.原文 || '作用原文未给出 · 待校订',
  描述: '【' + x.转数 + '转 · ' + (x.置信度 || '未标注') + '】' + (x.战斗 || x.原文 || ''),
  校订状态: x.置信度 || '未标注', 收录册: '四~五转',
  冒险: x.冒险 || '', 词条: x.词条 || [],
  // 阶段2g：机制描述补全展示字段（战斗原文已在 机制陈述，这里只补考据 / 冒险）
  机制来源: '四至五转蛊虫表 · 战斗原文',
  形态考据: [x.原文, x.订正].filter(Boolean).map(String),
  冒险层: x.冒险 ? [String(x.冒险)] : [], 机制分句: []
}));
// 阶段2b：用户提供的两份数值资料（由 建战斗数据.py 解析成权威 JSON）
const MOB_TABLE = JSON.parse(fs.readFileSync(path.join(ROOT, '历练点怪物表.json'), 'utf8'));
const GU_BOOST = JSON.parse(fs.readFileSync(path.join(ROOT, '蛊虫加强表.json'), 'utf8'));
// 阶段2c：怪表映射键改为【地形值】，地点的「名」与「名·深处」都登记到同一怪表点位；
// MOB_DEEP_TILES 供 encounter 判定「只有深处高危才有首领段」。
const MOB_TILES = (() => {
  const m = {};
  for (const row of MOB_TABLE.地点映射.filter(r => r.已挂载)) {
    const P = E.WORLD.PLACES[row.地图地点];
    // 阶段2d：7 个建筑类地点已收回寨内，寨内不刷怪；怪表文件本身不动（数值留档）
    if (P && P.类别 === '寨内建筑') continue;
    const a = E.WORLD.PLACE_AREAS[row.地图地点];
    if (a) { m[a.边缘] = row.怪表点位; m[a.深处] = row.怪表点位; }
    else m[row.地图地点] = row.怪表点位;      // 兜底：怪表点位未区域化时仍可挂
  }
  // 阶段2l：40 片南疆区域怪表未挂的，按已有档位复用，保证「可进入即可遇怪」
  const fb = MOB_TABLE.地点映射.find(r => r.已挂载);
  if (fb) for (const [name, a] of Object.entries(E.WORLD.PLACE_AREAS)) {
    if (a.来源 !== '原青茅山' && !m[a.边缘]) {
      m[a.边缘] = fb.怪表点位; m[a.深处] = fb.怪表点位;
    }
  }
  return m;
})();
const MOB_DEEP_TILES = Object.assign({}, E.WORLD.DEEP_TILES);
const MOB_BY_POINT = Object.fromEntries(MOB_TABLE.历练点.map(p => [p.名称, p]));
const MOB_PLACES_SNAP = Object.fromEntries(Object.entries(MOB_TILES).map(([place, point]) => {
  const pt = MOB_BY_POINT[point];
  return [place, { 点位: point, 档位: pt.推荐档位,
    普通怪: pt.普通怪.map(x => x.名称), 首领: pt.首领 ? pt.首领.名称 : null }];
}));
const GU_BY_Z = { 1: GU_LIST.filter(g => g.转数 === 1), 2: GU_LIST.filter(g => g.转数 === 2), 3: GU_LIST.filter(g => g.转数 === 3) };
const GU_BY_NAME = Object.fromEntries(GU_LIST.map(g => [g.名称, g]));
const CODES_FILE = path.join(__dirname, 'codes.json');
function codes() {
  try { return JSON.parse(fs.readFileSync(CODES_FILE, 'utf8')).codes || []; }
  catch (e) { return ['QINGMAO-2026']; }
}
function saveCodes(arr) { fs.writeFileSync(CODES_FILE, JSON.stringify({ codes: arr }, null, 2)); }

// ---------- 服务端 RNG（不可预测） ----------
function rng() { return crypto.randomBytes(4).readUInt32LE(0) / 4294967296; }
function randInt(n) { return crypto.randomInt(0, Math.max(1, n)); }

// ---------- world scope ----------
const WORLD = {
  days: store.worldGet('days', 0),
  shops: store.worldGet('shops', null),
  refreshKey: store.worldGet('refreshKey', ''),
  stalls: store.worldGet('stalls', []),
  startWall: Date.now()
};
if (!WORLD.worldChat) { WORLD.worldChat = []; persistWorld(); }
if (!WORLD.shops) { WORLD.shops = {}; E.VILLAGES.forEach(v => { WORLD.shops[v] = E.refreshShop(GU_BY_Z, v, rng); }); persistWorld(); }
function persistWorld() {
  store.worldSet('days', WORLD.days);
  store.worldSet('shops', WORLD.shops);
  store.worldSet('refreshKey', WORLD.refreshKey);
  store.worldSet('stalls', WORLD.stalls || []);
  store.worldSet('worldChat', WORLD.worldChat || []);
}

// ---------- 连接与在线表 ----------
// 阶段2m：地图重排（三寨全局坐标变化）后，老档一次性送回本寨出生点并重建迷雾
const WORLD_REV = '2m';
const online = new Map();       // accountId -> client
const playerCache = new Map();  // accountId -> 同一份 player 对象（命令队列与世界时钟共享）
// v0.1.2：断线宽限期。socket 关闭后不立刻清会话 / 结束切磋，给「切后台再回来 / 弱网」留重连窗口；
// 重连 hello 会取消宽限并接管，超时才真正离线。零 npm 依赖、纯内存、不落档。
const grace = new Map();        // accountId -> 已断开但仍保留现场的 client
// 可用环境变量调参（自检也用这个口子缩短等待），下限 5 秒防止误配成 0
const GRACE_SPAR_MS = Math.max(5000, Number(process.env.QM_GRACE_SPAR_MS) || 20 * 1000);
const GRACE_IDLE_MS = Math.max(5000, Number(process.env.QM_GRACE_IDLE_MS) || 120 * 1000);
function playerOf(id) {
  if (playerCache.has(id)) return playerCache.get(id);
  const p = store.player(id);
  if (p) {
    // 阶段1：老档（寨内局部坐标）一次性重映射为全局坐标，跑两次不漂移
    if (!p.global) {
      const reg = E.WORLD.REGIONS[p.village] || E.WORLD.REGIONS['古月寨'];
      p.mapR = Number(p.mapR || 0) + reg.innerR0;
      p.mapC = Number(p.mapC || 0) + reg.innerC0;
      p.pathQueue = []; p.moving = false;
      if (p.task && !p.task.faction) p.task.faction = p.village;
      if (p.task && typeof p.task.done === 'undefined') p.task.done = false;
      p.global = true;
      store.savePlayer(p.accountId, p);
    }
    // 阶段2m：三寨全局坐标重排；老档若非本版，送回本寨出生点 + 重建 explored 位图
    if (p.worldRev !== WORLD_REV) {
      const reg = E.WORLD.REGIONS[p.village] || E.WORLD.REGIONS['古月寨'];
      p.mapR = reg.birth.r; p.mapC = reg.birth.c;
      p.pathQueue = []; p.moving = false;
      p.explored = new Array(EXPL_WORDS).fill(0);
      p.marks = [];
      p.worldRev = WORLD_REV;
      store.savePlayer(p.accountId, p);
    }
    // 阶段2n：门槛字段老档兜底（只补字段，不动坐标 / explored / 背包）
    E.ensureGateFields(p);
    // 阶段2r：新增字段老档兜底，不动坐标 / 背包 / 已有蛊
    if (!p.guStock || typeof p.guStock !== 'object') p.guStock = {};
    if (!Array.isArray(p.refining)) p.refining = [];
    if (!Array.isArray(p.friends)) p.friends = [];
    if (!Array.isArray(p.chatInbox)) p.chatInbox = [];
    // 3h：杀招推演槽位老档兜底（核心蛊 1 + 辅助蛊 9）
    if (!p.killmove || !Array.isArray(p.killmove.aux) || p.killmove.aux.length !== 9)
      p.killmove = { core: null, aux: new Array(9).fill(null) };
    // 3i：杀招名录 / 推演任务 / 待命名（老档兜底）
    if (!Array.isArray(p.killmoves)) p.killmoves = [];
    if (!p.killmovePending) p.killmovePending = null;
    if (!p.killmoveDeduce) p.killmoveDeduce = null;
    // 3j：玉盘炼制任务 / 自创蛊登记 / 最近一次结果（老档兜底）
    if (!Array.isArray(p.craftJobs)) p.craftJobs = [];
    if (!p.customGu || typeof p.customGu !== 'object') p.customGu = {};
    if (!p.lastCraftResult) p.lastCraftResult = null;
    for (const m of (p.marks || [])) if (!m.kind) m.kind = '其他';
    // 2u：损伤蛊 / 蛊卵 / 队伍 / 摊位 / 昵称状态标记
    if (!p.damagedGu || typeof p.damagedGu !== 'object') p.damagedGu = {};
    if (!Array.isArray(p.guEggs)) p.guEggs = [];
    if (!Array.isArray(p.party)) p.party = [];
    if (!Array.isArray(p.stall)) p.stall = [];
    if (!p.nickAudit) p.nickAudit = '无需审核';
  // 阶段3a：本命 / 炼化字段老档兜底（不动坐标 / 背包 / 已装备）
  if (!Array.isArray(p.refinedGu)) {
    p.refinedGu = [];
    for (const _n of [...(p.equipped || []), ...(p.bag || [])])
      if (p.refinedGu.indexOf(_n) < 0) p.refinedGu.push(_n);
  }
  if (p.benming === undefined) p.benming = (p.refinedGu[0] || null);
  if (p.guRefine === undefined) p.guRefine = null;
  // 旧版「外来蛊自动炼化队列」直接视为已炼化并退回背包，避免老号卡死
  if (Array.isArray(p.refining) && p.refining.length) {
    for (const _x of p.refining) {
      if (_x.name) {
        (p.bag = p.bag || []).push(_x.name);
        if (p.refinedGu.indexOf(_x.name) < 0) p.refinedGu.push(_x.name);
      }
    }
    p.refining = [];
  }
    playerCache.set(id, p);
  }
  return p;
}
function savePlayer(p) {
  playerCache.set(p.accountId, p);       // 先更新权威内存态
  store.savePlayer(p.accountId, p);      // 再落 SQLite / 快照
}

function newPlayer(accountId, hello) {
  const birth = E.VILLAGES.includes(hello.birth) ? hello.birth : '古月寨';
  const b = (E.guRoomOf && E.guRoomOf(birth)) || E.WORLD.REGIONS[birth].birth;   // 阶段3a：出生在各寨蛊室
  const p = {
    accountId, nick: E.normNick(hello.nick) || '无名',
    gender: hello.gender === '女' ? '女' : '男',
    birth, village: birth, phase: 'kaiqiao', global: true, worldRev: WORLD_REV,
    permits: [], gatePass: {}, gateRules: [], wanted: false,
    vassalOf: '', dao: '正道', aptitudeTag: '', invited: false,
    aptitude: '', seaRatio: 0, talentRate: 0,
    kai: { step: 0, round: 0, results: [], picked: -1, done: false, settled: false, holding: false },
    zhuan: 1, xiao: 0, exp: 0, expNeed: CFG.EXP_BASE,
    hpMax: CFG.HP_BASE, hp: CFG.HP_BASE, qiaoCap: CFG.QIAO_BASE, speed: CFG.SPEED_BASE,
    power: CFG.POWER_BASE, zhenyuanMax: 0, zhenyuan: 0,
    stones: 0, merit: { 古月寨: 0, 白家寨: 0, 熊家寨: 0 },
    inventory: {}, bag: [], equipped: [], codexSeen: [], refineJobs: [],
    burnedDays: CFG.startAge * CFG.DAYS_PER_YEAR, dead: false,
    task: null, expBuffDays: 0, wineUntilDays: 0,
    mapR: b.r, mapC: b.c, moving: false, pathQueue: [], boarCd: 0, boarMiss: 0,
    koUntilDays: null, koPending: false, clanKey: '',
    fight: null, waitingAction: false, cooldowns: {}, buffs: {}, wet: 0, hots: {},
    lastAct: Date.now(), idle: false, logs: [],
    explored: new Array(EXPL_WORDS).fill(0), marks: [],
    // 阶段2r：A13 背包容蛊 / B17 外来蛊炼化 / D11 好友私聊
    guStock: {}, refining: [], friends: [], chatInbox: [], lifeBonusDays: 0,
    killmove: null, killmoves: [], killmovePending: null, killmoveDeduce: null,
    craftJobs: [], customGu: {}, lastCraftResult: null,
    // 阶段3a：所有蛊初始「未炼化」；guRefine 是当前手动炼化任务（最多 1 个）
    refinedGu: [], benming: null, guRefine: null,
    damagedGu: {}, guEggs: [], party: [], stall: [], nickAudit: '无需审核'
  };
  exploreAround(p, b.r, b.c);   // 出生视口直接算已探索，迷雾不会盖住自己脚下
  return p;
}
function log(p, s) { p.logs = (p.logs || []).concat('> ' + s).slice(-60); }
function gridOf(p) { return E.WORLD.grid; }
function tileOf(p) { return E.tileWorld(p.mapR, p.mapC); }

// ---------- 阶段2c：探索位图（迷雾） / 地图标记 ----------
// 12288 格 → 384 个 32 位整数，存档只多约 1.5KB；位运算统一 >>>0 避免符号位。
const EXPL_ROWS = E.WORLD.rows, EXPL_COLS = E.WORLD.cols;
const EXPL_WORDS = Math.ceil(EXPL_ROWS * EXPL_COLS / 32);
function ensureExplored(p) {
  if (!Array.isArray(p.explored) || p.explored.length !== EXPL_WORDS)
    p.explored = new Array(EXPL_WORDS).fill(0);
  return p.explored;
}
function exploreAround(p, r, c) {
  const a = ensureExplored(p), k = E.WORLD.VIEW_RADIUS;
  for (let rr = r - k; rr <= r + k; rr++) {
    for (let cc = c - k; cc <= c + k; cc++) {
      if (rr < 0 || rr >= EXPL_ROWS || cc < 0 || cc >= EXPL_COLS) continue;
      const i = rr * EXPL_COLS + cc, w = i >>> 5, b = i & 31;
      a[w] = (a[w] | (1 << b)) >>> 0;
    }
  }
}
function isExplored(p, r, c) {
  const a = ensureExplored(p);
  if (r < 0 || r >= EXPL_ROWS || c < 0 || c >= EXPL_COLS) return false;
  const i = r * EXPL_COLS + c;
  return ((a[i >>> 5] >>> (i & 31)) & 1) === 1;
}
/** 玩家脚下所属阵营（站在野外为 null） */
function currentFaction(p) { return E.regionFactionAt(p.mapR, p.mapC); }
/** 取商店 / 扣功绩用的键：站寨内用该寨，野外兜底本寨 */
function factionKey(p) { return currentFaction(p) || p.village; }
function recalcStats(p) {
  const s = E.levelStats(p.zhuan, p.xiao);
  const hr = p.hpMax > 0 ? p.hp / p.hpMax : 1, zr = p.zhenyuanMax > 0 ? p.zhenyuan / p.zhenyuanMax : 1;
  p.hpMax = s.hpMax; p.qiaoCap = s.qiaoCap; p.speed = s.speed; p.power = s.power;
  p.zhenyuanMax = E.zhenyuanMaxOf(p.qiaoCap, p.seaRatio);
  p.hp = E.clamp(Math.round(p.hpMax * hr), 0, p.hpMax);
  p.zhenyuan = E.clamp(Math.round(p.zhenyuanMax * zr), 0, p.zhenyuanMax);
}

// ---------- 阶段2r：A13 背包容蛊 / B17 外来蛊炼化 ----------
/** 阶段3a：所有获得的蛊（本命 / 掉落 / 交易 / 兑换 / 自炼）一律「未炼化」。
 *  玩家在背包点开蛊虫 → 选「炼化」→ 一游戏日 → 才可装入空窍。 */
// ===== v0.1.8：悬赏并发（最多同时 3 条）=====
// p.tasks 为权威数组；p.task 保留为「主任务」镜像，老前端 / 老代码继续可读。
const TASK_CAP = 3;
function taskList(p) {
  if (!Array.isArray(p.tasks)) p.tasks = p.task ? [p.task] : [];
  return p.tasks;
}
function syncTask(p) {
  const L = taskList(p);
  p.task = L[0] || null;
  return L;
}
function pickTask(p, id, doneOnly) {
  const L = syncTask(p);
  if (id) { const t = L.find(x => String(x.id) === String(id)); if (t && (!doneOnly || t.done)) return t; }
  return L.find(x => doneOnly ? x.done : (!x.done && x.event && !x.event.done)) || null;
}
// 历史地形别名：老存档 / 旧热更残留的「寒潭·老千八」一律显示新名
const TILE_ALIAS = Object.freeze({
  '寒潭·老千八': '寒潭', '寒潭·老千八·深处': '寒潭深处',
  '寒潭·老千八深处': '寒潭深处', '寒潭老千八': '寒潭', '寒潭老千八深处': '寒潭深处'
});
function tileName(x) { return TILE_ALIAS[x] || x; }

// ===== v0.1.0：开局礼物 =====

// 新注册账号背包放入 10 个「开窍礼盒」，每个可任选一只「一转且可使用」的蛊。
const GIFT_ITEM = '开窍礼盒';
const GIFT_POOL = (() => {
  const out = [];
  // v0.1.8：不可用蛊一律禁选（内建标记 + 不可使用蛊虫表 + 一转实际可释放）
  const bad = new Set();
  try {
    const tbl = JSON.parse(fs.readFileSync(path.join(ROOT, '不可使用蛊虫表.json'), 'utf8'));
    const g = tbl['蛊虫'] || {};
    for (const k of (Array.isArray(g) ? g : Object.keys(g))) {
      const nm = typeof k === 'string' ? k : (k && (k['蛊名'] || k['名称'])) || '';
      if (nm) bad.add(nm);
    }
  } catch (e) { /* 表缺失时退化为内建标记，不阻断启动 */ }
  for (const name of Object.keys(E.GU_SKILLS || {})) {
    if (E.guRankOf(name) !== 1) continue;
    const sk = E.GU_SKILLS[name] || {};
    if (sk.禁用 || sk.不可使用 || sk.仅收录) continue;
    if (bad.has(name)) continue;
    if (typeof E.canCastGu === 'function' && !E.canCastGu(name, 1)) continue;
    out.push(name);
  }
  return out.sort();
})();
function grantGu(p, name, source) {
  if (!name) return;
  if (!p.codexSeen.includes(name)) p.codexSeen.push(name);
  const gr = E.guRankOf(name) || (GU_BY_NAME[name] || {}).转数 || 1;
  if (gr > p.zhuan) {
    p.guEggs = p.guEggs || []; p.guEggs.push(name);
    log(p, '获得【' + name + '】· ' + gr + ' 转高于当前境界，暂存未炼化蛊卵');
    return;
  }
  p.bag = p.bag || []; p.bag.push(name);
  p.refinedGu = p.refinedGu || [];
  // 同名蛊可有多只：只要有一只未炼化，背包里就还能再炼化
  log(p, '获得未炼化蛊【' + name + '】（' + source + '）· 在背包点开它选「炼化」');
}
/** 阶段3a：手动炼化到期 → 记为已炼化并退回背包；第一只炼化完成的蛊自动成为本命蛊。
 *  本命蛊只作标记，不提供任何战斗加成；不可随意替换。 */
function settleRefining(p) {
  const g = p.guRefine;
  if (!g || WORLD.days < (g.untilDays || 0)) return;
  const name = g.name;
  p.bag = p.bag || []; p.bag.push(name);
  p.refinedGu = p.refinedGu || [];
  // 已炼化名单按「名字」去重；同名多只只需炼化一只即可全部使用
  const existed = p.refinedGu.indexOf(name) >= 0;
  if (!existed) p.refinedGu.push(name);
  if (!p.benming) {
    p.benming = name;
    log(p, '【' + name + '】成为你的本命蛊（本命不可随意替换，对战斗无影响）');
  }
  log(p, '炼化完成【' + name + '】· 已可装入空窍');
  p.guRefine = null;
}
/** 阶段2t/2u：合炼到期结算（成功率 + 炼蛊加成已在发起时算好；失败按 30/60/10 判蛊状态） */
function settleRefineJobs(p) {
  if (!p.refineJobs || !p.refineJobs.length) return;
  const left = [];
  const cap = E.qiaoSlots(p.zhuan, p.xiao);
  for (const j of p.refineJobs) {
    if (WORLD.days < (j.untilDays || 0)) { left.push(j); continue; }
    if (rng() < (j.率 || 0)) {
      grantGu(p, j.输出, '自炼');
      log(p, '合炼成功【' + j.名称 + '】→ 获得【' + j.输出 + '】');
      continue;
    }
    // 阶段3a：本命蛊合炼失败绝不死亡；50% 损伤（1 游戏天恢复）/ 50% 完好且无需恢复
    // 其余参与蛊沿用 2u 的 30% 死亡 / 60% 损伤 / 10% 完好；材料一律不返还
    const outcome = E.refineFailure(rng);
    const inputs = j.投入蛊 || [];
    const bm = p.benming;
    const bmCount = bm ? inputs.filter(n => n === bm).length : 0;
    const others = inputs.filter(n => n !== bm);
    const giveBack = n => {
      p.bag = p.bag || [];
      if (p.bag.length < cap) p.bag.push(n);
      else { p.guStock = p.guStock || {}; p.guStock[n] = (p.guStock[n] || 0) + 1; }
    };
    if (bmCount) {
      for (let k = 0; k < bmCount; k++) giveBack(bm);
      if (rng() < 0.5) {
        p.damagedGu = p.damagedGu || {};
        p.damagedGu[bm] = WORLD.days + 1;   // 一游戏天就恢复
        (p.equipped = p.equipped || []).length && (p.equipped = p.equipped.filter(x => x !== bm));
        log(p, '合炼失败【' + j.名称 + '】· 本命蛊【' + bm + '】受损，1 游戏天后恢复（不死亡）');
      } else {
        log(p, '合炼失败【' + j.名称 + '】· 本命蛊【' + bm + '】完好无损，无需恢复即可继续合炼');
      }
    }
    if (outcome === 'intact') {
      others.forEach(giveBack);
      log(p, '合炼失败【' + j.名称 + '】· 10% 蛊完好无损，参与蛊已返还；材料不返还');
    } else if (outcome === 'damaged') {
      p.damagedGu = p.damagedGu || {};
      const until = WORLD.days + E.U2.FAIL.damageDays;
      others.forEach(n => { giveBack(n); p.damagedGu[n] = until;
        (p.equipped = p.equipped || []).length && (p.equipped = p.equipped.filter(x => x !== n)); });
      log(p, '合炼失败【' + j.名称 + '】· 60% 参与蛊损伤（' + E.U2.FAIL.damageDays +
        ' 游戏天内效果不生效 / 不可使用 / 不可继续合炼）；材料不返还');
    } else {
      log(p, '合炼失败【' + j.名称 + '】· 30% 参与蛊死亡，不返还；材料不返还');
    }
  }
  p.refineJobs = left;
}

/** ==================== 阶段3i：杀招推演 / 数值 / 存档 / 释放 ==================== */
function kmSlotsOf(p) {
  const k = p.killmove || {}, aux = Array.isArray(k.aux) ? k.aux.slice(0, 9) : [];
  while (aux.length < 9) aux.push(null);
  return [k.core || null].concat(aux.map(x => x || null));
}
/** 蛊虫基础数值：优先战斗表；未收录蛊按转数档位兜底，保证杀招永远能算出来 */
function kmGuVal(n) {
  const s = E.GU_SKILLS[n];
  const rank = E.guRankOf(n) || (GU_BY_NAME[n] && GU_BY_NAME[n].转数) || (s && s.转数) || 1;
  let dmg = 0;
  if (s) {
    dmg = Number(s.伤害) || 0;
    if (!dmg) for (const q of (s.effects || []))
      if (['damage', 'shield', 'heal', 'heal_pct'].includes(q.type))
        dmg += (Number(q.value) || 0) * (Number(q.count) || 1);
  }
  if (!dmg) dmg = 50 * Math.max(1, rank);
  const zy = s ? Math.max(0, Number(s.真元) || 0) : 50 * Math.max(1, rank);
  const cd = s ? Math.max(0, Number(s.冷却) || 0) : 1;
  const traits = (s && Array.isArray(s.词条)) ? s.词条.slice() : [];
  const moon = !!(s && s.带月相词条);
  if (moon && !traits.includes('月相')) traits.push('月相');
  return { dmg, zy, cd, traits, moon, rank };
}
/** 数值口径：核心×1.4 + Σ辅助×1.2 向上取整；真元=Σ×0.8；冷却=平均向上取整且≥1；词条聚合 */
function kmStats(slots, p) {
  const all = slots.filter(Boolean), core = slots[0], aux = slots.slice(1).filter(Boolean);
  const v = n => kmGuVal(n);
  const value = Math.ceil((core ? v(core).dmg * 1.4 : 0) +
    aux.reduce((a, n) => a + v(n).dmg * 1.2, 0));
  const zy = Math.ceil(all.reduce((a, n) => a + v(n).zy, 0) * 0.8);
  const cd = Math.max(1, Math.ceil(all.reduce((a, n) => a + v(n).cd, 0) / Math.max(1, all.length)));
  const cnt = {}, traits = [];
  all.forEach(n => v(n).traits.forEach(t => {
    cnt[t] = (cnt[t] || 0) + 1;
    if (!traits.includes(t)) traits.push(t);
  }));
  const moon = all.some(n => v(n).moon);
  const statusLayers = [], effects = [];
  const DOT = ['灼烧', '中毒', '冻伤', '潮湿', '禁疗'];
  traits.forEach(t => {
    const c = cnt[t] || 1;
    if (DOT.includes(t)) statusLayers.push({ name: t, layers: Math.max(2, c) });
    if (t === '吸血') effects.push({ type: 'lifesteal', value: Math.min(0.6, 0.2 * c) });
    if (t === '护盾') effects.push({ type: 'shield', target: 'self', value: 80 * c });
    if (['闪避', '必中', '穿透', '标记'].includes(t)) effects.push({ type: 'pierce', value: 0, true_hit: true });
  });
  const rank = Math.max(1, ...all.map(n => v(n).rank));
  return { value, zy, cd, traits, moon, statusLayers, effects, rank, gu: all,
    zhuan: p.zhuan, xiao: p.xiao };
}
/** 可用判定：二转 / 组成蛊全在空窍 / 未损伤 / 无冷却 / 真元够 */
function killmoveUsable(p, km, cds, zy) {
  if ((p.zhuan || 1) < 2) return { ok: false, reason: '至少二转才能释放杀招' };
  const eq = p.equipped || [];
  const miss = km.gu.find(n => !eq.includes(n));
  if (miss) return { ok: false, reason: '【' + miss + '】不在空窍中' };
  const dm = km.gu.find(n => E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n));
  if (dm) return { ok: false, reason: '【' + dm + '】处于损伤期' };
  const cooling = km.gu.find(n => Number(cds && cds[n]) > 0);
  if (cooling) return { ok: false, reason: '【' + cooling + '】冷却中（剩 ' + cds[cooling] + ' 回合）' };
  const mfx = km.moon ? E.moonEffectFor(WORLD.days) : null;
  const cost = Math.max(0, Math.round(km.zy * (mfx ? mfx.costMul : 1)));
  if (zy < cost) return { ok: false, reason: '真元不足（需 ' + cost + '）' };
  return { ok: true, cost };
}
function killmovesMeta(p) {
  const sid = p.fight && p.fight.sparId, sp = sid && sparFights.get(sid);
  const you = sp ? (sp.a === p.accountId ? 'a' : 'b') : null;
  const cds = sp ? sp.cd[you] : (p.cooldowns || {});
  const zy = sp ? sp.zy[you] : p.zhenyuan;
  return (p.killmoves || []).map(k => {
    const u = killmoveUsable(p, k, cds, zy);
    return { id: k.id, usable: u.ok, reason: u.reason || '', cost: u.cost || 0 };
  });
}
/** 推演到期：圆全部清空 + 待命名（不做全局唯一限制，一只蛊可编入不同杀招） */
function settleKillmoveDeduce(p) {
  const g = p.killmoveDeduce;
  if (!g || WORLD.days < (g.untilDays || 0)) return;
  const slots = Array.isArray(g.slots) ? g.slots.slice(0, 10) : [];
  while (slots.length < 10) slots.push(null);
  p.killmovePending = { slots, stats: kmStats(slots, p),
    fromDays: g.fromDays, untilDays: g.untilDays };
  p.killmove = { core: null, aux: new Array(9).fill(null) };
  p.killmoveDeduce = null;
  log(p, '杀招推演完成 · 圆已自动清空 · 请为杀招取名（最多 16 字）');
}
/** 战斗中释放杀招：借引擎同源结算（月相/伤害/护盾/状态），再补「所有敌人」与组成蛊自身冷却 */
function castKillmove(ctx, km, p) {
  const logs = [];
  const key = '__KM3I_' + km.id + '_' + crypto.randomBytes(3).toString('hex');
  const mfx = km.moon ? E.moonEffectFor(ctx.worldDays) : null;
  const fx = [{ type: 'damage', target: 'enemy_all', value: km.value, count: 1,
    raw: '造成 ' + km.value + ' 点杀招伤害' }];
  (km.effects || []).forEach(e => fx.push(Object.assign({}, e)));
  E.GU_SKILLS[key] = { 转数: km.rank || 1, 真元: km.zy, 冷却: 0, 持续: 2,
    词条: km.traits || [], 带月相词条: !!km.moon, effects: fx };
  let res;
  try { res = E.resolvePlayerAction(ctx, [key], false, false); }
  finally { delete E.GU_SKILLS[key]; }
  res.logs.forEach(x => logs.push(String(x).split('【' + key + '】').join('【' + km.name + '】')));
  logs.unshift('释放杀招【' + km.name + '】· 数值 ' + km.value + ' · 真元 ' + km.zy +
    ' · 冷却参考 ' + km.cd + ' 回合 · 组成：' + km.gu.join('、'));
  const enemies = ctx.units.filter(u => !u.me);
  // 「所有受到伤害的敌人」：多敌时补刀（引擎默认结算首个敌人）
  if (enemies.length > 1) {
    const mul = E.damageMul((p.wineUntilDays || 0) > ctx.worldDays) * (mfx ? mfx.valueMul : 1);
    for (const e of enemies.slice(1)) {
      let d = Math.max(1, Math.round(km.value * mul * (1 - (e.减伤 || 0))));
      if ((e.shield || 0) > 0) { const ab = Math.min(e.shield, d); e.shield -= ab; d -= ab; }
      e.hp = Math.max(0, e.hp - d);
      logs.push('【' + km.name + '】→ ' + e.name + ' ' + d + ' 伤害，剩 ' + Math.round(e.hp));
    }
  }
  // 词条：灼烧 / 中毒 / 冻伤 / 潮湿 / 禁疗 对所有受伤敌人附加多层
  (km.statusLayers || []).forEach(st => {
    enemies.forEach(e => E.addStatus(e, st.name, st.layers, 2));
    logs.push('〔' + st.name + '〕对所有受伤敌人附加 ' + st.layers + ' 层');
  });
  // 组成蛊进入自身冷却，不受杀招冷却影响；无冷却者不进入
  const cds = ctx.player.cooldowns || {}, cdNames = [];
  for (const n of km.gu) {
    const sk = E.GU_SKILLS[n];
    let cd = sk ? Math.max(0, Number(sk.冷却) || 0) : 1;
    if (cd > 0) { cds[n] = cd; cdNames.push(n + '(' + cd + ')'); }
  }
  logs.push(cdNames.length ? ('组成蛊进入自身冷却（不受杀招冷却影响）：' + cdNames.join('、'))
    : '组成蛊均无冷却，不进入冷却');
  return { logs, win: E.battleOver(ctx.units).win };
}


/** ==================== 阶段3j：玉盘合炼（GuCreate 3c-3 同源） ====================
 *  规则只取「自创蛊想法.txt」与「自创算法与相关材料/」：蛊与材料各有 6 维向量，
 *  加权合成材料池 → 元素成分闸门 / 跨转闸 / 加权距离匹配 → 数值与变异。
 *  随机全部由服务端 rng 提供；客户端只做确定性推演展示。 */
const CRAFT_MATS = CRAFT.材料 || {}, CRAFT_GUS = CRAFT.投料视图 || {};
const CRAFT_BAN = CRAFT.禁投视图 || {}, CRAFT_PROTOS = Object.values(CRAFT.原型 || {});
const CRAFT_RECIPES = CRAFT.配方 || {}, CRAFT_TARGETS = CRAFT.配方目标 || {};
let craftInjected = false;
function craftPool(p) {
  const out = {};
  Object.assign(out, CRAFT_MATS, CRAFT_GUS);
  for (const n of Object.keys(CRAFT_BAN)) out[n] = Object.assign({}, CRAFT_BAN[n], { 可作材料: false });
  for (const [n, c] of Object.entries(p.customGu || {}))
    out[n] = { 名称: n, E: c.E || { '通用': 3 }, F: c.F || 1, M: c.M || 1,
      T: c.T || 1, R: c.R || 1, S: c.S || 2, 主元素: c.主元素 || '通用',
      __kind: '蛊', 回炉系数: 0.4, 计入升转闸: false, 可作材料: true };
  out['废蛊'] = { 名称: '废蛊', E: { '通用': 3 }, F: 1, M: 1, T: 1, R: 1, S: 2,
    __kind: '材料', 可作材料: true };
  // 配方材料串：零权重，不贡献向量；仅让固定配方路径能按名称核对
  for (const n of Object.keys(CRAFT_EXTRA))
    if (!out[n]) out[n] = { 名称: n, E: {}, F: 0, M: 0, T: 0, R: 0, S: 0,
      __kind: '材料', 可作材料: true, 仅名称: true, 主元素: '—' };
  if (p.benming && out[p.benming])
    out[p.benming] = Object.assign({}, out[p.benming], { 可作材料: false });
  return out;
}
function craftSplit(p) {
  const p0 = craftPool(p), mats = {}, gus = {};
  for (const n in p0) { if (p0[n].__kind === '蛊') gus[n] = p0[n]; else mats[n] = p0[n]; }
  return { mats, gus };
}
function craftCheckItems(p, items) {
  const pool = craftPool(p), used = [], seen = {}; let total = 0;
  for (const it of (Array.isArray(items) ? items : [])) {
    const n = String((it && (it.名称 || it.name)) || '').slice(0, 40);
    const q = Math.max(1, Math.min(8, parseInt((it && (it.数量 || it.qty)) || 1, 10) || 1));
    if (!n || seen[n]) return { ok: false, reason: '投料重复或名称为空' };
    seen[n] = 1; total += q;
    if (total > 8) return { ok: false, reason: '玉盘一次最多投 8 份' };
    if (p.benming === n) return { ok: false, reason: '【' + n + '】本命蛊禁投（3b 保护）' };
    const m = pool[n];
    if (!m) return { ok: false, reason: '【' + n + '】未登记 6 维向量，不能投入' };
    if (m['可作材料'] === false) return { ok: false, reason: '【' + n + '】禁投（不可使用向 / 本命蛊）' };
    if (m.__kind === '蛊' && n !== '废蛊' && E.GU_SKILLS[n] &&
        !(p.refinedGu || []).includes(n) && !(p.customGu || {})[n])
      return { ok: false, reason: '【' + n + '】尚未炼化，不能参与合炼' };
    const own = Number((p.inventory || {})[n] || 0) +
      (p.bag || []).filter(x => x === n).length +
      (p.equipped || []).filter(x => x === n).length +
      Number((p.guStock || {})[n] || 0);
    if (own < q) return { ok: false, reason: '【' + n + '】持有 ' + own + '，不足 ' + q };
    used.push({ 名称: n, 数量: q });
  }
  if (!used.length) return { ok: false, reason: '玉盘是空的' };
  return { ok: true, used };
}
function craftDeduct(p, used) {
  const pool = craftPool(p);
  for (const it of used) {
    let left = it.数量; const m = pool[it.名称] || {};
    if (m.__kind === '蛊' && it.名称 !== '废蛊') {
      p.bag = (p.bag || []).filter(n => { if (n === it.名称 && left > 0) { left--; return false; } return true; });
      if (left > 0) {
        const before = (p.equipped || []).length;
        p.equipped = (p.equipped || []).filter(n => { if (n === it.名称 && left > 0) { left--; return false; } return true; });
        if (p.equipped.length !== before && p.killmove) {
          if (p.killmove.core === it.名称) p.killmove.core = null;
          p.killmove.aux = (p.killmove.aux || []).map(x => x === it.名称 ? null : x);
        }
      }
      const gs = p.guStock || {};
      if (left > 0 && gs[it.名称]) {
        const take = Math.min(gs[it.名称], left); gs[it.名称] -= take; left -= take;
        if (!gs[it.名称]) delete gs[it.名称];
      }
    } else {
      p.inventory = p.inventory || {};
      p.inventory[it.名称] = Math.max(0, Number(p.inventory[it.名称] || 0) - it.数量);
    }
  }
}
/** 自创蛊（库内没有的名字）注入运行时：空窍 / 战斗 / 图鉴都能正常用 */
function customSkillOf(c) {
  const v = c.数值 || {}, d = Math.max(1, Math.round(Number(v.伤害 || v.护盾 || v.治疗 || 50) || 50));
  return { 转数: c.T || 1, 真元: Math.round(c.消耗 || 50), 冷却: Math.round(c.冷却 || 0),
    伤害: d, 词条: c.词条 ? [String(c.词条)] : [], 带月相词条: /月相/.test(c.词条 || ''),
    effects: [{ type: 'damage', target: 'enemy', value: d, count: 1, raw: '造成' + d + '点伤害' }],
    持续: null, 消耗自身: false, 机制陈述: '自创蛊 · 原型【' + (c.原型 || '—') + '】' };
}
function injectCustomGu(name, c) {
  if (!name || !c || c.沿用库内 || E.GU_SKILLS[name]) return;
  E.GU_SKILLS[name] = customSkillOf(c);
  if (E.GU_BATTLE && E.GU_BATTLE.gu) E.GU_BATTLE.gu[name] = { 转数: c.T || 1 };
}
function ensureCraftInjected() {
  if (craftInjected) return; craftInjected = true;
  try {
    for (const r of store.allPlayers()) {
      const p = playerOf(r.account_id); if (!p) continue;
      for (const [n, c] of Object.entries(p.customGu || {})) injectCustomGu(n, c);
    }
  } catch (e) { /* 存档读取失败不阻断启动 */ }
}
function craftUniqueName(p, base) {
  if (E.GU_SKILLS[base]) return base;                 // 库内同名 → 沿用库内数值
  if (!(p.customGu || {})[base]) return base;
  let i = 2; while ((p.customGu || {})[base + '·' + i]) i++;
  return base + '·' + i;                              // 同名不同数值 → 加序号，避免串蛊
}
function registerCraftGu(p, name, res, recipe) {
  const T = Number(res.产物转数 || (recipe && recipe.输出转数) || 1);
  const nums = res.数值 || (res.计算 && res.计算.数值) || {};
  const proto = CRAFT.原型[name];
  const cg = { 名称: name, T, 来源: '自创', 原型: res.原型 || (recipe && recipe.输出蛊虫) || name,
    变体: res.变体类型 || 'none', 数值: nums, 消耗: Math.round(nums.消耗 || 50),
    冷却: Math.round(nums.冷却 || 0), 词条: (proto && proto.词条) || '',
    非战斗效果: (proto && proto.非战斗效果) || res.非战斗效果 || null,
    E: (proto && proto.E) || { '通用': 3 }, F: (proto && proto.F) || 1,
    M: (proto && proto.M) || 1, R: (proto && proto.R) || 1, S: (proto && proto.S) || 2,
    主元素: (proto && proto.主元素) || '通用', 沿用库内: !!E.GU_SKILLS[name],
    __kind: '蛊', 可作材料: true };
  p.customGu = p.customGu || {}; p.customGu[name] = cg;
  injectCustomGu(name, cg);
  p.refinedGu = p.refinedGu || []; if (!p.refinedGu.includes(name)) p.refinedGu.push(name);
  p.bag = p.bag || []; p.bag.push(name);
  return cg;
}
function settleCraftJobs(p) {
  if (!p.craftJobs || !p.craftJobs.length) return;
  const left = [];
  for (const j of p.craftJobs) {
    if (WORLD.days < (j.untilDays || 0)) { left.push(j); continue; }
    const r = j.result || {}, V = r.材料池 || { S: 0 };
    const ok = ['完美匹配', '变异产出', '隐藏原型', '成功'].includes(r.结果) && !!r.产物;
    if (ok) {
      const name = craftUniqueName(p, String(r.产物));
      registerCraftGu(p, name, r, j.recipe);
      log(p, '玉盘炼制成功【' + name + '】· ' + r.结果 + ' · 已收入蛊虫袋（可装空窍 / 战斗 / 回炉）');
    } else if (r.结果 === '炸蛊') {
      const dmg = Math.max(1, Math.round(p.hpMax * 0.15));
      p.hp = Math.max(1, p.hp - dmg);
      log(p, '炸蛊！反噬 ' + dmg + ' 气血 · 材料全损');
    } else if (r.结果 === '废蛊' || Number(V.S || 0) >= 3) {
      p.inventory = p.inventory || {};
      p.inventory['废蛊'] = Number(p.inventory['废蛊'] || 0) + 1;
      log(p, '炼蛊失败 → 得到【废蛊】×1（低质材料，可再投入玉盘）· 材料全损');
    } else {
      const pool = craftPool(p);
      for (const it of (j.items || [])) {
        const back = Math.max(1, Math.ceil(Number(it.数量 || 1) / 2));
        const m = pool[it.名称] || {};
        if (m.__kind === '蛊' && it.名称 !== '废蛊') {
          for (let k = 0; k < back; k++) (p.bag = p.bag || []).push(it.名称);
        } else {
          p.inventory = p.inventory || {};
          p.inventory[it.名称] = Number(p.inventory[it.名称] || 0) + back;
        }
      }
      log(p, '炼蛊失败 · 按自创蛊想法 §7.1 返还 50% 投入（无产物）');
    }
    p.lastCraftResult = Object.assign({ id: j.id }, r);
  }
  p.craftJobs = left;
}

const teamInvites = new Map();   // 阶段2u：组队邀请（accountId -> 邀请人）
/** 2u / F02：组队助战单位 —— 与玩家同级（同速 / 我方 / 可承伤），不单独行动、不写队友存档 */
function partyAllies(p) {
  const out = [];
  for (const id of (p.party || [])) {
    if (id === p.accountId) continue;
    const q = playerOf(id);
    if (!q || !online.has(id) || q.dead) continue;
    if (q.mapR !== p.mapR || q.mapC !== p.mapC) continue;
    out.push({ id: 'ally_' + String(id).slice(0, 8), name: q.nick + '（助战）',
      speed: p.speed, hp: Math.round((q.hpMax || 100) * 0.5), max: Math.round((q.hpMax || 100) * 0.5),
      atk: Math.round((q.power || 10) * 0.6), me: true, noAct: true, ally: true });
  }
  return out.slice(0, 3);
}
/** 按战斗所在地点补掉落（无怪表 profile 的野猪 / 闯关 / 委托事件用） */
function dropByTile(p) {
  const t = tileOf(p);
  const pt = D2.地点映射[t];
  const pool = pt && D2.点位掉落池[pt];
  if (!pool || !pool.length) return;
  const g = pool[randInt(pool.length)];
  const mats = g.掉落 || [];
  if (!mats.length) return;
  p.inventory = p.inventory || {};
  mats.forEach(m => { p.inventory[m] = (p.inventory[m] || 0) + 1; });
  log(p, '【' + t + '】掉落材料（' + g.名称 + '）：' + mats.join('、'));
  return g.名称;
}

// ---------- 快照（客户端只收，不自己算） ----------
function tilePlayers(p) {
  const out = [];
  for (const [id, c] of online) {
    if (id === p.accountId) continue;
    const q = playerOf(id);
    if (!q || q.dead || q.phase !== 'world') continue;   // 阶段1：跨寨同格互见，只看坐标
    if (q.mapR === p.mapR && q.mapC === p.mapC) {
      out.push({ accountId: id, nick: q.nick, realm: E.realmName(q.zhuan, q.xiao),
        tile: E.tileWorld(q.mapR, q.mapC), isFriend: (p.friends || []).includes(id) });
    }
  }
  return out;
}
// v0.1.0：悬赏榜改为【每个玩家独立】。
//   · seed = accountId + 游戏月 + 寨 + 转数 → 不同玩家互不干扰；
//   · 只刷「符合该玩家转数」的任务：第二辑按 转数档===z，第一辑按「适合」解析出的最低转数===z；
//   · 同一张榜允许任务重复出现（用户定版：内容可重复），凑满 6 张，永不空榜；
//   · 接取仍走 TASK_BY_ID，重复卡片用 slot 区分，服务端仍按 id 裁定。
function taskRank1(x) {
  const t = String(x.适合 || '');
  if (/三转/.test(t)) return 3;
  if (/二转/.test(t)) return 2;
  return 1;   // 「一转…以上 / 一转初阶即可」等一律归入 1 转档
}
function boardItem(x, seed, key, slot) {
  const is2 = x.辑 === '第二辑';
  const o = {
    slot: slot || 0,
    id: x.id, 委托名: x.委托名, 发布人: x.发布人, 地点: x.地点,
    目标: x.目标, 适合: x.适合, 委托文本: x.委托文本, 完成文本: x.完成文本,
    合理化: x.合理化, 战斗档: x.战斗档, 战斗怪: x.战斗怪,
    辑: is2 ? '第二辑' : '第一辑',
    转数档: is2 ? (x.转数档 || null) : taskRank1(x),
    难度档: x.难度档 || null,
    可轮换: x.可轮换 || '', 完成条件: x.完成条件 || '',
    难度依据: x.难度依据 || '', 备注: x.备注 || '',
    目标明细: x.目标明细 || null, 提交物: x.提交物 || null,
    奖励元石: is2 ? x.奖励元石 : null,
    奖励材料: is2 ? (x.奖励材料 || []) : [],
    发榜寨: x.发榜寨, 联署: !!x.联署,
    奖励配方: null, 配方轮换: []
  };
  if (is2 && x.奖励配方) {
    const all = [x.奖励配方].concat((x.配方轮换 || []).filter(r => r !== x.奖励配方));
    o.奖励配方 = all[Math.abs(E.hashStr(key + '|' + x.id + '|' + slot)) % all.length];
    o.配方轮换 = all;
  }
  return o;
}
function boardFor(p) {
  const f = factionKey(p);
  const z = Math.max(1, Math.min(5, Number(p.zhuan) || 1));
  const monthKey = E.dateParts(WORLD.days).key;
  const key = monthKey + '|' + f + '|z' + z;
  // 玩家独立种子：同一月份/寨/转数下，不同账号抽到的榜不同；彼此不共享任何状态。
  const seed = E.hashStr(String(p.accountId || '') + '|' + key);
  // 只保留符合该玩家转数的任务（三寨联署任务任何寨都可挂）
  const newPool = TASK_POOL_2.接入.filter(x => Number(x.转数档) === z);
  const oldPool = TASK_POOL.接入.filter(x => taskRank1(x) === z &&
    (x.发榜寨 === f || x.联署));
  const pool = newPool.concat(oldPool);
  const items = [];
  if (pool.length) {
    for (let slot = 0; slot < TASK_BOARD_SIZE; slot++) {
      // 每槽独立扰动，允许同一任务重复上榜；不同玩家 seed 不同 → 内容不同
      const idx = Math.abs((seed + slot * 104729 + slot * slot * 31) | 0) % pool.length;
      items.push(boardItem(pool[idx], seed, key, slot));
    }
  }
  const refresh = items.length
    ? (TASK_BOARD_TEXT.board_2nd_refresh || TASK_BOARD_TEXT.board_refresh_01)
    : (TASK_BOARD_TEXT.board_refresh_empty || '榜上换了新纸，浆糊还没干。');
  return { key, faction: f, 转数档: z, refresh, items,
    owner: String(p.accountId || ''),   // 前端展示「本榜专属」用
    total: pool.length, 第二辑数: newPool.length, 第一辑数: oldPool.length,
    元石阶梯: TASK_POOL_2.元石阶梯 };
}

function snapshot(p) {
  return {
    type: 'snapshot',
    serverTime: Date.now(),
    world: {
      days: WORLD.days, date: E.gameDate(WORLD.days),
      moon: E.moonPhase(new Date()), moonBonus: E.moonBonus(),
      moonCycle: E.moonPhaseOfDays(WORLD.days),   // 阶段2e：冒险层 8 相，进入战斗锁定当日
      moonCycleBonus: E.moonBonusFor(['月相'], WORLD.days),
      refreshKey: WORLD.refreshKey, nextRefreshDay: CFG.REFRESH_DAY,
      shops: WORLD.shops[factionKey(p)] || [],
      currentFaction: currentFaction(p), regionId: E.regionAt(p.mapR, p.mapC),
      currentMerit: p.merit[factionKey(p)] || 0,
      villageMerit: p.merit[p.village] || 0,
      onlineCount: online.size
    },
    viewport: E.viewportOf(p.mapR, p.mapC),
    tile: { r: p.mapR, c: p.mapC, name: tileName(tileOf(p)), players: tilePlayers(p),
      boarCd: p.boarCd, boarMiss: p.boarMiss,
      gatePlace: E.gatePlaceOf(p.mapR, p.mapC),
      gateLayer: E.gatePlaceOf(p.mapR, p.mapC)
        ? E.gateLayerAt(E.gatePlaceOf(p.mapR, p.mapC), p.mapR, p.mapC) : -1 },
    player: {
      accountId: p.accountId, nick: p.nick, gender: p.gender, birth: p.birth,
      village: p.village, regionFaction: currentFaction(p), lp: E.VILLAGE_LP[p.village], phase: p.phase,
      aptitude: p.aptitude, seaRatio: p.seaRatio, talentRate: p.talentRate,
      kai: p.kai, zhuan: p.zhuan, xiao: p.xiao, realm: E.realmName(p.zhuan, p.xiao),
      exp: p.exp, expNeed: p.expNeed, hp: p.hp, hpMax: p.hpMax,
      zhenyuan: p.zhenyuan, zhenyuanMax: p.zhenyuanMax, qiaoCap: p.qiaoCap,
      speed: p.speed, power: p.power,
      stones: p.stones, merit: p.merit[p.village], inventory: p.inventory,
      bag: p.bag, equipped: p.equipped || [], codexSeen: p.codexSeen, expBuffDays: p.expBuffDays,
      guStock: p.guStock || {}, refining: p.refining || [],
      // 阶段3a：本命 / 炼化态（权威）
      refinedGu: p.refinedGu || [], benming: p.benming || null,
      killmove: p.killmove || null, killmoves: p.killmoves || [],
      killmovePending: p.killmovePending || null, killmoveDeduce: p.killmoveDeduce || null,
      customGu: p.customGu || {}, craftJobs: p.craftJobs || [],
      lastCraftResult: p.lastCraftResult || null, craftVersion: '3j',
      killmovesMeta: killmovesMeta(p),
      killmovePreview: (p.zhuan || 1) >= 2 ? kmStats(kmSlotsOf(p), p) : null,
      cooldowns: p.cooldowns || {}, killmoveEnabled: (p.killmoves || []).length > 0,
      guRefine: p.guRefine || null, refineDays: E.U2.REFINE_DAYS || 1,
      friends: p.friends || [], chatInbox: p.chatInbox || [],
      // 阶段3b：好友请求 / 世界聊天历史 / 空窍可用传送蛊
      friendRequests: p.friendRequests || [], worldChat: WORLD.worldChat || [],
      teleportGu: teleportGuOf(p),
      lifeBonusDays: lifeBonusOf(p), adventure: adventureOfP(p),
      canLevel: E.canLevel(p), levelManual: CFG.LEVEL_MANUAL,
      wineActive: p.wineUntilDays > WORLD.days, winExp: E.winExpOf(p.zhuan, p.xiao),
      burnedDays: p.burnedDays, leftYears: E.leftYears(p.burnedDays, lifeBonusOf(p)), dead: p.dead,
      task: syncTask(p)[0] || null, tasks: taskList(p), taskCap: TASK_CAP,
      board: boardFor(p), unlockedRecipes: p.unlockedRecipes || [],
      giftItem: GIFT_ITEM, giftPool: GIFT_POOL,
      koPending: p.koPending, koLeftDays: p.koPending ? Math.max(0, p.koUntilDays - WORLD.days) : 0,
      idle: p.idle, idleMode: CFG.IDLE_MODE, qiaoSlots: E.qiaoSlots(p.zhuan, p.xiao),
      waitingAction: p.waitingAction, fight: p.fight, spar: sparViewFor(p),
      codexSchools: E.codexSchools(REV_CODEX), clanKey: p.clanKey || '',
      refineJobs: p.refineJobs || [], logs: p.logs || [],
      // 2u：损伤蛊 / 蛊卵 / 队伍 / 摊位 / 昵称状态
      damagedGu: p.damagedGu || {}, guEggs: p.guEggs || [], party: p.party || [],
      nickAudit: p.nickAudit || '无需审核',
      stalls: WORLD.stalls || [],
      // 阶段2n：进入门槛玩家态（规则配置由同源 engine.GATE_RULES 提供，不随快照下发）
      permits: p.permits || [], gatePass: p.gatePass || {}, gateRules: p.gateRules || [],
      wanted: !!p.wanted, vassalOf: p.vassalOf || '', dao: p.dao || '正道',
      aptitudeTag: p.aptitudeTag || '', invited: !!p.invited,
      // 阶段2c：探索位图 / 地图标记（小地图迷雾与标记的数据源，服务端权威）
      explored: ensureExplored(p), marks: p.marks || [],
      moonFx: E.moonEffectFor(WORLD.days)
    },
    cfg: {
      // 阶段2r：施工单配置（商铺常驻表 / 标记分类 / 月相八相）同源下发，客户端不自己造口径
      shopItems: ITEM_ALL, markKinds: CFG.MARK_KINDS,
      markColors: CFG.MARK_COLORS, moonPhaseFx: CFG.MOON_PHASE_FX,
      columns: CFG.CODEX_COLUMNS, koDays: CFG.KO_DAYS, columnsGuSell: CFG.GU_SELL,
      meritRate: CFG.MERIT_RATE, wine: CFG.WINE, innHeal: CFG.INN_HEAL,
      rebirthConfirm: CFG.REBIRTH_CONFIRM, kaiRebrush: CFG.KAI_REBRUSH,
      hangTiles: E.HANG_TILES, codexKinds: CFG.CODEX_KINDS.concat(['机制']),
      places: E.WORLD.PLACES,   // 阶段2a：地点元数据随快照下发，客户端不自己造口径
      // 阶段2b：刷怪概率 / 地点档位 / 蛊虫加强档位
      encounterRates: { normal: CFG.ENC_NORMAL, boss: CFG.ENC_BOSS, bamboo: CFG.ENCOUNTER },
      mobPlaces: MOB_PLACES_SNAP, guTiers: CFG.GU_TIERS,
      mobTableStat: MOB_TABLE.meta.统计, guBoostCount: GU_BOOST.meta.解析条目,
      guSkills: [...new Set(Object.keys(E.GU_SKILLS).concat(Object.keys(p.customGu || {})))],
      kaiDotSize: CFG.KAI_DOT_SIZE, kaiVisionRange: CFG.KAI_VISION_RANGE,
      kaiVisionAngle: CFG.KAI_VISION_ANGLE,
      kaiDotAdvancePerStep: CFG.KAI_DOT_ADVANCE_PER_STEP,
      kaiDotAdvanceMax: CFG.KAI_DOT_ADVANCE_MAX,
      startDate: CFG.START_DATE, winExpSmall: CFG.WIN_EXP_SMALL, winExpBig: CFG.WIN_EXP_BIG,
      qiaoSlotsBase: CFG.QIAO_SLOTS_BASE, dangerCost: CFG.DANGER_COST,
       matCats: E.materialCats(MAT_LIST), matTotal: MAT_LIST.length,
       clanStipend: CFG.CLAN_STIPEND,
       viewRadius: E.WORLD.VIEW_RADIUS, pathMaxSteps: E.WORLD.PATH_MAX_STEPS,
       worldRows: E.WORLD.rows, worldCols: E.WORLD.cols,
       u2: { fail: E.U2.FAIL, stallFee: E.U2.STALL_FEE, teamDrop: E.U2.TEAM_DROP,
             teleport: E.U2.TELEPORT, audit: E.buffDebuffAudit() },
       coreArea: E.WORLD.CORE_AREA, worldRev: WORLD_REV, gateMeta: E.GATE_META,
       castLimit: E.CFG.CAST_LIMIT, killmoveEnabled: E.CFG.KILLMOVE_ENABLED,
       regions: E.WORLD.REGIONS,
       // 阶段2c：地点区域 / 地形归属 / 深处集合，供小地图画边界与高危色
       placeAreas: E.WORLD.PLACE_AREAS, placeTileMap: E.WORLD.PLACE_TILE_MAP,
       deepTiles: E.WORLD.DEEP_TILES, deepRatio: 0.52,
       exploreWords: EXPL_WORDS
    }
  };
}
// 步骤 6：统一走 NET.pushFrame —— 老包原样全量，声明 caps.patch 的客户端收差量
function push(p) { const c = online.get(p.accountId); if (c) NET.pushFrame(c, NET.decorate(snapshot(p), c)); }
function pushAll() { for (const [id] of online) { const p = playerOf(id); if (p) push(p); } }

// ---------- 命令队列（单线程串行） ----------
const queue = [];
let draining = false;
function enqueue(client, msg) {
  queue.push({ client, msg });
  if (!draining) { draining = true; setImmediate(drain); }
}
function drain() {
  const job = queue.shift();
  if (!job) { draining = false; return; }
  try { handle(job.client, job.msg); }
  catch (e) {
    job.client.send({ type: 'error', msg: '裁决异常：' + e.message });
    console.error('[handle]', e);
  }
  setImmediate(drain);
}

// ---------- 意图校验 ----------
const INTENTS = new Set([
  'hello', 'kaiqiao_hold', 'kaiqiao_pick', 'move_path', 'shop_trade', 'drink',
  'inn_rest', 'inn_news', 'use_stone', 'battle_start', 'battle_action', 'battle_leave',
  'accept_task', 'submit_task', 'redeem_merit', 'codex_query', 'refine_start', 'trade_offer', 'trade_confirm',
  'rebirth', 'leave_village', 'clan_stipend', 'trade_update', 'trade_lock',
  'trade_cancel', 'level_up', 'equip_set', 'spar_offer', 'spar_accept', 'spar_decline',
  'spar_action', 'spar_surrender', 'player_info', 'ping',
  'gate_enter', // 阶段2n：申请进入某势力层级（服务端权威扣费 / 验令牌）
  'map_mark'   // 阶段2c：放大地图的标记（服务端权威存档）
  , 'task_event_start',  // 阶段2p：走到委托事件空地后触发那一场战斗
  // 阶段2r：施工单新意图
  'gu_claim', 'friend_add', 'chat', 'chat_read', 'travel_mark'
]);
// 阶段3a：补齐 switch 里已有分支、但漏登记白名单的意图
// （摆摊 / 组队 / 杀招 / 手动炼化）。缺了它，点「摆摊」会被「未知意图」直接拒绝。
for (const _t of ['stall_list', 'stall_add', 'stall_buy', 'stall_cancel',
                  'team_invite', 'team_accept', 'team_leave',
                  'killmove_query', 'killmove_set', 'killmove_deduce_start',
                  'killmove_name', 'killmove_delete', 'gu_refine', 'gu_craft']) INTENTS.add(_t);
// 阶段3b：世界频道 / 好友请求同意
for (const _t of ['world_chat', 'friend_accept', 'friend_reject']) INTENTS.add(_t);
// v0.1.0：开窍礼盒 / 热更新查询
for (const _t of ['gift_open', 'hotfix_query', 'net_full_sync', 'tap_login']) INTENTS.add(_t);

// ===== 阶段3c：启动即自检，缺任何一个关键意图都在日志里点名 =====
const MISSING_INTENTS = (BUILD_DOC.required_intents || []).filter(t => !INTENTS.has(t));
console.log('[蛊仙传] BUILD_ID=' + BUILD_ID + ' (base=' + BUILD_BASE + ') · 已登记意图=' + INTENTS.size +
  ' · 白名单自检=' + (MISSING_INTENTS.length ? '缺 ' + MISSING_INTENTS.join(',') : '通过'));
if (!BUILD_FROM_FILE) console.warn('[蛊仙传][警告] 版本戳来自内置兜底，不是 BUILD_ID.json —— 请整包覆盖');
if (MISSING_INTENTS.length)
  console.error('[蛊仙传][版本自检] 白名单缺意图：' + MISSING_INTENTS.join(', ') +
    ' —— 摆摊/炼化/好友会回「未知意图」，请确认 node server/index.js 已重启到 ' + BUILD_ID);

function need(c, cond, msg) { if (!cond) { c.send({ type: 'error', msg }); return false; } return true; }

// ---------- 第十二轮：面对面交易会话（左右双面板 / 各自锁定 / 双方锁定成交） ----------
function tradeView(tid, t, whoId) {
  const p = t.payload;
  const a = playerOf(t.from_id), b = playerOf(t.to_id);
  return { type: 'trade_state', trade_id: tid, you: whoId === t.from_id ? 'a' : 'b',
    a: { nick: (a && a.nick) || p.a_nick || '对方', give: p.a.give, locked: p.a.locked },
    b: { nick: (b && b.nick) || p.b_nick || '对方', give: p.b.give, locked: p.b.locked } };
}
function tradeBroadcast(tid, t) {
  for (const id of [t.from_id, t.to_id]) {
    const c = online.get(id);
    if (c) c.send(tradeView(tid, t, id));
  }
}
function tradeProblem(who, pack) {
  if (!who || (who.stones || 0) < (pack.stones || 0)) return '元石不足';
  for (const [n, k] of Object.entries(pack.items || {})) {
    // Q103：已放入空窍的蛊虫不能交易（也不自动卸下），必须先卸下
    if ((who.equipped || []).includes(n)) return '【' + n + '】已放入空窍，不能交易，请先卸下';
    if ((who.inventory[n] || 0) < k && !(k === 1 && who.bag.includes(n))) return '你没有足够的 ' + n;
  }
  return null;
}
function tradeEnough(who, pack) { return !tradeProblem(who, pack); }
function tradeMove(from, to, pack) {
  from.stones -= (pack.stones || 0); to.stones += (pack.stones || 0);
  for (const [n, k] of Object.entries(pack.items || {})) {
    if ((from.inventory[n] || 0) >= k) { from.inventory[n] -= k; to.inventory[n] = (to.inventory[n] || 0) + k; }
    else { const idx = from.bag.indexOf(n); if (idx >= 0) { from.bag.splice(idx, 1); dropEquipped(from, n); grantGu(to, n, '交易'); } }
  }
}
/** 双方都锁定 → 服务端原子换手；任何一步不足则整单作废，不部分成交 */
function tradeSettle(tid, t, client) {
  const a = playerOf(t.from_id), b = playerOf(t.to_id), p = t.payload;
  if (!tradeEnough(a, p.a.give) || !tradeEnough(b, p.b.give)) {
    store.tradeState(tid, 'invalid');
    tradeBroadcast(tid, { ...t, state: 'invalid' });
    if (client) client.send({ type: 'trade_done', ok: false, msg: '一方物品/元石已不足，交易取消' });
    return false;
  }
  tradeMove(a, b, p.a.give); tradeMove(b, a, p.b.give);
  store.tradeState(tid, 'done');
  savePlayer(a); savePlayer(b);
  log(a, '交易 ' + tid + ' 双方锁定，成立'); log(b, '交易 ' + tid + ' 双方锁定，成立');
  store.audit(t.from_id, 'trade_lock', { trade_id: tid }, 'done');
  for (const id of [t.from_id, t.to_id]) {
    const c = online.get(id);
    if (c) c.send({ type: 'trade_done', ok: true, msg: '双方已锁定 · 交易成立' });
  }
  push(a); push(b);
  return true;
}

// ---------- 第十三轮：空窍卸下 / 玩家切磋 ----------
/** 蛊被出售 / 交易走时，自动从空窍卸下，避免出现「已装备但不在背包」 */
function dropEquipped(p, name) {
  if (!p.equipped) return;
  const i = p.equipped.indexOf(name);
  if (i >= 0) p.equipped.splice(i, 1);
}
const sparPending = new Map();   // spar_id -> { from, to, ts }
const sparFights = new Map();    // spar_id -> 切磋战斗会话（服务端权威，双方真打一场）
/** Q100：切磋不再一次性裁定，进战斗以实际结果为准；以下为会话与视图 */
function sparView(p) {
  const sid = p.fight && p.fight.sparId, s = sid && sparFights.get(sid);
  if (!s) return null;
  const you = s.a === p.accountId ? 'a' : 'b', opp = you === 'a' ? 'b' : 'a';
  const mi = you === 'a' ? s.units[0] : s.units[1], oi = you === 'a' ? s.units[1] : s.units[0];
  return { spar_id: sid, you, waiting: s.waiting, running: s.running,
    nickA: s.nickA, nickB: s.nickB, logs: s.logs.slice(-8),
    zhenyuan: s.zy[you], zhenyuanMax: s.zyMax[you], cooldowns: Object.assign({}, s.cd[you]),
    units: [
      { id: 'me', name: mi.name, speed: mi.speed, hp: mi.hp, max: mi.max, atk: mi.atk },
      { id: 'e1', name: oi.name, speed: oi.speed, hp: oi.hp, max: oi.max, atk: oi.atk }
    ],
    progress: { me: s.progress[you], e1: s.progress[opp] } };
}
function sparViewFor(p) { return sparView(p); }
function sparPush(s) {
  for (const id of [s.a, s.b]) { const pp = playerOf(id); if (pp) push(pp); }
}
function endSpar(s, winner, reason) {
  const a = playerOf(s.a), b = playerOf(s.b);
  const wname = winner === 'a' ? s.nickA : s.nickB;
  for (const [id, hp, zy] of [[s.a, s.start.a.hp, s.start.a.zy], [s.b, s.start.b.hp, s.start.b.zy]]) {
    const pp = playerOf(id);
    if (pp) { pp.hp = hp; pp.zhenyuan = zy; pp.fight = null; pp.waitingAction = false; }
  }
  sparFights.delete(s.sid);
  const out = { type: 'spar_result', spar_id: s.sid,
    winner: winner === 'a' ? s.a : s.b, noDamage: true,
    msg: reason === 'leave'
      ? '切磋结束 · 对方离开战斗，双方已退出 · 不扣血 / 元石，不给经验'
      : ('切磋结束 · 胜者 ' + wname +
        (reason === 'surrender' ? '（对方认输）' : '（以实际战斗结果为准）') +
        '，不扣血 / 元石，不给经验') };
  for (const id of [s.a, s.b]) { const c = online.get(id); if (c) c.send(out); }
  if (a) { log(a, out.msg); savePlayer(a); push(a); }
  if (b) { log(b, out.msg); savePlayer(b); push(b); }
  store.audit(s.a, 'spar_action', { spar_id: s.sid, winner: out.winner }, 'done');
}
/** 50ms 推进：双方都是真人，走满 100 只给该玩家弹行动面板，敌方不自动出手 */
function advanceSparFights() {
  for (const s of sparFights.values()) {
    if (!s.running || s.waiting) continue;
    const ready = E.battleTick(s.units, s.progress);
    if (!ready.length) continue;
    const actor = ready[0];
    s.progress[actor] -= CFG.TRACK_MAX;
    s.waiting = actor; s.running = false;
    sparPush(s);
  }
}

// ---------- 意图裁决 ----------
// ===== Tap 登录接入 · 官方 v4 闭环（替换 pending_official_doc 占位）=====
// 客户端送 Access Token **整包**（kid / token_type / mac_key / mac_algorithm / scopes）；
// 服务端用 kid + mac_key 签 MAC 头向 open.tapapis.cn 换 openid，绝不采信 msg.openid。
// 查到映射 → 沿用旧 accountId；查不到 → 确定性派生 accountId、建号再绑。
// 成功后**直接建立会话**（approved + online + build + push），不要求客户端再发 hello，
// 否则「未登录态 → tap_login 走队列 → 等不到 snapshot」会形成死锁。
// 任何一步失败都 fallback:true 回自建账号入口，玩家不卡死。
function tapFail(client, internal, reason) {
  // 只写内部错误分类与原因，绝不写 token / mac_key / 响应体
  TAPMAP.logInternal(String(internal || 'OPENAPI_UNKNOWN'), String(reason || '校验失败'));
  return client.send({ type: 'tap_login_ack', ok: false,
    reason: String(internal || 'OPENAPI_FAILED'), fallback: true });
}

/** 未映射身份：确定性建号（复用 hello 的建号口径，不碰 qingmao.db 结构） */
function tapCreatePlayer(openid, unionid, scope) {
  const id = TAPMAP.deriveAccountId(openid);
  let p = playerOf(id);
  let created = false;
  if (!p) {
    const code = (codes()[0] || '');
    // 无密码：Tap 身份由平台 token 证明；重连走 hello 时 acc0.pass 为空，无需密码。
    store.ensureAccount(id, code, '');
    let nick = TAPMAP.deriveNick(id, 0), seq = 0;
    while (store.nickOwner(nick) && store.nickOwner(nick) !== id && seq < 20) {
      nick = TAPMAP.deriveNick(id, ++seq);
    }
    if (store.nickOwner(nick) && store.nickOwner(nick) !== id) return null;
    if (!store.nickOwner(nick) && !store.nickClaim(nick, id)) return null;
    p = newPlayer(id, { nick });
    const bm = E.BENMING[p.birth];
    if (bm) { p.bag.push(bm); p.codexSeen.push(bm); }
    for (let i = 0; i < 10; i++) p.bag.push(GIFT_ITEM);   // v0.1.0 开窍礼盒
    savePlayer(p);
    log(p, 'TapTap 身份建号成功，进入开窍大典');
    created = true;
  }
  const bound = TAPMAP.bind(openid, id, unionid, scope);
  if (!bound || !bound.ok) {
    TAPMAP.logInternal('MAP_BIND_FAIL', 'openid 映射写入失败：' + (bound && bound.reason));
    return null;
  }
  return { id, p, nick: p.nick, code: (codes()[0] || ''), created, bound: true };
}

function handleTapLogin(client, msg) {
  // 兼容：客户端可附带 client_id（公开值）；带了但与本应用不一致 → 拒绝，防跨应用混用
  const claimed = String(msg.client_id || '').trim();
  if (claimed && claimed !== TAP_CONF.clientId) {
    return tapFail(client, 'CLIENT_ID_MISMATCH', 'client_id 与本应用不一致');
  }
  // 整包字段；旧版只发 access_token 字符串 → TAPAPI.verify 内部明确降级
  const token = (msg.token && typeof msg.token === 'object') ? msg.token : {
    kid: msg.kid, token_type: msg.token_type, mac_key: msg.mac_key,
    mac_algorithm: msg.mac_algorithm, scopes: msg.scopes
  };
  const scope = String(msg.scopes || (token.scopes && token.scopes.join && token.scopes.join(',')) || '');

  TAPAPI.verify(token, res => {
    if (!res || !res.ok || res.fallback) {
      return tapFail(client, (res && res.internal) || 'OPENAPI_FAILED',
        (res && res.reason) || '校验失败，降级自建账号入口');
    }
    const openid = String(res.openid || '');
    if (!openid) return tapFail(client, 'BAD_RESPONSE', '换回的 openid 为空');
    // msg.openid / msg.unionid 一律忽略：openid 只能来自平台响应

    const acc = TAPMAP.lookup(openid);
    let id, p, nick, code, created = false;
    if (acc) {
      id = acc;
      p = playerOf(id);
      if (!p) return tapFail(client, 'PLAYER_MISSING', '映射账号档不存在，降级自建入口');
      nick = p.nick; code = (codes()[0] || '');
      TAPMAP.bind(openid, id, res.unionid, scope);   // 刷新 lastLoginAt / unionid
    } else {
      const made = tapCreatePlayer(openid, res.unionid, scope);
      if (!made) return tapFail(client, 'CREATE_FAILED', '建号或绑定失败，降级自建入口');
      id = made.id; p = made.p; nick = made.nick; code = made.code; created = made.created;
    }

    // ===== 建立会话：与 hello 成功段同口径，但不校验密码 / 邀请码（身份已由平台证明）=====
    client.accountId = id;
    client.state = 'approved';
    client.patchCap = !!(msg.caps && msg.caps.patch);
    const old = online.get(id);
    const reconnecting = !!(old && old !== client && old.closed) || grace.has(id);
    if (old && old !== client) {
      if (!old.closed) old.send({ type: 'notice', msg: '账号在其他位置登录' });
      try { old.socket.end(); } catch (e) {}
    }
    grace.delete(id);
    if (reconnecting) NET.onRejoin(id);
    online.set(id, client);

    client.send({ type: 'build', build_id: BUILD_ID, base: BUILD_BASE,
      patch: BUILD_PATCH, app: BUILD_DOC.app,
      intents_ok: MISSING_INTENTS.length === 0, missing: MISSING_INTENTS,
      intents: INTENTS.size });
    client.send({ type: 'tap_login_ack', ok: true, accountId: id, nick, code,
      scopes: scope || res.scopes || '', bound: !!acc, created, fallback: false });
    log(p, 'TapTap 登录成功 · openid=' + openid);       // 只记 openid，不记 mac_key / token
    TAPMAP.logInternal('TAP_LOGIN_OK', 'openid=' + openid + ' accountId=' + id +
      (created ? ' created' : ' bound'));
    console.log('[tap] login ok openid=' + openid + ' accountId=' + id +
      (created ? ' created' : ' bound'));
    savePlayer(p);
    push(p);
    store.audit(id, 'tap_login', { openid }, 'approved');
  });
}

function handle(client, msg) {
  if (!msg || typeof msg !== 'object') return;
  const type = String(msg.type || '');
  // ===== C-1 / L1：双协议分流 ===== 老帧（无 net_seq）原路径一寸不动
  {
    if (type === 'telemetry') return NET.telemetry(client, msg);
    // Tap 登录不进 NET.pre：避免把登录意图混进 gate.py 的意图/RTT 口径
    // （补充条款第 7 节「接登录不污染正在收的埋点数据」）。
    if (type === 'tap_login') return handleTapLogin(client, msg);
    if (type === 'net_events_since') return NET.eventsSince(client, msg);
    const _n = NET.pre(client, msg);
    if (_n && _n.reject) return;
  }
  if (!INTENTS.has(type)) return client.send({ type: 'error', msg: '未知意图：' + type });
  if (type === 'ping') { client.send({ type: 'pong', t: Date.now() }); return; }
  // 阶段3a：炼化期间什么都不能做（世界时钟 tick 仍推进，到期自动完成）
  const _lockP = playerOf(client.accountId);
  if (_lockP && _lockP.guRefine && !['hello', 'ping', 'chat_read', 'player_info'].includes(type))
    return client.send({ type: 'error', msg: '炼化期间不能进行任何操作（剩 ' +
      Math.max(0, _lockP.guRefine.untilDays - WORLD.days).toFixed(1) + ' 游戏天）' });
  // 3i：推演杀招期间与炼化同锁（世界时钟仍推进，到期自动完成）
  if (_lockP && _lockP.killmoveDeduce &&
      !['hello', 'ping', 'chat_read', 'player_info', 'killmove_query'].includes(type))
    return client.send({ type: 'error', msg: '推演杀招期间不能进行任何操作（剩 ' +
      Math.max(0, _lockP.killmoveDeduce.untilDays - WORLD.days).toFixed(1) + ' 游戏天）' });

  // event_id 幂等（hello/ping 除外，允许重连重放）
  if (type !== 'hello' && !store.once(String(msg.event_id || ''), client.accountId, type)) {
    return client.send({ type: 'error', msg: '重复 event_id，已忽略' });
  }

  // ===== 步骤 6：差量基线丢失时客户端主动请求整份快照 =====
  if (type === 'net_full_sync') {
    NET.resetPatch(client);
    push(p);
    return;
  }

  // ===== 3m：登录与注册（审核机制暂时移除） =====
  if (type === 'hello') {
    const id = String(msg.account_id || '').trim().slice(0, 40);
    const code = String(msg.code || '').trim();
    const pass = String(msg.password || msg.pass || '');
    if (!need(client, id, '缺少账号')) return;
    if (!need(client, /^[\w\u4e00-\u9fa5.-]{2,20}$/.test(id), '账号需 2~20 字（中英文 / 数字 / _ . -）')) return;
    if (!need(client, codes().includes(code), '邀请码无效')) return;
    const passHash = pass ? crypto.createHash('sha256')
      .update('qm3m|' + id + '|' + pass, 'utf8').digest('hex') : '';
    const acc0 = store.account(id);
    if (!acc0) {
      // 首次注册：必须设置密码（账号唯一由主键保证）
      if (!need(client, pass.length >= 4, '首次注册请设置至少 4 位密码')) return;
      if (!need(client, pass.length <= 64, '密码过长（最多 64 位）')) return;
    } else if (acc0.pass) {
      // 老账号：必须密码匹配（防止别人冒用你的账号 / 重复注册同名账号）
      if (!pass) return client.send({ type: 'error', msg: '该账号已存在，请输入密码登录（账号不可重复）' });
      if (!need(client, passHash === acc0.pass, '密码错误')) return;
    } else if (pass) {
      // 3l 及更早的老档没有密码：本次登录顺手补上
      store.setPass(id, passHash);
    }
    const acc = store.ensureAccount(id, code, passHash);
    client.accountId = id;
    client.state = 'approved';       // 3m：无需审核，注册即进
    // 步骤 6：能力协商。只有显式声明 caps.patch=1 的客户端才收差量；
    // 老包 / 浏览器老页不带该字段 → 永远原样全量，零新增下发字段。
    client.patchCap = !!(msg.caps && msg.caps.patch);
    // v0.1.2：同账号接管。旧连接已断开（重连）→ 静默接管、取消宽限；
    // 旧连接仍活跃（真·多端登录）→ 才提示「其他位置登录」并踢掉，避免两端互踢。
    const old = online.get(id);
    const reconnecting = !!(old && old !== client && old.closed) || grace.has(id);
    if (old && old !== client) {
      if (!old.closed) old.send({ type: 'notice', msg: '账号在其他位置登录' });
      try { old.socket.end(); } catch (e) {}
    }
    grace.delete(id);
    if (reconnecting) NET.onRejoin(id);   // 步骤 3：重连路径只落一条观测，不改下发
    let p = playerOf(id);

    // ===== 阶段1e：昵称唯一（服务端权威，客户端说了不算）=====
    const wantNick = E.normNick(!p ? msg.nick : p.nick);
    if (!need(client, wantNick.length > 0, '昵称不能为空（请填 1~16 个字）')) return;
    const owner = store.nickOwner(wantNick);
    if (owner && owner !== id) {
      client.send({ type: 'error', msg: (!p
        ? '昵称「' + wantNick + '」已被占用，请换一个'
        : '昵称「' + p.nick + '」与其他账号重复，请联系管理员改名：node server/admin.js rename ' + id + ' 新昵称') });
      store.audit(id, 'hello', { nick: wantNick }, 'nick_taken');
      return;
    }
    if (!owner && !store.nickClaim(wantNick, id)) {
      return client.send({ type: 'error', msg: '昵称登记失败，请稍后重试' });
    }

    online.set(id, client);
    // 阶段3c：登录成功立刻上报版本，前端据此判定「两端是否同一份包」
    client.send({ type: 'build', build_id: BUILD_ID, base: BUILD_BASE,
      patch: BUILD_PATCH, app: BUILD_DOC.app,
      intents_ok: MISSING_INTENTS.length === 0, missing: MISSING_INTENTS,
      intents: INTENTS.size });
    if (!p) {
      p = newPlayer(id, Object.assign({}, msg, { nick: wantNick }));
      // 本命蛊
      const bm = E.BENMING[p.birth];
      p.bag.push(bm); p.codexSeen.push(bm);
      log(p, '开窍后获得初始蛊【' + bm + '】· 未炼化状态，需在背包里点「炼化」');
      // v0.1.0：10 个开窍礼盒，每个可任选一只一转可用蛊
      for (let _i = 0; _i < 10; _i++) p.bag.push(GIFT_ITEM);
      log(p, '获得【' + GIFT_ITEM + '】×10 · 在背包点开可任选一转蛊');
      savePlayer(p);
      log(p, '账号注册成功，进入开窍大典');
    } else if (p.nick !== wantNick) {
      p.nick = wantNick;
      savePlayer(p);
    }
    log(p, (reconnecting ? '重新连接：' : '上线：') + E.gameDate(WORLD.days));
    savePlayer(p);
    push(p);
    store.audit(id, 'hello', { code }, 'approved');
    return;
  }

  // 以下意图必须已审核在线
  if (!need(client, client.accountId && client.state === 'approved' && online.get(client.accountId) === client,
    '请先登录')) return;
  const p = playerOf(client.accountId);
  if (!need(client, p, '玩家档不存在')) return;
  p.lastAct = Date.now(); p.idle = false;

  switch (type) {
    // ===== 开窍：按住由服务端按 0.2 秒推进 =====
    case 'kaiqiao_hold': {
      if (!need(client, p.phase === 'kaiqiao' && !p.kai.done, '当前不在开窍阶段')) break;
      p.kai.holding = !!msg.on;
      if (p.kai.holding && p.kai.settled) { p.kai.step = 0; p.kai.settled = false; }
      push(p); break;
    }
    case 'kaiqiao_pick': {
      if (!need(client, p.kai.done && p.kai.picked < 0, '三次未走完或已选择')) break;
      const i = Number(msg.index);
      if (!need(client, Number.isInteger(i) && p.kai.results[i], '无效天赋序号')) break;
      // 三次后只能选一个，不能重刷（CFG.KAI_REBRUSH=false）
      const r = p.kai.results[i];
      p.kai.picked = i;
      p.aptitude = r.name; p.seaRatio = r.sea;
      p.talentRate = CFG.TALENT_DAILY[r.name] || 0;
      p.phase = 'world';
      recalcStats(p); p.hp = p.hpMax; p.zhenyuan = p.zhenyuanMax;
      log(p, '开窍完毕：天赋【' + r.name + '】，元海 ' + E.seaText(r.sea) +
        '，每日 +' + (p.talentRate * 100).toFixed(1) + '% 所需经验');
      savePlayer(p); push(p); break;
    }

    // ===== 移动：服务端 BFS 寻路 + 逐格推进 =====
    case 'move_path': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.koPending && !p.moving && !p.fight, '当前不能移动')) break;
      const r = Number(msg.r), c = Number(msg.c);
      const wade = !!(E.canWade && E.canWade(p, r, c));   // 阶段2l：特殊涉水资格
      if (!E.passableWorld(r, c, wade)) {
        const tt = E.tileWorld(r, c);
        const why = E.WORLD.RIVER_NAMES.indexOf(tt) >= 0
          ? '大江不可移动、不可涉水，只能在渡口过江'
          : tt === E.WORLD.WADE ? '浅滩需特殊条件才能涉水'
          : '寨墙 / 山岩 / 空白地格不可选择';
        client.send({ type: 'toast', msg: why, warn: true, ms: 1000 }); break;
      }
      // 阶段2n：身份 / 令牌硬拦层（经济与武力不拦通行，站上去再申请进入）
      const gp = E.gatePlaceOf(r, c);
      if (gp && !E.passableWorldFor(p, r, c, wade)) {
        const gl = E.gateLayerAt(gp, r, c);
        const g = E.gateCheck(gp, gl, p);
        const L = (g.rule && g.rule.层 && g.rule.层[Math.min(gl, g.rule.层.length - 1)]) || {};
        const why = (g.miss && g.miss.length ? g.miss[0] : ('「' + gp + '·' + (L.名 || '核心') + '」不对外开放'));
        client.send({ type: 'toast', msg: why, warn: true, ms: 1800 }); break;
      }
      if (Math.abs(r - p.mapR) > E.WORLD.VIEW_RADIUS || Math.abs(c - p.mapC) > E.WORLD.VIEW_RADIUS) {
        client.send({ type: 'toast', msg: '超出视野范围', warn: true, ms: 1000 }); break;
      }
      if (r === p.mapR && c === p.mapC) { client.send({ type: 'toast', msg: '已经在该地块' }); break; }
      // 阶段2r / B31：赶路类冒险蛊取最高值扩大步数，不叠乘（G13）
      const q = E.findPathWorld(p.mapR, p.mapC, r, c, wade,
        E.WORLD.PATH_MAX_STEPS + adventureOfP(p).moveBonus);
      if (!q || !q.length) {
        client.send({ type: 'toast', msg: '有障碍挡路，无法到达该地块', warn: true, ms: 1000 }); break;
      }
      p.pathQueue = q; p.moving = true;
      log(p, '自动寻路 → r' + r + 'c' + c + '（' + q.length + ' 格）');
      push(p); break;
    }

    // ===== 阶段2n：申请进入势力层级（权威扣费 / 验令牌 / 落规矩标记） =====
    case 'gate_enter': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能申请进入')) break;
      const place = String(msg.place || E.gatePlaceOf(p.mapR, p.mapC) || '');
      if (!place || !E.gateRuleOf(place)) {
        client.send({ type: 'toast', msg: '此处没有进入门槛', warn: true }); break;
      }
      const layer = (msg.layer === undefined || msg.layer === null)
        ? E.gateLayerAt(place, p.mapR, p.mapC) : Math.max(0, Math.min(3, Number(msg.layer) || 0));
      // 只允许申请「当前所在格」或相邻可达层，拒绝远程越级申请
      const here = E.gatePlaceOf(p.mapR, p.mapC);
      if (place !== here) {
        client.send({ type: 'toast', msg: '请先走到该地点再申请进入', warn: true }); break;
      }
      const g = E.gateCheck(place, layer, p);
      if (g.passed) { client.send({ type: 'toast', msg: '已验过 ' + g.层名 + '，无需重复缴纳' }); break; }
      if (!g.ok) {
        client.send({ type: 'toast', msg: '未能进入「' + place + '·' + g.层名 + '」：' + g.miss.join('；'), warn: true, ms: 2200 });
        log(p, '申请进入 ' + place + '·' + g.层名 + ' 被拒：' + g.miss.join('；'));
        break;
      }
      if (g.cost > 0) {
        p.stones = Math.max(0, (p.stones || 0) - g.cost);
        log(p, '入 ' + place + '·' + g.层名 + '，缴纳 ' + g.cost + ' 枚元石');
      } else {
        log(p, '通过 ' + place + '·' + g.层名 + ' 的身份 / 令牌核验');
      }
      p.gatePass[place + '#' + layer] = true;
      const L = (g.rule && g.rule.层 && g.rule.层[Math.min(layer, g.rule.层.length - 1)]) || {};
      (L.规则 || []).forEach(x => { if (p.gateRules.indexOf(x) < 0) p.gateRules.push(x); });
      savePlayer(p); push(p);
      client.send({ type: 'toast', msg: '已进入 ' + place + ' · ' + g.层名
        + (g.cost ? '（-' + g.cost + ' 元石）' : '') + (g.hints.length ? '｜' + g.hints[0] : '') });
      break;
    }

    // ===== v0.1.0：开窍礼盒（任选一只一转可用蛊）=====
    case 'gift_open': {
      const name = String(msg.gu || '');
      if (!need(client, !p.dead, '当前不能开礼盒')) break;
      const gi = (p.bag || []).indexOf(GIFT_ITEM);
      if (!need(client, gi >= 0, '没有可用的' + GIFT_ITEM)) break;
      if (!need(client, GIFT_POOL.includes(name), '该蛊不在一转可用列表')) break;
      p.bag.splice(gi, 1);
      grantGu(p, name, GIFT_ITEM);
      savePlayer(p); push(p);
      client.send({ type: 'toast', msg: '礼盒开启：获得未炼化蛊【' + name + '】· 剩余礼盒 ' +
        p.bag.filter(x => x === GIFT_ITEM).length + ' 个' });
      break;
    }
    case 'hotfix_query': {
      // 页面询问当前热更基线（native 层另有更精确的版本注入）
      let mf = null;
      try { mf = JSON.parse(fs.readFileSync(path.join(ROOT, 'hotfix', 'manifest.json'), 'utf8')); }
      catch (e) {}
      // manifest 是 {payload, sig} 签名结构，版本在 payload 内；兼容早期扁平格式
      let hv = BUILD_ID;
      try {
        if (mf && mf.payload) hv = (JSON.parse(mf.payload).version) || hv;
        else if (mf && mf.version) hv = mf.version;
      } catch (e) {}
      client.send({ type: 'hotfix', version: hv,
        base: BUILD_BASE, endpoint: '/hotfix/manifest.json',
        min_native: (BUILD_DOC.hotfix || {}).min_native || 16 });
      break;
    }

    // ===== 阶段2u：用户批注裁定新增协议（组队 / 摆摊 / 传送 / 隐藏悬赏 / 杀招 / 审核） =====
    case 'team_invite': {
      if (!need(client, p.phase === 'world' && !p.dead, '当前不能组队')) break;
      const to = String(msg.to || ''), q = playerOf(to);
      if (!need(client, q && online.has(to), '对方不在线')) break;
      if (!need(client, q.mapR === p.mapR && q.mapC === p.mapC, '对方不在同一格')) break;
      teamInvites.set(to, p.accountId);
      const c = online.get(to);
      if (c) c.send({ type: 'team_invite', from: p.accountId, nick: p.nick });
      log(p, '向 ' + q.nick + ' 发起组队邀请'); push(p); break;
    }
    case 'team_accept': {
      const from = teamInvites.get(p.accountId);
      if (!need(client, !!from, '没有待处理的组队邀请')) break;
      teamInvites.delete(p.accountId);
      const q = playerOf(from);
      if (!need(client, !!q, '邀请人已离线')) break;
      const members = [...new Set([from, p.accountId, ...(q.party || []), ...(p.party || [])])].slice(0, 4);
      for (const id of members) {
        const m = playerOf(id); if (!m) continue;
        m.party = members.filter(x => x !== id); savePlayer(m); push(m);
        log(m, '组队成功：队伍 ' + members.length + ' 人（助战单位与玩家同级）');
      }
      break;
    }
    case 'team_leave': {
      const old = p.party || [];
      p.party = []; savePlayer(p); push(p);
      for (const id of old) { const m = playerOf(id); if (m) { m.party = (m.party || []).filter(x => x !== p.accountId); savePlayer(m); push(m); } }
      log(p, '已离开队伍'); break;
    }
    case 'stall_list': {
      sendStall(client, p); break;
    }
    case 'stall_add': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能摆摊')) break;
      // 阶段3d：客户端历史版本未传 kind，导致物品也一律被「尚未炼化」拒绝。
      // 这里以服务端权威物品表兜底：固定物品永远可上架，蛊虫才要求已炼化。
      const _name0 = String(msg.name || '');
      const _isItem = !!ITEM_ALL[_name0] || String(msg.kind || '') === '物品';
      if (!need(client, _isItem || (p.refinedGu || []).includes(_name0),
                '这只蛊尚未炼化，请先在背包里点「炼化」完成后再上架')) break;
      const name = _name0, qty = E.clamp(parseInt(msg.qty, 10) || 1, 1, 99);
      const price = Math.max(1, parseInt(msg.price, 10) || 1);
      if (!need(client, !(p.equipped || []).includes(name), '【' + name + '】在空窍中，不能上架')) break;
      const fixed = !!ITEM_ALL[name];
      let ok = false;
      if (fixed || (p.inventory && p.inventory[name] >= qty)) { p.inventory[name] -= qty; ok = true; }
      else if ((p.bag || []).filter(n => n === name).length >= qty) {
        let left = qty; p.bag = p.bag.filter(n => { if (n === name && left > 0) { left--; return false; } return true; }); ok = true;
      } else if ((p.guStock || {})[name] >= qty) { p.guStock[name] -= qty; ok = true; }
      if (!need(client, ok, '背包数量不足或物品不可上架')) break;
      const it = { id: 'S' + crypto.randomBytes(5).toString('hex'), seller: p.accountId,
        sellerNick: p.nick, name, qty, price, kind: fixed ? '物品' : '蛊虫', 元石: false };
      WORLD.stalls = WORLD.stalls || []; WORLD.stalls.push(it); persistWorld();
      log(p, '摆摊上架【' + name + '】×' + qty + '，单价 ' + price + ' 元石（成交收 1% 手续费）');
      savePlayer(p); push(p); sendStall(client, p);
      break;
    }
    case 'stall_buy': {
      const id = String(msg.id || ''), list = WORLD.stalls || [];
      const i = list.findIndex(x => x.id === id);
      if (!need(client, i >= 0, '摊位不存在')) break;
      const it = list[i];
      if (!need(client, it.seller !== p.accountId, '不能买自己的摊位')) break;
      const qty = E.clamp(parseInt(msg.qty, 10) || 1, 1, it.qty);
      const total = it.price * qty, fee = E.stallFee(total);
      if (!need(client, p.stones >= total, '元石不足（需 ' + total + '）')) break;
      p.stones -= total;
      if (it.kind === '物品') p.inventory[it.name] = (p.inventory[it.name] || 0) + qty;
      else for (let k = 0; k < qty; k++) grantGu(p, it.name, '摆摊');
      const seller = playerOf(it.seller);
      if (seller) { seller.stones += total - fee; log(seller, '摊位成交【' + it.name + '】×' + qty +
        '：+' + (total - fee) + ' 元石（已扣 1% 手续费 ' + fee + '）'); savePlayer(seller); push(seller); }
      it.qty -= qty; if (it.qty <= 0) list.splice(i, 1);
      persistWorld(); log(p, '买下【' + it.name + '】×' + qty + '，付 ' + total + ' 元石');
      savePlayer(p); push(p); sendStall(client, p);
      break;
    }
    case 'stall_cancel': {
      const id = String(msg.id || ''), list = WORLD.stalls || [];
      const i = list.findIndex(x => x.id === id && x.seller === p.accountId);
      if (!need(client, i >= 0, '摊位不存在或不是你的')) break;
      const it = list[i];
      if (it.kind === '物品') p.inventory[it.name] = (p.inventory[it.name] || 0) + it.qty;
      else { p.guStock = p.guStock || {}; p.guStock[it.name] = (p.guStock[it.name] || 0) + it.qty; }
      list.splice(i, 1); persistWorld();
      log(p, '撤摊【' + it.name + '】×' + it.qty + '，已退回'); savePlayer(p); push(p);
      sendStall(client, p);
      break;
    }
    case 'teleport': {
      if (!need(client, !p.fight && !p.koPending && !p.dead, '战斗 / 昏迷中不能传送')) break;
      const rad = E.teleportRadiusOf(p.equipped || []);
      if (!need(client, rad > 0, '需先装备洞地蛊 / 星门蛊（冒险层）')) break;
      const r = Number(msg.r), c = Number(msg.c);
      if (!need(client, Number.isInteger(r) && Number.isInteger(c), '坐标非法')) break;
      const tile = E.tileWorld(r, c);
      if (!need(client, !!tile && isExplored(p, r, c) &&
        Math.abs(r - p.mapR) <= rad && Math.abs(c - p.mapC) <= rad,
        '目标需已探索（无迷雾）、在传送半径 ' + rad + ' 格内且可通行')) break;
      p.mapR = r; p.mapC = c; p.pathQueue = []; p.moving = false;
      exploreAround(p, r, c);
      log(p, '冒险层传送【' + (p.equipped || []).find(n => E.U2.TELEPORT[n]) + '】→ r' +
        r + 'c' + c + '（' + tile + '）'); savePlayer(p); push(p); break;
    }
    case 'hidden_task': {
      if (!need(client, tileOf(p) === '酒肆', '不在酒肆')) break;
      syncTask(p);
      if (!need(client, taskList(p).length < TASK_CAP, '在身任务已满（最多 ' + TASK_CAP + ' 条）')) break;
      const fk = factionKey(p), id = 'hidden_' + E.hashStr(p.accountId + '|' + E.dateParts(WORLD.days).key);
      const spot = E.taskEventSpot(fk, ['路', '草地'], [{ r: p.mapR, c: p.mapC }], E.hashStr(id));
      if (!need(client, !!spot, '寨内暂无可用空地')) break;
      const _ht = { id, name: '酒肆·隐藏悬赏', remain: CFG.TASK_DAYS, faction: fk, done: false,
        完成文本: '这单子不入榜，酒钱照付。', hidden: true,
        event: { r: spot.r, c: spot.c, tile: spot.tile, 委托名: '酒肆·隐藏悬赏',
          战斗怪: '野猪', done: false } };
      taskList(p).push(_ht); syncTask(p);
      log(p, '酒肆接下隐藏悬赏（不入悬赏榜）· ' + CFG.TASK_DAYS + ' 游戏天，打赢寨内空地那场即可提交');
      savePlayer(p); push(p); break;
    }
    case 'killmove_query': {
      client.send({ type: 'killmoves', 未开放: false, 推演: (p.zhuan || 1) >= 2,
        killmove: p.killmove || null, killmoves: p.killmoves || [],
        killmovePending: p.killmovePending || null, killmoveDeduce: p.killmoveDeduce || null,
        zhuan: p.zhuan || 1,
        说明: '阶段3i：二转解锁推演；核心蛊+至少2辅助蛊可推演（1 游戏天）；完成命名后收录，战斗中可释放' });
      break;
    }
    case 'killmove_set': {
      // 3i：推演装配。至少二转；只允许已解锁圆、空窍已有蛊、不重复。
      if (!need(client, (p.zhuan || 1) >= 2, '杀招推演需至少二转实力')) break;
      if (!need(client, !p.killmoveDeduce && !p.killmovePending, '推演中 / 待命名时不能改圆')) break;
      const raw = Array.isArray(msg.slots) ? msg.slots.slice(0, 10) : [];
      const slots = new Array(10).fill(null);
      for (let i = 0; i < 10; i++) { const x = raw[i]; slots[i] = (x == null || x === '') ? null : String(x); }
      const auxMax = Math.min(9, p.zhuan || 1);
      for (let i = auxMax + 1; i <= 9; i++) slots[i] = null;
      const used = slots.filter(Boolean);
      if (!need(client, new Set(used).size === used.length, '同一只蛊不能重复放入杀招')) break;
      const bad = used.find(n => !(p.equipped || []).includes(n));
      if (!need(client, !bad, '杀招只能放入空窍里已有的蛊虫：' + (bad || ''))) break;
      if (!need(client, used.length <= auxMax + 1, '超出已解锁圆数量（' + (auxMax + 1) + ' 个）')) break;
      p.killmove = { core: slots[0], aux: slots.slice(1, 10) };
      log(p, '杀招推演：已装配 ' + used.length + ' 只蛊');
      savePlayer(p); push(p);
      client.send({ type: 'killmoves', 推演: true, killmove: p.killmove,
        说明: '已保存杀招推演装配' });
      break;
    }
    case 'killmove_deduce_start': {
      if (!need(client, (p.zhuan || 1) >= 2, '杀招推演需至少二转实力')) break;
      if (!need(client, !p.killmoveDeduce, '已有杀招在推演中')) break;
      if (!need(client, !p.killmovePending, '请先为已推演完成的杀招取名')) break;
      const slots = kmSlotsOf(p), aux = slots.slice(1).filter(Boolean);
      if (!need(client, slots[0] && aux.length >= 2, '需放入核心蛊 + 至少 2 个辅助蛊才能推演')) break;
      const used = slots.filter(Boolean);
      const bad = used.find(n => !(p.equipped || []).includes(n));
      if (!need(client, !bad, '组成蛊需全部在空窍中：' + (bad || ''))) break;
      const dm = used.find(n => E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n));
      if (!need(client, !dm, '【' + (dm || '') + '】损伤期不可推演')) break;
      p.killmoveDeduce = { slots: slots.slice(), fromDays: WORLD.days, untilDays: WORLD.days + 1 };
      log(p, '开始推演杀招（' + used.length + ' 只蛊）· 需 1 游戏天，期间不能进行任何操作');
      savePlayer(p); push(p);
      client.send({ type: 'killmoves', 说明: '推演已开始 · 需 1 游戏天' });
      break;
    }
    case 'killmove_name': {
      if (!need(client, p.killmovePending, '没有待命名的杀招')) break;
      const name = String(msg.name == null ? '' : msg.name).trim().slice(0, 16);
      if (!need(client, name, '杀招名不能为空')) break;
      if (!need(client, !(p.killmoves || []).some(k => k.name === name), '已有同名杀招')) break;
      const st = p.killmovePending.stats || kmStats(p.killmovePending.slots || [], p);
      const id = 'K' + crypto.randomBytes(6).toString('hex');
      const km = { id, name, zhuan: p.zhuan, xiao: p.xiao,
        slots: (p.killmovePending.slots || []).slice(), gu: st.gu,
        value: st.value, zy: st.zy, cd: st.cd, traits: st.traits, moon: st.moon,
        statusLayers: st.statusLayers, effects: st.effects, rank: st.rank,
        createdDays: WORLD.days };
      (p.killmoves = p.killmoves || []).push(km);
      p.killmovePending = null;
      log(p, '杀招推演完成并命名【' + name + '】· 数值 ' + st.value + ' / 真元 ' + st.zy +
        ' / 冷却参考 ' + st.cd + ' 回合');
      savePlayer(p); push(p);
      client.send({ type: 'killmoves', 说明: '杀招【' + name + '】已收录到「已有杀招」', killmoves: p.killmoves });
      break;
    }
    case 'killmove_delete': {
      const id = String(msg.id || '');
      const before = (p.killmoves || []).length;
      p.killmoves = (p.killmoves || []).filter(k => k.id !== id && k.name !== id);
      if (!need(client, p.killmoves.length < before, '没有这个杀招')) break;
      log(p, '删除杀招 ' + id);
      savePlayer(p); push(p);
      client.send({ type: 'killmoves', 说明: '杀招已删除', killmoves: p.killmoves });
      break;
    }
    case 'nick_audit': {
      client.send({ type: 'nick_audit', state: p.nickAudit || '无需审核',
        说明: '3m：注册即放行，无需人工审核；昵称仅做全服唯一校验' });
      break;
    }

    case 'gu_craft': {
      // 3j：玉盘投料。服务端权威校验 + 服务端 rng 一次性裁定，到期入库。
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能炼制')) break;
      if (!need(client, !p.guRefine && !p.killmoveDeduce, '炼化 / 推演杀招期间不能炼制')) break;
      ensureCraftInjected();
      const mode = msg.mode === 'refine' ? 'refine' : 'create';
      const rid = String(msg.recipe_id || '');
      const rec = mode === 'refine' ? CRAFT_RECIPES[rid] : null;
      if (mode === 'refine' && !need(client, !!rec, '请先选择合炼目标配方')) break;
      const chk = craftCheckItems(p, Array.isArray(msg.items) ? msg.items : []);
      if (!need(client, chk.ok, chk.reason)) break;
      const used = chk.used, pool = craftPool(p);
      let res = null, days = 1, costZy = 80, costStone = 20, jobName = '自创蛊';
      if (mode === 'create') {
        res = GuCreate.createGu(used, pool, CRAFT_PROTOS, null, { random: rng }, true);
      } else {
        const { mats, gus } = craftSplit(p);
        const tp = CRAFT.原型[rec.输出蛊虫] ||
                   CRAFT.原型[(CRAFT_TARGETS[rid] || {})['输出蛊']] || null;
        const d = GuCreate.refineDecision(rec, used, mats, gus, tp, null, { random: rng });
        if (!need(client, d.路径 !== '不可合炼', '不可合炼：' + d.说明)) break;
        const vec = d.自由路径 || {};
        const V = vec.材料池 || GuCreate.calcPoolVector(used, pool) || { S: 0 };
        const eff = Number(vec.有效匹配度 || 0);
        const L = Number((vec.转数闸 || {}).L || 1);
        const success = rng() < Number(d.成功率 || 0);
        if (success) {
          const fv = tp ? GuCreate.calcFinalValues(tp, V, eff, L, null, 'none') : { 数值: {} };
          res = { 结果: '成功', 产物: rec.输出蛊虫, 产物转数: rec.输出转数 || L,
            产物类别: tp ? tp.产物类别 : '战斗蛊', 变体类型: 'none',
            数值: fv.数值 || {}, 非战斗效果: fv['非战斗效果'] || null,
            原型: tp ? tp.名称 : rec.输出蛊虫, 匹配度: Number(vec.匹配度 || 0),
            材料池: V, 路径: d.路径 };
        } else {
          const sv = Number(V.S || 0);
          res = { 结果: sv > 4.5 ? '炸蛊' : (sv >= 3 ? '废蛊' : '失败'), 材料池: V,
            失败原因: '炼制未成（' + d.路径 + ' 路径 · 成功率 ' +
              Math.round(Number(d.成功率 || 0) * 100) + '%）',
            材料损失: sv > 2 ? '全损' : '50%' };
        }
        days = Math.max(1, Number(rec.游戏日 || 1));
        costZy = Number(rec.真元成本 || 0); costStone = Number(rec.元石成本 || 0);
        jobName = rec.配方名 || '合炼';
      }
      if (!need(client, p.zhenyuan >= costZy, '真元不足（需 ' + costZy + '）')) break;
      if (!need(client, p.stones >= costStone, '元石不足（需 ' + costStone + '）')) break;
      // createGu 把数值放在 计算.数值；统一回写，产物 / 结果弹窗 / 战斗注入共用
      if (res && res.计算 && res.计算.数值 && !Object.keys(res.数值 || {}).length)
        res.数值 = res.计算.数值;
      if (res && res.计算 && !res.非战斗效果 && res.计算['非战斗效果'])
        res.非战斗效果 = res.计算['非战斗效果'];
      if (!need(client, (p.craftJobs || []).length < 3, '同时最多 3 个炼制任务')) break;
      p.zhenyuan -= costZy; p.stones -= costStone;
      craftDeduct(p, used);
      p.craftJobs = p.craftJobs || [];
      const jid = 'C' + crypto.randomBytes(6).toString('hex');
      p.craftJobs.push({ id: jid, 名称: jobName, mode, items: used,
        recipe: rec ? { 输出蛊虫: rec.输出蛊虫, 输出转数: rec.输出转数 } : null,
        result: res, fromDays: WORLD.days, untilDays: WORLD.days + days });
      log(p, '玉盘投入 ' + used.length + ' 种 · ' + jobName + ' · 需 ' + days +
        ' 游戏天（结果已由服务端裁定，到期入库）');
      savePlayer(p); push(p); break;
    }

    // ===== 商铺：蛊可以出售 =====
    case 'shop_trade': {
      const mode = msg.mode === 'sell' ? 'sell' : 'buy';
      const name = String(msg.item || ''), qty = E.clamp(parseInt(msg.qty, 10) || 1, 1, CFG.QTY_MAX_BUY);
      const fixed = ITEM_ALL[name];
      const bagIdx = p.bag.indexOf(name);
      const own = fixed ? (p.inventory[name] || 0) : (bagIdx >= 0 ? 1 : 0);
      const price = fixed ? (mode === 'buy' ? fixed.买价 : fixed.卖价)
        : (E.CFG.GU_SELL[(GU_BY_NAME[name] || {}).转数 || 1]);
      if (mode === 'buy') {
        if (!need(client, fixed, '该物品不可购买')) break;
        if (fixed.仅酒肆 && tileOf(p) !== '酒肆') {
          client.send({ type: 'toast', msg: name + ' 只在酒肆出售', warn: true }); break;
        }
        if (!need(client, p.stones >= price * qty, '元石不足')) break;
        p.stones -= price * qty; p.inventory[name] = (p.inventory[name] || 0) + qty;
        log(p, '买入 ' + name + ' ×' + qty + '，付 ' + price * qty + ' 元石');
      } else {
        if (!need(client, !(p.equipped || []).includes(name),
          '【' + name + '】已放入空窍，不能出售，请先卸下')) break;
        if (!need(client, own >= qty, '背包数量不足')) break;
        if (fixed) p.inventory[name] -= qty;
        else { p.bag.splice(bagIdx, 1); dropEquipped(p, name); }   // 蛊可以出售，已装备的自动卸下
        p.stones += price * qty;
        log(p, '卖出 ' + name + ' ×' + qty + '，得 ' + price * qty + ' 元石');
      }
      savePlayer(p); push(p); break;
    }

    // ===== 酒肆：买酒在商铺弹窗里走 shop_trade('青竹酒')；这里只管饮用 =====
    case 'drink': {
      if (!need(client, (p.inventory['青竹酒'] || 0) > 0, '背包里没有青竹酒')) break;
      p.inventory['青竹酒']--;
      p.wineUntilDays = WORLD.days + CFG.WINE.days;
      log(p, '饮用青竹酒：伤害 +' + ((CFG.WINE.damageMul - 1) * 100) + '%、战斗速度 ' +
        CFG.WINE.speedDelta + ' 点，持续 ' + CFG.WINE.days + ' 游戏天');
      savePlayer(p); push(p); break;
    }
    case 'inn_rest': {
      if (!need(client, tileOf(p) === '客栈', '不在客栈')) break;
      p.hp = Math.round(p.hpMax * CFG.INN_HEAL);
      log(p, '客栈休息：气血回满 ' + p.hp + '/' + p.hpMax);
      savePlayer(p); push(p); break;
    }
    case 'inn_news': {
      if (!need(client, tileOf(p) === '客栈', '不在客栈')) break;
      client.send({ type: 'toast', msg: '〔消息内容留空，由你写〕当前只做机制钩子：客栈可打听消息。' });
      log(p, '客栈打听消息（内容留空）'); push(p); break;
    }

    // ===== 元石 buff =====
    case 'use_stone': {
      if (!need(client, p.expBuffDays < CFG.STONE_BUFF_LOCK, '元石加成已有 97~99 天，不可再使用')) break;
      if (!need(client, p.stones >= 1, '元石不足')) break;
      p.stones--; p.expBuffDays = Math.min(CFG.STONE_BUFF_MAX, p.expBuffDays + CFG.STONE_BUFF_DAYS);
      log(p, '使用 1 元石：每日 +2% 经验，剩余 ' + p.expBuffDays.toFixed(1) + ' 天');
      savePlayer(p); push(p); break;
    }

    // ===== 战斗 =====
    case 'battle_start': {
      if (!need(client, !p.fight && !p.koPending && !p.dead, '当前不能开战')) break;
      const kind = msg.kind === 'boarKing' ? 'boarKing'
        : msg.kind === 'boar' ? 'boar' : 'arena';
      const enemy = E.makeEnemy(kind, p.hpMax);
      // 青竹酒：战斗速度 -5（只影响战斗，不影响地图移动）
      const spd = Math.max(1, p.speed + (p.wineUntilDays > WORLD.days ? CFG.WINE.speedDelta : 0));
      p.fight = {
        kind, running: true,
        units: [{ id: 'me', name: p.nick, speed: spd, hp: p.hp, max: p.hpMax, atk: p.power, me: true }, enemy].concat(partyAllies(p)),
        progress: { me: 0, e1: 0 }, logs: []
      };
      p.cooldowns = {}; p.buffs = {}; p.wet = 0; p.hots = {};
      log(p, (kind === 'boar' ? '遭遇野猪' : '进入闯关') + '：战斗速度 ' + spd);
      push(p); break;
    }
    // 阶段2p：委托事件战斗——必须站在服务端刷出的那格空地才能触发
    case 'task_event_start': {
      syncTask(p);
      const _te = pickTask(p, msg.task_id ? String(msg.task_id) : null, false);
      if (!need(client, !!_te && !_te.done && _te.event && !_te.event.done,
        '没有待处理的委托事件')) break;
      const ev = _te.event;
      if (!need(client, p.mapR === ev.r && p.mapC === ev.c, '需走到委托事件所在空地')) break;
      if (!need(client, !p.fight && !p.koPending && !p.dead, '当前不能开战')) break;
      const t = TASK_BY_ID[_te.id];
      let enemy = null, profile = null;
      if (t && t.战斗种类 === 'profile' && MOB_BY_POINT[t.怪表点位]) {
        const pt = MOB_BY_POINT[t.怪表点位];
        profile = (t.战斗档 === 'boss' ? pt.首领 : (pt.普通怪 || [])[0]) || pt.首领 || null;
      }
      if (profile) enemy = E.makeEnemy('profile', p.hpMax, profile);
      else enemy = E.makeEnemy(t && t.战斗种类 === 'boarKing' ? 'boarKing' : 'boar', p.hpMax);
      const spd = Math.max(1, p.speed + (p.wineUntilDays > WORLD.days ? CFG.WINE.speedDelta : 0));
      p.fight = {
        kind: 'task', taskEvent: true, taskId: _te.id, running: true, profile,
        units: [{ id: 'me', name: p.nick, speed: spd, hp: p.hp, max: p.hpMax, atk: p.power, me: true }, enemy].concat(partyAllies(p)),
        progress: { me: 0, e1: 0 }, logs: []
      };
      p.cooldowns = {}; p.buffs = {}; p.wet = 0; p.hots = {};
      log(p, '委托事件【' + _te.name + '】触发：' + enemy.name +
        '（寨内空地 r' + ev.r + 'c' + ev.c + '）· 打赢即算完成');
      savePlayer(p); push(p); break;
    }
    case 'battle_action': {
      if (!need(client, p.waitingAction && p.fight, '未轮到你行动')) break;
      // 3i：杀招释放（与蛊虫 / 普攻 / 调息互斥，单次 1 项）
      const kmId = String(msg.killmove || '');
      if (kmId) {
        const km = (p.killmoves || []).find(k => k.id === kmId || k.name === kmId);
        if (!need(client, km, '杀招不存在')) break;
        const u = killmoveUsable(p, km, p.cooldowns || {}, p.zhenyuan);
        if (!need(client, u.ok, u.reason)) break;
        const res = castKillmove({ units: p.fight.units, player: p, worldDays: WORLD.days }, km, p);
        res.logs.forEach(x => log(p, x));
        p.hp = p.fight.units[0].hp;
        p.waitingAction = false;
        if (res.win || p.fight.units.filter(u => u.hp > 0 && !u.noAct && !u.summon).length <= 1) finishBattle(p, res.win);
        else p.fight.running = true;
        savePlayer(p); push(p); break;
      }
      // 阶段2o：一次行动只可释放 1 只蛊虫（杀招走上面分支）
      const allSeq = Array.isArray(msg.seq) ? msg.seq : [];
      const seq = allSeq.slice(0, E.CFG.CAST_LIMIT);
      const equipped = p.equipped || [];
      const raw = [...new Set(seq)];        // 只有这 1 项参与裁决
      const rawAll = [...new Set(allSeq)];  // 全部提交项只用于给出提示，不参与结算
      if (allSeq.length > seq.length)
        log(p, '一次行动只能释放 ' + E.CFG.CAST_LIMIT + ' 个施放项（蛊虫 / 杀招），多余 ' +
          (allSeq.length - seq.length) + ' 项已忽略');
      // 阶段2e：4~5 转蛊需达对应转数；1~3 转已收录蛊虫全部可释放
      const uniq = raw.filter(n => E.GU_SKILLS[n] && E.canCastGu(n, p.zhuan) &&
        p.bag.includes(n) && equipped.includes(n) &&
        !E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n));
      raw.filter(n => E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n))
        .forEach(n => log(p, '【' + n + '】处于损伤期，效果不生效、不可使用'));
      rawAll.filter(n => E.GU_SKILLS[n] && !E.canCastGu(n, p.zhuan))
        .forEach(n => log(p, '【' + n + '】' + E.guRankOf(n) + ' 转蛊，需达对应转数才能释放'));
      rawAll.filter(n => E.GU_SKILLS[n] && E.canCastGu(n, p.zhuan) &&
        p.bag.includes(n) && !equipped.includes(n))
        .forEach(n => log(p, '【' + n + '】未放入空窍，不能释放，效果不生效'));
      // 3k：蛊虫 + 普攻组合，resolvePlayerAction 本身就是「先 seq 后 doAttack」
      if (uniq.length && msg.attack)
        log(p, '组合行动：先释放【' + uniq.join('、') + '】，再普攻');
      const res = E.resolvePlayerAction(
        { units: p.fight.units, player: p, worldDays: WORLD.days },
        uniq, !!msg.attack, !!msg.rest
      );
      res.logs.forEach(s => log(p, s));
      p.hp = p.fight.units[0].hp;
      p.waitingAction = false;
      if (res.win || p.fight.units.filter(u => u.hp > 0 && !u.noAct && !u.summon).length <= 1) finishBattle(p, res.win);
      else p.fight.running = true;
      savePlayer(p); push(p); break;
    }
    case 'battle_leave': {
      // 3h：切磋中任一方离开 → 双方战斗面板一起退出（服务端权威清场）
      const sid = p.fight && p.fight.sparId;
      if (sid) {
        const sp = sparFights.get(sid);
        if (sp) endSpar(sp, sp.a === p.accountId ? 'b' : 'a', 'leave');
        else { p.fight = null; p.waitingAction = false; log(p, '离开战斗'); push(p); }
      } else {
        if (p.fight) { p.fight = null; p.waitingAction = false; log(p, '离开战斗'); }
        push(p);
      }
      break;
    }
    case 'map_mark': {
      // 阶段2c：放大地图的标记，服务端权威存档；text 为空 = 删除该格标记
      const r = Number(msg.r), c = Number(msg.c);
      if (!Number.isInteger(r) || !Number.isInteger(c) ||
          r < 0 || r >= EXPL_ROWS || c < 0 || c >= EXPL_COLS) break;
      const text = String(msg.text == null ? '' : msg.text).trim().slice(0, 24);
      const kind = E.markKindOf(msg.kind);   // B23：分类颜色区分
      p.marks = (p.marks || []).filter(m => !(m.r === r && m.c === c));
      if (text) p.marks.push({ r, c, text, kind });
      if (p.marks.length > 60) p.marks = p.marks.slice(-60);
      log(p, text ? ('地图标记 r' + r + 'c' + c + '：' + text)
                  : ('移除地图标记 r' + r + 'c' + c));
      savePlayer(p); push(p); break;
    }

    // ===== 悬赏 / 功绩商店 =====
    case 'accept_task': {
      syncTask(p);
      if (!need(client, tileOf(p) === '悬赏榜' && taskList(p).length < TASK_CAP,
        '不在悬赏榜或在身任务已满（最多 ' + TASK_CAP + ' 条）')) break;
      const fk = factionKey(p), b = boardFor(p), z = Math.max(1, Math.min(5, Number(p.zhuan) || 1));
      const tid = String(msg.task_id || '');
      // 旧客户端不带 task_id 时取榜首，保持兼容；带 id 时必须确实在本次榜上
      let t = TASK_BY_ID[tid];
      const onBoard = b.items.some(x => x.id === tid);
      const joint = !!(TASK2_BY_ID[tid] && TASK2_BY_ID[tid].联署);
      if (!t || !onBoard || (t.发榜寨 !== fk && !joint)) t = TASK_BY_ID[b.items[0] && b.items[0].id];
      if (!need(client, !!t, '榜上没有这张委托')) break;
      const bi = b.items.find(x => x.id === t.id) || {};
      // v0.1.8：只接「与玩家当前转数相等」的榜单任务（boardFor 已按 z 过滤，这里再兜一道）
      if (!need(client, !bi.转数档 || Number(bi.转数档) === z, '该委托不是你当前转数的榜单')) break;
      // 阶段2p：守夜 / 守护 / 巡查 / 采集统一合理化为「寨内空地刷一个战斗事件」，不做夜晚判定
      const spot = E.taskEventSpot(fk, t.偏好格, [{ r: p.mapR, c: p.mapC }],
        E.hashStr(p.accountId + '|' + t.id));
      if (!need(client, !!spot, '寨内暂无可用空地')) break;
      const _nt = {
        id: t.id, name: t.委托名, remain: CFG.TASK_DAYS, faction: fk, done: false,
        完成文本: t.完成文本,
        辑: t.辑 || '第一辑', 难度档: t.难度档 || null, 转数档: t.转数档 || null,
        联署: !!joint || !!t.联署,
        // 3l：第二辑奖励随任务存档，提交时按数值发；第一辑仍走 CFG.TASK_STONE
        reward: t.辑 === '第二辑' ? {
          元石: t.奖励元石, 材料: t.奖励材料 || [],
          配方: bi.奖励配方 || t.奖励配方 || null
        } : null,
        提交物: (t.目标明细 ? (t.目标明细.mat || []).concat(t.目标明细.gu || []) : []),
        event: { r: spot.r, c: spot.c, tile: spot.tile, 委托名: t.委托名,
          战斗怪: t.战斗怪, done: false }
      };
      taskList(p).push(_nt); syncTask(p);
      log(p, '接取悬赏【' + t.委托名 + '】· 发榜寨 ' + fk + '，' + CFG.TASK_DAYS + ' 游戏天；在身 ' +
        taskList(p).length + '/' + TASK_CAP + '；' + TASK_BOARD_TEXT.board_accept);
      log(p, '委托事件已刷在寨内空地 r' + spot.r + 'c' + spot.c + '（' + spot.tile +
        '）：走过去触发一场战斗，打赢就算完成，回来交差');
      if (t.辑 === '第二辑') {
        log(p, '委托【' + t.委托名 + '】· ' + (t.难度档 || '') + ' ' + z + ' 转榜 · 奖励 元石 ' +
          t.奖励元石 + (_nt.提交物.length ? ' · 提交物 ' + _nt.提交物.map(x => x.名称 + '×' + x.数量).join('、') : ''));
        if (t.难度档 === 'D4') log(p, TASK_BOARD_TEXT.board_2nd_high_turn);
        if (_nt.联署) log(p, TASK_BOARD_TEXT.board_2nd_joint);
      }
      push(p); break;
    }
    // ===== 阶段2r：施工单新意图 =====
    case 'gu_refine': {   // 阶段3a：手动炼化一只未炼化蛊，一游戏日
      const name = String(msg.name || '');
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能炼化')) break;
      if (!need(client, !p.guRefine, '已有蛊在炼化中')) break;
      const bagIdx = (p.bag || []).indexOf(name);
      if (!need(client, bagIdx >= 0, '背包里没有这只未炼化蛊')) break;
      // 已炼化的同名蛊可直接使用；这里只允许炼化尚未炼化的那一只
      p.bag.splice(bagIdx, 1);
      const days = E.U2.REFINE_DAYS || 1;
      p.guRefine = { name, fromDays: WORLD.days, untilDays: WORLD.days + days };
      log(p, '开始炼化【' + name + '】· 需 ' + days + ' 游戏天；炼化期间不能进行任何操作');
      push(p); break;
    }
    case 'gu_claim': {   // A13：把背包里待收入的蛊放进空窍
      if (!need(client, (p.refinedGu || []).includes(String(msg.name || '')), '这只蛊尚未炼化')) break;
      const n = String(msg.name || '');
      if (!need(client, (p.guStock || {})[n] > 0, '背包里没有这只蛊')) break;
      if (!need(client, p.bag.length < E.qiaoSlots(p.zhuan, p.xiao), '空窍槽位已满')) break;
      p.guStock[n]--; if (!p.guStock[n]) delete p.guStock[n];
      p.bag.push(n);
      log(p, '把【' + n + '】从背包收入空窍');
      push(p); break;
    }
    case 'friend_add': {   // 阶段3b：发送请求，对方同意后才互为好友
      const to = String(msg.to || ''), q = playerOf(to);
      if (!need(client, to !== p.accountId && q, '对方不存在')) break;
      p.friends = p.friends || [];
      if (p.friends.includes(to)) { client.send({ type: 'toast', msg: '已经是好友了' }); break; }
      q.friendRequests = q.friendRequests || [];
      if (!q.friendRequests.some(x => x.from === p.accountId))
        q.friendRequests.push({ from: p.accountId, from_nick: p.nick, days: WORLD.days });
      savePlayer(q);
      const oc = online.get(to);
      if (oc) oc.send({ type: 'friend_request', from: p.accountId, from_nick: p.nick });
      client.send({ type: 'toast', msg: '好友请求已发送，等待对方同意' });
      log(p, '向 ' + q.nick + ' 发送好友请求');
      push(p); break;
    }
    case 'friend_accept': {   // 同意 → 双方互为好友
      const from = String(msg.from || ''), q = playerOf(from);
      if (!need(client, q && from !== p.accountId, '请求不存在')) break;
      p.friendRequests = (p.friendRequests || []).filter(x => x.from !== from);
      p.friends = p.friends || []; q.friends = q.friends || [];
      if (!p.friends.includes(from)) p.friends.push(from);
      if (!q.friends.includes(p.accountId)) q.friends.push(p.accountId);
      savePlayer(q); push(q);
      const oc = online.get(from);
      if (oc) oc.send({ type: 'friend_result', ok: true, msg: p.nick + ' 同意了你的好友请求' });
      client.send({ type: 'toast', msg: '已与 ' + q.nick + ' 互为好友' });
      log(p, '同意了 ' + q.nick + ' 的好友请求');
      push(p); break;
    }
    case 'friend_reject': {
      const from = String(msg.from || ''), q = playerOf(from);
      p.friendRequests = (p.friendRequests || []).filter(x => x.from !== from);
      const oc = online.get(from);
      if (oc) oc.send({ type: 'friend_result', ok: false, msg: p.nick + ' 婉拒了你的好友请求' });
      client.send({ type: 'toast', msg: '已拒绝好友请求' });
      if (q) log(p, '婉拒了 ' + q.nick + ' 的好友请求');
      push(p); break;
    }
    case 'world_chat': {   // 阶段3b：大世界频道（服务端权威广播 + 留历史）
      const text = String(msg.text == null ? '' : msg.text).trim().slice(0, 120);
      if (!need(client, text, '消息不能为空')) break;
      const item = { from: p.accountId, nick: p.nick, text, days: WORLD.days };
      WORLD.worldChat = (WORLD.worldChat || []).concat(item).slice(-120);
      persistWorld();
      for (const [id, c] of online) c.send(Object.assign({ type: 'world_chat' }, item));
      log(p, '世界频道：' + text);
      push(p); break;
    }
    case 'chat': {   // 3h：好友私聊不限距离；陌生人私聊需同格
      const to = String(msg.to || '');
      const q = playerOf(to);
      if (!need(client, q, '对方不存在')) break;
      const text = String(msg.text == null ? '' : msg.text).trim().slice(0, 120);
      if (!need(client, text, '消息不能为空')) break;
      const isFriend = (p.friends || []).includes(to);
      const near = q.mapR === p.mapR && q.mapC === p.mapC;
      if (!need(client, isFriend || near,
        '陌生人私聊需与对方在同一地块；加好友后不限距离')) break;
      const c = online.get(to);
      if (c) c.send({ type: 'chat', from: p.accountId, from_nick: p.nick, text, days: WORLD.days });
      else {
        q.chatInbox = (q.chatInbox || []).concat({ from: p.accountId, from_nick: p.nick,
          text, days: WORLD.days }).slice(-50);
        savePlayer(q);
      }
      // 3m：私聊内容只进聊天面板「私聊」页 / 离线留言，不再混进系统日志
      store.audit(p.accountId, 'chat', { to }, 'ok');
      push(p); break;
    }
    case 'chat_read': {
      p.chatInbox = []; push(p); break;
    }
    case 'travel_mark': {   // B31 直达：已探索 / 已标记目的地，不推进途经格
      const r = Number(msg.r), c = Number(msg.c);
      if (!need(client, adventureOfP(p).canDirect, '空窍里没有直达类冒险蛊')) break;
      if (!need(client, E.passableWorld(r, c, false), '目的地不可通行')) break;
      const marked = (p.marks || []).some(m => m.r === r && m.c === c);
      if (!need(client, marked || isExplored(p, r, c), '目的地需已探索或已标记')) break;
      p.mapR = r; p.mapC = c; p.pathQueue = []; p.moving = false;
      exploreAround(p, r, c);
      log(p, '冒险层直达 → r' + r + 'c' + c + '（' + E.tileWorld(r, c) + '）· 不推进途经格');
      push(p); break;
    }
    case 'submit_task': {
      // P3：必须回发榜寨的悬赏榜手动提交才发奖
      syncTask(p);
      const tsk = pickTask(p, msg.task_id ? String(msg.task_id) : null, true);
      if (!need(client, !!tsk, '没有已完成可提交的悬赏')) break;
      if (!need(client, tileOf(p) === '悬赏榜', '需站在悬赏榜才能提交')) break;
      const f = tsk.faction, cur = currentFaction(p);
      // 3l：三寨联署（T5-06）按设计稿 Q-C 当前口径「任一联署寨均收」
      const jointOk = tsk.联署 && ['古月寨', '熊家寨', '白家寨'].includes(cur);
      if (!jointOk && cur !== f) {
        client.send({ type: 'toast', msg: '必须回发榜寨（' + f + '）提交', warn: true, ms: 2200 });
        log(p, TASK_BOARD_TEXT.board_wrong_clan + '（' + f + ' 领的，去 ' + f +
          ' 交；这儿是 ' + (cur || '野外') + '）');
      }
      if (!need(client, jointOk || cur === f, '必须回发榜寨（' + f + '）提交')) break;
      // 3l：提交物校验（材料按 inventory；蛊须已炼化，沿用 3b 口径）
      const req = tsk.提交物 || [];
      const lack = [];
      for (const x of req) {
        if (x.需已炼化) {
          const have = ((p.guStock || {})[x.名称] || 0) +
            (p.bag || []).filter(n => n === x.名称).length;
          const refined = (p.refinedGu || []).includes(x.名称);
          if (have < x.数量 || !refined)
            lack.push(x.名称 + '×' + x.数量 + (refined ? '（数量不足）' : '（未炼化不收）'));
        } else {
          const have = (p.inventory || {})[x.名称] || 0;
          if (have < x.数量) lack.push(x.名称 + '×' + x.数量 + '（还差 ' + (x.数量 - have) + '）');
        }
      }
      if (lack.length) {
        log(p, TASK_BOARD_TEXT.board_2nd_fail_keep + ' 还差：' + lack.join('、'));
        client.send({ type: 'toast', msg: '提交物不齐：' + lack.join('、'), warn: true, ms: 2600 });
        break;
      }
      // 扣提交物
      for (const x of req) {
        if (x.需已炼化) {
          let left = x.数量;
          const st = (p.guStock || {})[x.名称] || 0, take = Math.min(st, left);
          if (take) { p.guStock[x.名称] = st - take; if (!p.guStock[x.名称]) delete p.guStock[x.名称]; left -= take; }
          for (let i = 0; i < left; i++) {
            const k = (p.bag || []).indexOf(x.名称);
            if (k >= 0) p.bag.splice(k, 1);
          }
        } else {
          p.inventory[x.名称] = (p.inventory[x.名称] || 0) - x.数量;
          if (p.inventory[x.名称] <= 0) delete p.inventory[x.名称];
        }
      }
      if (req.some(x => !x.需已炼化)) log(p, TASK_BOARD_TEXT.board_2nd_mat_submit);
      if (req.some(x => x.需已炼化)) log(p, TASK_BOARD_TEXT.board_2nd_gu_submit);
      // 发奖：第二辑按任务数值；第一辑保持旧口径
      const rw = tsk.reward;
      const stones = rw ? Number(rw.元石 || 0) : CFG.TASK_STONE;
      p.stones += stones;
      p.merit[f] = (p.merit[f] || 0) + CFG.TASK_MERIT;
      log(p, '提交悬赏【' + tsk.name + '】：+' + stones + ' 元石、+' + CFG.TASK_MERIT + ' ' + f + ' 功绩');
      if (rw && (rw.材料 || []).length) {
        for (const x of rw.材料) p.inventory[x.名称] = (p.inventory[x.名称] || 0) + Number(x.数量 || 0);
        log(p, '奖励材料：' + rw.材料.map(x => x.名称 + '×' + x.数量).join('、'));
      }
      // 配方只解锁登记，不直接发产物蛊（产物仍走 未炼化 → 1 游戏日炼化 → 空窍）
      if (rw && rw.配方) {
        p.unlockedRecipes = p.unlockedRecipes || [];
        if (!p.unlockedRecipes.includes(rw.配方)) p.unlockedRecipes.push(rw.配方);
        log(p, '解锁合炼配方【' + rw.配方 + '】· ' + TASK_BOARD_TEXT.board_2nd_recipe);
      }
      log(p, TASK_BOARD_TEXT.board_submit);
      if (tsk.完成文本) log(p, '【' + tsk.name + '】' + tsk.完成文本);
      const _si = taskList(p).indexOf(tsk); if (_si >= 0) taskList(p).splice(_si, 1);
      syncTask(p); savePlayer(p); push(p); break;
    }
    case 'redeem_merit': {
      if (!need(client, tileOf(p) === '悬赏榜', '不在悬赏榜')) break;
      const fk = factionKey(p);   // P1：可用其他寨的功绩商店，功绩仍按各寨独立
      const i = Number(msg.index), it = (WORLD.shops[fk] || [])[i];
      if (!need(client, it && !it.售罄, '该条目已兑或不存在')) break;
      const price = E.meritPriceOfGu(it.转数);
      if (!need(client, (p.merit[fk] || 0) >= price, fk + ' 功绩不足（需 ' + price + '）')) break;
      p.merit[fk] = (p.merit[fk] || 0) - price; it.售罄 = true;
      grantGu(p, it.名称, '兑换');   // A13/B17：外来蛊先炼化，空窍满放背包
      WORLD.shops[fk][i] = it; persistWorld();
      log(p, '功绩兑换【' + it.名称 + '】−' + price + ' 本寨功绩');
      savePlayer(p); pushAll(); break;   // 商店是 world scope，广播给全服
    }

    // ===== 图鉴：蛊虫 / 材料 / 机制，全部由服务端筛选排序后下发 =====
    // ===== 阶段2t：合炼（配方核验 → 扣投入 → 按游戏日到期结算） =====
    case 'refine_start': {
      const id = String(msg.id || '');
      const gu = {};
      (p.bag || []).forEach(n => { gu[n] = (gu[n] || 0) + 1; });
      // 2u：损伤期蛊不可继续合炼（同源 engine.refineCheck 判定）
      const mats = Object.assign({}, p.inventory || {});
      const adv = adventureOfP(p);
      const chk = E.refineCheck({ gu, mats, stones: p.stones, zhenyuan: p.zhenyuan,
        zhuan: p.zhuan, refineBonus: adv.refineBonus,
        damagedGu: p.damagedGu, worldDays: WORLD.days }, id);
      if (!need(client, chk.ok, chk.reason)) break;
      // 阶段3a：未炼化的蛊不能参与合炼
      const r0 = chk.recipe;
      const unr = (r0.输入 || []).find(x => !(p.refinedGu || []).includes(x.n));
      if (!need(client, !unr, '【' + (unr ? unr.n : '') + '】尚未炼化，不能参与合炼')) break;
      // 扣蛊（从空窍袋里按数量移除）/ 扣材料 / 扣元石与真元
      const r = chk.recipe;
      for (const x of (r.输入 || [])) {
        let left = x.q;
        p.bag = (p.bag || []).filter(n => {
          if (n === x.n && left > 0) { left--; return false; }
          return true;
        });
      }
      for (const m of (r.材料 || [])) p.inventory[m] = Math.max(0, (p.inventory[m] || 0) - 1);
      p.stones -= chk.costStone;
      p.zhenyuan = Math.max(0, p.zhenyuan - chk.costZy);
      p.refineJobs = p.refineJobs || [];
      const inputs = [];
      for (const x of (r.输入 || [])) for (let i = 0; i < (x.q || 1); i++) inputs.push(x.n);
      p.refineJobs.push({ id, 名称: r.配方名, 输出: r.输出, 率: chk.rate,
        失败: r.失败, 投入蛊: inputs, untilDays: WORLD.days + (chk.days || 1) });
      log(p, '开始合炼【' + r.配方名 + '】· 成功率 ' + Math.round(chk.rate * 100) +
        '%（含炼蛊加成）· 需 ' + (chk.days || 1) + ' 游戏天');
      push(p);
      break;
    }

    case 'codex_query': {
      const kind = E.CFG.CODEX_KINDS.includes(msg.kind) ? msg.kind : (msg.kind === '机制' ? '机制' : '蛊虫');
      const cols = CFG.CODEX_COLUMNS;
      if (kind === '材料') {
        const cats = (Array.isArray(msg.cats) ? msg.cats : []).map(String);
        const q = String(msg.q || '');
        const list = E.materialFilter(MAT_LIST, cats, q);
        client.send({ type: 'codex', kind, columns: cols, total: MAT_LIST.length,
          count: list.length, cats: E.materialCats(MAT_LIST), 新增材料: NEW_MAT,
          items: list.map(x => ({ 名称: x.名称, 分类: x.分类, 出现次数: x.出现次数,
            求证: x.求证, 仙材: !!x.仙材, 作用说明: x.作用说明,
            获取方式: (E.MAT_SOURCES && E.MAT_SOURCES[x.名称]) || '未知' })) });
        break;
      }
      if (kind === '机制') {
        client.send({ type: 'codex', kind, columns: cols, total: 0, count: 0,
          mech: MECH ? Object.assign({}, MECH, MECH_LAND) : MECH_LAND });
        break;
      }
      const zs = (Array.isArray(msg.zhuan) ? msg.zhuan : []).map(Number).filter(n => [1, 2, 3, 4, 5].includes(n));
      const ss = (Array.isArray(msg.schools) ? msg.schools : []).map(String);
      // 阶段2t / q2：暂按新表来 —— 图鉴主列表统一用修订收录索引（640 条），
      // 旧 275 / 318 保留为历史数据源与富字段来源，不再作为展示口径
      const pool = REV_CODEX;
      // 3k：蛊虫栏检索（名称 / 流派 / 机制陈述 / 形态考据），材料栏沿用 materialFilter
      const q = String(msg.q || '').trim().toLowerCase();
      let list = E.codexFilter(pool, zs, ss).filter(g =>
        !q || (String(g.名称 || '') + ' ' + String(g.流派 || '') + ' ' +
               String(g.机制陈述 || '') + ' ' + [].concat(g.形态考据 || []).join(' '))
               .toLowerCase().indexOf(q) >= 0);
      // 名称命中排前面（稳定排序，同组内仍按原转数顺序）
      if (q) list.sort((a, b) =>
        (String(b.名称 || '').toLowerCase().indexOf(q) >= 0 ? 1 : 0) -
        (String(a.名称 || '').toLowerCase().indexOf(q) >= 0 ? 1 : 0));
      client.send({ type: 'codex', kind, columns: cols, total: pool.length,
        count: list.length, schools: E.codexSchools(pool),
        items: list.map(g => ({ 名称: g.名称, 转数: g.转数, 流派: g.流派 || null,
          描述: g.机制陈述 || '作用原文未给出 · 待校订',   // 阶段2g：已按战斗表效果原文补全
          已获得: p.codexSeen.includes(g.名称),
          机制来源: g.机制来源 || '', 形态考据: g.形态考据 || [],
          机制分句: g.机制分句 || [], 冒险层: g.冒险层 || [],
          修订状态: REV_IDX[g.名称] || null })) });
      break;
    }

    // ===== 家主阁：最小机制钩子，每游戏月一次族俸（纯判定走引擎） =====
    case 'clan_stipend': {
      if (!need(client, p.phase === 'world' && !p.dead, '当前不能领取族俸')) break;
      if (!need(client, tileOf(p) === '家主阁', '不在家主阁')) break;
      if (!need(client, currentFaction(p) === p.village, '族俸只有本寨玩家才能领取')) break;
      const r = E.clanStipend({ clanKey: p.clanKey || '' }, WORLD.days);
      if (!r.ok) { client.send({ type: 'toast', msg: r.reason + '：每游戏月仅一次', warn: true }); break; }
      p.clanKey = r.key; p.stones += r.stone;
      p.merit[p.village] = (p.merit[p.village] || 0) + r.merit;
      log(p, '家主阁：领取族俸 +' + r.stone + ' 元石 / +' + r.merit + ' ' + p.village + ' 功绩（最小钩子）');
      client.send({ type: 'toast', msg: '族俸已领：+' + r.stone + ' 元石 / +' + r.merit + ' 功绩' });
      break;
    }

    // ===== 自由交易 v2：左右双面板 / 背包放入 / 各自锁定 / 双方锁定成交 =====
    case 'trade_offer': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能交易')) break;
      const to = String(msg.to || '');
      const q = playerOf(to);
      if (!need(client, q && online.has(to), '对方不在线')) break;
      if (!need(client, q.mapR === p.mapR && q.mapC === p.mapC, '对方不在同一格')) break;
      const give = msg.give || { stones: 0, items: {} }, want = msg.want || { stones: 0, items: {} };
      if (!need(client, (give.stones || 0) >= 0 && (want.stones || 0) >= 0, '元石数量非法')) break;
      const probA = tradeProblem(p, give), probB = tradeProblem(q, want);
      if (!need(client, !probA, probA || '')) break;
      if (!need(client, !probB, probB || '')) break;
      const tid = 'T' + crypto.randomBytes(6).toString('hex');
      const payload = {
        a: { give, locked: false }, b: { give: want, locked: false },
        a_nick: p.nick, b_nick: q.nick
      };
      store.tradeNew(tid, p.accountId, to, payload);
      const t = { from_id: p.accountId, to_id: to, payload, state: 'pending' };
      tradeBroadcast(tid, t);
      log(p, '向 ' + q.nick + ' 发起交易 ' + tid + '（等待双方锁定）');
      push(p); break;
    }
    // 未锁定时，从背包把自己这一侧的交易物改好（点「背包」放入物品）
    case 'trade_update': {
      const tid = String(msg.trade_id || ''), t = store.tradeGet(tid);
      if (!need(client, t && t.state === 'pending' &&
        (t.from_id === p.accountId || t.to_id === p.accountId), '交易单无效')) break;
      const side = t.from_id === p.accountId ? 'a' : 'b';
      if (!need(client, !t.payload[side].locked, '已锁定，不能再改交易物')) break;
      const give = msg.give || { stones: 0, items: {} };
      if (!need(client, (give.stones || 0) >= 0, '元石数量非法')) break;
      const probU = tradeProblem(p, give);
      if (!need(client, !probU, probU || '')) break;
      t.payload[side].give = give;
      store.tradeSave(tid, t.payload);
      tradeBroadcast(tid, t); break;
    }
    // Q94：锁定后再次点击同一个按钮 = 取消锁定，取消后可继续改交易物
    case 'trade_lock': {
      const tid = String(msg.trade_id || ''), t = store.tradeGet(tid);
      if (!need(client, t && t.state === 'pending' &&
        (t.from_id === p.accountId || t.to_id === p.accountId), '交易单无效')) break;
      const side = t.from_id === p.accountId ? 'a' : 'b';
      t.payload[side].locked = !t.payload[side].locked;
      store.tradeSave(tid, t.payload);
      if (t.payload.a.locked && t.payload.b.locked) tradeSettle(tid, t, client);
      else tradeBroadcast(tid, t);
      break;
    }
    case 'trade_cancel': {
      const tid = String(msg.trade_id || ''), t = store.tradeGet(tid);
      if (!need(client, t && t.state === 'pending' &&
        (t.from_id === p.accountId || t.to_id === p.accountId), '交易单无效')) break;
      store.tradeState(tid, 'cancelled');
      for (const id of [t.from_id, t.to_id]) {
        const c = online.get(id);
        if (c) c.send({ type: 'trade_done', ok: false, msg: '交易已取消' });
      }
      break;
    }
    // 兼容旧客户端：accept=true 视为双方直接锁定成交，accept=false 取消
    case 'trade_confirm': {
      const tid = String(msg.trade_id || ''), t = store.tradeGet(tid);
      if (!need(client, t && t.to_id === p.accountId && t.state === 'pending', '交易单无效')) break;
      if (!msg.accept) {
        store.tradeState(tid, 'declined');
        for (const id of [t.from_id, t.to_id]) {
          const c = online.get(id); if (c) c.send({ type: 'trade_done', ok: false, msg: '对方拒绝了交易' });
        }
        break;
      }
      t.payload.a.locked = true; t.payload.b.locked = true;
      store.tradeSave(tid, t.payload);
      tradeSettle(tid, t, client); break;
    }

    // ===== 第十三轮：手动进阶（不论大小阶，一次点一阶） =====
    case 'level_up': {
      if (!need(client, p.phase === 'world' && !p.dead, '当前不能进阶')) break;
      if (!need(client, E.canLevel(p), '经验未满，需手动进阶')) break;
      const n = E.applyLevel(p);
      p.zhuan = n.zhuan; p.xiao = n.xiao; p.exp = n.exp; p.expNeed = n.expNeed;
      recalcStats(p);
      log(p, n.big ? '手动破境！晋升 ' + E.realmName(p.zhuan, p.xiao)
        : '手动进阶 · 升小境界：' + E.realmName(p.zhuan, p.xiao));
      savePlayer(p); push(p); break;
    }
    // ===== 第十三轮：空窍装备（只有这里的蛊虫才在战斗生效） =====
    case 'equip_set': {
      const arr = Array.isArray(msg.equipped) ? msg.equipped.map(String) : [];
      const cap = E.qiaoSlots(p.zhuan, p.xiao);
      if (!need(client, arr.length <= cap, '空窍槽位上限 ' + cap + ' 只')) break;
      if (!need(client, new Set(arr).size === arr.length, '空窍里不能重复放入同一只蛊')) break;
      const bad = arr.find(n => !p.bag.includes(n));
      if (!need(client, !bad, '空窍只能放入背包已有的蛊虫：' + (bad || ''))) break;
      // 阶段3a：未炼化的蛊不能装入空窍
      const unr = arr.find(n => !(p.refinedGu || []).includes(n));
      if (!need(client, !unr, '【' + (unr || '') + '】尚未炼化，不能装入空窍')) break;
      // 本命蛊不能随意替换：一旦设定，必须一直留在空窍里
      if (p.benming && !arr.includes(p.benming) && (p.equipped || []).includes(p.benming))
        if (!need(client, false, '本命蛊【' + p.benming + '】不可卸下 / 替换')) break;
      const dmg = arr.find(n => E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n));
      if (!need(client, !dmg, '【' + (dmg || '') + '】处于损伤期，不可使用')) break;
      p.equipped = arr.slice(0, cap);
      // 3h：卸下的蛊若还在杀招圆里，一并清掉，保持空窍与杀招一致
      try {
        if (p.killmove && Array.isArray(p.killmove.aux)) {
          const keep = n => p.equipped.includes(n);
          if (p.killmove.core && !keep(p.killmove.core)) p.killmove.core = null;
          p.killmove.aux = p.killmove.aux.map(n => (n && keep(n)) ? n : null);
        }
      } catch (e) {}
      log(p, '空窍装备更新：' + (p.equipped.length ? p.equipped.join('、') : '（空）'));
      savePlayer(p); push(p); break;
    }
    // ===== 第十三轮：玩家切磋（同格 / 双方确认 / 服务端一次性裁定） =====
    case 'spar_offer': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight && !p.koPending, '当前不能切磋')) break;
      const to = String(msg.to || ''), q = playerOf(to);
      if (!need(client, q && online.has(to), '对方不在线')) break;
      if (!need(client, q.mapR === p.mapR && q.mapC === p.mapC, '对方不在同一格')) break;
      if (!need(client, !q.dead && !q.fight && !q.koPending, '对方当前不能切磋')) break;
      const sid = 'S' + crypto.randomBytes(6).toString('hex');
      sparPending.set(sid, { from: p.accountId, to, ts: Date.now() });
      const oc = online.get(to);
      if (oc) oc.send({ type: 'spar_offer', spar_id: sid, from: p.accountId, from_nick: p.nick });
      client.send({ type: 'toast', msg: '切磋请求已发给 ' + q.nick });
      log(p, '向 ' + q.nick + ' 发起切磋 ' + sid);
      break;
    }
    case 'spar_accept': {
      const sid = String(msg.spar_id || ''), req = sparPending.get(sid);
      if (!need(client, req && req.to === p.accountId, '切磋请求无效')) break;
      sparPending.delete(sid);
      const a = playerOf(req.from);
      if (!need(client, a && online.has(req.from), '发起方不在线')) break;
      if (!need(client, !a.fight && !p.fight, '一方已在战斗中')) break;
      const ua = { id: 'a', name: a.nick, speed: a.speed, hp: a.hp, max: a.hpMax, atk: a.power };
      const ub = { id: 'b', name: p.nick, speed: p.speed, hp: p.hp, max: p.hpMax, atk: p.power };
      const s = { sid, a: req.from, b: p.accountId, nickA: a.nick, nickB: p.nick,
        units: [ua, ub], progress: { a: 0, b: 0 }, running: true, waiting: null,
        zy: { a: a.zhenyuan, b: p.zhenyuan }, zyMax: { a: a.zhenyuanMax, b: p.zhenyuanMax },
        cd: { a: {}, b: {} }, buffs: { a: {}, b: {} }, wet: { a: 0, b: 0 }, hots: { a: {}, b: {} },
        power: { a: a.power, b: p.power }, logs: [], acts: 0,
        start: { a: { hp: a.hp, zy: a.zhenyuan }, b: { hp: p.hp, zy: p.zhenyuan } } };
      sparFights.set(sid, s);
      a.fight = { sparId: sid, kind: 'spar', running: false, units: [], progress: {} };
      p.fight = { sparId: sid, kind: 'spar', running: false, units: [], progress: {} };
      a.waitingAction = false; p.waitingAction = false;
      for (const id of [s.a, s.b]) {
        const c = online.get(id);
        if (c) c.send({ type: 'toast', msg: '切磋开始 · 以实际战斗结果为准（无奖励）' });
      }
      log(a, '与 ' + p.nick + ' 进入切磋战斗 ' + sid);
      log(p, '与 ' + a.nick + ' 进入切磋战斗 ' + sid);
      savePlayer(a); savePlayer(p); sparPush(s); break;
    }
    case 'spar_action': {
      const sid = String(msg.spar_id || ''), s = sparFights.get(sid);
      if (!need(client, s, '切磋战斗无效')) break;
      const you = s.a === p.accountId ? 'a' : 'b';
      if (!need(client, s.waiting === you, '未轮到你行动')) break;
      const opp = you === 'a' ? 'b' : 'a', mi = you === 'a' ? 0 : 1, oi = 1 - mi;
      const us = s.units;
      us[mi].me = true; us[oi].me = false;   // resolvePlayerAction 靠 u.me 找敌我
      // 3i：切磋同口径，杀招释放
      const kmId = String(msg.killmove || '');
      if (kmId) {
        const km = (p.killmoves || []).find(k => k.id === kmId || k.name === kmId);
        if (!need(client, km, '杀招不存在')) break;
        const u = killmoveUsable(p, km, s.cd[you], s.zy[you]);
        if (!need(client, u.ok, u.reason)) break;
        const stk = { zhenyuan: s.zy[you], zhenyuanMax: s.zyMax[you], cooldowns: s.cd[you],
          buffs: s.buffs[you], wet: s.wet[you], hots: s.hots[you],
          power: s.power[you], wineUntilDays: 0 };
        const res = castKillmove({ units: [us[mi], us[oi]], player: stk, worldDays: WORLD.days }, km, p);
        s.zy[you] = stk.zhenyuan;
        res.logs.forEach(x => s.logs.push('> ' + x));
        s.acts++;
        let end = null;
        if (res.win || us[oi].hp <= 0) end = you;
        else if (s.acts >= CFG.SPAR_MAX_ACTIONS) {
          end = us[mi].hp / Math.max(1, us[mi].max) >= us[oi].hp / Math.max(1, us[oi].max) ? you : opp;
          s.logs.push('> 达到行动上限，按剩余血量比例裁定');
        }
        if (end) endSpar(s, end);
        else { s.waiting = null; s.running = true; sparPush(s); }
        break;
      }
      // 阶段2o：切磋同口径，单次 1 个施放项
      const allSeq = Array.isArray(msg.seq) ? msg.seq : [];
      const seq = [...new Set(allSeq)].slice(0, E.CFG.CAST_LIMIT);
      if (allSeq.length > seq.length)
        s.logs.push('> 一次行动只能释放 ' + E.CFG.CAST_LIMIT + ' 个施放项，多余项已忽略');
      const allowed = seq.filter(n => E.GU_SKILLS[n] && (p.equipped || []).includes(n));
      seq.filter(n => E.GU_SKILLS[n] && !allowed.includes(n))
        .forEach(n => { s.logs.push('> 【' + n + '】未放入空窍，不能释放'); });
      const st = { zhenyuan: s.zy[you], zhenyuanMax: s.zyMax[you], cooldowns: s.cd[you],
        buffs: s.buffs[you], wet: s.wet[you], hots: s.hots[you],
        power: s.power[you], wineUntilDays: 0 };
      // 3k：切磋同口径，先蛊后普攻
      if (allowed.length && msg.attack)
        s.logs.push('> 组合行动：先释放【' + allowed.join('、') + '】，再普攻');
      const res = E.resolvePlayerAction({ units: [us[mi], us[oi]], player: st, worldDays: WORLD.days },
        allowed, !!msg.attack, !!msg.rest);
      s.zy[you] = st.zhenyuan;
      res.logs.forEach(x => s.logs.push('> ' + x));
      s.acts++;
      let end = null;
      if (res.win || us[oi].hp <= 0) end = you;
      else if (s.acts >= CFG.SPAR_MAX_ACTIONS) {
        end = us[mi].hp / Math.max(1, us[mi].max) >= us[oi].hp / Math.max(1, us[oi].max) ? you : opp;
        s.logs.push('> 达到行动上限，按剩余血量比例裁定');
      }
      if (end) endSpar(s, end);
      else { s.waiting = null; s.running = true; sparPush(s); }
      break;
    }
    case 'player_info': {
      // Q109：不列蛊名、不显示具体数值，只回传转数与阶数
      const to = String(msg.to || ''), q = playerOf(to);
      if (!need(client, q && online.has(to), '对方不在线')) break;
      if (!need(client, q.mapR === p.mapR && q.mapC === p.mapC, '对方不在同一格')) break;
      client.send({ type: 'player_info', accountId: to, nick: q.nick, gender: q.gender,
        village: q.village, realm: E.realmName(q.zhuan, q.xiao), zhuan: q.zhuan, xiao: q.xiao,
        tile: E.tileWorld(q.mapR, q.mapC), isFriend: (p.friends || []).includes(to) });
      break;
    }
    case 'spar_surrender': {
      // Q111：切磋中任一方随时可以认输，对方获胜
      const sid = String(msg.spar_id || (p.fight && p.fight.sparId) || '');
      const s = sparFights.get(sid);
      if (!need(client, s && (s.a === p.accountId || s.b === p.accountId), '当前没有可认输的切磋')) break;
      const loser = s.a === p.accountId ? 'a' : 'b', winner = loser === 'a' ? 'b' : 'a';
      s.logs.push('> ' + p.nick + ' 认输');
      endSpar(s, winner, 'surrender');
      break;
    }
    case 'spar_decline': {
      const sid = String(msg.spar_id || ''), req = sparPending.get(sid);
      if (!need(client, req && (req.to === p.accountId || req.from === p.accountId), '切磋请求无效')) break;
      sparPending.delete(sid);
      const out = { type: 'spar_result', spar_id: sid, cancelled: true, msg: '切磋已取消' };
      for (const id of [req.from, req.to]) { const c = online.get(id); if (c) c.send(out); }
      break;
    }

    // ===== 出寨 / 转世（需要确认） =====
    case 'leave_village': {
      // 阶段1：连续大地图，不再切 village 瞬移；二转门槛保留（pass_gate 别名）
      if (!need(client, p.zhuan >= 2, '晋升到二转才允许出寨门')) break;
      const g = E.WORLD.REGIONS[p.village].gateOuter;
      const q = E.findPathWorld(p.mapR, p.mapC, g.r, g.c);
      if (!q || !q.length) { client.send({ type: 'toast', msg: '请先走到本寨寨门', warn: true }); break; }
      p.pathQueue = q; p.moving = true;
      log(p, '出寨门 → 沿路走出（连续大地图，不切换阵营）');
      savePlayer(p); push(p); break;
    }
    case 'rebirth': {
      if (!need(client, p.dead || msg.confirm === true, '转世需要确认')) break;
      // 主动转世也要求二次确认
      if (!p.dead && !CFG.REBIRTH_CONFIRM) { /* 口径要求确认，恒要求 */ }
      const fresh = newPlayer(p.accountId, { nick: p.nick, gender: p.gender, birth: p.birth });
      const bm = E.BENMING[fresh.birth];
      fresh.bag.push(bm); fresh.codexSeen.push(bm);
      Object.assign(p, fresh);
      log(p, '转世：全部清空，重走开窍大典');
      savePlayer(p); push(p); break;
    }
  }
  // 统一持久化：任何分支的改动都落到同一份权威对象 + SQLite / 快照，
  // 避免「命令队列改了内存、世界时钟又从库里读回旧值」互相覆盖。
  savePlayer(p);
  push(p);
}

// ---------- 战斗结算 ----------
function finishBattle(p, win) {
  const f = p.fight;
  if (!f) return;
  p.fight = null; p.waitingAction = false;
  if (win) {
    const wx = E.winExpOf(p.zhuan, p.xiao);   // Q4：胜利经验随境界放大
    const gained = E.addExp(p, wx);            // Q99：经验满后不再增加，不保留溢出
    p.stones += CFG.WIN_STONE;
    const winWord = f.kind === 'boarKing' ? '击退野猪王'
      : f.kind === 'boar' ? '击退野猪'
      : f.profile ? '击败【' + f.profile.名称 + '】' : '闯关胜';
    log(p, winWord + '：经验 +' + gained +
      (gained < wx ? '（已达当前需求上限，不再累积）' : '') + '、元石 +' + CFG.WIN_STONE);
    // 阶段2b：怪表掉落（材料 + 蛊虫挂靠，首领必掉元石）
    let lastDropMob = '';
    if (!f.profile) lastDropMob = dropByTile(p) || '';   // 阶段2r / A08：按所在地点的怪表点位结算材料
    // 阶段2t：新增材料 89 条挂点按怪名独立掷概率（不影响原 20% 掉落）
    const mobName = f.profile ? (f.profile.名称 || '') : lastDropMob;
    const newDrops = E.refineRollDrops(mobName, rng);
    if (newDrops.length) {
      p.inventory = p.inventory || {};
      newDrops.forEach(x => { p.inventory[x.name] = (p.inventory[x.name] || 0) + x.q; });
      log(p, '新增材料掉落：' + newDrops.map(x => x.name + '×' + x.q).join('、'));
    }
    // 2u / F02：每只普通敌怪随机掉落 3~5 个相关材料（可重复、不设 CD）
    if (f.tier !== 'boss' && f.kind !== 'boarKing') {
      const rel = (f.profile && (f.profile.掉落 || []).filter(x => x !== '元石')) || [];
      const pool = rel.length ? rel : Object.keys(E.refineShopA());
      if (pool.length) {
        const n = E.partyDropCount(rng), got = {};
        for (let i = 0; i < n; i++) { const m = pool[randInt(pool.length)]; got[m] = (got[m] || 0) + 1; }
        p.inventory = p.inventory || {};
        for (const m in got) p.inventory[m] = (p.inventory[m] || 0) + got[m];
        log(p, '普通敌怪掉落 ' + n + ' 个相关材料：' +
          Object.keys(got).map(k => k + '×' + got[k]).join('、'));
      }
    }
    if (f.profile) {
      const mats = (f.profile.掉落 || []).filter(x => x !== '元石');
      p.inventory = p.inventory || {};
      mats.forEach(m => { p.inventory[m] = (p.inventory[m] || 0) + 1; });
      if (mats.length) log(p, '掉落材料：' + mats.join('、'));
      if ((f.profile.掉落 || []).includes('元石')) { p.stones += 1; log(p, '首领必掉：元石 +1'); }
      const gd = f.profile.蛊虫掉落;
      if (gd && rng() < gd.概率) {
        const known = !!GU_BY_NAME[gd.蛊名];
        if (known) {
          grantGu(p, gd.蛊名, '掉落');   // A13/B17：外来蛊先炼化，空窍满放背包
          log(p, '掉落蛊虫【' + gd.蛊名 + '】（' + Math.round(gd.概率 * 100) + '%）');
        } else if (!known) {
          // 跨转掉落：按「未炼化的蛊卵／合炼材料」入库，达到对应转数后启用
          p.guEggs = p.guEggs || [];
          p.guEggs.push(gd.蛊名);
          log(p, '获得未炼化的蛊卵【' + gd.蛊名 + '】（' + Math.round(gd.概率 * 100) +
            '%）· 达对应转数后启用');
        }
      }
    }
    if (rng() < CFG.DROP_RATE) {
      const pool = GU_BY_Z[1] || [];
      if (pool.length) {
        const g = pool[randInt(pool.length)];
        grantGu(p, g.名称, '掉落');
        log(p, '掉落一转蛊【' + g.名称 + '】（20%）');
      }
    }
    // 阶段2p：新任务必须打赢「委托事件」那一场；老档没有 event 时仍按旧口径「赢一场即完成」
    // v0.1.8：多任务并发 —— 按 fight.taskId 精确定位，老档降级到「第一条未完成」
    const _TL = syncTask(p);
    const _fin = (f.taskId ? _TL.find(x => String(x.id) === String(f.taskId) && !x.done) : null)
      || _TL.find(x => !x.done && (f.taskEvent || !x.event)) || null;
    if (_fin) {
      _fin.done = true;   // P3：打赢只标记完成，奖励要回发榜寨悬赏榜提交才发
      if (_fin.event) _fin.event.done = true;
      const tt = TASK_BY_ID[_fin.id];
      log(p, '悬赏【' + _fin.name + '】已完成：请回 ' + (_fin.faction || p.village) +
        ' 悬赏榜提交后领取奖励');
      if (tt) log(p, '【' + tt.委托名 + '】' + tt.完成文本);
    } else if (!f.taskEvent && _TL.some(x => !x.done)) {
      const _w = _TL.find(x => !x.done);
      log(p, '（本场非委托事件，悬赏【' + _w.name + '】仍需去寨内空地打完委托那一场）');
    }
    // 进阶改为手动：胜利经验只累计，等玩家点「进阶」，不论大小阶都不自动升
  } else {
    const loss = Math.floor(p.stones * CFG.KO_STONE);
    p.stones -= loss;
    p.koPending = true; p.koUntilDays = E.koUntil(WORLD.days);
    p.pathQueue = []; p.moving = false;
    log(p, '战败：昏倒 0.5 游戏天，损失 10% 元石 = ' + loss);
  }
  savePlayer(p);
}

// ---------- 权威时钟（1 秒 tick） ----------
function worldTick() {
  ensureCraftInjected();   // 3j：重启后把存档里的自创蛊注回运行时

  // v0.1.2：宽限期到期才真正离线；期间若已被新连接接管（online.get 换了 client）直接跳过。
  for (const [id, c] of grace) {
    if (online.get(id) !== c) { grace.delete(id); continue; }
    if (Date.now() < c.graceUntil) continue;
    grace.delete(id);
    online.delete(id);
    try {
      const pp = playerOf(id);
      const sid = pp && pp.fight && pp.fight.sparId;
      if (sid) { const sp = sparFights.get(sid); if (sp) endSpar(sp, sp.a === id ? 'b' : 'a', 'leave'); }
    } catch (e) {}
  }

  const t = E.tickDays(1, false);
  WORLD.days += t.worldDays;

  // Q：挂机 = 服务端检测到玩家离线（无连接），不再看无操作时长；离线玩家仍按挂机推进世界时钟
  const ids = new Set([...online.keys(), ...store.allPlayers().map(r => r.account_id)]);
  for (const id of ids) {
    const p = playerOf(id); if (!p) continue;
    p.idle = !online.has(id);
    const tick = E.tickDays(1, p.idle);
    const burn = tick.burnedDays, taskD = tick.taskDays;

    // 2u：损伤到期恢复 / 蛊卵达到可炼化转数后进入炼化队列
    if (p.damagedGu) for (const n of Object.keys(p.damagedGu))
      if (p.damagedGu[n] <= WORLD.days) { delete p.damagedGu[n]; log(p, '【' + n + '】损伤恢复'); }
    if (p.guEggs && p.guEggs.length) {
      const keep = [];
      for (const n of p.guEggs) {
        const gr = E.guRankOf(n) || (GU_BY_NAME[n] || {}).转数 || 1;
        if (gr <= p.zhuan) {
          p.bag = p.bag || []; p.bag.push(n);
          log(p, '【' + n + '】已达 ' + p.zhuan + ' 转，成为未炼化蛊，可在背包里炼化');
        } else keep.push(n);
      }
      p.guEggs = keep;
    }
    settleRefining(p);   // 阶段2r / B17：炼化到期自动收入空窍（满则放背包）
    settleKillmoveDeduce(p); // 3i：推演到期 → 清空圆 + 待命名
    settleCraftJobs(p);      // 3j：玉盘到期 → 产物入库 / 失败损耗
    settleRefineJobs(p); // 阶段2t：合炼到期结算（成功产出 / 失败损耗）
    if (!p.dead) {
      p.burnedDays += burn;
      if (!p.koPending) E.dailyRecover(p, t.worldDays);   // Q51：每日回血 + 回真元
      // v0.1.8：逐条扣减，超时各自失效，不互相牵连
      const _TL2 = syncTask(p);
      for (let _i = _TL2.length - 1; _i >= 0; _i--) {
        const _t = _TL2[_i];
        _t.remain -= taskD;
        if (_t.remain <= 0) {
          const pen = E.taskPenalty(p, _t.faction || p.village);
          log(p, '悬赏【' + _t.name + '】超时失效，扣奖励 10%：-' + pen.stones + ' 元石 / -' + pen.merit + ' 功绩');
          log(p, TASK_BOARD_TEXT.board_timeout);
          _TL2.splice(_i, 1);
        }
      }
      syncTask(p);
      if (p.talentRate > 0 || p.expBuffDays > 0) {
        E.addExp(p, E.dailyExpGain(p.expNeed, p.talentRate, p.expBuffDays > 0) * t.worldDays);
        // 进阶改为手动：每日经验只累计、满了封顶，不触发自动升级
      }
      if (p.expBuffDays > 0) p.expBuffDays = Math.max(0, p.expBuffDays - t.worldDays);

      // Q11：寿元到期 —— 冻结实体 / 强制结束战斗 / 踢入转世（只能选转世）
      if (p.burnedDays >= CFG.maxAge * CFG.DAYS_PER_YEAR + lifeBonusOf(p)) {
        p.burnedDays = CFG.maxAge * CFG.DAYS_PER_YEAR + lifeBonusOf(p);
        p.dead = true;
        if (CFG.DEATH_FREEZE) {   // Q11：口径由 engine.js 统一供给
          p.fight = null; p.waitingAction = false;
          p.pathQueue = []; p.moving = false; p.koPending = false; p.kai.holding = false;
        }
        log(p, '寿元已尽：冻结实体、强制结束战斗，只能选择转世');
      }
    }
    // 昏迷按游戏天醒（0.5 游戏天）
    if (p.koPending && WORLD.days >= p.koUntilDays) {
      p.koPending = false; p.koUntilDays = null;
      p.hp = Math.round(p.hpMax * CFG.KO_HP);
      log(p, '昏迷结束（0.5 游戏天），醒来气血 ' + p.hp);
    }
    // 开窍按住：服务端 0.2 秒推进（1 秒 = 5 步）
    if (p.phase === 'kaiqiao' && p.kai.holding && !p.kai.done && !p.dead) {
      for (let i = 0; i < 5 && !p.kai.done; i++) {
        if (p.kai.settled) { p.kai.step = 0; p.kai.settled = false; }
        const r = E.kaiStep({ step: p.kai.step }, rng);
        p.kai.step = r.step;
        if (r.failed || r.capped) {
          const res = E.kaiSettle(p.kai.step, r.capped ? '50 步封顶' : '失败 · 按已走到 ' + r.step + ' 步结算');
          p.kai.results[p.kai.round] = res;
          p.kai.round++; p.kai.settled = true;
          p.kai.done = p.kai.round >= 3;
          p.kai.holding = false;
          log(p, '第 ' + p.kai.round + ' 次结算：' + res.name + ' / ' + res.steps + ' 步 / 元海 ' + E.seaText(res.sea));
          break;
        }
      }
    }
    savePlayer(p);
  }

  // 功绩商店：每游戏月 5 号整月刷新一次（world scope）
  const dp = E.dateParts(WORLD.days);
  if (dp.d === CFG.REFRESH_DAY && dp.key !== WORLD.refreshKey) {
    WORLD.refreshKey = dp.key;
    E.VILLAGES.forEach(v => { WORLD.shops[v] = E.refreshShop(GU_BY_Z, v, rng); });
    persistWorld();
    console.log('[world] 功绩商店刷新', dp.key);
  }
  persistWorld();
  pushAll();
}

// ---------- 战斗推进（50ms tick，服务端裁决；走满 100 弹行动面板） ----------
function advanceFights() {
  for (const [id] of online) {
    const p = playerOf(id);
    if (!p || !p.fight || !p.fight.running || p.waitingAction || p.dead) continue;
    const ready = E.battleTick(p.fight.units, p.fight.progress);
    if (!ready.length) continue;
    const actor = ready[0];
    p.fight.progress[actor] -= CFG.TRACK_MAX;   // 溢出继承
    if (actor === 'me') {
      p.waitingAction = true; p.fight.running = false;
      log(p, '走满 100 → 轮到你行动');
    } else {
      // 阶段2e：野怪「特点 / 首领特性 / 附带」由同源 engine.enemyTurn 逐条结算
      const enemy = p.fight.units.find(u => !u.me);
      const r = E.enemyTurn({ units: p.fight.units, player: p, worldDays: WORLD.days }, enemy, rng);
      r.logs.forEach(x => log(p, x));
      const me = p.fight.units.find(u => u.me);
      p.hp = me.hp;
      if (r.over.over) finishBattle(p, r.over.win);
    }
    savePlayer(p); push(p);
  }
}
setInterval(() => { advanceFights(); advanceSparFights(); }, 50);

// ---------- 移动逐格推进（0.2 秒 / 格，服务端裁决） ----------
setInterval(() => {
  for (const [id] of online) {
    const p = playerOf(id); if (!p || !p.moving || !p.pathQueue.length || p.dead || p.koPending || p.fight) continue;
    const [r, c] = p.pathQueue.shift();
    // 阶段2n：逐格复核身份硬拦层，防止绕过 UI 直接发坐标
    if (!E.passableWorldFor(p, r, c, !!(E.canWade && E.canWade(p, r, c)))) {
      p.pathQueue = []; p.moving = false;
      const gp = E.gatePlaceOf(r, c);
      const cc = online.get(id);
      if (cc) cc.send({ type: 'toast', msg: (gp ? '「' + gp + '」核心区' : '前方') + '需身份 / 令牌，已止步', warn: true, ms: 1800 });
      log(p, '止步于势力核心区（身份门槛）');
      savePlayer(p); push(p); continue;
    }
    if (E.gateNeedsTwo(p.zhuan, p.mapR, p.mapC, r, c)) {
      // 出寨门需二转：从寨内走向野外才拦，进寨不拦
      p.pathQueue = []; p.moving = false;
      const cc = online.get(id);
      if (cc) cc.send({ type: 'toast', msg: '出寨门需要二转', warn: true, ms: 1000 });
      log(p, '出寨门需二转，已停在寨内');
      savePlayer(p); push(p); continue;
    }
    const from = tileOf(p);
    p.mapR = r; p.mapC = c; p.lastAct = Date.now();
    exploreAround(p, r, c);          // 阶段2c：每走一格揭开当前视口的迷雾
    const tile = E.tileWorld(r, c);
    // 阶段2c：Q136 分段遇怪（普通 40% / 首领 15%，同一次 roll）；首领只在深处高危格
    const enc = E.encounter(from, tile, { cd: p.boarCd, miss: p.boarMiss },
      rng, MOB_TILES, MOB_DEEP_TILES);
    p.boarCd = enc.cd; p.boarMiss = enc.miss;
    if (enc.hit) {
      let enemy, kind, profile = null, mobPoint = enc.mobPoint;
      if (tile === '竹林深处' && enc.tier === 'boss') {
        enemy = E.makeEnemy('boarKing', p.hpMax); kind = 'boarKing';
      } else if (enc.tier === 'normal' && (tile === '竹林' || tile === '竹林深处')) {
        enemy = E.makeEnemy('boar', p.hpMax); kind = 'boar';
      } else if (mobPoint && MOB_BY_POINT[mobPoint]) {
        const pt = MOB_BY_POINT[mobPoint];
        const pool = enc.tier === 'boss' ? [pt.首领].filter(Boolean) : pt.普通怪;
        if (pool.length) {
          profile = pool[randInt(pool.length)];
          enemy = E.makeEnemy('profile', p.hpMax, profile);
          kind = enc.tier === 'boss' ? 'boss' : 'normal';
        }
      }
      if (!enemy) { enemy = E.makeEnemy('boar', p.hpMax); kind = 'boar'; }
      const zoneWord = (tile === '竹林' || tile === '竹林深处') ? tile
        : (enc.deep ? '深处高危' : '边缘低危');
      const tierWord = enc.tier === 'boss'
        ? '首领 ' + Math.round(enc.rateBoss * 100) + '%'
        : '普通 ' + Math.round(enc.rateNormal * 100) + '%';
      log(p, '⚠ 在' + tile + '（' + zoneWord + '）遇到' + enemy.name +
        '（' + tierWord + ' 段' + (enc.pity ? '，8 次保底' : '') + '）' +
        (mobPoint ? ' ／ ' + mobPoint : '') + '；下 ' + CFG.BOAR_CD + ' 次移动不再遇');
      p.pathQueue = []; p.moving = false;
      const spd = Math.max(1, p.speed + (p.wineUntilDays > WORLD.days ? CFG.WINE.speedDelta : 0));
      p.fight = { kind, tier: enc.tier, mobPoint, profile, running: true,
        units: [{ id: 'me', name: p.nick, speed: spd, hp: p.hp, max: p.hpMax, atk: p.power, me: true }, enemy].concat(partyAllies(p)),
        progress: { me: 0, e1: 0 }, logs: [] };
      p.cooldowns = {}; p.buffs = {}; p.wet = 0; p.hots = {};
    }
    if (!p.pathQueue.length) p.moving = false;
    savePlayer(p); push(p);
  }
}, CFG.MOVE_SEC * 1000);

// ---------- 静态 HTTP ----------
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.md': 'text/markdown; charset=utf-8', '.png': 'image/png', '.db': 'application/octet-stream' };

// 公开监听 :: 之后，管理员可能用「本机全局 IPv6 地址」自连管理端点。
// 只认 127.0.0.1/::1 会把这种自连误判成远程而 403，因此把本机所有接口地址都算作本机；
// 公网客户端的 remoteAddress 不在集合里，也不会等于服务端 localAddress，仍然 403。
function localIPSet() {
  const set = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1', '0:0:0:0:0:0:0:1']);
  try {
    for (const list of Object.values(os.networkInterfaces() || {}))
      for (const a of (list || [])) {
        if (!a || !a.address) continue;
        const x = String(a.address).toLowerCase().split('%')[0];
        set.add(x);
        if (a.family === 'IPv4' || /^\d+\.\d+\.\d+\.\d+$/.test(x)) set.add('::ffff:' + x);
      }
  } catch (e) {}
  return set;
}
function isLocalReq(req) {
  const norm = s => String(s || '').toLowerCase().replace(/^\[|\]$/g, '').split('%')[0];
  const ip = norm(req.socket.remoteAddress), la = norm(req.socket.localAddress);
  return localIPSet().has(ip) || (!!la && la === ip);
}

// 管理端点：只允许本机访问（审核落在服务端进程内，避免多进程各持一份内存库）
function adminRoute(req, res, u) {
  const local = isLocalReq(req);
  const send = (obj, code) => {
    res.writeHead(code || 200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify(obj));
  };
  if (!local) return send({ ok: false, msg: '管理端点仅本机可访问' }, 403);
  const q = new URL(req.url, 'http://localhost').searchParams;
  let out = { ok: true };
  try {
    if (u === '/admin/list') {
      out = { ok: true, pending: store.pending(), accounts: store.accounts(),
        nicks: store.nickList(), codes: codes(),
        persistence: store.fileMode ? 'SQLite 文件（WAL）' : '内存 SQLite + 原子快照 ' + store.snapFile };
    } else if (u === '/admin/approve') {
      const id = String(q.get('id') || '');
      const a = store.approve(id);
      if (!a) out = { ok: false, msg: '账号不存在，需先由客户端 hello 创建' };
      else {
        store.flush();
        const c = online.get(id);
        if (c) {
          c.state = 'approved'; online.set(id, c);
          const p = playerOf(id);
          if (p) { log(p, '管理端已确认账号状态'); savePlayer(p); push(p); }
          else c.send({ type: 'notice', msg: '审核已通过，请重新发送 hello 完成创角' });
        }
        store.audit(id, 'admin_approve', { id }, 'approved');
        out = { ok: true, account: a };
      }
    } else if (u === '/admin/addcode') {
      const code = String(q.get('code') || '').trim();
      if (code) { const c = codes(); if (!c.includes(code)) c.push(code); saveCodes(c); }
      out = { ok: true, codes: codes() };
    } else if (u === '/admin/del') {
      // 阶段1e：删单个账号 —— 踢下线 / 清内存态 / 释放昵称 / 落盘
      const id = String(q.get('id') || '').trim();
      if (!id) out = { ok: false, msg: '缺少 id' };
      else {
        const c = online.get(id);
        if (c) { c.send({ type: 'notice', msg: '账号已被管理员删除' }); try { c.socket.end(); } catch (e) {} online.delete(id); }
        playerCache.delete(id);
        for (const [sid, sp] of sparPending) if (sp.from === id || sp.to === id) sparPending.delete(sid);
        for (const [sid, sf] of sparFights) if (sf.a === id || sf.b === id) sparFights.delete(sid);
        const had = store.deleteAccount(id);
        store.audit(id, 'admin_del', { id }, had ? 'deleted' : 'not_found');
        store.flush();
        out = { ok: true, deleted: had, id, note: '该昵称已释放，可被新账号使用' };
      }
    } else if (u === '/admin/purge') {
      // 删全部账号（保留邀请码与 world 时间）：等价「清空存档.bat」但不用停服
      const n = store.purgeAccounts();
      for (const [id, c] of online) { try { c.send({ type: 'notice', msg: '全部账号已清空' }); c.socket.end(); } catch (e) {} }
      online.clear(); playerCache.clear(); sparPending.clear(); sparFights.clear();
      store.audit('', 'admin_purge', { count: n }, 'purged');
      store.flush();
      out = { ok: true, deleted: n, note: '邀请码 codes.json 保留；world 时钟保留' };
    } else if (u === '/admin/rename') {
      // 解历史重名：给指定账号换一个不冲突的昵称
      const id = String(q.get('id') || '').trim();
      const raw = String(q.get('nick') || '');
      const nick = E.normNick(raw);
      if (!id || !nick) out = { ok: false, msg: '需要 id 与合法 nick' };
      else {
        const owner = store.nickOwner(nick);
        if (owner && owner !== id) out = { ok: false, msg: '昵称「' + nick + '」已被 ' + owner + ' 占用' };
        else {
          const p = playerOf(id);
          if (!p) out = { ok: false, msg: '账号或角色档不存在：' + id };
          else {
            store.nickClaim(nick, id); p.nick = nick; savePlayer(p); store.flush();
            store.audit(id, 'admin_rename', { nick }, 'renamed');
            out = { ok: true, id, nick };
          }
        }
      }
    } else if (u === '/admin/codes') out = { ok: true, codes: codes() };
    else if (u === '/admin/audit') out = { ok: true, rows: store.auditTail(Number(q.get('n') || 20)) };
    else if (u === '/admin/flush') out = { ok: store.flush(), snapFile: store.snapFile, fileMode: store.fileMode };
    else out = { ok: false, msg: '未知管理命令' };
  } catch (e) { out = { ok: false, msg: e.message }; }
  return send(out);
}

// 公开监听后不能把整个工程目录摊开：只放行客户端真正需要的一级静态文件。
// server/ 下除 client.html 之外（源码、运行时数据、存档、tools、docs、bat、py）一律 403。
const PUBLIC_EXT = new Set(['.html', '.js', '.json', '.css', '.png', '.jpg', '.jpeg',
  '.gif', '.svg', '.ico', '.md', '.txt', '.woff', '.woff2']);
function publicAllowed(u) {
  if (u === '/health' || u === '/server/client.html') return true;
  // v0.1.6 立绘图鉴：只放行 server/ 下的扁平立绘 png，不摊开 server/ 其它内容
  if (/^\/server\/lh_[A-Za-z0-9_]+\.png$/.test(u)) return true;
  // v0.1.0：热更新目录下只放行 manifest 与打包好的资源文件，私钥/脚本一律不外露
  if (/^\/hotfix\/[A-Za-z0-9._-]+$/.test(u) && !u.includes('..')) {
    return /\.(json|zip|html|js|css|png|jpg|txt)$/i.test(u);
  }
  const parts = u.split('/').filter(Boolean);
  if (parts.length !== 1) return false;
  if (!PUBLIC_EXT.has(path.extname(u).toLowerCase())) return false;
  if (/codes\.json|\.db$|\.snapshot\.json$|清空存档|删除账号/i.test(u)) return false;
  return true;
}
function healthJSON(req) {
  const h = String(req.headers.host || '');
  let hv = (BUILD_DOC && BUILD_DOC.build_id) || 'v0.1.0';
  try {
    const mf = JSON.parse(fs.readFileSync(path.join(ROOT, 'hotfix', 'manifest.json'), 'utf8'));
    const pl = (mf && mf.payload) ? JSON.parse(mf.payload) : mf;   // v0.1.x 清单是 {payload,sig}
    if (pl && pl.version) hv = pl.version + (pl.disabled ? '(disabled)' : '');
  } catch (e) {}
  return { ok: true, app: '蛊仙传', build: (BUILD_DOC && BUILD_DOC.build_id) || 'v0.1.0',
    base: BUILD_BASE, hotfix: hv, hotfix_endpoint: '/hotfix/manifest.json',
    listen: HOST, port: PORT, host: h, ws: 'ws://' + h, time: Date.now(),
      online: online.size, grace: grace.size, net: NET.info(),
      patch: NET.bandwidth(),
      tap: { mapRows: TAPMAP.stats().rows, openapi: 'v4_mac_basic_info',
        region: 'CN', clientId: TAP_CONF.clientId, fallback: true } };   // C-1 / 步骤 6 / Tap 接入概况
}
function serve(req, res) {
  if (req.method !== 'GET' && req.method !== 'HEAD') { res.writeHead(405); return res.end('method not allowed'); }
  let u;
  try { u = decodeURIComponent((req.url || '/').split('?')[0]); }
  catch (e) { res.writeHead(400); return res.end('bad request'); }
  if (u === '/health') {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end(JSON.stringify(healthJSON(req)));
  }
  // C-1 / L0：每日健康面板与聚合接口，复用管理端的「仅本机」判定
  if (u === '/net/daily' || u === '/net/dashboard' || u === '/net/ground') {
    if (!isLocalReq(req)) { res.writeHead(403); return res.end('forbidden'); }
    const qd = new URL(req.url, 'http://localhost').searchParams;
    if (u === '/net/ground') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      return res.end(JSON.stringify(NET.ground()));
    }
    if (u === '/net/daily') {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      return res.end(JSON.stringify(NET.daily(qd.get('day') || '')));
    }
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end(NET.dashboardHTML());
  }
  if (u.startsWith('/admin/')) return adminRoute(req, res, u);
  if (u === '/' || u === '/client.html') u = '/server/client.html';
  if (!publicAllowed(u) || u.includes('..')) { res.writeHead(403); return res.end('forbidden'); }
  // 热更新文件落在 ROOT/hotfix/（两级目录设计不变：ROOT=/opt/qms，server/ 是子目录）
  const isHotfix = u.startsWith('/hotfix/');
  const f = isHotfix ? path.join(ROOT, 'hotfix', u.slice('/hotfix/'.length))
                     : path.join(ROOT, u);
  if (!f.startsWith(ROOT)) { res.writeHead(403); return res.end('forbidden'); }
  fs.readFile(f, (err, buf) => {
    if (err) { res.writeHead(404); return res.end('not found: ' + u); }
    let body = buf;
    if (u === '/server/client.html' && process.env.QM_AUTO_WS === '1') {
      // 3l：默认地址已写死为 ws://lindeyuming.dns.army:8787 且默认锁定，
      // 因此默认不再按页面 host 覆盖。仅 QM_AUTO_WS=1 时为本地/自测开启 host 跟随。
      const inject = '<script id="qmIPv6AutoWs">/* 服务端注入：ws 目标跟随页面地址 */' +
        '(function(){try{var e=document.getElementById("url");if(!e)return;' +
        'e.value=(location.protocol==="https:"?"wss:":"ws:")+"//"+location.host;' +
        '}catch(x){}})();</script>';
      const s = buf.toString('utf8'), k = s.lastIndexOf('</body>');
      body = Buffer.from(k > 0 ? (s.slice(0, k) + inject + s.slice(k)) : (s + inject), 'utf8');
    }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream',
      'Cache-Control': 'no-store', 'Content-Length': body.length });
    if (req.method === 'HEAD') return res.end();
    res.end(body);
  });
}

const httpServer = http.createServer(serve);
const hub = ws.attach(httpServer, {
  onOpen(c) { c.send({ type: 'hello_ack', msg: '青茅山权威服务端已连接，请发送 hello 意图',
    motd: '客户端只发意图 · 服务端裁决 · event_id 幂等' }); },
  onText(c, text) {
    let msg; try { msg = JSON.parse(text); } catch (e) { return c.send({ type: 'error', msg: '非法 JSON' }); }
    enqueue(c, msg);
  },
  onClose(c) {
    try { NET.resetPatch(c); } catch (e) {}   // 步骤 6：宽限期不持有整份快照
    // v0.1.2：不立刻删 online / 结束切磋，保留现场给重连。
    // ws.js 已把 c.closed=true，c.send() 会安全空转；online.size 在宽限期内仍算在线（不算挂机）。
    if (!c.accountId || online.get(c.accountId) !== c) return;
    let inSpar = false;
    try {
      const pp = playerOf(c.accountId);
      inSpar = !!(pp && pp.fight && pp.fight.sparId);
    } catch (e) {}
    c.graceUntil = Date.now() + (inSpar ? GRACE_SPAR_MS : GRACE_IDLE_MS);
    grace.set(c.accountId, c);
  }
});

/** 枚举本机可对外地址，IPv6 按 URL 规范加方括号；过滤回环 / 链路本地 / ULA */
function publicAddrs(port, fam) {
  const out = [];
  try {
    for (const list of Object.values(os.networkInterfaces() || {}))
      for (const a of (list || [])) {
        if (!a || a.internal || !a.address) continue;
        if (fam === 'IPv4' && a.family === 'IPv6') continue;
        if (fam === 'IPv6' && HOST !== '::' && a.family === 'IPv4') continue;
        const x = String(a.address).split('%')[0];
        if (a.family === 'IPv6' && /^(::1|fe80|fc|fd)/i.test(x)) continue;
        if (a.family === 'IPv4' && /^169\.254\./.test(x)) continue;
        const h = a.family === 'IPv6' ? '[' + x + ']' : x;
        out.push({ url: 'http://' + h + ':' + port + '/client.html', ws: 'ws://' + h + ':' + port });
      }
  } catch (e) {}
  return out;
}
function listenLog() {
  const a = httpServer.address() || {}, fam = String(a.family || '');
  const dual = fam === 'IPv6' && HOST === '::';
  const loopOnly = HOST === '::1' || HOST === '127.0.0.1';
  const desc = fam === 'IPv6'
    ? (HOST === '::' ? '（IPv6 双栈，同时接受 IPv4 映射连接）'
       : HOST === '::1' ? '（仅本机 IPv6 回环）' : '（IPv6）')
    : '（IPv4' + (HOST === '::' ? '；IPv6 不可用已自动回退' : '') + '）';
  const L = [
    '============================================================',
    ' 青茅山 · 权威服务端已启动',
    ' 监听        ' + HOST + ' : ' + PORT + ' ' + desc
  ];
  if (fam === 'IPv4' || dual) L.push(' 本机 IPv4   http://127.0.0.1:' + PORT + '/client.html');
  if (fam === 'IPv6') L.push(' 本机 IPv6   http://[::1]:' + PORT + '/client.html');
  L.push(' 单机原型    http://' + (fam === 'IPv6' && !dual ? '[::1]' : '127.0.0.1') +
    ':' + PORT + '/青茅山.html');
  const ext = publicAddrs(PORT, fam);
  if (loopOnly) {
    L.push(' 对外地址   当前仅监听回环，外部设备无法连接；去掉 HOST 或设 HOST=:: 才对外开放');
  } else if (ext.length) {
    L.push(' 可对外地址（复制给测试者；IPv6 的方括号不能省）：');
    for (const x of ext) L.push('   ' + x.url + '   →   WebSocket 填 ' + x.ws);
  } else L.push(' 可对外地址（未探测到非回环地址，请检查网卡 / 安全组 / 路由器 IPv6）');
  L.push(' 联通探测    curl "http://<上面的地址>/health"',
    ' 数据库      ' + (process.env.DB || path.join(__dirname, 'data', 'qingmao.db')),
    ' 持久化      ' + (store.fileMode ? 'SQLite 文件（WAL）' : '内存 SQLite + 原子快照 ' + store.snapFile),
    ' 邀请码      ' + codes().join(', '),
    ' 账号管理    node server/admin.js list | rename <id> <新昵称> | addcode <邀请码>  （3m 起注册即进，无需审核）',
    ' ------------------------------------------------------------',
    ' 公网测试提示：放行 TCP ' + PORT + '（IPv6 安全组 / 光猫 / 系统防火墙都要放）；',
    ' 客户端地址栏用上面的 http URL 打开，服务端地址会自动回填，无需手改；',
    ' /admin/ 管理端点仍仅本机可访问；建议先换掉默认邀请码：',
    '   node server/admin.js addcode <新邀请码>',
    '============================================================');
  console.log(L.join('\n'));
}
// 显式传 '::'（等价于不传 host，但更明确）；系统无 IPv6 时自动回退到不传 host，
// 避免 EAFNOSUPPORT 让整个服务端起不来。HOST 由调用方显式指定时不回退。
function bind(host, allowFallback) {
  const onErr = e => {
    if (allowFallback && ['EAFNOSUPPORT', 'EADDRNOTAVAIL', 'EINVAL'].indexOf(e.code) >= 0) {
      console.warn('[监听] ' + host + ' 不可用（' + e.code + '），回退到「不传 host」由系统决定');
      httpServer.removeAllListeners('error');
      bind(null, false);
    } else {
      console.error('[监听失败] ' + (e && e.message ? e.message : String(e)));
      process.exit(1);
    }
  };
  httpServer.once('error', onErr);
  const ready = () => {
    httpServer.removeListener('error', onErr);
    httpServer.on('error', e => console.error('[HTTP] ' + (e && e.message ? e.message : String(e))));
    listenLog();
  };
  if (host) httpServer.listen(PORT, host, ready);
  else httpServer.listen(PORT, ready);
}
bind(HOST, HOST === '::');
setInterval(worldTick, 1000);

// 优雅退出
process.on('SIGINT', () => { console.log('\n[exit] 保存 world 并关闭数据库'); persistWorld(); store.close(); process.exit(0); });

/* 2U_CORE_APPLIED */

/* 2U_PROTO_APPLIED */
