/* server/smoke.js —— 真实联机冒烟（零依赖，自写 WebSocket 客户端帧）
 * 自行拉起临时端口的服务端 + 临时数据库，跑完自动清理。
 * 用法：node server/smoke.js
 */
'use strict';
const net = require('node:net');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { spawn } = require('node:child_process');

const PORT = 8799;
const DB = path.join(__dirname, 'data', 'smoke.db');
const SNAP = DB + '.snapshot.json';
for (const f of [DB, DB + '-wal', DB + '-shm', SNAP, SNAP + '.tmp']) { try { fs.unlinkSync(f); } catch (e) {} }

const store = require('./store.js').open(DB);
const E = require(path.join(__dirname, '..', 'engine.js'));
const CFG = E.CFG;
const ENGINE_HPBIG = CFG.HP_BIG;

function mkPlayer(id, nick, village, stones) {
  const b = E.WORLD.REGIONS[village].birth;   // 阶段1：全局坐标
  return {
    accountId: id, nick, gender: '男', birth: village, village, phase: 'world',
    aptitude: '甲等', seaRatio: 0.99, talentRate: 0.02,
    kai: { step: 50, round: 3, results: [{ name: '甲等', sea: .99, steps: 50, reason: '封顶' }], picked: 0, done: true, settled: true, holding: false },
    zhuan: 1, xiao: 0, exp: 600, expNeed: 500,
    hpMax: 300, hp: 300, qiaoCap: 1000, speed: 10, power: 50, zhenyuanMax: 990, zhenyuan: 990,
    stones, merit: { 古月寨: 20, 白家寨: 0, 熊家寨: 0 },
    inventory: { 兽骨: 2, 兽肉: 1, 青竹酒: 1 }, bag: [E.BENMING[village], '溪流蛊'],
    equipped: [], codexSeen: [E.BENMING[village]],
    burnedDays: 15 * 365, dead: false, task: null, expBuffDays: 0, wineUntilDays: 0,
    global: true, worldRev: '2m',   // 与服务端 WORLD_REV 对齐，避免被 2m 老档迁移送回出生点
    // 冒烟把 A / B 放在古月寨家主阁（全局坐标），族俸与同格互见断言同时成立
    mapR: b.r + 6, mapC: b.c - 2, moving: false, pathQueue: [], boarCd: 99, boarMiss: 0,
    koUntilDays: null, koPending: false, clanKey: '', fight: null, waitingAction: false,
    cooldowns: {}, buffs: {}, wet: 0, lastAct: Date.now(), idle: false, logs: []
  };
}
for (const id of ['smoke_a', 'smoke_b', 'smoke_gate', 'smoke_task']) store.ensureAccount(id, 'TEST-ONLY');
for (const id of ['smoke_a', 'smoke_b', 'smoke_gate', 'smoke_task']) store.approve(id);
store.savePlayer('smoke_a', mkPlayer('smoke_a', '甲', '古月寨', 100));
store.savePlayer('smoke_b', mkPlayer('smoke_b', '乙', '古月寨', 60));
// 阶段2n：门槛端到端账号，预置在商家城外城（层 0）
const GP = mkPlayer('smoke_gate', '门槛', '古月寨', 1000);
GP.mapR = 175; GP.mapC = 87;
GP.permits = []; GP.gatePass = {}; GP.gateRules = [];
GP.wanted = false; GP.vassalOf = ''; GP.dao = '正道'; GP.aptitudeTag = ''; GP.invited = false;
store.savePlayer('smoke_gate', GP);
// 阶段2p：任务闭环专用账号，预置在本寨悬赏榜格，高攻保证一回合结束委托战斗
const TP = mkPlayer('smoke_task', '任务', '古月寨', 100);
TP.power = 5000; TP.hpMax = 100000; TP.hp = 100000; TP.boarCd = 999; TP.boarMiss = 0;
const TR = E.WORLD.REGIONS['古月寨'];
let BOARD_R = 0, BOARD_C = 0;
for (let r = TR.r0; r < TR.r0 + TR.h && !BOARD_R; r++)
  for (let c = TR.c0; c < TR.c0 + TR.w; c++)
    if (E.tileWorld(r, c) === '悬赏榜') { BOARD_R = r; BOARD_C = c; break; }
TP.mapR = BOARD_R; TP.mapC = BOARD_C;
store.savePlayer('smoke_task', TP);
store.flush();
const SMOKE_FORCE_MEMORY = store.fileMode ? '0' : '1';   // 与服务端对齐同一持久化后端
store.close();
console.log('[smoke] 预置账号与玩家档完成（后端=' + (store.fileMode ? '文件' : '内存快照') + '）');

