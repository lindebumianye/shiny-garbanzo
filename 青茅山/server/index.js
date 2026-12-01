/* =========================================================================
 * server/index.js —— 青茅山 · 权威服务端（零 npm 依赖）
 *
 * 启动：node server/index.js            （默认 http://127.0.0.1:8787）
 * 联机客户端：http://127.0.0.1:8787/client.html
 * 管理：node server/admin.js list | approve <accountId> | addcode <code>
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

const ROOT = path.resolve(__dirname, '..');
const E = require(path.join(ROOT, 'engine.js'));
const CFG = E.CFG;
const ws = require('./ws.js');
const store = require('./store.js').open(process.env.DB || path.join(__dirname, 'data', 'qingmao.db'));
const PORT = Number(process.env.PORT || 8787);

// ---------- 权威数据 ----------
const GUDOC = JSON.parse(fs.readFileSync(path.join(ROOT, '蛊虫图鉴.json'), 'utf8'));
const GU_LIST = GUDOC.蛊虫 || [];
const MECH = GUDOC.修订机制 || null;                 // 第十轮：手册修订词条（仅登记）
// 阶段2o：机制图鉴落地台账（同源统计 / 词条状态 / 还差什么），不改战斗数值
const MECH_LAND = JSON.parse(fs.readFileSync(path.join(ROOT, '机制落地台账.json'), 'utf8'));
// 阶段2p：悬赏任务池（用户文案生成，服务端权威接取 / 事件点 / 战斗怪）
const TASK_POOL = JSON.parse(fs.readFileSync(path.join(ROOT, '任务池.json'), 'utf8'));
const TASK_BY_ID = Object.fromEntries(TASK_POOL.接入.map(x => [x.id, x]));
const TASK_BOARD_TEXT = TASK_POOL.看板;
const TASK_BOARD_SIZE = 4;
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
    for (const m of (p.marks || [])) if (!m.kind) m.kind = '其他';
    // 2u：损伤蛊 / 蛊卵 / 队伍 / 摊位 / 人工审核标记
    if (!p.damagedGu || typeof p.damagedGu !== 'object') p.damagedGu = {};
    if (!Array.isArray(p.guEggs)) p.guEggs = [];
    if (!Array.isArray(p.party)) p.party = [];
    if (!Array.isArray(p.stall)) p.stall = [];
    if (!p.nickAudit) p.nickAudit = '待人工审核';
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
    // 阶段3a：所有蛊初始「未炼化」；guRefine 是当前手动炼化任务（最多 1 个）
    refinedGu: [], benming: null, guRefine: null,
    damagedGu: {}, guEggs: [], party: [], stall: [], nickAudit: '待人工审核'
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
// 阶段2p：悬赏榜按【发榜寨 + 游戏月】确定性刷新，每寨每玩家 4 条；不做随机漂移
function boardFor(p) {
  const f = factionKey(p);
  const pool = TASK_POOL.接入.filter(x => x.发榜寨 === f);
  const key = E.dateParts(WORLD.days).key + '|' + f;
  const seed = E.hashStr(p.accountId + '|' + key);
  const n = Math.min(TASK_BOARD_SIZE, pool.length), items = [], used = {};
  for (let i = 0; i < n; i++) {
    let j = Math.abs((seed + i * 7919) | 0) % pool.length;
    while (used[j]) j = (j + 1) % pool.length;
    used[j] = 1;
    const x = pool[j];
    items.push({ id: x.id, 委托名: x.委托名, 发布人: x.发布人, 地点: x.地点,
      目标: x.目标, 适合: x.适合, 委托文本: x.委托文本, 完成文本: x.完成文本,
      合理化: x.合理化, 战斗档: x.战斗档, 战斗怪: x.战斗怪 });
  }
  const refresh = pool.length
    ? TASK_BOARD_TEXT['board_refresh_0' + (1 + Math.abs(seed) % 3)]
    : TASK_BOARD_TEXT.board_refresh_empty;
  return { key, faction: f, refresh, items, total: pool.length };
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
    tile: { r: p.mapR, c: p.mapC, name: tileOf(p), players: tilePlayers(p),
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
      guRefine: p.guRefine || null, refineDays: E.U2.REFINE_DAYS || 1,
      friends: p.friends || [], chatInbox: p.chatInbox || [],
      // 阶段3b：好友请求 / 世界聊天历史 / 空窍可用传送蛊
      friendRequests: p.friendRequests || [], worldChat: WORLD.worldChat || [],
      teleportGu: teleportGuOf(p),
      lifeBonusDays: lifeBonusOf(p), adventure: adventureOfP(p),
      canLevel: E.canLevel(p), levelManual: CFG.LEVEL_MANUAL,
      wineActive: p.wineUntilDays > WORLD.days, winExp: E.winExpOf(p.zhuan, p.xiao),
      burnedDays: p.burnedDays, leftYears: E.leftYears(p.burnedDays, lifeBonusOf(p)), dead: p.dead,
      task: p.task, board: boardFor(p), koPending: p.koPending, koLeftDays: p.koPending ? Math.max(0, p.koUntilDays - WORLD.days) : 0,
      idle: p.idle, idleMode: CFG.IDLE_MODE, qiaoSlots: E.qiaoSlots(p.zhuan, p.xiao),
      waitingAction: p.waitingAction, fight: p.fight, spar: sparViewFor(p),
      codexSchools: E.codexSchools(REV_CODEX), clanKey: p.clanKey || '',
      refineJobs: p.refineJobs || [], logs: p.logs || [],
      // 2u：损伤蛊 / 蛊卵 / 队伍 / 摊位 / 人工审核
      damagedGu: p.damagedGu || {}, guEggs: p.guEggs || [], party: p.party || [],
      nickAudit: p.nickAudit || '待人工审核',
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
      guSkills: Object.keys(E.GU_SKILLS),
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
function push(p) { const c = online.get(p.accountId); if (c) c.send(snapshot(p)); }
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
                  'killmove_query', 'gu_refine']) INTENTS.add(_t);
// 阶段3b：世界频道 / 好友请求同意
for (const _t of ['world_chat', 'friend_accept', 'friend_reject']) INTENTS.add(_t);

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
    zhenyuan: s.zy[you], zhenyuanMax: s.zyMax[you],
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
    msg: '切磋结束 · 胜者 ' + wname +
      (reason === 'surrender' ? '（对方认输）' : '（以实际战斗结果为准）') +
      '，不扣血 / 元石，不给经验' };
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
function handle(client, msg) {
  if (!msg || typeof msg !== 'object') return;
  const type = String(msg.type || '');
  if (!INTENTS.has(type)) return client.send({ type: 'error', msg: '未知意图：' + type });
  if (type === 'ping') { client.send({ type: 'pong', t: Date.now() }); return; }
  // 阶段3a：炼化期间什么都不能做（世界时钟 tick 仍推进，到期自动完成）
  const _lockP = playerOf(client.accountId);
  if (_lockP && _lockP.guRefine && !['hello', 'ping', 'chat_read', 'player_info'].includes(type))
    return client.send({ type: 'error', msg: '炼化期间不能进行任何操作（剩 ' +
      Math.max(0, _lockP.guRefine.untilDays - WORLD.days).toFixed(1) + ' 游戏天）' });

  // event_id 幂等（hello/ping 除外，允许重连重放）
  if (type !== 'hello' && !store.once(String(msg.event_id || ''), client.accountId, type)) {
    return client.send({ type: 'error', msg: '重复 event_id，已忽略' });
  }

  // ===== 登录与审核 =====
  if (type === 'hello') {
    const id = String(msg.account_id || '').trim().slice(0, 40);
    const code = String(msg.code || '').trim();
    if (!need(client, id, '缺少 account_id')) return;
    if (!need(client, codes().includes(code), '邀请码无效')) return;
    const acc = store.ensureAccount(id, code);
    client.accountId = id;
    client.state = acc.state;
    if (acc.state !== 'approved') {
      client.send({ type: 'notice', msg: '账号待人工审核，请联系管理员放行（account_id=' + id + '）' });
      store.audit(id, 'hello', { code }, 'pending');
      return;
    }
    // 同账号顶号：旧连接强制下线
    const old = online.get(id);
    if (old && old !== client) { old.send({ type: 'notice', msg: '账号在其他位置登录' }); old.socket.end(); }
    let p = playerOf(id);

    // ===== 阶段1e：昵称唯一（服务端权威，客户端说了不算）=====
    // 新档用本次 hello 填的昵称；老档用存档里的昵称（忽略 hello 里改名的企图）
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
    if (!p) {
      p = newPlayer(id, Object.assign({}, msg, { nick: wantNick }));
      // 本命蛊
      const bm = E.BENMING[p.birth];
      p.bag.push(bm); p.codexSeen.push(bm);
      log(p, '开窍后获得初始蛊【' + bm + '】· 未炼化状态，需在背包里点「炼化」');
      savePlayer(p);
      log(p, '账号审核通过，进入开窍大典');
    } else if (p.nick !== wantNick) {
      p.nick = wantNick;   // 老档写回归一值，显示与判定一致
      savePlayer(p);
    }
    log(p, '上线：' + E.gameDate(WORLD.days));
    savePlayer(p);
    push(p);
    store.audit(id, 'hello', { code }, 'approved');
    return;
  }

  // 以下意图必须已审核在线
  if (!need(client, client.accountId && client.state === 'approved' && online.get(client.accountId) === client,
    '请先通过账号审核')) return;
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
      if (!need(client, (p.refinedGu || []).includes(String(msg.name || '')) || (msg.kind === '物品'),
                '这只蛊尚未炼化，不能上架')) break;
      const name = String(msg.name || ''), qty = E.clamp(parseInt(msg.qty, 10) || 1, 1, 99);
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
      if (!need(client, !p.task, '已有在身任务')) break;
      const fk = factionKey(p), id = 'hidden_' + E.hashStr(p.accountId + '|' + E.dateParts(WORLD.days).key);
      const spot = E.taskEventSpot(fk, ['路', '草地'], [{ r: p.mapR, c: p.mapC }], E.hashStr(id));
      if (!need(client, !!spot, '寨内暂无可用空地')) break;
      p.task = { id, name: '酒肆·隐藏悬赏', remain: CFG.TASK_DAYS, faction: fk, done: false,
        完成文本: '这单子不入榜，酒钱照付。', hidden: true,
        event: { r: spot.r, c: spot.c, tile: spot.tile, 委托名: '酒肆·隐藏悬赏',
          战斗怪: '野猪', done: false } };
      log(p, '酒肆接下隐藏悬赏（不入悬赏榜）· ' + CFG.TASK_DAYS + ' 游戏天，打赢寨内空地那场即可提交');
      savePlayer(p); push(p); break;
    }
    case 'killmove_query': {
      client.send({ type: 'killmoves', 已有: [], 推演: [], 未开放: true,
        说明: '阶段2u：空窍面板上方新增杀招按钮与面板（已有杀招 / 推演杀招）；杀招数据表、合炼规则等剩余部分按用户批注先挂起' });
      break;
    }
    case 'nick_audit': {
      client.send({ type: 'nick_audit', state: p.nickAudit || '待人工审核',
        说明: '阶段2u / F16：昵称内容审核由人工审核，不做自动敏感词过滤' });
      break;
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
      if (!need(client, p.task && !p.task.done && p.task.event && !p.task.event.done,
        '没有待处理的委托事件')) break;
      const ev = p.task.event;
      if (!need(client, p.mapR === ev.r && p.mapC === ev.c, '需走到委托事件所在空地')) break;
      if (!need(client, !p.fight && !p.koPending && !p.dead, '当前不能开战')) break;
      const t = TASK_BY_ID[p.task.id];
      let enemy = null, profile = null;
      if (t && t.战斗种类 === 'profile' && MOB_BY_POINT[t.怪表点位]) {
        const pt = MOB_BY_POINT[t.怪表点位];
        profile = (t.战斗档 === 'boss' ? pt.首领 : (pt.普通怪 || [])[0]) || pt.首领 || null;
      }
      if (profile) enemy = E.makeEnemy('profile', p.hpMax, profile);
      else enemy = E.makeEnemy(t && t.战斗种类 === 'boarKing' ? 'boarKing' : 'boar', p.hpMax);
      const spd = Math.max(1, p.speed + (p.wineUntilDays > WORLD.days ? CFG.WINE.speedDelta : 0));
      p.fight = {
        kind: 'task', taskEvent: true, running: true, profile,
        units: [{ id: 'me', name: p.nick, speed: spd, hp: p.hp, max: p.hpMax, atk: p.power, me: true }, enemy].concat(partyAllies(p)),
        progress: { me: 0, e1: 0 }, logs: []
      };
      p.cooldowns = {}; p.buffs = {}; p.wet = 0; p.hots = {};
      log(p, '委托事件【' + p.task.name + '】触发：' + enemy.name +
        '（寨内空地 r' + ev.r + 'c' + ev.c + '）· 打赢即算完成');
      savePlayer(p); push(p); break;
    }
    case 'battle_action': {
      if (!need(client, p.waitingAction && p.fight, '未轮到你行动')) break;
      // 阶段2o：一次行动只可释放 1 只蛊虫 / 1 个杀招（杀招未开放，msg.killmove 暂不解析）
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
      if (p.fight) { p.fight = null; p.waitingAction = false; log(p, '离开战斗'); }
      push(p); break;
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
      if (!need(client, tileOf(p) === '悬赏榜' && !p.task, '不在悬赏榜或已有任务')) break;
      const fk = factionKey(p), b = boardFor(p);
      const tid = String(msg.task_id || '');
      // 旧客户端不带 task_id 时取榜首，保持兼容；带 id 时必须确实在本次榜上
      let t = TASK_BY_ID[tid];
      if (!t || t.发榜寨 !== fk || !b.items.some(x => x.id === tid)) t = TASK_BY_ID[b.items[0] && b.items[0].id];
      if (!need(client, !!t, '榜上没有这张委托')) break;
      // 阶段2p：守夜 / 守护 / 巡查 / 采集统一合理化为「寨内空地刷一个战斗事件」，不做夜晚判定
      const spot = E.taskEventSpot(fk, t.偏好格, [{ r: p.mapR, c: p.mapC }],
        E.hashStr(p.accountId + '|' + t.id));
      if (!need(client, !!spot, '寨内暂无可用空地')) break;
      p.task = {
        id: t.id, name: t.委托名, remain: CFG.TASK_DAYS, faction: fk, done: false,
        完成文本: t.完成文本,
        event: { r: spot.r, c: spot.c, tile: spot.tile, 委托名: t.委托名,
          战斗怪: t.战斗怪, done: false }
      };
      log(p, '接取悬赏【' + t.委托名 + '】· 发榜寨 ' + fk + '，' + CFG.TASK_DAYS + ' 游戏天；' +
        TASK_BOARD_TEXT.board_accept);
      log(p, '委托事件已刷在寨内空地 r' + spot.r + 'c' + spot.c + '（' + spot.tile +
        '）：走过去触发一场战斗，打赢就算完成，回来交差');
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
    case 'chat': {   // D11：加好友后可私聊；传信类冒险蛊允许跨距离，否则需同格
      const to = String(msg.to || '');
      if (!need(client, (p.friends || []).includes(to), '只能给好友发私聊')) break;
      const q = playerOf(to);
      if (!need(client, q, '好友不存在')) break;
      const text = String(msg.text == null ? '' : msg.text).trim().slice(0, 120);
      if (!need(client, text, '消息不能为空')) break;
      const adv = adventureOfP(p);
      const near = q.mapR === p.mapR && q.mapC === p.mapC;
      if (!need(client, near || adv.canChat || adv.canDirect,
        '需与好友同格，或空窍里有传信 / 直达类冒险蛊')) break;
      const c = online.get(to);
      if (c) c.send({ type: 'chat', from: p.accountId, from_nick: p.nick, text, days: WORLD.days });
      else {
        q.chatInbox = (q.chatInbox || []).concat({ from: p.accountId, from_nick: p.nick,
          text, days: WORLD.days }).slice(-50);
        savePlayer(q);
      }
      log(p, '私聊 → ' + q.nick + '：' + text);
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
      if (!need(client, p.task && p.task.done, '没有已完成可提交的悬赏')) break;
      if (!need(client, tileOf(p) === '悬赏榜', '需站在悬赏榜才能提交')) break;
      const f = p.task.faction;
      if (currentFaction(p) !== f) {
        client.send({ type: 'toast', msg: '必须回发榜寨（' + f + '）提交', warn: true, ms: 2200 });
        log(p, TASK_BOARD_TEXT.board_wrong_clan + '（' + f + ' 领的，去 ' + f +
          ' 交；这儿是 ' + (currentFaction(p) || '野外') + '）');
      }
      if (!need(client, currentFaction(p) === f, '必须回发榜寨（' + f + '）提交')) break;
      p.stones += CFG.TASK_STONE;
      p.merit[f] = (p.merit[f] || 0) + CFG.TASK_MERIT;
      log(p, '提交悬赏【' + p.task.name + '】：+' + CFG.TASK_STONE +
        ' 元石、+' + CFG.TASK_MERIT + ' ' + f + ' 功绩');
      log(p, TASK_BOARD_TEXT.board_submit);
      if (p.task.完成文本) log(p, '【' + p.task.name + '】' + p.task.完成文本);
      p.task = null; push(p); break;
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
      const list = E.codexFilter(pool, zs, ss);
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
    if (p.task && !p.task.done && (f.taskEvent || !p.task.event)) {
      p.task.done = true;   // P3：打赢只标记完成，奖励要回发榜寨悬赏榜提交才发
      if (p.task.event) p.task.event.done = true;
      const tt = TASK_BY_ID[p.task.id];
      log(p, '悬赏【' + p.task.name + '】已完成：请回 ' + (p.task.faction || p.village) +
        ' 悬赏榜提交后领取奖励');
      if (tt) log(p, '【' + tt.委托名 + '】' + tt.完成文本);
    } else if (p.task && !p.task.done && !f.taskEvent) {
      log(p, '（本场非委托事件，悬赏【' + p.task.name + '】仍需去寨内空地打完委托那一场）');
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
    settleRefineJobs(p); // 阶段2t：合炼到期结算（成功产出 / 失败损耗）
    if (!p.dead) {
      p.burnedDays += burn;
      if (!p.koPending) E.dailyRecover(p, t.worldDays);   // Q51：每日回血 + 回真元
      if (p.task) { p.task.remain -= taskD; if (p.task.remain <= 0) {
        const pen = E.taskPenalty(p, p.task.faction || p.village);   // 阶段1：按发榜寨扣（P2）
        log(p, '悬赏【' + p.task.name + '】超时失效，扣奖励 10%：-' + pen.stones + ' 元石 / -' + pen.merit + ' 功绩');
        log(p, TASK_BOARD_TEXT.board_timeout);
        p.task = null; } }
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

// 管理端点：只允许本机访问（审核落在服务端进程内，避免多进程各持一份内存库）
function adminRoute(req, res, u) {
  const ip = req.socket.remoteAddress || '';
  const local = ip === '127.0.0.1' || ip === '::1' || ip === '::ffff:127.0.0.1';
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
          if (p) { log(p, '账号审核通过（管理端放行）'); savePlayer(p); push(p); }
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

function serve(req, res) {
  let u = decodeURIComponent((req.url || '/').split('?')[0]);
  if (u.startsWith('/admin/')) return adminRoute(req, res, u);
  if (u === '/' || u === '/client.html') u = '/server/client.html';
  // 敏感文件不对外
  if (/codes\.json|\/data\/|\.db|\.snapshot\.json$|清空存档|删除账号/i.test(u)) { res.writeHead(403); return res.end('forbidden'); }
  if (u.includes('..')) { res.writeHead(403); return res.end('forbidden'); }
  const f = path.join(ROOT, u);
  if (!f.startsWith(ROOT)) { res.writeHead(403); return res.end('forbidden'); }
  fs.readFile(f, (err, buf) => {
    if (err) { res.writeHead(404); return res.end('not found: ' + u); }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream',
      'Cache-Control': 'no-store' });
    res.end(buf);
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
  onClose(c) { if (c.accountId && online.get(c.accountId) === c) online.delete(c.accountId); }
});

httpServer.listen(PORT, '0.0.0.0', () => {
  console.log('============================================================');
  console.log(' 青茅山 · 权威服务端已启动');
  console.log(' 联机客户端  http://127.0.0.1:' + PORT + '/client.html');
  console.log(' 单机原型    http://127.0.0.1:' + PORT + '/青茅山.html');
  console.log(' 数据库      ' + (process.env.DB || path.join(__dirname, 'data', 'qingmao.db')));
  console.log(' 持久化      ' + (store.fileMode ? 'SQLite 文件（WAL）' : '内存 SQLite + 原子快照 ' + store.snapFile));
  console.log(' 邀请码      ' + codes().join(', '));
  console.log(' 审核放行    node server/admin.js approve <account_id>');
  console.log('============================================================');
});
setInterval(worldTick, 1000);

// 优雅退出
process.on('SIGINT', () => { console.log('\n[exit] 保存 world 并关闭数据库'); persistWorld(); store.close(); process.exit(0); });

/* 2U_CORE_APPLIED */

/* 2U_PROTO_APPLIED */
