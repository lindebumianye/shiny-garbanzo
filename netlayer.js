/* =========================================================================
 * v0.1.3 · 步骤 3+4+6 / 地基 + 兼容层 + 差量推流   server/netlayer.js  (schema v2)
 *
 * 在 C-1（v1）之上新增，原有语义一寸不动：
 *   ① 不带 net_seq 的帧 = 老包 → 仍完全走原路径，不回包、不改协议；
 *      现在改为「内存聚合计数」，补齐 A/B 对照能力，仍不逐帧落盘。
 *   ② 带 net_seq 的帧 = 新包 → 单调序号 / 事件流 / 拒绝回执全部保留。
 *   ③ 事件日志 append-only 升级 schema v2：每条带 prev_hash 哈希链，
 *      v1 老行可续链、可读，不迁移、不重写、不进存档三件套。
 *   ④ 定期锚点：每 N 个已确认事件或 T 秒由服务端确认并落 anchors/，
 *      字段复用 snapshot(p) 的权威态；独立于 qingmao.db 三件套。
 *   ⑤ 四条消费路径定死（本轮只提供接口 + 校验，不切换任何状态）：
 *      LOCAL→STRICT 尾段并入 / 断线重连按 net_seq 去重补发 /
 *      DEGRADED 从锚点重建 / 存档只允许以锚点为可信起点并入。
 *   ⑥ 宏观校验取同源死口径：E.WORLD.PATH_MAX_STEPS + moveBonus；
 *      组合伤害按 f.logs 逐条累加，不按 HP 差值反推。
 *   ⑦ 埋点 / 日志 / 锚点任何异常都吞掉，绝不拖垮游戏主循环。
 *   ⑧ 步骤 4：位置跳变只读审计（始终开，只记不拦）+ LOCAL 灰度闸门骨架
 *      （QM_LOCAL_GRAY 默认 OFF → 零开销、零行为变化；白名单反向判定）。
 *   ⑨ 步骤 6：按能力分流的差量推流。老包 / 未声明 caps.patch 的客户端永远收
 *      原样全量 snapshot（零新增字段）；声明能力的客户端收 type:'patch'，
 *      由前端 qm015Patch 还原成完整快照再走原 onmessage 链路。
 *      基线丢失 / diff 异常 / net_full_sync → 自动退回全量，绝不丢帧。
 *
 * 零外部依赖：只用 node:fs / node:path / node:crypto。
 * ========================================================================= */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const SCHEMA_V = 2;
const MAX_EVENT_REPLY = 120;
const ZERO_HASH = '0'.repeat(64);

// ===== 步骤 4：兼容层收尾 / 灰度闸门骨架 =====
// 默认 OFF：不带 net_seq 的老帧一寸不动；带 net_seq 的新帧也只多两条只读审计。
// 打开需显式设 QM_LOCAL_GRAY=1，且仅在真实闸门 GO 之后；本轮不接状态机。
const LOCAL_GRAY = process.env.QM_LOCAL_GRAY === '1';
// 步骤 6：差量统计开关（默认开；关掉省一次 stringify，统计归零）
const BW_STATS = process.env.QM_BW_STATS !== '0';
const PATCH_MAX_DEPTH = Math.max(0, Number(process.env.QM_PATCH_DEPTH || 2));
// 白名单优于黑名单：只允许这 3 类本地定稿，其余一律 STRICT
// ③「exploreAround 迷雾揭开」由 worldTick 服务端自动完成，无客户端意图，不入表
const LOCAL_WHITELIST = new Set(['move_path', 'battle_action']);
const LOCAL_WHITELIST_DOC = [
  '移动路径与位置（受 E.WORLD.PATH_MAX_STEPS + moveBonus 宏观速度校验）',
  'exploreAround 迷雾揭开（只影响自己视野；worldTick 自动，无客户端意图）',
  '非对抗 PvE 战斗的表现播放（数值仍服务端裁决）'
];
// 跨玩家 / 经济 / 对抗入口：只作步骤 5 PREP 迁移回归清单，不参与判定（黑名单必漏）
const CROSS_PLAYER_INTENTS = [
  'spar_offer','spar_accept','spar_decline','spar_action','spar_surrender',
  'trade_offer','trade_update','trade_lock','trade_confirm','trade_cancel',
  'team_invite','team_accept','team_leave','player_info','world_chat','chat',
  'friend_add','friend_accept','friend_reject',
  'stall_list','stall_add','stall_buy','stall_cancel',
  'accept_task','submit_task','task_event_start','hidden_task',
  'redeem_merit','shop_trade','inn_rest','use_stone','drink',
  'gate_enter','leave_village','rebirth','clan_stipend','equip_set',
  'teleport','travel_mark','map_mark','nick_audit','level_up',
  'gu_claim','gu_craft','gu_refine','refine_start','gift_open',
  'codex_query','battle_start','battle_leave',
  'kaiqiao_hold','kaiqiao_pick','killmove_set','killmove_deduce_start',
  'killmove_name','killmove_delete','killmove_query'
];

// 锚点触发阈值（可用环境变量覆盖，不改代码即可调）
const ANCHOR_EVERY_N = Math.max(1, Number(process.env.QM_ANCHOR_EVERY_N || 50));
const ANCHOR_EVERY_MS = Math.max(1000, Number(process.env.QM_ANCHOR_EVERY_MS || 30000));
// legacy 纯观测聚合（不逐帧落盘）
const LEGACY_FLUSH_N = Math.max(1, Number(process.env.QM_LEGACY_FLUSH_N || 200));
const LEGACY_FLUSH_MS = Math.max(1000, Number(process.env.QM_LEGACY_FLUSH_MS || 10000));