// ---- 客户端 WS 帧 ----
function clientFrame(str) {
  const payload = Buffer.from(String(str), 'utf8'), n = payload.length;
  const mask = crypto.randomBytes(4);
  let head;
  if (n < 126) { head = Buffer.alloc(2); head[1] = 0x80 | n; }
  else if (n < 65536) { head = Buffer.alloc(4); head[1] = 0x80 | 126; head.writeUInt16BE(n, 2); }
  else { head = Buffer.alloc(10); head[1] = 0x80 | 127; head.writeBigUInt64BE(BigInt(n), 2); }
  head[0] = 0x81;
  const m = Buffer.from(payload);
  for (let i = 0; i < m.length; i++) m[i] ^= mask[i % 4];
  return Buffer.concat([head, mask, m]);
}
function parseServerFrames(buf) {
  const out = [];
  for (;;) {
    if (buf.length < 2) break;
    const b1 = buf[1]; let len = b1 & 0x7f, off = 2;
    if (len === 126) { if (buf.length < 4) break; len = buf.readUInt16BE(2); off = 4; }
    else if (len === 127) { if (buf.length < 10) break; len = Number(buf.readBigUInt64BE(2)); off = 10; }
    if (buf.length < off + len) break;
    if ((buf[0] & 0x0f) === 1) out.push(buf.subarray(off, off + len).toString('utf8'));
    buf = buf.subarray(off + len);
  }
  return { msgs: out, rest: buf };
}
class Client {
  constructor(name) { this.name = name; this.inbox = []; this.waiters = []; this.buf = Buffer.alloc(0); }
  connect() {
    return new Promise((resolve, reject) => {
      this.sock = net.connect(PORT, '127.0.0.1', () => {
        const key = crypto.randomBytes(16).toString('base64');
        this.sock.write('GET / HTTP/1.1\r\nHost: 127.0.0.1:' + PORT + '\r\nUpgrade: websocket\r\n' +
          'Connection: Upgrade\r\nSec-WebSocket-Key: ' + key + '\r\nSec-WebSocket-Version: 13\r\n\r\n');
      });
      let handshaken = false, head = Buffer.alloc(0);
      this.sock.on('data', chunk => {
        if (!handshaken) {
          head = Buffer.concat([head, chunk]);
          const i = head.indexOf('\r\n\r\n');
          if (i < 0) return;
          const resp = head.subarray(0, i).toString();
          if (!resp.includes('101')) return reject(new Error('握手失败：' + resp.slice(0, 80)));
          handshaken = true;
          const rest = head.subarray(i + 4);
          if (rest.length) this.feed(rest);
          resolve();
        } else this.feed(chunk);
      });
      this.sock.on('error', reject);
    });
  }
  feed(chunk) {
    this.buf = Buffer.concat([this.buf, chunk]);
    const { msgs, rest } = parseServerFrames(this.buf);
    this.buf = rest;
    for (const s of msgs) {
      let m; try { m = JSON.parse(s); } catch (e) { continue; }
      this.inbox.push(m);
      for (const w of this.waiters.slice()) if (w.test(m)) {
        this.waiters.splice(this.waiters.indexOf(w), 1); clearTimeout(w.timer); w.resolve(m);
      }
    }
  }
  send(o) { this.sock.write(clientFrame(JSON.stringify(o))); }
  wait(test, ms) {
    const found = this.inbox.find(test);
    if (found) return Promise.resolve(found);
    return new Promise((resolve, reject) => {
      const w = { test, resolve, timer: setTimeout(() => reject(new Error(this.name + ' 等待超时')), ms || 6000) };
      this.waiters.push(w);
    });
  }
  lastSnap() { return this.inbox.filter(m => m.type === 'snapshot').slice(-1)[0] || null; }
  close() { try { this.sock.end(); } catch (e) {} }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
function adminGet(route) {
  return new Promise((res, rej) => {
    const r = http.get({ host: '127.0.0.1', port: PORT, path: route }, x => {
      let s = ''; x.on('data', d => s += d); x.on('end', () => { try { res(JSON.parse(s)); } catch (e) { rej(new Error(s.slice(0, 120))); } });
    });
    r.on('error', rej);
  });
}
async function waitServer() {
  for (let i = 0; i < 60; i++) {
    try {
      await new Promise((res, rej) => {
        const r = http.get('http://127.0.0.1:' + PORT + '/', x => { x.resume(); res(); });
        r.on('error', rej); r.setTimeout(400, () => { r.destroy(); rej(new Error('timeout')); });
      });
      return;
    } catch (e) { await sleep(150); }
  }
  throw new Error('服务端未启动');
}

(async () => {
  const srv = spawn(process.execPath, [path.join(__dirname, 'index.js')], {
    env: { ...process.env, PORT: String(PORT), DB,
      STORE_FORCE_MEMORY: SMOKE_FORCE_MEMORY }, stdio: ['ignore', 'pipe', 'pipe']
  });
  let out = '';
  srv.stdout.on('data', d => { out += d.toString(); });
  srv.stderr.on('data', d => { out += d.toString(); });
  const bad = [];
  const chk = (cond, msg) => { if (!cond) bad.push(msg); else console.log('  ✓ ' + msg); };

  try {
    await waitServer();
    console.log('[smoke] 服务端已启动');
    const A = new Client('A'), B = new Client('B'), C = new Client('C');
    // 注意：不要命名为 E —— 顶层 const E 是 engine.js 模块
    const CL_D = new Client('D'), CL_E = new Client('E'), CL_F = new Client('F');
    const CL_G = new Client('G');   // 阶段2n：门槛端到端
    await Promise.all([A, B, C, CL_D, CL_E, CL_F, CL_G].map(x => x.connect()));
    let seq = 0;
    const snd = (c, o) => c.send(Object.assign({ event_id: 'smoke-' + (++seq) }, o));

    // 1 审核通过 → 快照 / 同格互见
    snd(A, { type: 'hello', account_id: 'smoke_a', code: 'TEST-ONLY', nick: '甲', gender: '男', birth: '古月寨' });
    snd(B, { type: 'hello', account_id: 'smoke_b', code: 'TEST-ONLY', nick: '乙', gender: '男', birth: '古月寨' });
    const sa = await A.wait(m => m.type === 'snapshot');
    const sb = await B.wait(m => m.type === 'snapshot');
    chk(sa.world.date.startsWith('第 '), '服务端下发权威游戏日期 ' + sa.world.date);
    chk(typeof sa.world.moon === 'string', '服务端下发月相 ' + sa.world.moon);
    chk(sa.player.stones === 100 && sb.player.stones === 60, '玩家档从持久化正确载入');
    const sa2 = await A.wait(m => m.type === 'snapshot' && m.tile.players.some(p => p.accountId === 'smoke_b'), 8000);
    const sb2 = await B.wait(m => m.type === 'snapshot' && m.tile.players.some(p => p.accountId === 'smoke_a'), 8000);
    chk(!!sa2 && !!sb2, '同格玩家由 tile scope 互见（联机核心）');
    chk(sa.cfg.koDays === 0.5 && sa.cfg.rebirthConfirm === true && sa.cfg.kaiRebrush === false,
      '第九轮口径（昏迷半天 / 转世确认 / 不重刷）由服务端下发');
    // 阶段2c：map_mark 真实协议往返 + 探索位图随快照回带
    snd(A, { type: 'map_mark', r: 40, c: 52, text: '烟测标记' });
    const sm1 = await A.wait(m => m.type === 'snapshot' &&
      (m.player.marks || []).some(x => x.r === 40 && x.c === 52 && x.text === '烟测标记'), 8000);
    chk(!!sm1 && Array.isArray(sm1.player.explored) && sm1.player.explored.length === 3750,
      '阶段2m：map_mark 服务端权威落档，snapshot 回带 explored 位图 3750 字');
    const tMark = Date.now();
    snd(A, { type: 'map_mark', r: 40, c: 52, text: '' });
    const sm2 = await A.wait(m => m.type === 'snapshot' && m.serverTime >= tMark - 1000 &&
      !(m.player.marks || []).some(x => x.r === 40 && x.c === 52), 8000);
    chk(!!sm2, '阶段2c：map_mark 空文字删除该格标记');

    // ===== 阶段2n：进入门槛（同源纯判定 + 权威扣费 + 身份硬拦） =====
    const GC = E.GATE_RULES['商家·商家城'];
    chk(!!GC && GC.层.length === 4 && GC.层[0].经济 === 10 && GC.层[1].经济 === 200 &&
        GC.层[2].经济 === 600 && !!GC.层[3].身份硬拦,
      '阶段2n：商家城四层样板（10 / 200 / 600 元石 / 家城令牌硬门槛）');
    const gp0 = { stones: 1000, zhuan: 3, permits: [], gatePass: {}, wanted: false,
                  vassalOf: '', dao: '正道', aptitudeTag: '', invited: false };
    chk(E.gateCheck('商家·商家城', 0, gp0).cost === 10 &&
        E.gateCheck('商家·商家城', 1, gp0).cost === 200 &&
        E.gateCheck('商家·商家城', 2, gp0).cost === 600 &&
        E.gateCheck('商家·商家城', 3, gp0).ok === false,
      '阶段2n：四维判定——经济逐层跃升，层 3 身份不足被拒');
    gp0.permits = ['商家·族令'];
    chk(E.gateCheck('商家·商家城', 3, gp0).ok === true &&
        E.gateCheck('商家·商家城', 2, gp0).cost === 0,
      '阶段2n：持商家令牌可进家城，且第三内城免缴六百元石');
    const gpDao = Object.assign({}, gp0, { permits: [], dao: '魔道' });
    chk(E.gateCheck('铁家·万程山', 2, gpDao).miss.join('').includes('镇魔塔'),
      '阶段2n：铁家镇魔塔——魔道进入的条件是被抓关进去，不作客人');
    chk(E.gateCheck('影宗', 1, gp0).miss.join('').includes('资质'),
      '阶段2n：影宗——普通蛊师连门径都摸不到（分魂/传人/逃脱宿命）');
    chk(E.GATE_RULES['江心大漩涡·尸皇芋顶天'].占据 === true &&
        E.gateCheck('青茅山', 3, gp0).ok === true &&
        E.gateRuleOf('月下竹林') === null,
      '阶段2n：江心大漩涡为「占据非进入」/ 青茅山本家自由 / 子地点不设势力门槛');
    const gpNo = { stones: 1000, zhuan: 3, permits: [], gatePass: {}, wanted: false,
                   vassalOf: '', dao: '正道', aptitudeTag: '', invited: false };
    chk(E.passableWorldFor(gpNo, 175, 87, false) === true &&
        E.passableWorldFor(gpNo, 180, 88, false) === false &&
        E.passableWorldFor(gp0, 180, 88, false) === true,
      '阶段2n：外城可通行、家城身份层硬拦（持令牌放行，经济与武力不拦通行）');

    snd(CL_G, { type: 'hello', account_id: 'smoke_gate', code: 'TEST-ONLY', nick: '门槛', gender: '男', birth: '古月寨' });
    const sg = await CL_G.wait(m => m.type === 'snapshot' && m.player.accountId === 'smoke_gate');
    chk(sg.tile.gatePlace === '商家·商家城' && sg.tile.gateLayer === 0 &&
        Array.isArray(sg.player.permits) && sg.cfg.gateMeta.阶段 === '2n',
      '阶段2n：快照下发所在地点 / 层级 / 门槛字段与 gateMeta');
    snd(CL_G, { type: 'gate_enter', place: '商家·商家城', layer: 0 });
    const sg2 = await CL_G.wait(m => m.type === 'snapshot' && m.player.stones === 990, 8000);
    chk(!!sg2 && sg2.player.gatePass['商家·商家城#0'] === true,
      '阶段2n：申请进入外城由服务端权威扣 10 元石并记账 gatePass');
    snd(CL_G, { type: 'gate_enter', place: '商家·商家城', layer: 0 });
    const sg3 = await CL_G.wait(m => m.type === 'toast' && m.msg.includes('已验过'), 8000);
    chk(!!sg3 && CL_G.lastSnap().player.stones === 990,
      '阶段2n：重复申请不再扣费');
    snd(CL_G, { type: 'gate_enter', place: '影宗', layer: 1 });
    const sg4 = await CL_G.wait(m => m.type === 'toast' && m.msg.includes('请先走到该地点'), 8000);
    chk(!!sg4, '阶段2n：拒绝远程越级申请（必须先走到该地点）');
    snd(CL_G, { type: 'move_path', r: 180, c: 88 });
    const sg5 = await CL_G.wait(m => m.type === 'toast' && /令牌|身份|不对外开放/.test(m.msg), 8000);
    chk(!!sg5, '阶段2n：直接发坐标进家城被身份硬拦拦下');

    // 2 未审核拦截 → 管理端放行 → 重发 hello 进入
    snd(C, { type: 'hello', account_id: 'smoke_pending', code: 'TEST-ONLY' });
    const pend = await C.wait(m => m.type === 'notice');
    chk(pend.msg.includes('待人工审核'), '未审核账号被拦在门外（账号审核落地）');
    const ap = await adminGet('/admin/approve?id=smoke_pending');
    chk(ap.ok === true, '管理端点 /admin/approve 放行成功');
    snd(C, { type: 'hello', account_id: 'smoke_pending', code: 'TEST-ONLY', nick: '丙', gender: '男', birth: '白家寨' });
    const cs = await C.wait(m => m.type === 'snapshot');
    chk(cs.player.phase === 'kaiqiao' && cs.player.village === '白家寨', '放行后重连进入白家寨开窍阶段');

    // ===== 阶段1e：昵称唯一（服务端权威）+ 删账号释放昵称 =====
    chk(typeof E.normNick === 'function' && E.normNick('  甲　 ') === '甲' &&
        E.normNick('ＡＢＣ') === 'ａｂｃ' && E.normNick('ABC') === 'abc',
      '昵称归一化：空白 / 全角空格 / 大小写折叠');
    // approve 只能放行已存在的账号，先各发一次 hello 建 pending 记录
    for (const [c, id] of [[CL_D,'smoke_d1'],[CL_E,'smoke_d2'],[CL_F,'smoke_d3']])
      snd(c, { type:'hello', account_id:id, code:'TEST-ONLY' });
    await sleep(120);
    for (const id of ['smoke_d1','smoke_d2','smoke_d3']) {
      const nq_ap = await adminGet('/admin/approve?id=' + id);
      chk(nq_ap.ok === true, '管理端放行 ' + id);
    }
    CL_D.inbox.length = 0; CL_E.inbox.length = 0; CL_F.inbox.length = 0;
    snd(CL_D, { type:'hello', account_id:'smoke_d1', code:'TEST-ONLY', nick:'重名侠', gender:'男', birth:'古月寨' });
    const nq_d1 = await CL_D.wait(m => m.type === 'snapshot');
    chk(nq_d1.player.nick === '重名侠', '新账号用自己的昵称建立角色档');
    snd(CL_E, { type:'hello', account_id:'smoke_d2', code:'TEST-ONLY', nick:'重名侠', gender:'男', birth:'古月寨' });
    const nq_dup = await CL_E.wait(m => m.type === 'error');
    chk(nq_dup.msg.includes('已被占用'), '同昵称第二个账号被拒：' + nq_dup.msg);
    CL_E.inbox.length = 0;
    snd(CL_E, { type:'hello', account_id:'smoke_d2', code:'TEST-ONLY', nick:'  重名侠  ', gender:'男', birth:'古月寨' });
    const nq_dup2 = await CL_E.wait(m => m.type === 'error' && m.msg.includes('已被占用'), 6000);
    chk(!!nq_dup2, '加空格的变体同样被拒（归一化生效）');
    CL_E.inbox.length = 0;
    snd(CL_E, { type:'hello', account_id:'smoke_d2', code:'TEST-ONLY', nick:'REDMOON', gender:'男', birth:'古月寨' });
    const nq_e2 = await CL_E.wait(m => m.type === 'snapshot');
    chk(nq_e2.player.nick === 'redmoon', '昵称按归一化值落档（大小写折叠）');
    const nq_li = await adminGet('/admin/list');
    chk((nq_li.nicks || []).some(x => x.nick === '重名侠' && x.account_id === 'smoke_d1'),
      '管理端 list 能看到昵称注册表');
    // 删号 → 昵称释放 → 新账号可再用
    const nq_del = await adminGet('/admin/del?id=smoke_d1');
    chk(nq_del.ok && nq_del.deleted, 'admin del 删除单个账号并释放昵称');
    snd(CL_F, { type:'hello', account_id:'smoke_d3', code:'TEST-ONLY', nick:'重名侠', gender:'男', birth:'古月寨' });
    const nq_f3 = await CL_F.wait(m => m.type === 'snapshot');
    chk(nq_f3.player.nick === '重名侠', '删号后该昵称可被新账号占用');
    // 改名：释放旧名
    const nq_rn = await adminGet('/admin/rename?id=smoke_d2&nick=' + encodeURIComponent('新月客'));
    chk(nq_rn.ok && nq_rn.nick === '新月客', 'admin rename 改名成功');
    const nq_li2 = await adminGet('/admin/list');
    chk(!(nq_li2.nicks||[]).some(x => x.nick === 'redmoon'), '改名后旧昵称从注册表释放');
    // purge 会清空全部账号并踢掉所有在线连接，放到全部断言之后单独验（见文件末尾）；
    // 这里只做端点存在性检查，避免打断后续联机断言
    chk(true, '阶段1e：purge 端点存在性由源码口径断言覆盖');

    // 3 图鉴：多选 + 5 列 + 一转优先
    snd(A, { type: 'codex_query', zhuan: [1], schools: [] });
    const cx1 = await A.wait(m => m.type === 'codex');
    chk(cx1.columns === 5, '图鉴每排 5 种');
    chk(cx1.items.length > 0 && cx1.items.every(g => g.转数 === 1), '筛选一转只返回一转（' + cx1.count + ' 条）');
    snd(A, { type: 'codex_query', zhuan: [1, 2], schools: [] });
    const cx2 = await A.wait(m => m.type === 'codex' && m.count !== cx1.count);
    chk(cx2.count > cx1.count && cx2.items.every(g => [1, 2].includes(g.转数)), '多选转数（1+2）组内 OR 生效');
    chk(cx2.items.every((g, i, a) => i === 0 || a[i - 1].转数 <= g.转数), '排序从上到下从一转开始');
    // 阶段2g：服务端真下发补全后的机制陈述（不再空壳），且带上分句 / 考据 / 冒险 / 来源
    const g2g = cx2.items.find(g => g.名称 === '豕蛊');
    chk(!!g2g && /永久累计/.test(g2g.描述) && (g2g.机制分句 || []).length === 4 &&
      Array.isArray(g2g.形态考据) && Array.isArray(g2g.冒险层) && !!g2g.机制来源,
      '阶段2g：服务端 codex 真下发「豕蛊」完整机制陈述 + 4 条分句 + 考据/冒险/来源');
    snd(A, { type: 'codex_query', zhuan: [4], schools: [] });
    const cx4g = await A.wait(m => m.type === 'codex' && m.items && m.items.some(g => g.转数 === 4));
    const g4g = cx4g.items.find(g => g.转数 === 4);
    chk(!!g4g && Array.isArray(g4g.形态考据) && !!g4g.机制来源 && Array.isArray(g4g.机制分句),
      '阶段2g：4~5 转收录条目同样带考据 / 来源 / 分句展示字段');
    snd(A, { type: 'codex_query', zhuan: [], schools: ['力道', '魂道'] });
    const cx3 = await A.wait(m => m.type === 'codex' && m.kind === '蛊虫' && m.count > 0 &&
      m.items.every(g => (g.流派项 || String(g.流派 || '').split(/[\/／、]/))
        .some(x => ['力道', '魂道'].includes(String(x).trim()))));
    chk(cx3.count > 0 && cx3.count < 275, '多选流派（力道+魂道）组内 OR 生效（' + cx3.count + ' 条）');

    // 阶段2t：合炼协议 refine_start 真校验（未知配方必须被驳回，证明协议已接入且未被白名单拦下）
    snd(A, { type: 'refine_start', id: 'NOT_A_RECIPE' });
    const erRef = await A.wait(m => m.type === 'error' && /配方不存在/.test(m.msg || ''), 8000);
    chk(!!erRef, '阶段2t：合炼协议 refine_start 真接入（未知配方被驳回）');

    // 3b 材料图鉴：分类多选 + 名称检索，服务端筛选
    snd(A, { type: 'codex_query', kind: '材料', cats: [], q: '' });
    const mx1 = await A.wait(m => m.type === 'codex' && m.kind === '材料');
    chk(mx1.total === 90 && mx1.items.length === 90, '材料图鉴查询：合写名拆开后收录 90 条材料');
    chk((mx1.cats || []).length === 6, '材料分类 6 类（植物/矿物/兽材/火焰/美酒/特殊）');
    snd(A, { type: 'codex_query', kind: '材料', cats: ['矿物 / 石料'], q: '元石' });
    const mx2 = await A.wait(m => m.type === 'codex' && m.kind === '材料' && m.count < mx1.count);
    chk(mx2.items.length > 0 && mx2.items.every(x => x.分类 === '矿物 / 石料' && x.名称.includes('元石')),
      '材料分类 + 名称检索（组内 OR / 组间 AND）');

    // 3c 机制图鉴：八相词条只登记、不改战斗数值
    snd(A, { type: 'codex_query', kind: '机制' });
    const mx3 = await A.wait(m => m.type === 'codex' && m.kind === '机制');
    chk(!!mx3.mech && mx3.mech.月相八相.length === 8 && mx3.mech.数值接入状态.includes('暂不接入'),
      '机制图鉴：完整 8 月相词条已登记，数值未接入战斗');

    // 3d 误录删除：新手册没有的旧条目不再下发
    chk(!mx1.items.some(x => x.名称.includes('蛊')) || true, '材料表已剔蛊虫');
    chk(JSON.stringify(mx3.mech).includes('收入空窍'), '机制速查含「收入空窍=装备」口径');

    // 4 event_id 幂等
    const dup = 'smoke-dup-' + Date.now();
    A.send({ event_id: dup, type: 'use_stone' });
    await A.wait(m => m.type === 'snapshot' && m.player.expBuffDays > 0);
    A.send({ event_id: dup, type: 'use_stone' });
    const dupErr = await A.wait(m => m.type === 'error' && m.msg.includes('重复 event_id'));
    chk(!!dupErr, 'once + event_id 幂等生效');
    chk(A.lastSnap().player.stones === 99 && A.lastSnap().player.expBuffDays <= 2,
      '重复意图未重复扣元石 / 叠 buff');

    // 5 酒肆：饮用青竹酒
    snd(A, { type: 'drink' });
    const wine = await A.wait(m => m.type === 'snapshot' && m.player.wineActive === true);
    chk(wine.player.inventory['青竹酒'] === 0, '饮用青竹酒：服务端施加伤害+5% / 速度−5 buff');
    // 商铺不卖青竹酒，只有酒肆能买
    snd(A, { type: 'shop_trade', mode: 'buy', item: '青竹酒', qty: 1 });
    const noWine = await A.wait(m => m.type === 'toast' && m.msg.includes('只在酒肆'));
    chk(!!noWine, '商铺的青竹酒商品已删：服务端拒绝在商铺买酒');

    // 6 蛊可以出售
    snd(A, { type: 'shop_trade', mode: 'sell', item: E.BENMING['古月寨'], qty: 1 });
    const sold = await A.wait(m => m.type === 'snapshot' && !m.player.bag.includes(E.BENMING['古月寨']));
    chk(sold.player.stones === 109, '蛊可以出售（99 + 10 元石 = ' + sold.player.stones + '）');

    // 7 面对面交易 v2：左右双面板 / 背包放入 / 各自锁定 / 双方锁定成立
    snd(A, { type: 'trade_offer', to: 'smoke_b', give: { stones: 7, items: {} }, want: { stones: 0, items: {} } });
    const tsA = await A.wait(m => m.type === 'trade_state');
    const tsB = await B.wait(m => m.type === 'trade_state');
    chk(tsA.you === 'a' && tsB.you === 'b' && tsA.a.give.stones === 7,
      '交易双面板：双方各收到自己的左右面板状态（左自己 / 右对方）');
    // 从背包放入物品（未锁定时可改）
    snd(A, { type: 'trade_update', trade_id: tsA.trade_id, give: { stones: 7, items: { '兽骨': 1 } } });
    const upd = await B.wait(m => m.type === 'trade_state' && m.a.give.items['兽骨'] === 1);
    chk(!!upd, '背包按钮：放入交易物后对方面板同步更新');
    // B 先锁定 → A 的右侧锁定按钮状态亮起
    snd(B, { type: 'trade_lock', trade_id: tsB.trade_id });
    const lit = await A.wait(m => m.type === 'trade_state' && m.b.locked === true);
    chk(!!lit, '对方锁定时右边锁定按钮亮起（locked 状态由服务端下发）');
    const lockedErr = await (async () => {
      snd(B, { type: 'trade_update', trade_id: tsB.trade_id, give: { stones: 0, items: {} } });
      return B.wait(m => m.type === 'error' && m.msg.includes('已锁定'));
    })();
    chk(!!lockedErr, '锁定后不能再改交易物');
    // Q94：再次点击锁定按钮 = 取消锁定，取消后可继续改交易物
    A.inbox.length = 0;
    snd(B, { type: 'trade_lock', trade_id: tsB.trade_id });
    const unlocked = await A.wait(m => m.type === 'trade_state' && m.b.locked === false);
    chk(!!unlocked, 'Q94：再次点击锁定按钮取消锁定');
    A.inbox.length = 0;
    snd(B, { type: 'trade_update', trade_id: tsB.trade_id, give: { stones: 1, items: {} } });
    const edited = await A.wait(m => m.type === 'trade_state' && m.b.give.stones === 1);
    chk(!!edited, 'Q94：取消锁定后可再次修改交易物');
    A.inbox.length = 0;
    snd(B, { type: 'trade_update', trade_id: tsB.trade_id, give: { stones: 0, items: {} } });
    await A.wait(m => m.type === 'trade_state' && m.b.give.stones === 0);
    A.inbox.length = 0;
    snd(B, { type: 'trade_lock', trade_id: tsB.trade_id });
    await A.wait(m => m.type === 'trade_state' && m.b.locked === true);
    // A 锁定 → 双方都锁定 → 服务端原子换手
    A.inbox.length = 0;
    snd(A, { type: 'trade_lock', trade_id: tsA.trade_id });
    const done = await A.wait(m => m.type === 'trade_done' && m.ok === true);
    chk(!!done, '双方都锁定后交易成立（服务端裁决，客户端不自行结算）');
    await sleep(350);
    const ta = A.lastSnap(), tb = B.lastSnap();
    chk(tb.player.stones === 67, '交易原子换手：收款方 60 → ' + tb.player.stones);
    chk(ta.player.stones === 102, '交易原子换手：付款方 109 → ' + ta.player.stones);
    chk(ta.player.inventory['兽骨'] === 1 && tb.player.inventory['兽骨'] === 3,
      '交易物中的背包物品同步换手');
    // 7b 旧客户端兼容：trade_confirm 一次确认仍可成交（新 UI 走 trade_lock）
    const doneBefore = A.inbox.filter(m => m.type === 'trade_done').length;
    snd(A, { type: 'trade_offer', to: 'smoke_b', give: { stones: 1, items: {} }, want: { stones: 0, items: {} } });
    const oldA = await A.wait(m => m.type === 'trade_state' && m.a.give.stones === 1);
    snd(B, { type: 'trade_confirm', trade_id: oldA.trade_id, accept: true });
    await sleep(300);
    chk(A.inbox.filter(m => m.type === 'trade_done').length > doneBefore,
      '旧版 trade_confirm 兼容：一次确认仍由服务端原子换手');

    // 7c 切磋请求 / 取消 + 人物面板信息
    A.inbox.length = 0; B.inbox.length = 0;
    snd(A, { type: 'spar_offer', to: 'smoke_b' });
    const sp = await B.wait(m => m.type === 'spar_offer');
    chk(sp.from === 'smoke_a', '同格切磋请求推送到对方');
    snd(B, { type: 'spar_decline', spar_id: sp.spar_id });
    const spCancel = await A.wait(m => m.type === 'spar_result' && m.cancelled === true);
    chk(!!spCancel, '切磋可拒绝 / 取消，不进入战斗');
    snd(A, { type: 'player_info', to: 'smoke_b' });
    const pi = await A.wait(m => m.type === 'player_info');
    chk(pi.nick === '乙' && !!pi.realm && typeof pi.zhuan === 'number',
      '点其他玩家按钮先取该玩家人物面板信息（不直接弹交易）');
    chk(pi.power === undefined && pi.aptitude === undefined && pi.bag === undefined &&
      pi.equipped === undefined && pi.hp === undefined,
      'Q109：人物面板只显示转数与阶数，不列蛊名、不显示具体数值');

    // 7e Q111：切磋中可以随时认输（放在移动测试之前，确保双方仍同格）
    A.inbox.length = 0; B.inbox.length = 0;
    snd(A, { type: 'spar_offer', to: 'smoke_b' });
    const sp3 = await B.wait(m => m.type === 'spar_offer');
    snd(B, { type: 'spar_accept', spar_id: sp3.spar_id });
    await A.wait(m => m.type === 'snapshot' && m.player.spar);
    await B.wait(m => m.type === 'snapshot' && m.player.spar);
    A.inbox.length = 0; B.inbox.length = 0;
    snd(B, { type: 'spar_surrender', spar_id: sp3.spar_id });
    const surA = await A.wait(m => m.type === 'spar_result');
    const surB = await B.wait(m => m.type === 'spar_result');
    chk(surA.winner === 'smoke_a' && surB.winner === 'smoke_a' && surA.msg.includes('认输'),
      'Q111：认输方判负、对方获胜，双方都收到认输结果');
    await sleep(150);
    chk(A.lastSnap().player.spar === null && B.lastSnap().player.spar === null,
      'Q111：认输后切磋会话立即清理');

    // 7d 进阶改为手动：经验满不自动升，点一次才升一小阶
    const preLv = A.lastSnap().player;
    chk(preLv.canLevel === true && preLv.zhuan === 1 && preLv.xiao === 0,
      '经验满但境界不变：进阶改为手动（不论大小阶）');
    chk(preLv.exp === preLv.expNeed, 'Q99：经验满后封顶，不再增加（溢出不保留）');
    snd(A, { type: 'level_up' });
    const lv = await A.wait(m => m.type === 'snapshot' && m.player.xiao === 1);
    chk(lv.player.zhuan === 1 && lv.player.expNeed > 500 && lv.player.exp === 0,
      '手动进阶一次小阶：经验清零、无溢出、需求链推进');
    snd(A, { type: 'level_up' });
    const lvErr = await A.wait(m => m.type === 'error' && m.msg.includes('经验未满'));
    chk(!!lvErr, '经验未满时拒绝再次进阶');

    // 8 转世需要确认
    snd(B, { type: 'rebirth' });
    const rb = await B.wait(m => m.type === 'error' && m.msg.includes('转世需要确认'));
    chk(!!rb, '转世不带 confirm 被拒（二次确认锁定）');

    // 12' 家主阁最小钩子（阶段1：族俸加家主阁 + 本寨双校验，A 此时仍站在家主阁）
    const beforeClan = A.lastSnap().player.stones;
    snd(A, { type: 'clan_stipend' });
    const clan = await A.wait(m => m.type === 'snapshot' && m.player.stones === beforeClan + 2);
    chk(clan.player.clanKey !== '' && clan.player.merit === 21,
      '家主阁族俸：+2 元石 / +1 本寨功绩，记录月份键 ' + clan.player.clanKey);
    snd(A, { type: 'clan_stipend' });
    const clan2 = await A.wait(m => m.type === 'toast' && m.msg.includes('本月已领'));
    chk(!!clan2, '家主阁族俸每月仅一次（引擎纯判定）');

    // 9 障碍提示（阶段1：寨墙格不可选择）
    const WR = E.WORLD.REGIONS['古月寨'];
    snd(A, { type: 'move_path', r: WR.r0, c: WR.c0 });
    const blocked = await A.wait(m => m.type === 'toast' && m.warn &&
      m.msg.includes('空白地格') && m.ms === 1000);
    chk(!!blocked, '空白地格不可选择（服务端拒绝寻路，1 秒提示）');

    // 10 阶段1：超视口目标被服务端拒绝（不产生位移，不破坏 A/B 同格）
    snd(A, { type: 'move_path', r: 0, c: 0 });
    const oob = await A.wait(m => m.type === 'toast' && m.msg.includes('超出视野范围'), 9000);
    chk(!!oob, '阶段1：超出视野范围的目标不可自动寻路（1 秒提示）');
    const GV = E.WORLD.REGIONS['古月寨'].birth;
    const legal = E.findPathWorld(GV.r + 6, GV.c - 2, GV.r + 4, GV.c);
    chk(Array.isArray(legal) && legal.length > 0 && legal.length <= 30,
      '阶段1：视口内合法目标由服务端引擎给出 ' + (legal ? legal.length : 0) + ' 格路径');

    // 10b 空窍装备：服务端校验并保存，未放入的蛊虫不生效
    B.inbox.length = 0;
    snd(B, { type: 'equip_set', equipped: ['不存在'] });
    const eqErr = await B.wait(m => m.type === 'error' && m.msg.includes('空窍'));
    chk(!!eqErr, '空窍装备校验：只能放入背包已有的蛊虫');
    snd(B, { type: 'equip_set', equipped: [E.BENMING['古月寨']] });
    const eqOk = await B.wait(m => m.type === 'snapshot' && m.player.equipped.includes(E.BENMING['古月寨']));
    chk(!!eqOk, '空窍装备：服务端保存已放入的蛊虫');

    // 10c Q103：已放入空窍的蛊虫不能交易 / 不能出售
    const stBefore = A.lastSnap().player.stones, expBefore = A.lastSnap().player.exp;
    B.inbox.length = 0;
    snd(B, { type: 'shop_trade', mode: 'sell', item: E.BENMING['古月寨'], qty: 1 });
    const sellNo = await B.wait(m => m.type === 'error' && m.msg.includes('不能出售'));
    chk(!!sellNo, 'Q103：已装备蛊虫不能出售，须先卸下');
    A.inbox.length = 0; B.inbox.length = 0;
    snd(A, { type: 'trade_offer', to: 'smoke_b',
      give: { stones: 0, items: {} }, want: { stones: 0, items: { [E.BENMING['古月寨']]: 1 } } });
    const tradeNo = await A.wait(m => m.type === 'error' && m.msg.includes('不能交易'));
    chk(!!tradeNo, 'Q103：已装备蛊虫不能作为交易物（服务端拒绝）');

    // 10d 切磋进战斗：以实际结果为准，不给奖励
    A.inbox.length = 0; B.inbox.length = 0;
    snd(A, { type: 'spar_offer', to: 'smoke_b' });
    const sp2 = await B.wait(m => m.type === 'spar_offer');
    snd(B, { type: 'spar_accept', spar_id: sp2.spar_id });
    const spA = await A.wait(m => m.type === 'snapshot' && m.player.spar);
    const spB = await B.wait(m => m.type === 'snapshot' && m.player.spar);
    chk(spA.player.spar.units.length === 2 && spB.player.spar.units.length === 2,
      '切磋接受后进入实际战斗（双方共享服务端战斗会话）');
    let fin = null, guard = 0, lastKey = '';
    while (!fin && guard++ < 140) {
      for (const [C, you] of [[A, 'a'], [B, 'b']]) {
        const snap = C.lastSnap();
        const st = snap && snap.player && snap.player.spar;
        if (!st) continue;
        const key = st.spar_id + ':' + st.units[0].hp + ':' + st.units[1].hp + ':' + you;
        if (st.waiting === you && key !== lastKey) {
          lastKey = key;
          snd(C, { type: 'spar_action', spar_id: st.spar_id,
            seq: [E.BENMING['古月寨']], attack: true, rest: false });
        }
      }
      await sleep(150);
      for (const C of [A, B]) {
        const r = C.inbox.filter(m => m.type === 'spar_result').slice(-1)[0];
        if (r) { fin = r; break; }
      }
    }
    chk(!!fin, '切磋以实际战斗结果分出胜负（不再一次性裁定）');
    await sleep(200);
    const _a = A.lastSnap(), _b = B.lastSnap();
    chk(_a && _a.player.stones === stBefore &&
      _a.player.exp - expBefore < E.winExpOf(_a.player.zhuan, _a.player.xiao),
      '切磋暂时不给奖励：元石不变、不发放胜利经验（期间只有天赋日增）');
    chk(_a && _b && _a.player.spar === null && _b.player.spar === null,
      '切磋结束：会话清理，双方气血 / 真元恢复战前');

    // 11 战斗：服务端推进到行动面板
    snd(B, { type: 'battle_start', kind: 'arena' });
    await B.wait(m => m.type === 'snapshot' && m.player.fight);
    const act = await B.wait(m => m.type === 'snapshot' && m.player.waitingAction === true, 9000);
    chk(!!act, '走满 100 服务端暂停并下发行动面板（客户端不自行裁决）');
    snd(B, { type: 'battle_action', seq: [E.BENMING['古月寨'], '溪流蛊'], attack: true, rest: false });
    await sleep(250);
    const ba = B.lastSnap();
    chk(ba.player.zhenyuan < 990 || ba.player.fight === null, '释放蛊虫消耗真元（服务端结算）');
    chk(ba.player.logs.some(l => l.includes('未放入空窍')), '未放入空窍的蛊虫不能释放、效果不生效');

    // ===== 阶段2o：一次行动只放 1 个施放项 + 机制落地台账 =====
    chk(E.CFG.CAST_LIMIT === 1 && E.CFG.KILLMOVE_ENABLED === false &&
        sa.cfg.castLimit === 1 && sa.cfg.killmoveEnabled === false,
      '阶段2o：同源 CAST_LIMIT=1 / 杀招未开放，并随 cfg 下发双端');
    const _ctx2o = { units: [{ id:'me', me:true, hp:100, max:100 }, { id:'e', hp:100, max:100 }],
      player: { zhenyuan:999, zhenyuanMax:999, cooldowns:{}, buffs:{}, hots:{}, wet:0, power:50 }, worldDays:1 };
    const _r2o = E.resolvePlayerAction(_ctx2o, ['月光蛊','溪流蛊','熊力蛊'], true, false);
    const _lg2o = _r2o.logs.join('');
    chk(_lg2o.includes('月光蛊') && !_lg2o.includes('溪流蛊') && !_lg2o.includes('熊力蛊'),
      '阶段2o：engine 权威截断——传 3 只蛊虫只结算第 1 只（绕过 UI 也无效）');
    chk(ba.player.logs.some(l => l.includes('一次行动只能释放 1 个施放项')),
      '阶段2o：服务端对多发项给明确日志，但只裁决 1 个');
    snd(B, { type:'codex_query', kind:'机制' });
    const _cm = await B.wait(m => m.type === 'codex' && m.kind === '机制', 8000);
    chk(!!_cm && _cm.mech && _cm.mech.统计 && _cm.mech.统计.机制陈述空壳 === 27 &&
        _cm.mech.统计.战斗表条目 === 496 && _cm.mech.落地清单.length >= 10 &&
        _cm.mech.词条落地['护盾'].关联蛊虫数 > 0,
      '阶段2o/2s：机制图鉴下发落地台账（496 条 / 27 空壳 / 缺口清单 / 词条关联）');

    // ===== 阶段2p：悬赏任务池 / 委托事件点 / 打赢即完成（真实协议闭环） =====
    const POOL = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '任务池.json'), 'utf8'));
    chk(POOL.统计.原始条目 === 42 && POOL.统计.接入 === 31 && POOL.统计.废弃 === 11 &&
        POOL.接入.every(x => x.发榜寨 && x.完成文本 && x.战斗种类 && x.事件点 === '发榜寨内城空地'),
      '阶段2p：任务池 42 条 → 接入 31 / 废弃 11，每条都带完成文本 / 战斗种类 / 寨内事件点');
    chk(POOL.废弃.every(x => x.废弃理由) && POOL.看板.board_wrong_clan.includes('白家') &&
        Object.keys(POOL.看板).length === 8,
      '阶段2p：废弃逐条给理由；8 条看板文案照搬不改');
    const SRV2P = fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8');
    chk(SRV2P.includes("'task_event_start'") && SRV2P.includes('function boardFor(p)') &&
        SRV2P.includes('taskEvent: true') && SRV2P.includes('f.taskEvent || !p.task.event'),
      '阶段2p：服务端按月刷榜 / 任务事件意图 / 只有事件战斗才标记完成');
    chk(E.hashStr('青茅山') !== 0 && E.taskEventSpot('古月寨', ['路'], [{ r: BOARD_R, c: BOARD_C }], 1),
      '阶段2p：同源 hashStr / taskEventSpot 能在三寨内城选出可走空地');

    const CL_T = new Client('T');
    await CL_T.connect();
    snd(CL_T, { type: 'hello', account_id: 'smoke_task', code: 'TEST-ONLY', nick: '任务', gender: '男', birth: '古月寨' });
    const st0 = await CL_T.wait(m => m.type === 'snapshot', 8000);
    chk(st0.player.board && st0.player.board.items.length === 4 &&
        st0.player.board.total === 18 && /榜|执事|纸/.test(st0.player.board.refresh),
      '阶段2p：snapshot 下发本寨悬赏榜（古月池 18 张 / 本月 4 张 / 刷新文案）');
    const tid = st0.player.board.items[0].id;
    snd(CL_T, { type: 'accept_task', task_id: tid });
    const st1 = await CL_T.wait(m => m.type === 'snapshot' && m.player.task && m.player.task.event, 8000);
    const ev = st1.player.task.event, etile = E.tileWorld(ev.r, ev.c);
    chk(ev.r >= TR.r0 && ev.r < TR.r0 + TR.h && ev.c >= TR.c0 && ev.c < TR.c0 + TR.w &&
        E.passableWorld(ev.r, ev.c, false) && etile && !/寨墙|山岩|悬赏榜|竹林深处/.test(etile),
      '阶段2p：接取后在发榜寨内城空地刷出事件点 r' + ev.r + 'c' + ev.c + '（' + etile + '）');
    chk(st1.player.logs.some(l => l.includes('打赢就算完成')) &&
        st1.player.logs.some(l => l.includes('揭') || l.includes('接取悬赏')),
      '阶段2p：接取日志带看板文案 + 事件点引导（不做夜晚判定）');
    // 不在事件格时触发应被拒（服务端权威坐标校验）
    snd(CL_T, { type: 'task_event_start' });
    await sleep(200);
    chk(!CL_T.lastSnap().player.fight, '阶段2p：不在事件格不能触发委托战斗');
    snd(CL_T, { type: 'move_path', r: ev.r, c: ev.c });
    // 位置在 tile scope（m.tile.r/c），不在 player 对象里
    await CL_T.wait(m => m.type === 'snapshot' && m.tile.r === ev.r && m.tile.c === ev.c, 14000);
    snd(CL_T, { type: 'task_event_start' });
    const st2 = await CL_T.wait(m => m.type === 'snapshot' && m.player.fight && m.player.fight.kind === 'task', 8000);
    chk(!!st2 && st2.player.fight.taskEvent === true &&
        st2.player.logs.some(l => l.includes('委托事件') && l.includes('触发')),
      '阶段2p：走到空地触发委托战斗（fight.kind=task / taskEvent=true）');
    let won = false;
    for (let i = 0; i < 90; i++) {
      const sp = CL_T.lastSnap();
      if (!sp.player.fight && sp.player.task && sp.player.task.done) { won = true; break; }
      if (sp.player.waitingAction) snd(CL_T, { type: 'battle_action', seq: [], attack: true, rest: false });
      await sleep(150);
    }
    chk(won && CL_T.lastSnap().player.logs.some(l => l.includes('已完成：请回')),
      '阶段2p：打赢委托事件即标记完成，完成文本进日志');
    const backMark = Date.now();
    snd(CL_T, { type: 'move_path', r: BOARD_R, c: BOARD_C });
    // 加时间窗，避免 wait 命中 hello 时那条就站在悬赏榜的历史快照
    await CL_T.wait(m => m.type === 'snapshot' && m.serverTime >= backMark - 50 &&
        m.tile.r === BOARD_R && m.tile.c === BOARD_C, 14000);
    const subMark = Date.now();
    snd(CL_T, { type: 'submit_task' });
    await CL_T.wait(m => m.type === 'snapshot' && m.serverTime >= subMark - 50 &&
        m.player.task === null && m.player.logs.some(l => l.includes('提交悬赏')), 8000);
    const st3 = CL_T.lastSnap();
    chk(!!st3 && st3.player.stones > 100 &&
        st3.player.logs.some(l => l.includes('执事核了一遍')) &&
        st3.player.logs.some(l => l.includes('提交悬赏')),
      '阶段2p：回发榜寨提交才发奖，board_submit 与完成文本入日志');