function sha(s) { return crypto.createHash('sha256').update(String(s)).digest('hex'); }
function dayOf(ts) {
  // 面板按 CST-8 自然日切片，与运维看板口径一致
  return new Date(ts + 8 * 3600 * 1000).toISOString().slice(0, 10);
}
function pct(arr, q) {
  if (!arr || !arr.length) return null;
  const a = arr.slice().sort((x, y) => x - y);
  const i = Math.min(a.length - 1, Math.max(0, Math.ceil(q * a.length) - 1));
  return Math.round(a[i] * 10) / 10;
}
function avg(arr) {
  if (!arr || !arr.length) return null;
  return Math.round(arr.reduce((s, x) => s + x, 0) / arr.length * 10) / 10;
}
function topN(map, n) {
  return Object.entries(map).sort((a, b) => b[1] - a[1]).slice(0, n)
    .map(([k, v]) => ({ name: k, count: v }));
}
function safeId(id) {
  // 中文账号不能一律替换成下划线：多个不同昵称会塌成同一个文件、互相覆盖导致链断裂。
  // 保留 Unicode 文件名，只去掉路径危险字符，并附账号摘要保证唯一。
  const s = String(id || 'anon');
  const base = s.replace(/[\/\\:*?"<>|\u0000-\u001f]/g, '_').slice(0, 60);
  return base + '-' + sha(s).slice(0, 10);
}

function init(opt) {
  opt = opt || {};
  const store = opt.store;
  const getPlayer = opt.getPlayer || (() => null);
  const savePlayer = opt.savePlayer || (() => {});
  const worldOf = opt.worldOf || (() => ({}));
  const rulesOf = opt.rulesOf || (() => ({}));
  const dir = opt.dir || path.join(__dirname, 'data');
  const logDir = path.join(dir, 'netlog');
  const anchorDir = path.join(dir, 'anchors');
  try { fs.mkdirSync(logDir, { recursive: true }); } catch (e) {}
  try { fs.mkdirSync(anchorDir, { recursive: true }); } catch (e) {}

  const pending = new WeakMap();       // client -> {seq, ct, t}
  const lastMem = new Map();           // accountId -> seq（存档不可用时的兜底）
  const chainLast = new Map();         // day -> 最后一行原文 hash（v1/v2 混合可续）
  const anchorLast = new Map();        // accountId -> 最后一行原文 hash
  const anchorCnt = new Map();         // accountId -> 距上次锚点的已确认事件数
  const anchorAt = new Map();          // accountId -> 上次锚点时刻
  const legacyObs = { n: 0, types: Object.create(null), lastFlush: Date.now(), total: 0 };
  const auditCnt = { jump: 0, grayLocal: 0, grayStrict: 0 };
  const bw = { legacyFrames: 0, legacyBytes: 0, fullFrames: 0, fullBytes: 0,
    patchFrames: 0, patchBytes: 0, wouldBeBytes: 0, ops: 0, dels: 0,
    fallbacks: 0 };

  function dayFile(day) { return path.join(logDir, String(day).replace(/[^\d-]/g, '') + '.ndjson'); }
  function anchorFile(id) { return path.join(anchorDir, safeId(id) + '.ndjson'); }

  /** 启动时恢复链尾：读当日文件最后一行原文，重算 hash。v1 行没有 prev_hash 也能续 */
  function restoreChain(day) {
    if (chainLast.has(day)) return;
    try {
      const f = dayFile(day);
      if (!fs.existsSync(f)) { chainLast.set(day, ZERO_HASH); return; }
      const lines = fs.readFileSync(f, 'utf8').split('\n').filter(Boolean);
      chainLast.set(day, lines.length ? sha(lines[lines.length - 1]) : ZERO_HASH);
    } catch (e) { chainLast.set(day, ZERO_HASH); }
  }

  /** append-only 写事件日志；每条带 prev_hash（上一行原文的 sha256） */
  function append(rec) {
    try {
      const ts = rec.ts || Date.now();
      const day = dayOf(ts);
      restoreChain(day);
      const obj = Object.assign({ v: SCHEMA_V, day: day, ts: ts }, rec,
        { prev_hash: chainLast.get(day) || ZERO_HASH });
      const line = JSON.stringify(obj) + '\n';
      fs.appendFileSync(dayFile(day), line, 'utf8');
      chainLast.set(day, sha(line.trim()));
    } catch (e) { /* 埋点绝不影响业务 */ }
  }

  /** 锚点：服务端确认的权威态，独立于存档三件套 */
  function anchorState(p) {
    const keys = ['hp', 'hpMax', 'zhenyuan', 'zhenyuanMax', 'mapR', 'mapC', 'phase',
      'nick', 'birth', 'gender', 'dead', 'seaRatio', 'bag', 'equipped', 'damagedGu',
      'explored', 'marks', 'task', 'boarCd', 'boarMiss', 'koPending', 'permits',
      'gatePass', 'wanted', 'dao', 'nickAudit', 'merit', 'yuanShi', 'guRefine',
      'killmoveDeduce', 'killmoves', 'customGu', 'craftJobs', 'netSeq', 'pathQueue', 'moving'];
    const out = {};
    for (const k of keys) {
      if (!(k in p)) continue;
      let v = p[k];
      try {
        // 超大数组只存摘要，防锚点文件膨胀（explored / bag 可能很长）
        if (Array.isArray(v) && v.length > 400) {
          out[k] = { __digest: sha(JSON.stringify(v)), n: v.length };
        } else if (v && typeof v === 'object') {
          const s = JSON.stringify(v);
          out[k] = s.length > 8000 ? { __digest: sha(s), bytes: s.length } : v;
        } else out[k] = v;
      } catch (e) { /* 循环引用等跳过 */ }
    }
    return out;
  }

  function writeAnchor(p, reason) {
    try {
      const id = String(p && p.accountId || '');
      if (!id) return null;
      let w = {}; try { w = worldOf() || {}; } catch (e) {}
      let prev = anchorLast.get(id);
      if (!prev) {
        try {
          const f = anchorFile(id);
          if (fs.existsSync(f)) {
            const ls = fs.readFileSync(f, 'utf8').split('\n').filter(Boolean);
            if (ls.length) prev = sha(ls[ls.length - 1]);
          }
        } catch (e) {}
      }
      const obj = {
        v: SCHEMA_V, kind: 'anchor', accountId: id, ts: Date.now(),
        day: dayOf(Date.now()), seq: getLast(id), reason: reason || 'periodic',
        world: { days: w.days == null ? null : w.days, refreshKey: w.refreshKey == null ? null : w.refreshKey },
        state: anchorState(p),
        prev_hash: prev || ZERO_HASH
      };
      const line = JSON.stringify(obj) + '\n';
      fs.appendFileSync(anchorFile(id), line, 'utf8');
      anchorLast.set(id, sha(line.trim()));
      anchorCnt.set(id, 0);
      anchorAt.set(id, Date.now());
      // 事件日志里留一条可聚合的指针（锚点本体在 anchors/，不重复全量）
      append({ kind: 'anchor', accountId: id, seq: obj.seq, reason: obj.reason,
        anchor_ts: obj.ts, ts: obj.ts });
      return obj;
    } catch (e) { return null; }
  }

  /** 每次 push 都会经过 decorate：在这里判断是否该落锚点（首次登录必落，解冷启动悖论） */
  function maybeAnchor(client) {
    try {
      const id = client && client.accountId;
      if (!id) return;
      const p = getPlayer(id);
      if (!p) return;
      const n = anchorCnt.get(id) || 0;
      const at = anchorAt.get(id) || 0;
      const now = Date.now();
      if (!at) { writeAnchor(p, 'session_start'); return; }
      if (n >= ANCHOR_EVERY_N || now - at >= ANCHOR_EVERY_MS) writeAnchor(p, 'periodic');
      maybeFlushLegacy(false);
    } catch (e) {}
  }

  /** legacy 帧纯观测：内存聚合，定期 append 一条，不逐帧落盘、不回包、不改语义 */
  function observeLegacy(msg) {
    try {
      legacyObs.n++; legacyObs.total++;
      const t = String((msg && msg.type) || '?').slice(0, 40);
      legacyObs.types[t] = (legacyObs.types[t] || 0) + 1;
      maybeFlushLegacy(false);
    } catch (e) {}
  }
  function maybeFlushLegacy(force) {
    try {
      const now = Date.now();
      if (!legacyObs.n) return;
      if (!force && legacyObs.n < LEGACY_FLUSH_N && now - legacyObs.lastFlush < LEGACY_FLUSH_MS) return;
      append({ kind: 'legacy_observe', count: legacyObs.n,
        types: Object.entries(legacyObs.types).slice(0, 20), ts: now });
      legacyObs.n = 0; legacyObs.types = Object.create(null); legacyObs.lastFlush = now;
    } catch (e) {}
  }

  function getLast(id) {
    if (!id) return 0;
    try {
      const p = getPlayer(id);
      if (p) return Math.max(0, Number(p.netSeq) || 0);
    } catch (e) {}
    return lastMem.get(id) || 0;
  }
  function setLast(id, seq) {
    lastMem.set(id, seq);
    try {
      const p = getPlayer(id);
      if (p) { p.netSeq = seq; savePlayer(p); }   // 落存档，重连/换设备可续号
    } catch (e) {}
  }

  /* 最小正确状态：拒绝回执随附，客户端据此静默对齐，不做回滚动画 */
  function authoritative(id, last) {
    const out = { seq: last };
    try {
      const p = getPlayer(id);
      if (!p) return out;
      out.phase = p.phase;
      out.hp = Math.round(p.hp || 0);
      out.hpMax = Math.round(p.hpMax || 0);
      out.r = p.mapR; out.c = p.mapC;
      out.zhenyuan = Math.round(p.zhenyuan || 0);
      out.inFight = !!p.fight;
      out.waitingAction = !!p.waitingAction;
      out.kaiStep = (p.kai && p.kai.step) || 0;
      out.seaRatio = p.seaRatio;
    } catch (e) {}
    return out;
  }

  function reject(client, seq, last, reason) {
    const id = client.accountId || '';
    const rec = { kind: 'reject', accountId: id, seq: seq, last: last, reason: reason, ts: Date.now() };
    append(rec);
    client.send({ type: 'net_reject', net_seq: seq, last_processed_seq: last,
      reason: reason, authoritative: authoritative(id, last), t: rec.ts });
    return { reject: true, reason: reason };
  }

  /**
   * handle() 最开头调用。
   * @return {legacy:true} 老帧放行 | {reject:true} 已回执 | {ok:true,seq} 新帧接受
   */
  function pre(client, msg) {
    const s = msg.net_seq;
    if (s == null) { observeLegacy(msg); return { legacy: true }; }   // ① 老路径，一寸不动
    if (!Number.isInteger(s) || s < 1) return reject(client, s, getLast(client.accountId), 'bad_seq');
    const id = client.accountId;
    if (!id || !client.state || client.state !== 'approved')
      return reject(client, s, 0, 'no_session');           // hello 不该带 seq
    const last = getLast(id);
    if (s <= last) return reject(client, s, last, 'duplicate_or_rollback');
    if (s > last + 1) return reject(client, s, last, 'gap');   // 不缓冲乱序，回正确状态

    setLast(id, s);                                        // ③ 已处理（含后续被规则拒绝）
    anchorCnt.set(id, (anchorCnt.get(id) || 0) + 1);
    const now = Date.now();
    pending.set(client, { seq: s, ct: Number(msg.ct) || 0, t: now });
    const type = String(msg.type || '');
    append({ kind: 'intent', accountId: id, seq: s, type: type,
      ct: Number(msg.ct) || 0, at: now, result: 'accepted', ts: now });
    // 事件流骨架：C-2 会在这里填完整状态 diff，C-3 用它做差量推
    const au = authoritative(id, s);
    append({ kind: 'event', accountId: id, seq: s, type: type,
      at: now, state: au, ts: now });

    // 步骤 4-A：位置跳变只读审计（只记不拦、不回包、不改裁决）
    // 老帧在 s==null 分支已直接返回，这里零开销；坐标帧才取 r/c。
    const tr = Number(msg.r), tc = Number(msg.c);
    if (Number.isFinite(tr) && Number.isFinite(tc) && au.r != null) {
      const cap = pathCap(id);
      const dist = Math.abs(tr - Number(au.r)) + Math.abs(tc - Number(au.c));
      if (dist > cap) {
        auditCnt.jump++;
        append({ kind: 'jump_audit', accountId: id, seq: s, type: type,
          from: { r: au.r, c: au.c }, to: { r: tr, c: tc },
          dist: dist, cap: cap, action: 'log_only', ts: now });
      }
    }

    // 步骤 4-B：灰度闸门骨架。默认 OFF → 直接跳过，零开销、零行为变化。
    const gg = grayGuard(id, s, type);

    return Object.assign({ ok: true, seq: s }, gg ? { gray: gg } : {});
  }

  /** push() 里装饰 snapshot：每次都带 last，便于重连续号；有 pending 再带 ack */
  function decorate(snap, client) {
    try {
      const id = client && client.accountId;
      snap.net_seq = { last: getLast(id) };
      const pd = client && pending.get(client);
      if (pd) {
        pending.delete(client);
        if (Date.now() - pd.t < 1500) {
          snap.net_ack = { seq: pd.seq, ct: pd.ct, st: Date.now() };
          append({ kind: 'ack', accountId: id || '', seq: pd.seq,
            ct: pd.ct, st: snap.net_ack.st, ts: snap.net_ack.st });
        }
      }
      maybeAnchor(client);   // 步骤 3：定期锚点 + 首次登录锚点（不改原下发字段）
    } catch (e) {}
    return snap;
  }

  /** L0 埋点上报：带外帧，不参与权威序号、不回 snapshot */
  function telemetry(client, msg) {
    const m = (msg && msg.metrics) || {};
    append({ kind: 'telemetry', accountId: client.accountId || String((msg && msg.accountId) || ''),
      ts: Date.now(), data: {
        day: m.day, accountId: m.accountId || '', sessionMs: Number(m.sessionMs) || 0,
        rtt: (Array.isArray(m.rtt) ? m.rtt : []).slice(0, 200).map(Number).filter(x => x >= 0 && x < 30000),
        firstFrame: (Array.isArray(m.firstFrame) ? m.firstFrame : []).slice(0, 200).map(Number).filter(x => x >= 0 && x < 30000),
        corrections: Number(m.corrections) || 0,
        intents: Number(m.intents) || 0,
        snapBytes: (Array.isArray(m.snapBytes) ? m.snapBytes : []).slice(0, 300).map(Number).filter(x => x > 0 && x < 2e7),
        stalls: Number(m.stalls) || 0,
        errors: (Array.isArray(m.errors) ? m.errors : []).slice(0, 40).map(x => String(x).slice(0, 120)),
        build: String(m.build || '').slice(0, 40)
      } });
    return { ok: true };
  }

  // ======================= 四条消费路径（第 0 条地基核心） =======================

  /** 读某账号最近一条锚点（服务端确认的可信起点） */
  function anchorOf(id) {
    try {
      const f = anchorFile(id);
      if (!fs.existsSync(f)) return null;
      const lines = fs.readFileSync(f, 'utf8').split('\n').filter(Boolean);
      if (!lines.length) return null;
      return JSON.parse(lines[lines.length - 1]);
    } catch (e) { return null; }
  }

  /**
   * 路径 ②：断线重连 —— 补锚点之后的事件，按 net_seq 去重 / 排序。
   * 只返回「已由服务端确认」的 event 行；未确认的本地定稿不在这里。
   */
  function tailSince(id, since) {
    const s = Math.max(0, Number(since) || 0);
    const seen = new Set(), out = [];
    try {
      const days = [dayOf(Date.now()), dayOf(Date.now() - 86400000)];
      for (const d of days) {
        const f = dayFile(d);
        if (!fs.existsSync(f)) continue;
        for (const line of fs.readFileSync(f, 'utf8').split('\n')) {
          if (!line) continue;
          let r; try { r = JSON.parse(line); } catch (e) { continue; }
          if (r.kind !== 'event' || r.accountId !== id || (r.seq || 0) <= s) continue;
          if (seen.has(r.seq)) continue;              // 去重
          seen.add(r.seq);
          out.push({ seq: r.seq, type: r.type, at: r.at, state: r.state, prev_hash: r.prev_hash });
        }
      }
    } catch (e) {}
    out.sort((a, b) => a.seq - b.seq);                // 排序
    return { ok: true, anchor: anchorOf(id), since: s, last: getLast(id),
      events: out.slice(0, MAX_EVENT_REPLY) };
  }

  /** 同源死口径：移动上界 = E.WORLD.PATH_MAX_STEPS + adventureOfP(p).moveBonus */
  function pathCap(id) {
    let r = {}; try { r = rulesOf() || {}; } catch (e) {}
    const base = Number(r.pathMaxSteps) || 12;
    let bonus = 0;
    try { if (r.moveBonusOf) bonus = Number(r.moveBonusOf(getPlayer(id))) || 0; } catch (e) {}
    return base + bonus;
  }

  /** 组合伤害按 f.logs 逐条累加，绝不按 HP 差值反推（R2 老坑） */
  function sumDamageFromLogs(logs) {
    let total = 0, hits = 0;
    for (const l of (logs || [])) {
      const s = String((l && (l.text || l.msg || l.s)) || l || '');
      const m = s.match(/(\d+)\s*(?:点)?\s*伤害/);
      if (m) { total += Number(m[1]); hits++; }
    }
    return { total: total, hits: hits };
  }

  /**
   * 宏观校验：两锚点间路径长度上界 + 伤害累加。
   * 只校验「确定性几何」，随机量（遇怪/掉落/暴击）不在这里定稿。
   */
  function macroCheck(id, fromState, tail) {
    const cap = pathCap(id);
    const accepted = [], rejected = [];
    let last = fromState || null;
    for (const e of (tail || [])) {
      const st = e && e.state || {};
      let ok = true, why = '';
      if (last && st.r != null && last.r != null) {
        const d = Math.abs(Number(st.r) - Number(last.r)) + Math.abs(Number(st.c) - Number(last.c));
        if (d > cap) { ok = false; why = 'path_over_cap'; }
      }
      (ok ? accepted : rejected).push({ seq: e && e.seq, why: why });
      if (st.r != null) last = st;
    }
    return { ok: rejected.length === 0, cap: cap, accepted: accepted, rejected: rejected,
      damage: sumDamageFromLogs([].concat.apply([],
        (tail || []).map(x => (x.state && x.state.logs) || []))) };
  }

  /**
   * 步骤 4-B：灰度闸门骨架（默认 OFF）。
   * 白名单反向判定：不在白名单的一律 STRICT，避免黑名单漏掉跨玩家入口。
   * 本函数只返回标记 + 落观测，**不切换任何状态、不改任何裁决、不回包**。
   */
  function grayGuard(id, seq, type) {
    if (!LOCAL_GRAY) return null;              // ← 默认 OFF：整段零开销
    const allowed = LOCAL_WHITELIST.has(String(type));
    const mark = allowed
      ? { local: true, whitelist: true }
      : { strict: true, whitelist: false, reason: 'not_whitelisted' };
    if (allowed) auditCnt.grayLocal++; else auditCnt.grayStrict++;
    append({ kind: 'gray_guard', accountId: String(id || ''), seq: seq,
      type: String(type), decision: allowed ? 'LOCAL' : 'STRICT',
      note: '骨架标记，未接状态机', ts: Date.now() });
    return mark;
  }

  /**
   * 步骤 4-A：兼容层收尾自检 —— 三套帧口径，供 /net/ground 与回归脚本读取。
   * 返回的是「契约描述」，不是运行时拦截；老帧路径在本文件第一行就已返回。
   */
  function compatContract() {
    return {
      legacy: { hasNetSeq: false, behaviour: '原路径一寸不动', audit: false, reply: false },
      modern: { hasNetSeq: true, behaviour: '单调序号 + 事件流 + 拒绝回执', audit: true, reply: true },
      mixed: { behaviour: '同进程按帧分流，互不影响', forceUpdate: false },
      noNewDownstreamFieldsWhenGrayOff: !LOCAL_GRAY,
      whitelist: Array.from(LOCAL_WHITELIST),
      whitelistDoc: LOCAL_WHITELIST_DOC,
      crossPlayerIntents: CROSS_PLAYER_INTENTS.slice(),
      crossPlayerUsedForDecision: false,
      note: '跨玩家清单只作步骤 5 PREP 迁移逐项回归，不参与白名单判定（黑名单必漏）'
    };
  }

  /**
   * 路径 ①：LOCAL → STRICT —— 尾段事件 + 最近锚点并入，服务端定权威坐标。
   * 本轮只定接口与校验，不接状态机、不改任何下发。
   */
  function mergeIntoStrict(id, tail) {
    const a = anchorOf(id);
    const chk = macroCheck(id, a && a.state, tail || []);
    return { ok: !!a && chk.ok, path: 'LOCAL_TO_STRICT', anchor: a,
      fromSeq: a ? a.seq : 0, accepted: chk.accepted, rejected: chk.rejected,
      cap: chk.cap, damage: chk.damage,
      note: '尾段事件经宏观校验后并入；随机结果仍由服务端按锚点重放裁决' };
  }

  /**
   * 路径 ③：DEGRADED —— 丢弃锚点之后未确认的本地定稿，从最近锚点重建。
   * 冷启动悖论的解：session_start 必落一个锚点，永远有可信起点。
   */
  function rebuildFromAnchor(id) {
    const a = anchorOf(id);
    return { ok: !!a, path: 'DEGRADED', anchor: a, fromSeq: a ? a.seq : 0,
      discardAfter: a ? a.seq : null, authoritative: a ? a.state : null,
      note: a ? '丢弃锚点之后未确认本地定稿，从锚点重建；不自动回 LOCAL'
              : '无锚点：拒绝降级重建，保持 STRICT 并报警' };
  }

  /**
   * 路径 ④：存档边界 —— 事件日志 / 锚点都是 append-only 观测与重放输入，
   * 不写 qingmao.db 三件套；未来 LOCAL 态只允许以锚点为可信起点并入。
   */
  function archiveBoundary() {
    const db = String(opt.dbFile || (store && (store.dbFile || store.snapFile)) || '');
    const lf = dayFile(dayOf(Date.now())), af = anchorFile('probe');
    return { eventLogWritesArchive: false, anchorWritesArchive: false,
      dbFile: db || null, logDir: logDir, anchorDir: anchorDir,
      disjoint: path.dirname(lf) !== path.dirname(af) && !lf.startsWith(dir + '/qingmao.db'),
      note: '存档仍由 store.savePlayer 写；事件日志与锚点只作审计 / 重放 / 降级起点' };
  }

  /** 重连接入点：只记一条观测，不下发、不改协议 */
  function onRejoin(id) {
    append({ kind: 'rejoin', accountId: String(id || ''), seq: getLast(id), ts: Date.now() });
    maybeFlushLegacy(true);
  }

  /** 链完整性校验（供 /net/ground 与校验脚本用） */
  function chainCheck(day) {
    const d = /^\d{4}-\d{2}-\d{2}$/.test(String(day || '')) ? String(day) : dayOf(Date.now());
    const out = { ok: true, day: d, total: 0, v2: 0, v1: 0, broken: 0, firstBroken: null };
    try {
      const f = dayFile(d);
      if (!fs.existsSync(f)) return out;
      let prev = ZERO_HASH;
      const lines = fs.readFileSync(f, 'utf8').split('\n').filter(Boolean);
      for (let i = 0; i < lines.length; i++) {
        out.total++;
        let r; try { r = JSON.parse(lines[i]); } catch (e) { continue; }
        if (r.v >= 2) {
          out.v2++;
          const want = r.prev_hash;
          if (want !== prev) {
            out.broken++; out.ok = false;
            if (out.firstBroken == null) out.firstBroken = i + 1;
          }
        } else out.v1++;
        prev = sha(lines[i]);
      }
    } catch (e) {}
    return out;
  }

  function anchorStats() {
    const out = { accounts: 0, total: 0, chainOk: true, broken: 0 };
    try {
      for (const fn of fs.readdirSync(anchorDir)) {
        if (!fn.endsWith('.ndjson')) continue;
        out.accounts++;
        const lines = fs.readFileSync(path.join(anchorDir, fn), 'utf8').split('\n').filter(Boolean);
        out.total += lines.length;
        let prev = ZERO_HASH;
        for (const line of lines) {
          let r; try { r = JSON.parse(line); } catch (e) { continue; }
          if (r.v >= 2 && r.prev_hash !== prev) { out.chainOk = false; out.broken++; }
          prev = sha(line);
        }
      }
    } catch (e) {}
    return out;
  }

  /** 地基总览（只读，本机端点用） */
  // ======================= 步骤 6：差量推流 =======================

  /** 结构化 diff：数组视为原子，引用相同直接跳过（静态大配置零序列化成本） */
  function safeStr(v) {
    try { return JSON.stringify(v); } catch (e) { return String(v); }
  }
  function diffSnapshots(oldS, newS, maxDepth) {
    const ops = [], del = [];
    const md = Number.isInteger(maxDepth) ? maxDepth : PATCH_MAX_DEPTH;
    function walk(a, b, path, depth) {
      const A = (a && typeof a === 'object' && !Array.isArray(a)) ? a : {};
      const B = (b && typeof b === 'object' && !Array.isArray(b)) ? b : {};
      for (const k of Object.keys(B)) {
        if (!(k in A)) { ops.push([path.concat(k), B[k]]); continue; }
        const av = A[k], bv = B[k];
        if (av === bv) continue;                       // 引用相同 → 静态块直接跳过
        const plain = av && bv && typeof av === 'object' && typeof bv === 'object' &&
          !Array.isArray(av) && !Array.isArray(bv);
        if (plain && depth < md) walk(av, bv, path.concat(k), depth + 1);
        else if (safeStr(av) !== safeStr(bv)) ops.push([path.concat(k), bv]);
      }
      for (const k of Object.keys(A)) if (!(k in B)) del.push(path.concat(k));
    }
    walk(oldS, newS, [], 0);
    return { ops, del };
  }

  /**
   * 统一推流入口。替代原 index.js 的 c.send(NET.decorate(snapshot(p), c))。
   * - 老包 / 未声明能力 → 原样全量，零新增字段
   * - 新包 → 首帧 full，之后只发 ops/del；任何异常退回全量并清基线
   */
  function pushFrame(client, full) {
    if (!client || !full || full.type !== 'snapshot') return false;
    if (!client.patchCap) {
      if (BW_STATS) {
        bw.legacyFrames++;
        bw.legacyBytes += safeStr(full).length;
      }
      try { client.send(full); return true; } catch (e) { return false; }
    }
    try {
      const rev = (client._patchRev || 0) + 1;
      client._patchRev = rev;
      const frame = { type: 'patch', rev: rev, base: client._lastSnap ? rev - 1 : 0 };
      if (!client._lastSnap) frame.full = full;
      else {
        const d = diffSnapshots(client._lastSnap, full, PATCH_MAX_DEPTH);
        frame.ops = d.ops; frame.del = d.del;
        bw.ops += d.ops.length; bw.dels += d.del.length;
      }
      client._lastSnap = Object.assign({}, full, {
        player: JSON.parse(JSON.stringify(full.player))
      });
      if (BW_STATS) {
        const fsz = safeStr(full).length, psz = safeStr(frame).length;
        bw.wouldBeBytes += fsz;
        if (frame.full) { bw.fullFrames++; bw.fullBytes += psz; }
        else { bw.patchFrames++; bw.patchBytes += psz; }
      }
      client.send(frame);
      return true;
    } catch (e) {
      // 差量路径任何异常：清基线、退回全量，绝不丢帧
      bw.fallbacks++;
      client._lastSnap = null;
      try { client.send(full); return false; } catch (x) { return false; }
    }
  }

  /** 客户端请求全量 / 重连 / 顶号时清基线 */
  function resetPatch(client) { if (client) client._lastSnap = null; }

  function bandwidth() {
    const sent = bw.fullBytes + bw.patchBytes;
    return Object.assign({}, bw, {
      sentBytes: sent,
      savedPct: bw.wouldBeBytes ? Math.round((1 - sent / bw.wouldBeBytes) * 10000) / 100 : null,
      avgPatchBytes: bw.patchFrames ? Math.round(bw.patchBytes / bw.patchFrames) : null,
      legacyAvgBytes: bw.legacyFrames ? Math.round(bw.legacyBytes / bw.legacyFrames) : null
    });
  }

  function ground() {
    const a = anchorStats(), c = chainCheck();
    return { ok: true, schema: SCHEMA_V, chain: c, anchors: a,
      legacy: { observed: legacyObs.total, pending: legacyObs.n,
        flushN: LEGACY_FLUSH_N, flushMs: LEGACY_FLUSH_MS },
      audit: { jump: auditCnt.jump, grayLocal: auditCnt.grayLocal, grayStrict: auditCnt.grayStrict },
      bandwidth: bandwidth(),
      patchStream: { enabled: true, byCapability: 'caps.patch=1', maxDepth: PATCH_MAX_DEPTH,
        legacyUntouched: true, fallbackToFull: true, statsEnabled: BW_STATS },
      gray: { enabled: LOCAL_GRAY, whitelist: Array.from(LOCAL_WHITELIST),
        whitelistDoc: LOCAL_WHITELIST_DOC, stateMachineAttached: false,
        note: LOCAL_GRAY ? '已开启：仅输出骨架标记，状态机仍未接入' : '默认关闭：零开销、零行为变化' },
      compat: compatContract(),
      config: { anchorEveryN: ANCHOR_EVERY_N, anchorEveryMs: ANCHOR_EVERY_MS },
      paths: ['LOCAL_TO_STRICT', 'REJOIN_TAIL', 'DEGRADED_REBUILD', 'ARCHIVE_BOUNDARY'],
      archive: archiveBoundary(),
      dualProtocol: 'legacy_frames_untouched', forceUpdate: false };
  }

  /** L1 事件流查询骨架（C-2 重放 / C-3 差量的读取口子先定型） */
  function eventsSince(client, msg) {
    const since = Math.max(0, Number(msg.since) || 0);
    const id = client.accountId || '';
    const out = [];
    try {
      const f = dayFile(dayOf(Date.now()));
      if (fs.existsSync(f)) {
        const lines = fs.readFileSync(f, 'utf8').split('\n');
        for (let i = lines.length - 1; i >= 0 && out.length < MAX_EVENT_REPLY; i--) {
          if (!lines[i]) continue;
          let r; try { r = JSON.parse(lines[i]); } catch (e) { continue; }
          if (r.kind !== 'event' || r.accountId !== id || (r.seq || 0) <= since) continue;
          out.push({ seq: r.seq, type: r.type, at: r.at, state: r.state });
        }
      }
    } catch (e) {}
    out.reverse();
    client.send({ type: 'net_events', since: since, last: getLast(id),
      events: out, t: Date.now() });
    return { ok: true };
  }

  /** 每日健康面板聚合（读当天；兼容 v1/v2 混合日志） */
  function daily(day) {
    const d = /^\d{4}-\d{2}-\d{2}$/.test(String(day || '')) ? String(day) : dayOf(Date.now());
    const rtt = [], firstFrame = [], snapBytes = [], errors = {};
    const sessions = {};
    let intents = 0, rejects = 0, events = 0, acks = 0, tel = 0;
    let corrections = 0, stalls = 0, legacyFrames = 0, anchorMarks = 0, rejoins = 0;
    let jumpAudits = 0, grayLocal = 0, grayStrict = 0;
    try {
      const f = dayFile(d);
      if (fs.existsSync(f)) {
        for (const line of fs.readFileSync(f, 'utf8').split('\n')) {
          if (!line) continue;
          let r; try { r = JSON.parse(line); } catch (e) { continue; }
          const id = String(r.accountId || '');
          if (id && r.kind !== 'legacy_observe') {
            const s = sessions[id] || (sessions[id] = { first: r.ts, last: r.ts, sessionMs: 0 });
            if (r.ts < s.first) s.first = r.ts;
            if (r.ts > s.last) s.last = r.ts;
          }
          if (r.kind === 'intent') intents++;
          else if (r.kind === 'reject') rejects++;
          else if (r.kind === 'event') events++;
          else if (r.kind === 'anchor') anchorMarks++;
          else if (r.kind === 'rejoin') rejoins++;
          else if (r.kind === 'legacy_observe') legacyFrames += Number(r.count) || 0;
          else if (r.kind === 'jump_audit') jumpAudits++;
          else if (r.kind === 'gray_guard') {
            if (r.decision === 'LOCAL') grayLocal++; else grayStrict++;
          }
          else if (r.kind === 'ack') {
            acks++;
            // 只收可信客户端时间戳：毫秒级 epoch 且与服务端 st 相差 <30s
            if (r.ct > 1e12 && r.st >= r.ct && r.st - r.ct < 30000) rtt.push(r.st - r.ct);
          }
          else if (r.kind === 'telemetry') {
            tel++;
            const m = r.data || {};
            (m.rtt || []).forEach(x => rtt.push(x));
            (m.firstFrame || []).forEach(x => firstFrame.push(x));
            (m.snapBytes || []).forEach(x => snapBytes.push(x));
            corrections += m.corrections || 0;
            stalls += m.stalls || 0;
            (m.errors || []).forEach(x => { errors[x] = (errors[x] || 0) + 1; });
            if (id && sessions[id]) sessions[id].sessionMs = Math.max(sessions[id].sessionMs || 0, m.sessionMs || 0);
          }
        }
      }
    } catch (e) {}
    const accounts = Object.keys(sessions);
    const ch = chainCheck(d), an = anchorStats();
    return {
      ok: true, day: d, schema: SCHEMA_V, generatedAt: Date.now(),
      counts: { intents, rejects, events, acks, telemetry: tel,
        accounts: accounts.length, corrections, stalls,
        legacyFrames, anchorMarks, rejoins,
        jumpAudits, grayLocal, grayStrict },
      latency: {
        rtt: { p50: pct(rtt, .5), p95: pct(rtt, .95), p99: pct(rtt, .99), avg: avg(rtt), samples: rtt.length },
        intentToFirstFrame: { p50: pct(firstFrame, .5), p95: pct(firstFrame, .95),
          p99: pct(firstFrame, .99), avg: avg(firstFrame), samples: firstFrame.length }
      },
      correctionRate: intents + rejects > 0
        ? Math.round((rejects + corrections) / (intents + rejects) * 10000) / 100 : null,
      snapshot: { avgBytes: avg(snapBytes), p95Bytes: pct(snapBytes, .95),
        peakBytes: snapBytes.length ? Math.max.apply(null, snapBytes) : null, samples: snapBytes.length },
      retention: { dau: accounts.length,
        avgSessionMin: avg(accounts.map(id => Math.round((sessions[id].last - sessions[id].first) / 60000 * 10) / 10)) },
      ground: { chainOk: ch.ok, chainBroken: ch.broken, chainV1: ch.v1, chainV2: ch.v2,
        anchorAccounts: an.accounts, anchorTotal: an.total, anchorChainOk: an.chainOk },
      bwSaved: (function(){var b=bandwidth();return b.savedPct;})(),
      bwPatchFrames: bw.patchFrames, bwPatchBytes: bw.patchBytes,
      bwFullFrames: bw.fullFrames, bwFullBytes: bw.fullBytes,
      bwLegacyFrames: bw.legacyFrames, bwLegacyAvg: bw.legacyFrames?Math.round(bw.legacyBytes/bw.legacyFrames):null,
      bwWouldBe: bw.wouldBeBytes, bwOps: bw.ops, bwDels: bw.dels,
      bwFallbacks: bw.fallbacks, bwDepth: PATCH_MAX_DEPTH,
      bwAvgPatch: bw.patchFrames?Math.round(bw.patchBytes/bw.patchFrames):null,
      grayEnabled: LOCAL_GRAY, grayStateMachine: false,
      grayWhitelist: Array.from(LOCAL_WHITELIST), grayCrossCount: CROSS_PLAYER_INTENTS.length,
      compatLegacy: '原路径一寸不动', compatModern: '序号+事件流+回执', forceUpdate: false,
      stalls: stalls,
      errorsTop: topN(errors, 8),
      sessions: accounts.slice(0, 20).map(id => ({ accountId: id,
        minutes: Math.round((sessions[id].last - sessions[id].first) / 60000 * 10) / 10 }))
    };
  }

  function info() {
    return { schema: SCHEMA_V, dir: logDir, anchorDir: anchorDir, enabled: true,
      chainEnabled: true, anchorEveryN: ANCHOR_EVERY_N, anchorEveryMs: ANCHOR_EVERY_MS,
      legacyObserve: true, jumpAudit: true,
      localGray: LOCAL_GRAY, grayStateMachineAttached: false,
      patchStream: true, patchMaxDepth: PATCH_MAX_DEPTH,
      dualProtocol: 'legacy_frames_untouched', forceUpdate: false };
  }

  /** 自包含每日健康面板（仅本机；无外部 CDN / 无构建） */
  function dashboardHTML() {
    return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>青茅山 · 网络健康面板</title>
<style>
:root{--bg:#0b1014;--card:#151c22;--line:#2a343c;--gold:#e8c56a;--dim:#8b969d;--ok:#7fd6a4;--warn:#ffb657;--bad:#ff6b6b}
*{box-sizing:border-box}body{margin:0;padding:14px;background:var(--bg);color:#e7edf0;
 font:13px/1.55 "WenQuanYi Micro Hei",system-ui,-apple-system,sans-serif}
h1{font-size:16px;margin:0 0 3px;color:var(--gold);letter-spacing:1px}
.sub{color:var(--dim);font-size:11px;margin-bottom:12px}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
input,button{background:var(--card);color:#e7edf0;border:1px solid var(--line);
 border-radius:6px;padding:5px 9px;font:inherit;font-size:12px}
button{cursor:pointer;color:var(--gold)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:9px;margin-bottom:12px}
.c{background:var(--card);border:1px solid var(--line);border-radius:9px;padding:9px 11px}
.c .k{color:var(--dim);font-size:10px;letter-spacing:.5px}
.c .v{font-size:21px;font-weight:700;color:var(--gold);margin-top:2px}
.c .n{color:var(--dim);font-size:10px;margin-top:1px}
.c.ok .v{color:var(--ok)}.c.warn .v{color:var(--warn)}.c.bad .v{color:var(--bad)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:9px;padding:10px 12px;margin-bottom:10px}
.panel h2{font-size:12px;margin:0 0 8px;color:var(--gold);letter-spacing:.5px}
table{width:100%;border-collapse:collapse;font-size:11px}
td{padding:3px 0;border-bottom:1px solid #202930}td:last-child{text-align:right;color:var(--gold)}
.tag{display:inline-block;padding:1px 6px;border:1px solid var(--line);border-radius:4px;margin:0 4px 4px 0;font-size:10px;color:var(--dim)}
.empty{color:var(--dim);font-size:11px}
</style></head><body>
<h1>青茅山 · 网络健康面板</h1>
<div class="sub">C-1 / L0 埋点 + 步骤 3 地基 · schema v2 · 按 CST-8 自然日 · append-only 哈希链 + 定期锚点</div>
<div class="bar"><label>日期 <input id="day" type="date"></label><button id="go">刷新</button>
<span class="tag" id="st">读取中…</span><span class="tag">老帧零改动</span><span class="tag">不强制更新</span></div>
<div class="grid" id="cards"></div>
<div class="panel"><h2>延迟分位（ms）</h2><table id="lat"></table></div>
<div class="panel"><h2>快照体积 / 留存 / 卡点</h2><table id="extra"></table></div>
<div class="panel"><h2>第 0 条地基</h2><table id="ground"></table></div>
<div class="panel"><h2>兼容层 / 灰度闸门</h2><table id="compat"></table></div>
<div class="panel"><h2>差量推流（步骤 6）</h2><table id="bw"></table></div>
<div class="panel"><h2>报错 Top</h2><div id="errs" class="empty">—</div></div>
<div class="panel"><h2>会话（前 20）</h2><div id="sess" class="empty">—</div></div>
<script>
function f(v,u){return v==null?'—':(typeof v==='number'?v.toLocaleString():v)+(u||'')}
function card(k,v,n,cls){return '<div class="c '+(cls||'')+'"><div class="k">'+k+'</div><div class="v">'+f(v)+'</div><div class="n">'+(n||'')+'</div></div>'}
function rows(o){return Object.keys(o).map(function(k){return '<tr><td>'+k+'</td><td>'+f(o[k])+'</td></tr>'}).join('')}
function load(){
  var d=document.getElementById('day').value;
  fetch('/net/daily?day='+encodeURIComponent(d)).then(function(r){return r.json()}).then(function(j){
    document.getElementById('st').textContent='已生成 · '+new Date(j.generatedAt).toLocaleTimeString();
    var c=j.counts||{},L=j.latency||{},R=L.rtt||{},F=L.intentToFirstFrame||{},S=j.snapshot||{},RT=j.retention||{},G=j.ground||{};
    var cr=j.correctionRate;
    document.getElementById('cards').innerHTML=
      card('意图帧',c.intents,'带 net_seq')+
      card('拒绝回执',c.rejects,'seq 重复/跳号',c.rejects>0?'warn':'ok')+
      card('纠正率',cr==null?'—':cr+'%','含前端对齐',cr!=null&&cr>5?'warn':'ok')+
      card('RTT p95',R.p95,'ms',R.p95>300?'bad':(R.p95>150?'warn':'ok'))+
      card('意图→首帧 p95',F.p95,'ms',F.p95>500?'bad':(F.p95>250?'warn':'ok'))+
      card('快照均值',S.avgBytes==null?'—':Math.round(S.avgBytes/1024),'KB · 峰值 '+(S.peakBytes==null?'—':Math.round(S.peakBytes/1024)+'KB'))+
      card('日活',RT.dau,'人 · 均会话 '+(RT.avgSessionMin==null?'—':RT.avgSessionMin+' 分'))+
      card('卡点',j.stalls,'>600ms 无快照',j.stalls>0?'warn':'ok')+
      card('哈希链',G.chainOk==null?'—':(G.chainOk?'完整':'断裂'),'v2 '+f(G.chainV2)+' / v1 '+f(G.chainV1),G.chainOk===false?'bad':'ok')+
      card('锚点',G.anchorTotal,'份 · '+f(G.anchorAccounts)+' 账号',G.anchorChainOk===false?'bad':'ok')+
      card('老帧观测',c.legacyFrames,'帧 · 聚合计数')+
      card('重连',c.rejoins,'次')+
      card('位置跳变审计',c.jumpAudits,'只记不拦',c.jumpAudits>0?'warn':'ok')+
      card('LOCAL 灰度',j.grayEnabled===true?'开':'关','默认关 · 骨架',j.grayEnabled===true?'warn':'ok')+
      card('流量节省',j.bwSaved==null?'—':j.bwSaved+'%','差量 vs 全量',j.bwSaved>50?'ok':'warn')+
      card('差量帧',j.bwPatchFrames,'均 '+f(j.bwAvgPatch)+' B')+
      card('老包全量帧',j.bwLegacyFrames,'均 '+f(j.bwLegacyAvg)+' B');
    document.getElementById('lat').innerHTML=rows({'RTT p50':R.p50,'RTT p95':R.p95,'RTT p99':R.p99,'RTT 均值':R.avg,'RTT 样本':R.samples,
      '首帧 p50':F.p50,'首帧 p95':F.p95,'首帧 p99':F.p99,'首帧均值':F.avg,'首帧样本':F.samples});
    document.getElementById('extra').innerHTML=rows({'快照均值(字节)':S.avgBytes,'快照 p95(字节)':S.p95Bytes,'快照峰值(字节)':S.peakBytes,
      '快照样本':S.samples,'事件流条数':c.events,'ack 条数':c.acks,'埋点批次':c.telemetry,'账号数':c.accounts});
    document.getElementById('ground').innerHTML=rows({'事件日志 schema':j.schema,'哈希链 v2 行':G.chainV2,'哈希链 v1 行':G.chainV1,
      '链断裂数':G.chainBroken,'锚点账号数':G.anchorAccounts,'锚点总数':G.anchorTotal,'锚点链':G.anchorChainOk===false?'断裂':'完整',
      '锚点标记':c.anchorMarks,'老帧观测':c.legacyFrames,'重连次数':c.rejoins});
    document.getElementById('bw').innerHTML=rows({'节省比例':j.bwSaved==null?'—':j.bwSaved+'%',
      '差量帧数':j.bwPatchFrames,'差量总字节':j.bwPatchBytes,'差量均字节':j.bwAvgPatch,
      '基线全量帧数':j.bwFullFrames,'基线全量字节':j.bwFullBytes,
      '老包全量帧数':j.bwLegacyFrames,'老包均字节':j.bwLegacyAvg,
      '等效全量字节':j.bwWouldBe,'ops / dels':f(j.bwOps)+' / '+f(j.bwDels),
      '异常回退':j.bwFallbacks,'diff 深度':j.bwDepth});
    document.getElementById('compat').innerHTML=rows({'老帧':j.compatLegacy||'原路径一寸不动',
      '新帧':j.compatModern||'序号+事件流+回执','强制更新':j.forceUpdate===true?'是':'否',
      '灰度开关':j.grayEnabled===true?'开':'关','状态机':j.grayStateMachine===true?'已接':'未接',
      '白名单':(j.grayWhitelist||[]).join(' / '),'跨玩家清单':(j.grayCrossCount||0)+' 项（仅回归用）'});
    var E=j.errorsTop||[];document.getElementById('errs').innerHTML=E.length?E.map(function(x){
      return '<span class="tag">'+x.name+' × '+x.count+'</span>'}).join(''):'<span class="empty">无报错</span>';
    var SS=j.sessions||[];document.getElementById('sess').innerHTML=SS.length?SS.map(function(x){
      return '<span class="tag">'+x.accountId+' · '+x.minutes+' 分</span>'}).join(''):'<span class="empty">无会话</span>';
  }).catch(function(e){document.getElementById('st').textContent='读取失败：'+e.message});
}
document.getElementById('day').value=new Date(Date.now()+8*3600*1000).toISOString().slice(0,10);
document.getElementById('go').onclick=load;load();setInterval(load,30000);
</script></body></html>`;
  }

  return { pre, decorate, telemetry, eventsSince, daily, dashboardHTML, info,
    onRejoin, ground, chainCheck, anchorStats, maybeFlushLegacy,
    grayGuard, compatContract, jumpAuditCount: () => auditCnt.jump,
    pushFrame, resetPatch, diffSnapshots, bandwidth,
    _internal: { append, getLast, setLast, dayFile, dayOf, logDir, anchorDir,
      anchorFile, anchorOf, writeAnchor, tailSince, mergeIntoStrict,
      rebuildFromAnchor, archiveBoundary, macroCheck, sumDamageFromLogs,
      pathCap, anchorState, legacyObs, LOCAL_WHITELIST, CROSS_PLAYER_INTENTS,
      LOCAL_GRAY, auditCnt } };
}

module.exports = { init, SCHEMA_V, dayOf, pct, sha,
  LOCAL_WHITELIST, LOCAL_WHITELIST_DOC, CROSS_PLAYER_INTENTS, LOCAL_GRAY };