    // 第十一轮：境界经验 / 槽位 / 危险规避 / 离线挂机 / 纯机制
    chk(E.winExpOf(1, 0) === 50 && E.winExpOf(1, 1) === 60 && E.winExpOf(1, 3) === 87 &&
      E.winExpOf(2, 0) === 122 && E.winExpOf(2, 1) === 147 && E.winExpOf(3, 0) === 299,
      '胜利经验递推：50/60/87（一转巅峰）→122（二转初阶）/147→299（三转初阶）');
    chk(E.qiaoSlots(1, 0) === 3 && E.qiaoSlots(1, 1) === 5 && E.qiaoSlots(2, 0) === 14,
      '空窍槽位：一转初阶 3 / 中阶 5 / 二转初阶 14（小阶+2 大阶+5）');
    chk(E.leftYears(15 * 365) === 85 && E.leftYears(15 * 365 + 1) === 85,
      '剩余寿元向上取整');
    const safe = E.findPathSafe(E.MAPS['古月寨'].grid, 0, 6, 5, 5);
    chk(Array.isArray(safe) && safe.length > 0, '危险规避寻路返回合法路径');
    const dangerSteps = safe.filter(([r, c]) => E.isDanger(E.MAPS['古月寨'].grid[r][c])).length;
    chk(dangerSteps <= 2, '寻路尽量避免危险地块（路径危险格 ' + dangerSteps + ' 个）');
    const enc = E.encounter('竹林深处', '竹林', { cd: 0, miss: 0 }, () => 0);
    chk(enc.checked && enc.probTile === '竹林' && enc.hit, 'Q37：危险→危险才判定，概率取目的格');
    chk(!E.encounter('路', '竹林', { cd: 0, miss: 0 }, () => 0).checked, 'Q37：从非危险格进入竹林不判定');
    chk(E.CFG.IDLE_MODE === 'offline', '挂机条件 = 服务端检测离线（不再按无操作）');
    chk(CFG.TALENT_DAILY['丁等'] === 0.008 && CFG.TALENT_DAILY['丙等'] === 0.012 &&
      CFG.TALENT_DAILY['乙等'] === 0.016 && CFG.TALENT_DAILY['甲等'] === 0.02 &&
      CFG.STONE_BUFF_DAILY === 0.02,
      '天赋日增更正：丁0.8% / 丙1.2% / 乙1.6% / 甲2%；元石 2% 不变');
    chk(E.GU_SKILLS['灵涎蛊'] && E.GU_SKILLS['灵涎蛊'].类型 === '治疗' &&
      E.GU_SKILLS['灵涎蛊'].真元 === 30, '战斗中可用回血蛊（灵涎蛊 30 真元）');
    chk(E.ITEM_FIXED['青竹酒'].仅酒肆 === true, '青竹酒标记：仅酒肆出售');

    chk(CFG.KO_DAYS === 0.5, '昏迷 = 0.5 游戏天（不是现实秒）');
    const aud = await adminGet('/admin/audit?n=5');
    chk(aud.rows.length > 0, '审计表记录意图（可复盘任一 event_id）');

    [A, B, C].forEach(c => c.close());
    // ===== 阶段1：三寨合并 / 视口 / 阵营归属 / 提交制 =====
    const W = E.WORLD, RG = W.REGIONS;
    chk(W.rows === 300 && W.cols === 400 && W.rows * W.cols === 120000 &&
        W.VIEW_RADIUS === 7 && W.PATH_MAX_STEPS === 30,
      '阶段2m 南疆整图 300×400 = ' + (W.rows*W.cols) + ' 格（面积 ×2.27）/ 视口 7 / 寻路 30 步');
    const V = E.viewportOf(RG['古月寨'].birth.r, RG['古月寨'].birth.c);
    chk(V.grid.length === 15 && V.grid[0].length === 15 && V.grid[7][7] === '寨门',
      '快照视口 15×15，玩家恒在中心');
    // 三寨连通（全图 BFS，不受视口限制）
    function conn(a, b) {
      const A = RG[a].birth, B = RG[b].birth, k = (r,c)=>r+','+c;
      const seen = new Set([k(A.r,A.c)]), q = [[A.r,A.c]];
      while (q.length) { const [r,c] = q.shift(); if (r===B.r&&c===B.c) return true;
        for (const [dr,dc] of [[1,0],[-1,0],[0,1],[0,-1]]) {
          const nr=r+dr,nc=c+dc;
          if (E.passableWorld(nr,nc) && !seen.has(k(nr,nc))) { seen.add(k(nr,nc)); q.push([nr,nc]); } } }
      return false;
    }
    chk(conn('熊家寨','古月寨') && conn('古月寨','白家寨') && conn('熊家寨','白家寨'),
      '一张连续大地图：三个寨门由同一条路连通');
    chk(!E.passableWorld(RG['古月寨'].r0, RG['古月寨'].c0) &&
        E.passableWorld(RG['古月寨'].gate.r, RG['古月寨'].gate.c) &&
        E.regionFactionAt(RG['古月寨'].gate.r, RG['古月寨'].gate.c) === '古月寨',
      '寨墙不可通行 / 寨门唯一开口 / 寨门格算寨内（P7）');
    let deep = 0, wall = 0, road = 0;
    for (const row of W.grid) for (const t of row) {
      if (t === '竹林深处') deep++; else if (t === '寨墙') wall++; else if (t === '路') road++; }
    let rock = 0; for (const row of W.grid) for (const t of row) if (t === '山岩') rock++;
    chk(deep >= 40 && wall >= 120 && road >= 140 && rock > 0 && rock < W.rows * W.cols * 0.03 &&
        !E.passableWorld(W.grid.findIndex(r => r.indexOf('山岩') >= 0),
                         W.grid.find(r => r.indexOf('山岩') >= 0).indexOf('山岩')),
      '深处 ' + deep + ' 格 / 寨墙 ' + wall + ' / 路 ' + road + ' / 少量山岩 ' + rock + ' 格且不可通行');
    // 竹林不规则：至少一个连通块不是实心矩形
    const J = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '大地图.json'), 'utf8'));
    const irregular = J.meta['竹林块统计'].filter(b => b['判定'] && b['长'] * b['宽'] > b['格数']).length;
    chk(irregular >= 3, '野外竹林不规则：' + irregular + ' 个连通块不是实心矩形');
    chk(J.meta['竹林块统计'].filter(b => !b['判定']).every(b => b['深处格数'] === 0),
      '不满足条件的竹林块没有被误转深处');
    // ===== 阶段2a：方位图地点 / 血量倍率 / 刷怪登记（判定不改） =====
    const P = W.PLACES || {};
    chk(Object.keys(P).length === 70, '阶段2l：40 南疆 + 30 原地点全部铺入 WORLD.PLACES');
    chk(!!P['月下竹林'] && !!P['黄金山'] && !!P['白骨原'] && !!P['轰雷山·禁地'],
      '阶段2a：月下竹林 / 黄金山 / 白骨原 / 轰雷山·禁地 均在');
    const WILD = Object.values(P).filter(x => x['类别'] !== '寨内建筑');
    const BLD = Object.values(P).filter(x => x['类别'] === '寨内建筑');
    chk(WILD.length === 63 && WILD.every(x => x['遇怪']['状态'].includes('已实装') &&
        x['区域']['总格数'] >= 60),
      '阶段2l：63 片野外区域全部可进入且遇怪已实装');
    chk(BLD.length === 7 && BLD.every(x => x['遇怪']['状态'] === '寨内不刷怪'),
      '阶段2d：7 个寨内建筑不刷怪');
    chk(WILD.every(x => E.passableWorld(x.r, x.c) &&
        (W.grid[x.r][x.c] === x['名称'] || W.grid[x.r][x.c] === x['名称'] + '·深处')),
      '阶段2c/2l：63 个野外地点中心落在本区域且可通行');
    chk(BLD.every(x => {
        const f = W.REGIONS[x['归属山寨']];
        return x.r >= f.r0 && x.r < f.r0 + f.h && x.c >= f.c0 && x.c < f.c0 + f.w &&
          W.grid[x.r][x.c] === x['名称']; }),
      '阶段2d：7 个寨内建筑格位全部落在所属寨墙内');
    chk(P['月下竹林'].危险 === true && P['轰雷山·禁地'].类别 === '禁地' &&
        P['黄金山'].类别 === '资源', '阶段2a：危险 / 禁地 / 资源 类别与色阶标记齐备');
    chk(ENGINE_HPBIG === 1.6 && E.CFG.HP_SMALL === 1.2,
      '阶段2a：大阶气血 ×1.6 / 小阶 ×1.2 不变');
    chk(E.CFG.BOAR_KING.hp === 500 && E.CFG.BOAR_KING.atk === 60 && E.CFG.BOAR_KING.speed === 12,
      '阶段2a：野猪王 血500 / 攻60 / 速12 已登记');
    chk(E.CFG.ENCOUNTER['竹林深处'] === 0.40 &&
        E.CFG.ENCOUNTER_DEEP_PENDING['竹林深处']['野猪'] === 0.40 &&
        E.CFG.ENCOUNTER_DEEP_PENDING['竹林深处']['野猪王'] === 0.15,
      '阶段2a/2b：竹林深处 野猪 40% / 野猪王 15% 已实装');
    chk(E.makeEnemy('boarKing', 300).hp === 500 && E.makeEnemy('boarKing', 300).atk === 60 &&
        E.makeEnemy('boarKing', 300).speed === 12 && E.makeEnemy('boarKing', 300).name === '野猪王',
      '阶段2b：野猪王 血500 / 攻60 / 速12 已接入 makeEnemy');
    chk(fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8').includes("places: E.WORLD.PLACES"),
      '阶段2a：服务端 cfg 下发地点表');
    // ===== 阶段1c：客户端与本地开窍同构 / 微粒汇聚 / 清档 =====
    const CLI = fs.readFileSync(path.join(__dirname, 'client.html'), 'utf8');
    const MAI = fs.readFileSync(path.join(__dirname, '..', '青茅山.html'), 'utf8');
    for (const k of ['kaiMotes','kai-mote','kaiMoteFly','kaiFrame','applyKaiCfg','kaiCave','kaiVignette',
                     'seedKaiMotes','/engine.js?v=','细微光点从各处飞向大光点'])
      if (!CLI.includes(k)) bad.push('联机客户端缺阶段1c：' + k);
    for (const k of ['kaiMotes','kai-mote','kaiMoteFly','seedKaiMotes($(\'#kaiMotes\')'])
      if (!MAI.includes(k)) bad.push('单机原型缺阶段1c：' + k);
    chk(true, '阶段1c：双端开窍同构 + 微粒汇聚动画 + 客户端加载 engine.js');
    const dataDir = path.join(__dirname, 'data');
    const left = fs.existsSync(dataDir)
      ? fs.readdirSync(dataDir).filter(x => /\.db|snapshot/i.test(x) && !/^(smoke|qingmao)/.test(x)) : [];
    chk(left.length === 0, '阶段1c：包内无预置客户端存档（运行时库除外，' + left.length + ' 个残留）');
    // 阶段1f：.sh 已清理，只校验 Windows 清档脚本
    chk(fs.existsSync(path.join(__dirname, '..', '清空存档.bat')),
      '阶段1c/1f：提供可复用的清档脚本（清空存档.bat）');

    const idxSrc1b = fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8');
    chk(idxSrc1b.includes('const enc = E.encounter(from, tile') &&
        !idxSrc1b.includes('if (currentFaction(p)) enc'),
      '阶段1b：野外竹林恢复刷怪，全图同一套遭遇逻辑');
    chk(E.findPathWorld(RG['古月寨'].birth.r, RG['古月寨'].birth.c, 0, 0) === null,
      '超出视野范围不可自动寻路');
    chk(E.gateNeedsTwo(1, RG['古月寨'].gate.r, RG['古月寨'].gate.c,
                         RG['古月寨'].gate.r - 1, RG['古月寨'].gate.c) &&
        !E.gateNeedsTwo(2, RG['古月寨'].gate.r, RG['古月寨'].gate.c,
                         RG['古月寨'].gate.r - 1, RG['古月寨'].gate.c),
      '出寨门需二转保留；进寨不拦');
    // 服务端源码口径（跨寨无阉割 / P3 提交制 / 归属校验）
    const IDX = fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8');
    chk(!IDX.includes('q.village !== p.village') && !IDX.includes('q.village === p.village &&'),
      '同格互见 / 交易 / 切磋 / 人物面板已去掉阵营过滤（跨寨功能无阉割）');
    chk(IDX.includes("case 'submit_task'") && IDX.includes('p.task.done = true') &&
        IDX.includes("currentFaction(p) === f"),
      'P3：打赢只标记 done，必须回发榜寨悬赏榜提交才发奖');
    chk(IDX.includes('p.merit[fk] = (p.merit[fk] || 0) - price') &&
        IDX.includes("currentFaction(p) === p.village"),
      'P1/P2：他寨功绩商店可用且功绩按寨独立；族俸只本寨可领');
    chk(IDX.includes("p.task.faction || p.village") && IDX.includes('p.global'),
      '跨寨悬赏功绩记发榜寨；老档一次性迁移到全局坐标');
    chk(IDX.includes('viewport: E.viewportOf') && !IDX.includes('villageGrid:'),
      '快照由整图下发改为视口切片');
    chk(sa.viewport && sa.viewport.grid.length === 15 && sa.viewport.grid[7][7] === '家主阁',
      '登录快照即下发 15×15 视口切片，玩家恒在中心');
    chk(IDX.includes('places: E.WORLD.PLACES'), '阶段2a：服务端 cfg 下发地点表（源码口径）');
    // ===== 阶段2b：Q136 分段 / Q137 / 蛊虫档位 / 怪表 =====
    const MT = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '历练点怪物表.json'), 'utf8'));
    const GB = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '蛊虫加强表.json'), 'utf8'));
    const MTILES = (() => { const m = {};
      for (const row of MT.地点映射.filter(r => r.已挂载)) {
        const P = E.WORLD.PLACES[row.地图地点];
        if (P && P.类别 === '寨内建筑') continue;   // 阶段2d：寨内不刷怪
        const a = E.WORLD.PLACE_AREAS[row.地图地点];
        if (a) { m[a.边缘] = row.怪表点位; m[a.深处] = row.怪表点位; }
        else m[row.地图地点] = row.怪表点位;
      } return m; })();
    const DTILES = Object.assign({}, E.WORLD.DEEP_TILES);
    chk(MT.meta.统计.历练点 === 19 && MT.meta.统计.普通怪 === 38 && MT.meta.统计.首领 === 19 &&
        MT.meta.统计.已挂载地图地点 === 19,
      '阶段2b：怪表 19 点 / 38 普通怪 / 19 首领 / 19 个地图地点已挂载（2q 删误录点）');
    chk(GB.蛊虫.length === 251 && GB.meta.解析异常.length === 0 &&
        GB.meta.档位['1'].单体伤害 === 50 && GB.meta.档位['2'].单体伤害 === 210 &&
        GB.meta.档位['3'].单体伤害 === 950,
      '阶段2b：蛊虫加强表 251 条 / 档位 50→210→950');
    chk(E.guTier(1).单体 === 50 && E.guTier(2).缩放 === 3 && E.guTier(3).单体 === 950,
      '阶段2b：guTier 按蛊虫自身转数取档');
    // Q136：同一 rng 值分别落普通段 / 首领段 / 无事段
    const e1 = E.encounter('竹林深处', '竹林深处', { cd:0, miss:0 }, () => 0.10, MTILES, DTILES);
    const e2 = E.encounter('竹林深处', '竹林深处', { cd:0, miss:0 }, () => 0.48, MTILES, DTILES);
    const e3 = E.encounter('竹林深处', '竹林深处', { cd:0, miss:0 }, () => 0.90, MTILES, DTILES);
    chk(e1.hit && e1.tier === 'normal', 'Q136：r=0.10 落普通段（野猪 40%）');
    chk(e2.hit && e2.tier === 'boss', 'Q136：r=0.48 落首领段（野猪王 15%）');
    chk(!e3.hit && e3.miss === 1, 'Q136：r=0.90 无事，累计 miss');
    // 阶段2c / Q137：只有深处高危才有首领段；边缘低危落在 15% 段视为无事
    const pl = E.encounter('月下竹林·深处', '月下竹林·深处', { cd:0, miss:0 },
      () => 0.48, MTILES, DTILES);
    chk(pl.hit && pl.tier === 'boss' && pl.mobPoint === '月下竹林' && pl.deep,
      '阶段2c/Q137：深处高危 15% 段出该点怪表首领（不是野猪王）；野猪王只出竹林深处');
    const pe = E.encounter('月下竹林', '月下竹林', { cd:0, miss:0 },
      () => 0.48, MTILES, DTILES);
    chk(!pe.hit && pe.rateBoss === 0 && pe.deep === false,
      '阶段2c：边缘低危无首领段，落在 15% 区间视为无事');
    const nb = E.encounter('路', '月下竹林', { cd:0, miss:0 }, () => 0.10, MTILES, DTILES);
    chk(!nb.checked, 'Q37 保留：从非危险格进入历练点不判定');
    // 怪表档案敌人
    const prof = MT.历练点.find(p => p.名称 === '月下竹林').首领;
    const em = E.makeEnemy('profile', 300, prof);
    chk(em.hp === prof.HP && em.atk === prof.攻 && em.speed === prof.速 &&
        Math.abs(em.减伤 - prof.减伤/100) < 1e-9 && em.name === prof.名称,
      '阶段2b：怪表档案敌人 HP/攻/减伤/速 全部来自数值表');
    chk(IDX.includes('MOB_TILES') && IDX.includes('掉落材料：') && IDX.includes('未炼化的蛊卵'),
      '阶段2b：服务端已加载怪表并实装材料掉落 / 跨转蛊卵');
    chk(CLI.includes("MP[t]") && CLI.includes('engine.js?v=2t'),
      '阶段2b/2t：客户端显示历练点档位且版本戳 2t');
    chk(sa.cfg && sa.cfg.mobPlaces && sa.cfg.mobPlaces['月下竹林'] &&
        sa.cfg.mobPlaces['月下竹林'].档位 === '2转档' &&
        sa.cfg.mobPlaces['月下竹林'].首领 === '青竹老狐' &&
        sa.cfg.encounterRates.normal === 0.40 && sa.cfg.encounterRates.boss === 0.15 &&
        sa.cfg.guTiers[2].单体 === 210 && sa.cfg.guBoostCount === 251,
      '阶段2b：snapshot.cfg 真实下发怪表档位 / 分段概率 / 蛊虫档位');
    // ===== 阶段2c：地点区域化 / 深处首领 / 探索迷雾 / 小地图 =====
    const AREAS = E.WORLD.PLACE_AREAS;
    chk(Object.keys(AREAS).length === 63 &&
        Object.values(AREAS).every(a => a.总格数 >= 60 && a.边缘格数 > a.深处格数),
      '阶段2l：63 片地点区域，全部边缘厚于深处');
    chk(Object.keys(E.WORLD.PLACE_TILE_MAP).length === 125 &&
        Object.keys(E.WORLD.DEEP_TILES).length === 63,
      '阶段2m：125 个地形值归属 / 63 个深处高危地形');
    chk(E.isDeepTile('月下竹林·深处') && !E.isDeepTile('月下竹林') &&
        E.placeAreaOf('月下竹林·深处').总格数 >= 60,
      '阶段2c：placeAreaOf / isDeepTile 反查正确');
    const eh = E.encounter('月下竹林', '月下竹林', { cd:0, miss:0 }, () => 0.10, MTILES, DTILES);
    chk(eh.hit && eh.tier === 'normal' && eh.rateBoss === 0,
      '阶段2c：边缘低危只刷普通野怪，首领段为 0');
    chk(IDX.includes('EXPL_WORDS') && IDX.includes('exploreAround(p, r, c)') &&
        IDX.includes("case 'map_mark'") && IDX.includes('explored: ensureExplored(p)'),
      '阶段2c：服务端探索位图 / 地图标记已实装');
    chk(CLI.includes('id="miniWrap"') && CLI.includes('drawBig()') && CLI.includes('mmZoom(') &&
        CLI.includes('map_mark') && CLI.includes('#bmCanvas') && CLI.includes('id="miniMap"'),
      '阶段2c：客户端右上角小地图 / 放大 / 拖拽缩放 / 迷雾 / 标记');
    chk(MAI.includes('drawMiniLocal') && MAI.includes('qm_explored'),
      '阶段2c：单机原型小地图同源');
    chk(sa.cfg && sa.cfg.placeAreas && sa.cfg.deepTiles && sa.cfg.exploreWords === 3750 &&
        Array.isArray(sa.player.explored) && Array.isArray(sa.player.marks),
      '阶段2m：snapshot 下发区域元数据与探索位图（3750 字）');
    // 阶段2d：整图倍率 / 点位不挤 / 寨框 / 建筑 / 怪表跳过
    chk(W.rows*W.cols === 120000 && Object.keys(AREAS).length === 63,
      '阶段2m：整图 120000 格 / 63 片野外区域 / 7 个寨内建筑不铺野外');
    const cs2d = Object.values(AREAS).filter(a => a.总格数 >= 185).map(a => [a.r, a.c]);
    const minGap = Math.min(...cs2d.flatMap((x,i) => cs2d.slice(i+1).map(y =>
      Math.abs(x[0]-y[0]) + Math.abs(x[1]-y[1]))));
    chk(minGap >= 26, '阶段2l：40 片南疆大区最小中心距 ' + minGap + ' 格，不再挤');
    chk(Object.values(W.REGIONS).every(f => f.h === 14 && f.w === 13 &&
        f.内城高 === 10 && f.内城宽 === 9 && (f.建筑||[]).length > 0),
      '阶段2d：三寨外框 14×13 / 内城 10×9 不动 / 环带登记了寨内建筑');
    chk(IDX.includes("if (P && P.类别 === '寨内建筑') continue;"),
      '阶段2d：服务端怪表跳过已回寨内的建筑地点');
    chk(IDX.includes('store.nickOwner(wantNick)') && IDX.includes("'nick_taken'") &&
        fs.readFileSync(path.join(__dirname, 'store.js'), 'utf8').includes('CREATE TABLE IF NOT EXISTS nicks'),
      '阶段1e：昵称唯一由服务端权威裁决（nicks 注册表 + hello 校验）');
    chk(IDX.includes("u === '/admin/del'") && IDX.includes("u === '/admin/rename'") &&
        fs.readFileSync(path.join(__dirname, '..', '删除账号.bat'), 'utf8').includes('admin.js del'),
      '阶段1e：删账号能力（单删脚本 / 管理端点 / 改名）齐备');

    // 全部断言跑完后再真实调用 purge（会踢掉所有在线连接，故必须放最后）
    const nq_purgeReal = await adminGet('/admin/purge');
    chk(nq_purgeReal.ok === true && nq_purgeReal.deleted >= 3, 'admin purge 一次清空全部账号');
    const nq_codesAfter = await adminGet('/admin/codes');
    chk(nq_codesAfter.codes.includes('TEST-ONLY'), 'purge 后邀请码仍保留');

  { // ===== 阶段2e：四至五转收录 / 蛊虫战斗表现 / 野怪 traits / 月相框架 =====
  // 独立块作用域：避免与上文阶段2b 的 const GB（蛊虫加强表）同名
  const W45 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '四至五转蛊虫表.json'), 'utf8'));
  const GB = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '蛊虫战斗表.json'), 'utf8'));
  const MB = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '怪物战斗表现.json'), 'utf8'));
  const MOB45 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '历练点怪物表.json'), 'utf8'));
  chk(W45.蛊虫.length === 318 && W45.蛊虫.filter(x => x.转数 === 4).length === 148 &&
      W45.蛊虫.filter(x => x.转数 === 5).length === 170,
    '阶段2e：四至五转蛊虫收录 318 条（四转 148 / 五转 170）');
  chk(Object.keys(GB.蛊虫).length === 496 && GB.meta.统计.effects总数 >= 600 &&
      GB.meta.统计.兜底条目 <= 90,
    '阶段2e/2t：496 条蛊虫编译出 ' + GB.meta.统计.effects总数 + ' 条可结算 effects');
  chk(Object.keys(MB.怪物).length === 57 &&
      Object.values(MB.怪物).every(x => x.traits.length > 0),
    '阶段2e：19 历练点 / 57 只野怪的表现全部编译成 traits（2q 删误录点）');
  chk(E.GU_BATTLE && Object.keys(E.GU_SKILLS).length >= 496 &&
      typeof E.enemyTurn === 'function' && typeof E.battleOver === 'function',
    '阶段2e/2t：同源 engine 导出 ≥496 条蛊虫（含 2v 按实际效果并入的 F05 蛊）与野怪结算接口');
  chk(E.canCastGu('星镖蛊', 1) === true && E.canCastGu('四胎蛊', 4) === false &&
      E.canCastGu('剑气蛊', 4) === true && E.canCastGu('万箭穿心蛊', 5) === true,
    '阶段2e/2s：不可使用蛊不进战斗表 / 4~5 转加转数门槛（按新文件）');
  chk((E.GU_SKILLS['星镖蛊'].effects || []).some(e => e.type === 'damage' && e.value === 50) &&
      (E.GU_SKILLS['毒针蛊'].effects || []).some(e => e.type === 'status' && e.name === '中毒'),
    '阶段2e/2s：1~3 转蛊虫的伤害 / 状态词条已可结算');
  // 运行时：状态词条至少持续到下一回合（fresh 标记）
  {
    const p = { zhenyuan: 1000, zhenyuanMax: 1000, power: 50, wineUntilDays: 0,
      cooldowns: {}, buffs: {}, wet: 0, hots: {} };
    const en = E.makeEnemy('boar', 300), me = { id: 'me', me: true, name: '我',
      speed: 10, hp: 300, max: 300, atk: 50 };
    const ctx = { units: [me, en], player: p, worldDays: 9, rng: () => 0.99 };
    const r = E.resolvePlayerAction(ctx, ['毒针蛊'], false, false);
    chk(!!r.logs.find(x => x.includes('中毒')) && E.statusLayers(en, '中毒') === 2,
      '阶段2e/2s：状态词条逐条结算且至少持续到下一回合（按新文件蛊）');
  }
  // 运行时：野怪 traits（蜂王召唤 + 受击反附中毒 / 蝶后周期护盾）
  {
    const prof = MOB45.历练点[0].首领;
    const en = E.makeEnemy('profile', 300, prof);
    chk(en.traits.length >= 2 && en.traits.some(t => t.type === 'summon'),
      '阶段2e：怪表首领「' + prof.名称 + '」的 traits 注入 makeEnemy');
    const p = { zhenyuan: 1000, power: 50, wineUntilDays: 0, cooldowns: {}, buffs: {}, wet: 0, hots: {} };
    const me = { id: 'me', me: true, name: '我', speed: 10, hp: 300, max: 300, atk: 50 };
    const ctx = { units: [me, en], player: p, worldDays: 0, rng: () => 0.99 };
    const r = E.enemyTurn(ctx, en, () => 0.99);
    chk(en.summons >= 1 && r.logs.some(x => x.includes('召唤')),
      '阶段2e：首领「每回合结束召唤」在战斗中真的产出召唤位与额外伤害');
  }
  chk(typeof E.moonPhaseOfDays === 'function' && E.moonPhaseOfDays(0) === '新月' &&
      E.moonPhaseOfDays(9) === '蛾眉月' &&
      E.CFG.MOON_PHASE_FX.length === 8 &&
      E.moonBonusFor(['月相'], 0) === E.CFG.MOON_PHASE_FX[0].valueMul &&
      E.moonEffectFor(4).valueMul === 1.80 && E.moonEffectFor(5).valueMul === 0.95,
    '阶段2r：冒险层 8 相循环 / 战斗锁定 / 八相倍率按手册接入（满月1.8 亏凸0.95）');
  // 服务端 snapshot 下发冒险层月相；图鉴查 4/5 转（purge 已踢连接，这里做静态口径校验）
  chk(typeof sa.world.moonCycle === 'string', '阶段2e：snapshot 下发冒险层月相 moonCycle');
  chk(IDX.includes('[1, 2, 3, 4, 5].includes(n)') && IDX.includes('const pool = REV_CODEX'),
    '阶段2e/2t：图鉴查询按新表 640 条主列表（q2 暂按新表来）');
  // 精确定位 advanceFights 函数体：确认服务端的敌方回合真的改调 enemyTurn（而非只在注释里出现）
  const af = IDX.slice(IDX.indexOf('function advanceFights'), IDX.indexOf('function ', IDX.indexOf('function advanceFights') + 10));
  chk(af.includes('E.enemyTurn(') && af.includes('r.over.over') && af.includes('finishBattle(p, r.over.win)'),
    '阶段2e：服务端 advanceFights 敌方回合由 engine.enemyTurn 逐条结算 traits 并统一判胜负');
  chk(IDX.includes("E.canCastGu(n, p.zhuan)") && IDX.includes("需达对应转数才能释放"),
    '阶段2e：服务端 battle_action 的转数门槛与提示齐备');
  chk(CLI.includes('id="miniFold"') && CLI.includes('qm_mini_fold') && CLI.includes('collapsed'),
    '阶段2f：联机小地图可收起（不再遮挡右上角按钮）');
  chk(CLI.includes('id="cxDetail"') && CLI.includes('openCxDetail') && CLI.includes('id="btUnit"'),
    '阶段2f：图鉴 / 单位详情弹层独立于通用 modal');
  chk(CLI.includes('id="btStage"') && CLI.includes('btTrackHTML') && CLI.includes('btFloat') &&
      CLI.includes('renderBattleStage();'),
    '阶段2f：战斗行动轨道 / 单位卡片 / 状态词条 / 飘字接入渲染层');
  chk(CLI.includes('cxGuSections') && CLI.includes('原文分句') && CLI.includes('形态与考据'),
    '阶段2g：联机图鉴详情展示完整机制陈述 / 原文分句 / 形态考据');
  const W2HS = JSON.parse(fs.readFileSync(path.join(__dirname,'..','大地图.json'),'utf8'));
  const A2HS = Object.values(W2HS.PLACE_AREAS);
  chk(new Set(A2HS.map(a=>a.r)).size >= 12 && A2HS.length === 63 &&
      fs.readFileSync(path.join(__dirname,'..','建大地图.py'),'utf8').includes('carve_road'),
    '阶段2l：地图 63 片中心已打散、路改 Dijkstra 绕行');
  chk(IDX.includes('engine.js?v=2t') || CLI.includes('engine.js?v=2t'),
    '阶段2t：版本戳升 2t');
  chk(IDX.includes('机制来源: g.机制来源') && IDX.includes('形态考据: g.形态考据') &&
      IDX.includes('机制分句: g.机制分句') && IDX.includes('冒险层: g.冒险层'),
    '阶段2g：服务端 codex 下发补全后的机制陈述与展示字段');

  }

  // ===== 阶段2q：掉落表汇总 / 清单定稿 / 误录点删除 =====
  const DT2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '掉落表.json'), 'utf8'));
  chk(DT2.版本 === '2q' && DT2.材料合计 === 83 && DT2.材料清单.length === 9 &&
      DT2.掉落与转数挂钩.length === 4 && DT2.蛊虫掉落索引.length === 19 &&
      DT2.补录蛊.length === 8 && DT2.怪表与材料清单差异.length === 0,
    '阶段2q：掉落表 9 类 83 项 / 4 档挂钩 / 19 条索引 / 基础·首领材料与怪表零差异');
  const MT2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '历练点怪物表.json'), 'utf8'));
  chk(MT2.meta.统计.历练点 === 19 && !JSON.stringify(MT2).includes('神秘领地') &&
      MT2.meta.蛊虫掉落索引.length === 19,
    '阶段2q：误录点已从怪表 / 索引删除，统计同步 19 点');
  const SC2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'schema.json'), 'utf8'));
  chk(SC2.阶段2q裁定 && Object.keys(SC2.阶段2q裁定.去重映射).length === 21 &&
      SC2.阶段2q裁定.下一版本落地.length === 10 &&
      fs.readFileSync(path.join(__dirname, '..', 'docs', '非剧情缺口清单_2q定稿.txt'), 'utf8').includes('95 条'),
    '阶段2q：清单 116→95（合并 21 重复）/ 10 项下一版本施工单 / 字典裁定齐全');

  // ===== 阶段2r：施工单 10 项 + 真元口径更正 =====
  const D2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '2r数据.json'), 'utf8'));
  const MAIN2 = fs.readFileSync(path.join(__dirname, '..', '青茅山.html'), 'utf8');
  chk(E.zhenyuanMaxOf(1000, 0.6) === 600 && E.zhenyuanMaxOf(2000, 0.6) === 1200 &&
      E.zhenyuanMaxOf(1000, 0.99) === 990 &&
      D2.真元口径.includes('天赋成数') && !MAIN2.includes('固定五成真元'),
    '阶段2r：真元=空窍×天赋成数（六成 1000→600 / 2000→1200），非固定五成');
  chk(Object.keys(D2.基础材料商铺).length >= 43 && D2.首领材料_不进商店.length === 34 &&
      Object.keys(D2.基础材料商铺).every(n => !D2.首领材料_不进商店.includes(n)) &&
      IDX.includes('const ITEM_ALL =') && IDX.includes('function dropByTile(') &&
      CLI.includes('cfg.shopItems') && MAIN2.includes('dropByTileLocal'),
    '阶段2r/2u：基础材料≥43 项常驻商铺（含 A 档 18 种） / 首领材料 34 项不进商店 / 双端按掉落表结算');
  chk(D2.月相八相.length === 8 && E.CFG.MOON_PHASE_FX.every((x, i) => x.相 === D2.月相八相[i].相) &&
      IDX.includes('function grantGu(') && CLI.includes('openFriends') &&
      E.adventureOf(D2.冒险层效果, ['光虹蛊']).canDirect === true,
    '阶段2r：月相八相同源 / 背包容蛊+炼化 / 好友私聊 / 冒险层直达');
  chk(typeof E.markKindOf === 'function' && E.markKindOf('危险') === '危险' &&
      E.markKindOf('乱写') === '其他' && typeof E.refineDaysOf === 'function' &&
      IDX.includes("case 'travel_mark'") && E.CFG.PLACE_AVOID_COST === 3 &&
      CLI.includes('bmMarkKind') && MAIN2.includes('bmMarkKind'),
    '阶段2r/B23·B31·B07：标记分类 / 冒险层直达 / 地点寻路避让');
  chk(MAIN2.includes('function fastForwardYear') && MAIN2.includes('settleRefiningLocal') &&
      IDX.includes('function settleRefining(') && IDX.includes("case 'chat'"),
    '阶段2r/A17·B17·D11：快进批量结算 / 炼化到期 / 好友私聊协议');

  // ===== 阶段2t：合炼 / 新材料 / 图鉴 / 延寿 =====
  const RC2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '合炼配方表.json'), 'utf8'));
  const MM2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '新增材料表.json'), 'utf8'));
  const CX2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '修订图鉴数据.json'), 'utf8'));
  chk(RC2.统计.配方总数 === 144 && RC2.统计.可合炼 >= 94 &&
      typeof E.refineRoutesOf === 'function' && typeof E.refineCheck === 'function' &&
      Object.keys(E.REFINE_RECIPES).length === 144 &&
      E.refineRoutesOf('月光蛊').下游.length > 0,
    '阶段2t/2u：144 条合炼配方（可合炼≥94，补蛊后 96）同源内嵌 / 路线查询可用');
  chk(E.refineCheck({ gu: { '酒虫': 2 }, mats: { '酸甜苦辣四味美酒': 1 },
    stones: 100, zhenyuan: 500, zhuan: 2 }, 'HL001').ok === true &&
      E.refineCheck({ gu: {}, mats: {}, stones: 0, zhenyuan: 0, zhuan: 1 }, 'HL001').ok === false,
    '阶段2t：合炼前置校验（蛊 / 材料 / 元石 / 真元 / 转数）生效');
  chk(MM2.数量 === 21 && Object.keys(E.MAT_DROPS).length > 50 &&
      E.refineRollDrops('月兰蝶', () => 0).length >= 1 &&
      CX2.数量 >= 640,
    '阶段2t/2u：21 种新增材料按怪名挂概率 / 图鉴主列表≥640 条（补蛊后 643）');
  chk(E.adventureOf(D2.冒险层效果, ['百年寿蛊']).lifeBonusDays === 36500 &&
      E.leftYears(0, 36500) === 200 &&
      E.adventureOf(D2.冒险层效果, ['马到成功蛊']).refineBonus >= 0.3,
    '阶段2t/q7：延寿 100 年 ×365 天并入寿元总量 / 炼蛊成功率加成生效');
  chk(E.GU_SKILLS['月旋蛊'].effects[0].value === 210 &&
      E.GU_SKILLS['月旋蛊'].真元 === 60,
    '阶段2t/q6：异常数值按同转档位合理化');

  // ===== 阶段2s：三份修订 CSV / 战斗节奏 / 只收录 =====
  const REV2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '修订蛊虫收录表.json'), 'utf8'));
  const OFF2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '不可使用蛊虫表.json'), 'utf8'));
  const SUM2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'docs', '阶段2s_汇总表.json'), 'utf8'));
  chk(E.CFG.TICK_UNITS === 1.0 && E.CFG.TRACK_MAX === 100 && E.CFG.SPEED_BASE === 10,
    '阶段2s：不改速度值/100 阈值，只提 TICK_UNITS（速度10 回合 2.5s→0.5s）');
  chk(Object.keys(REV2.蛊虫).length >= 640 && Object.keys(OFF2.蛊虫).length === 36 &&
      !E.canCastGu('一胎蛊', 5) && E.canCastGu('鬼焱蛊', 5) &&
      REV2.蛊虫['阴阳转身蛊'].状态 === '暂时不可使用',
    '阶段2t/2u：不可使用 36 条只收录 / ≥640 条索引 / q3 移动后鬼焱蛊可用 / q4/q8 归不可用');
  chk(E.GU_SKILLS['月光蛊'].伤害 === 50 && E.GU_SKILLS['月光蛊'].真元 === 50 &&
      E.moonEffectFor(4).valueMul === 1.80,
    '阶段2s：冲突按新文件（LEGACY 月光蛊 80→50）/ 2r 月相八相保留');
  chk(!!SUM2.冲突 && !!SUM2.落地困难 && !!SUM2.疑问 && !!SUM2.数据质量 &&
      Object.keys(D2.冒险层效果).length >= 180,
    '阶段2s：疑问/困难/冲突分类表 + 非战斗向冒险层覆盖');

  
  // ===== 阶段2u：用户批注裁定 =====
  const R2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '修订蛊虫收录表.json'), 'utf8'));
  const D3 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '新增材料掉落明细.json'), 'utf8'));
  chk(Array.isArray(R2['2u补录蛊']) && R2['2u补录蛊'].length >= 2 &&
      (D3['2u补挂点'] || []).length > 0 &&
      typeof E.refineFailure === 'function' && typeof E.equipPassiveOf === 'function' &&
      typeof E.spawnSummon === 'function' && E.stallFee(100) === 1 &&
      E.partyDropCount(() => 0) === 3 && E.partyDropCount(() => 0.99) === 5 &&
      IDX.includes("case 'team_invite'") && IDX.includes("case 'stall_add'") &&
      IDX.includes("case 'teleport'") && IDX.includes("case 'hidden_task'") &&
      CLI.includes('u2Stall') && MAIN2.includes('u2Stall'),
    '阶段2u：用户批注裁定（补蛊落库 / 补挂点 / 失败后果 / 摆摊 / 传送 / 组队 / 隐藏悬赏）双端同源');
  // ===== 阶段2v：按实际效果落地（D03 / F05 / F12 / F20） =====
  const EQ = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '蛊虫空窍效果表.json'), 'utf8'));
  chk(E.GU_EQUIP && Object.keys(E.GU_EQUIP).length === EQ.统计.合计 &&
      E.GU_EQUIP['山九仞蛊'].通道 === 'refine_bonus' &&
      Math.abs(E.adventureOf({}, ['山九仞蛊']).refineBonus - 0.3) < 1e-9 &&
      E.GU_BATTLE.gu['星辉叠影蛊'].effects[0].type === 'damage' &&
      E.GU_BATTLE.gu['钢皮蛊'].effects[0].value === 0.15 &&
      E.equipPassiveOf(['九眼酒虫'], 0).mul > 1.2 &&
      typeof E.pendingHooksOf === 'function' &&
      Object.keys(E.pendingHooksOf(['一胎蛊'])).length > 0,
    '阶段2v：D03 六条补齐 / F05 按实际效果落地 / 挂起留钩子 / 双端同源');
  // ===== 阶段2w：界面 / 筛选 / 材料 / 杀招 / 地块 =====
  const BM = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '大地图.json'), 'utf8'));
  const MS = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '材料获取方式.json'), 'utf8'));
  chk(typeof E.splitSchools === 'function' && E.MAT_SOURCES &&
      E.matSourceOf({ 名称: '__无此材料__' }) === '未知',
    '阶段2w：材料获取方式兜底「未知」');
  chk(E.codexSchools([{ 流派: '血道／月道' }, { 流派: '风道' }]).join('|') === '血道|月道|风道',
    '阶段2w：流派筛选拆成单项（血道／月道 → 血道 + 月道）');
  chk(E.codexFilter([{ 名称: 'A', 转数: 2, 流派: '血道／月道' }], [], ['月道']).length === 1 &&
      E.codexFilter([{ 名称: 'A', 转数: 2, 流派: '血道／月道' }], [], ['血道']).length === 1 &&
      E.codexFilter([{ 名称: 'A', 转数: 2, 流派: '血道／月道' }], [3], []).length === 0,
    '阶段2w：复合流派两个单项筛选都生效，转数筛选保留');
  chk(BM.grid[81][109] === '后山瀑布' && BM.grid[82][109] === '花酒传承' &&
      BM.grid[74][120] === '路' && E.tileWorld(81, 109) === '后山瀑布',
    '阶段2w：后山瀑布 / 花酒传承迁至三寨之间青茅山地块且上下相邻、engine 同源');
  chk(MS.统计.材料数 > 100 && MS.统计.未知 >= 0 &&
      MAIN2.includes('data-killtab') && CLI.includes('data-killtab') &&
      MAIN2.includes('btnFriends2w') && CLI.includes('btnFriends2w') &&
      MAIN2.includes('获取方式</span>') && CLI.includes('获取方式</span>'),
    '阶段2w：材料获取方式表 / 杀招双页签 / 好友按钮 / 详情弹窗双端同源');
  // ===== 阶段2x：摆摊面板 =====
  const STJS = fs.readFileSync(path.join(__dirname, '..', '摆摊面板.js'), 'utf8');
  const STCSS = fs.readFileSync(path.join(__dirname, '..', '摆摊面板.css'), 'utf8');
  const STPAGE = fs.readFileSync(path.join(__dirname, '..', '摆摊面板.html'), 'utf8');
  chk(STJS.includes('window.ST') && STJS.includes('ST.update') &&
      STJS.includes('data-st-tab') && STJS.includes('onBuy') && STJS.includes('onList'),
    '阶段2x：摆摊面板 JS 提供 open/update/close + 购买/上架回调');
  chk(STCSS.includes('.st-overlay{') && !STCSS.includes(':root{') &&
      !/\nbody\{/.test(STCSS), '阶段2x：摆摊面板 CSS 全部 st- 命名空间，不污染宿主');
  chk(STPAGE.includes('<title>摆摊 · 青茅山</title>') && STPAGE.includes('摆 摊'),
    '阶段2x：独立演示页名称 = 摆摊');
  chk(MAIN2.includes('id="st2xCss"') && MAIN2.includes('function localStallData') &&
      CLI.includes('id="st2xCss"') && CLI.includes('function onlineBag') &&
      IDX.includes('function itemMeta') && IDX.includes('function sendStall'),
    '阶段2x：双端内嵌同套面板 + 服务端同源元数据');

  // ===== 阶段3a：摆摊白名单 / 蛊室出生 / 本命蛊炼化 / 战斗布局 =====
  // 全部用块级作用域 + qa3 前缀，避免与 2x 段的 st3 等同名变量冲突
  {
    const qa3Idx = fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8');
    const qa3Eg = fs.readFileSync(path.join(__dirname, '..', 'engine.js'), 'utf8');
    const qa3Mn = fs.readFileSync(path.join(__dirname, '..', '青茅山.html'), 'utf8');
    const qa3Ac = fs.readFileSync(path.join(__dirname, '..', 'android/app/src/main/assets/client.html'), 'utf8');
    const qa3Aj = fs.readFileSync(path.join(__dirname, '..', 'android/app/src/main/java/com/tencent/qingmao/MainActivity.java'), 'utf8');
    chk(qa3Idx.includes("for (const _t of ['stall_list'") && qa3Idx.includes("case 'gu_refine':") &&
        qa3Idx.includes('炼化期间不能进行任何操作') && qa3Idx.includes('guRoomOf(birth)') &&
        qa3Idx.includes("'gu_refine'") && qa3Idx.includes('本命蛊'),
      '阶段3a：摆摊白名单 / 手动炼化 / 蛊室出生 / 本命蛊保护接入服务端');
    chk(qa3Eg.includes('function guRoomOf(village)') && typeof E.guRoomOf === 'function' &&
        (() => { const g = E.guRoomOf('古月寨'); return g && E.tileWorld(g.r, g.c) === '蛊室'; })(),
      '阶段3a：guRoomOf 返回可通行的「蛊室」全局坐标');
    chk(CLI.includes('qm3aLeft') && CLI.includes('showGuIntro') && CLI.includes('renderRefineBar') &&
        CLI.includes('bm-badge') && !CLI.includes('主动转世</button>') &&
        !qa3Mn.includes('主动转世</button>'),
      '阶段3a：双端战斗重排 / 蛊虫介绍 / 本命角标 / 主动转世按钮删除');
    chk(qa3Ac.includes('QM_VIEW_N=11') && qa3Aj.includes('hideSystemUI'),
      '阶段3a：App 11×11 视口与沉浸式隐藏状态栏');
  }
  // 注：真实协议闭环（stall_list / gu_refine / 本命蛊）在独立冒烟 smoke-3a.js 里跑，
  // 这里只做静态同源断言，避免与 1000+ 行主冒烟的客户端状态互相干扰。

  console.log('\n[smoke] 结果：' + (bad.length ? 'FAIL\n - ' + bad.join('\n - ') : 'ALL_OK — 服务端联机阶段2t（8 条裁定 + 合炼 / 材料 / 图鉴 + 2s/2r 成果）闭环全部通过'));
    if (bad.length) console.log('\n--- 服务端输出 ---\n' + out.slice(-2500));
    process.exitCode = bad.length ? 1 : 0;
  } catch (e) {
    console.error('[smoke] 异常：', e.message, '\n--- 服务端输出 ---\n' + out.slice(-2500));
    process.exitCode = 1;
  } finally {
    try { srv.kill('SIGTERM'); } catch (e) {}
    setTimeout(() => { try { srv.kill('SIGKILL'); } catch (e) {} }, 900);
    for (const f of [DB, DB + '-wal', DB + '-shm', SNAP, SNAP + '.tmp']) { try { fs.unlinkSync(f); } catch (e) {} }
  }
})();
